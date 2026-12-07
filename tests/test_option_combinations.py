''' End-to-end tests of peel the onion, two phase and super efficiency
    used together, run through the terminal routine and read back from
    the written xlsx file.
'''
import pytest
from openpyxl import load_workbook

import pyDEA.core.utils.run_routine as run_routine
from pyDEA.core.data_processing.parameters import Parameters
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


def _blocks(rows, value_column):
    ''' Splits a sheet into blocks, one per written model. Returns a
        dictionary that maps the model description (the first cell two rows
        above the 'DMU' header) to a dictionary that maps DMU name to the
        value in the given column.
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
        blocks[rows[count - 2][0]] = values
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

    def peel_that_fails_first(*args):
        solution, ranks, state = original(*args)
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

