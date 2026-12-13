''' End-to-end tests of peel the onion, two phase and super efficiency
    used together, run through the terminal routine and read back from
    the written xlsx file.
'''
import pytest
from openpyxl import load_workbook

import pyDEA.core.utils.run_routine as run_routine
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, convert_to_dictionary, read_data)
from pyDEA.core.models.peel_the_onion import EXTREME_EFFICIENT
from pyDEA.core.models import model_base
from pyDEA.core.models.model_progress_bar_decorator import (
    ProgressBarDecorator)
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE,
                                      LP_STATUS_INFEASIBLE_OR_UNBOUNDED,
                                      LP_STATUS_OPTIMAL)
from pyDEA.core.utils.model_builder import build_models
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from pyDEA.core.data_processing.write_data import (
    SUPER_EFFICIENCY_TARGETS_NOTE)
from pyDEA.core.utils.run_routine import RunMethodTerminal


DATA_FILE = 'tests/dataFromDEAbook_page181.xlsx'


@pytest.fixture(autouse=True)
def remove_pickled_files(request):
    request.addfinalizer(clean_up_pickled_files)


def _params(rts, orientation, maximize_slacks='', super_efficiency='',
            peel='yes', dea_form='env'):
    params = Parameters()
    params.update_parameter('DATA_FILE', DATA_FILE)
    params.update_parameter('INPUT_CATEGORIES', 'Doctors; Nurses')
    params.update_parameter('OUTPUT_CATEGORIES', 'Outpatients; Inpatients')
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('RETURN_TO_SCALE', rts)
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('MAXIMIZE_SLACKS', maximize_slacks)
    params.update_parameter('USE_SUPER_EFFICIENCY', super_efficiency)
    params.update_parameter('PEEL_THE_ONION', peel)
    return params


def _run(params, output_dir):
    ''' Runs the terminal routine and returns the rows of every sheet of
        the written xlsx file.
    '''
    output_dir.mkdir()
    RunMethodTerminal(params, '', 'xlsx', str(output_dir)).run(params)
    output_files = list(output_dir.glob('*.xlsx'))
    assert len(output_files) == 1, 'no output file was written'
    workbook = load_workbook(output_files[0], data_only=True)
    try:
        return {sheet.title: list(sheet.values)
                for sheet in workbook.worksheets}
    finally:
        workbook.close()


def _blocks(rows, value_column, heading_offset=2):
    ''' Splits a sheet into blocks, one per written model. Returns a
        dictionary that maps the model description (the first cell
        heading_offset rows above the 'DMU' header) to a dictionary that
        maps DMU name to the value in the given column.
    '''
    blocks = {}
    for count, row in enumerate(rows):
        if row[0] != 'DMU':
            continue
        values = {}
        for dmu_row in rows[count + 1:]:
            if dmu_row[0] is None or dmu_row[0] == 'DMU':
                break
            values[dmu_row[0]] = (dmu_row[value_column]
                                  if len(dmu_row) > value_column else None)
        blocks[rows[count - heading_offset][0]] = values
    return blocks


def _onion_ranks(sheets):
    return _blocks(sheets['OnionRank'], 2)


@pytest.mark.parametrize('orientation', ['input', 'both'])
def test_onion_ranks_are_written_under_their_own_model(orientation,
                                                       tmp_path):
    # With two phase every model has two solutions but one rank list;
    # ranks used to be written under the heading of the next solution, so
    # CRS ranks appeared under 'VRS second phase'.
    combined = _onion_ranks(_run(_params('both', orientation, 'yes'),
                                 tmp_path / 'combined'))
    expected = {}
    for rts in ('CRS', 'VRS'):
        single = _onion_ranks(_run(_params(rts, orientation),
                                   tmp_path / rts))
        expected.update(single)

    assert set(combined) == set(expected)
    assert not any('second phase' in heading for heading in combined)
    for heading, ranks in expected.items():
        assert combined[heading] == ranks, heading


def test_failed_peel_is_reported_for_any_model(monkeypatch, tmp_path,
                                               capsys):
    # The peel status used to be overwritten by the next model, so a failed
    # first peel followed by a successful one showed no error.
    original = run_routine.peel_the_onion_method
    calls = []

    def peel_that_fails_first(*args, **kwargs):
        solution, ranks, state = original(*args, **kwargs)
        calls.append(state)
        return solution, ranks, state and len(calls) > 1

    monkeypatch.setattr(run_routine, 'peel_the_onion_method',
                        peel_that_fails_first)
    _run(_params('both', 'input'), tmp_path / 'out')
    output = capsys.readouterr().out
    assert len(calls) == 2
    assert 'Peel the onion stopped early' in output
    assert 'Successfully solved' not in output


@pytest.mark.parametrize('super_efficiency', ['', 'yes'])
def test_targets_note_with_super_efficiency(super_efficiency, tmp_path):
    # With super efficiency, targets of a DMU with efficiency above 1 lie on
    # the frontier of the other DMUs; every Targets block says so.
    sheets = _run(_params('CRS', 'input', 'yes', super_efficiency, peel=''),
                  tmp_path / 'out')
    rows = sheets['Targets']
    headings = [rows[count - 2 if super_efficiency else count - 1][0]
                for count, row in enumerate(rows) if row[0] == 'DMU']
    assert headings == ['input orientation, CRS',
                        'input orientation, CRS second phase']
    notes = [row[0] for row in rows
             if row[0] == SUPER_EFFICIENCY_TARGETS_NOTE]
    assert len(notes) == (2 if super_efficiency else 0)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_peel_with_super_efficiency_has_standard_tiers(dea_form, rts,
                                                       tmp_path, capsys):
    # Tiers come from the standard model. Super efficiency used to decide
    # them, so under VRS the peel stopped in tier 1 (the VRS super
    # efficiency LP is infeasible for H14 in input and H1 in output
    # orientation) and other DMUs were ranked 'Infeasible/unbounded'.
    standard = _onion_ranks(_run(_params(rts, 'both', dea_form=dea_form),
                                 tmp_path / 'standard'))
    capsys.readouterr()
    super_eff = _onion_ranks(_run(_params(rts, 'both', super_efficiency='yes',
                                          dea_form=dea_form),
                                  tmp_path / 'super'))
    output = capsys.readouterr().out
    assert 'Peel the onion stopped early' not in output
    assert super_eff == standard
    for ranks in super_eff.values():
        assert all(isinstance(rank, int) for rank in ranks.values()), ranks


def _super_efficiency_scores(rts, orientation, dmu_names):
    ''' Super efficiency scores of the given DMUs, computed against the
        given DMUs only.
    '''
    categories, xls_data, _, _ = read_data(DATA_FILE)
    coefficients, _ = convert_to_dictionary(xls_data)
    coefficients = {name: values for name, values in coefficients.items()
                    if name in dmu_names}
    model_input = construct_input_data_instance(categories, coefficients)
    params = _params(rts, orientation, super_efficiency='yes', peel='')
    models, _ = build_models(params, model_input)
    solution = models[0].run()
    scores = {}
    for code in model_input.DMU_codes:
        name = model_input.get_dmu_user_name(code)
        if solution.lp_status[code] == LP_STATUS_OPTIMAL:
            scores[name] = solution.get_efficiency_score(code)
        else:
            scores[name] = EXTREME_EFFICIENT
    return scores


@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
@pytest.mark.parametrize('orientation', ['input', 'output'])
def test_super_efficiency_within_tier(rts, orientation, tmp_path):
    sheets = _run(_params(rts, orientation, super_efficiency='yes'),
                  tmp_path / 'out')
    rows = sheets['OnionRank']
    assert rows[2][:4] == ('DMU', 'Efficiency', 'Tier / Rank',
                           'Super efficiency within tier')
    tiers = _blocks(rows, 2)
    within = _blocks(rows, 3)
    assert len(tiers) == len(within) == 1
    tiers = next(iter(tiers.values()))
    within = next(iter(within.values()))
    assert set(within) == set(tiers)
    if rts == 'VRS':
        # infeasible VRS super efficiency LPs of extreme DMUs
        extreme = 'H14' if orientation == 'input' else 'H1'
        assert within[extreme] == EXTREME_EFFICIENT
        assert tiers[extreme] == 1
    for tier in sorted(set(tiers.values())):
        in_play = [name for name, rank in tiers.items() if rank >= tier]
        expected = _super_efficiency_scores(rts, orientation, in_play)
        for name, rank in tiers.items():
            if rank != tier:
                continue
            if isinstance(expected[name], str):
                assert within[name] == expected[name], name
            else:
                assert within[name] == pytest.approx(expected[name],
                                                     abs=1e-6), name
                if tier < max(tiers.values()):
                    assert within[name] >= 1 - 1e-6, name


def test_no_within_tier_column_without_super_efficiency(tmp_path):
    rows = _run(_params('VRS', 'input'), tmp_path / 'out')['OnionRank']
    assert rows[2][:3] == ('DMU', 'Efficiency', 'Tier / Rank')
    assert len(rows[2]) == 3 or rows[2][3] is None


@pytest.mark.parametrize('rts', ['CRS', 'VRS', 'both'])
def test_two_phase_super_efficiency_and_peel_together(rts, tmp_path,
                                                      capsys):
    standard = _onion_ranks(_run(_params(rts, 'both'),
                                 tmp_path / 'standard'))
    capsys.readouterr()
    sheets = _run(_params(rts, 'both', 'yes', 'yes'), tmp_path / 'all')
    output = capsys.readouterr().out
    assert 'Peel the onion stopped early' not in output
    assert 'Successfully solved' in output

    # tiers and their headings match plain peel the onion
    assert _onion_ranks(sheets) == standard
    within = _blocks(sheets['OnionRank'], 3)
    for heading, values in within.items():
        assert set(values) == set(standard[heading]), heading
        assert all(value is not None for value in values.values()), heading

    # every first and second phase solution is written, and every Targets
    # block has the super efficiency note
    efficiency = _blocks(sheets['EfficiencyScores'], 1, heading_offset=1)
    assert set(efficiency) == (
        set(standard) | {heading + ' second phase' for heading in standard})
    notes = [row for row in sheets['Targets']
             if row[0] == SUPER_EFFICIENCY_TARGETS_NOTE]
    assert len(notes) == len(efficiency)


def test_two_phase_super_efficiency_and_peel_with_categories(tmp_path,
                                                             capsys):
    def params(maximize_slacks, super_efficiency):
        p = _params('VRS', 'input', maximize_slacks, super_efficiency)
        p.update_parameter('DATA_FILE', 'tests/categorical_test.xlsx')
        p.update_parameter('INPUT_CATEGORIES', 'rein')
        p.update_parameter('OUTPUT_CATEGORIES', 'aus')
        p.update_parameter('CATEGORICAL_CATEGORY', 'category')
        return p

    standard = _onion_ranks(_run(params('', ''), tmp_path / 'standard'))
    capsys.readouterr()
    sheets = _run(params('yes', 'yes'), tmp_path / 'all')
    assert 'Peel the onion stopped early' not in capsys.readouterr().out
    assert _onion_ranks(sheets) == standard
    within = next(iter(_blocks(sheets['OnionRank'], 3).values()))
    assert set(within) == set(next(iter(standard.values())))


@pytest.mark.parametrize('orientation', ['input', 'output'])
def test_within_tier_label_when_highs_cannot_tell_infeasible_from_unbounded(
        orientation, monkeypatch, tmp_path):
    # HiGHS presolve often proves a super efficiency LP has no optimal
    # solution without saying whether it is infeasible or unbounded. Such
    # DMUs must still be labelled extreme efficient, not 'Infeasible or
    # unbounded'.
    params = _params('VRS', orientation, super_efficiency='yes')
    expected = _blocks(_run(params, tmp_path / 'plain')['OnionRank'], 3)

    real_solve_lp = model_base.solve_lp
    statuses = []

    def solve_lp(lp_model, options=None, **kwargs):
        status = real_solve_lp(lp_model, options, **kwargs)
        if status == LP_STATUS_INFEASIBLE:
            status = LP_STATUS_INFEASIBLE_OR_UNBOUNDED
            lp_model.pydea_lp_status = status
        statuses.append(status)
        return status

    monkeypatch.setattr(model_base, 'solve_lp', solve_lp)
    within = _blocks(_run(params, tmp_path / 'combined')['OnionRank'], 3)
    assert LP_STATUS_INFEASIBLE_OR_UNBOUNDED in statuses
    assert within == expected
    values = next(iter(within.values())).values()
    assert EXTREME_EFFICIENT in values


def test_failed_peel_message_does_not_guess_the_cause(monkeypatch, tmp_path,
                                                     capsys):
    # A peel can fail on any non-optimal status, solver errors included,
    # so the message must not claim the LP is infeasible or unbounded.
    original = run_routine.peel_the_onion_method

    def failing_peel(*args, **kwargs):
        solution, ranks, _ = original(*args, **kwargs)
        return solution, ranks, False

    monkeypatch.setattr(run_routine, 'peel_the_onion_method', failing_peel)
    _run(_params('CRS', 'input'), tmp_path / 'out')
    output = capsys.readouterr().out
    assert ('Peel the onion stopped early because an LP has no optimal '
            'solution in: input orientation, CRS') in output
    assert 'infeasible or unbounded' not in output


class _CountingRun(RunMethodTerminal):
    ''' Terminal run that counts progress updates the way the GUI does:
        init_before_run sizes the bar, decorated models step it.
    '''
    def init_before_run(self, nb_models, coefficients):
        self.budget = nb_models * len(coefficients)
        self.steps = 0

    def decorate_model(self, model_obj):
        run = self

        class Counter:
            def set(self, value):
                run.steps += 1

        return ProgressBarDecorator(model_obj, Counter())


@pytest.mark.parametrize('maximize_slacks, super_efficiency',
                         [('', ''), ('yes', ''), ('', 'yes'),
                          ('yes', 'yes')])
def test_peel_does_not_overrun_the_progress_bar(maximize_slacks,
                                                super_efficiency, tmp_path):
    # The model that decides tiers is solved once per tier; counting those
    # solves made the GUI bar overrun its budget, which a ttk progress bar
    # shows by wrapping around to empty.
    params = _params('both', 'both', maximize_slacks, super_efficiency)
    output_dir = tmp_path / 'out'
    output_dir.mkdir()
    run = _CountingRun(params, '', 'xlsx', str(output_dir))
    run.run(params)
    assert 0 < run.steps <= run.budget
