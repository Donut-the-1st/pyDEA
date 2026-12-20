''' Tests for the slacks-based measure (SBM) model of Tone (2001).

    Scores are compared with hand-derived values and with an independent
    reference written directly with PuLP from Tone's formulation: the
    oriented models without the Charnes-Cooper transformation, and the
    non-oriented model with its own transformation.
'''
import datetime

import pulp
import pytest
from openpyxl import load_workbook

import pyDEA.core.utils.model_factory as factory
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.read_data import (construct_input_data_instance,
                                                  convert_to_dictionary,
                                                  read_data)
from pyDEA.core.models.peel_the_onion import peel_the_onion_method
from pyDEA.core.utils.dea_utils import clean_up_pickled_files, solve_lp
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL, LP_STATUS_UNBOUNDED
from pyDEA.core.utils.run_routine import RunMethodTerminal

TOL = 1e-6

SMALL_CATEGORIES = ['I1', 'I2', 'O1', 'O2']
SMALL_DATA = {'A': [1, 3, 1, 1],
              'B': [2, 1, 1, 1],
              'C': [3, 1, 1, 1],
              'D': [2, 1, 1, 0.5],
              'E': [4, 4, 1, 1]}

# hand-derived SBM scores of SMALL_DATA under CRS: C has an input slack of 1
# (dominated by B), D an output slack of 0.5 (dominated by B) and E is
# projected onto B with input slacks 2 and 3
EXPECTED_SMALL_CRS = {
    'input': {'A': 1, 'B': 1, 'C': 5 / 6, 'D': 1, 'E': 3 / 8},
    'output': {'A': 1, 'B': 1, 'C': 1, 'D': 2 / 3, 'E': 5 / 12},
    'non': {'A': 1, 'B': 1, 'C': 5 / 6, 'D': 2 / 3, 'E': 3 / 8}}


@pytest.fixture(autouse=True)
def remove_pickled_files(request):
    request.addfinalizer(clean_up_pickled_files)


def _make_params(inputs, outputs, orientation, rts, model_type='SBM',
                 **extra):
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', '; '.join(inputs))
    params.update_parameter('OUTPUT_CATEGORIES', '; '.join(outputs))
    params.update_parameter('DEA_FORM', 'env')
    params.update_parameter('RETURN_TO_SCALE', rts)
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('MODEL_TYPE', model_type)
    for name, value in extra.items():
        params.update_parameter(name, value)
    return params


def _run(categories, data, inputs, outputs, orientation, rts, **extra):
    ''' Builds the model the same way the application does and runs it.

        Returns:
            tuple: (input data, solution, model, dict that maps DMU names to
                    internal DMU codes)
    '''
    model_input = construct_input_data_instance(categories, data)
    params = _make_params(inputs, outputs, orientation, rts, **extra)
    factory.add_input_and_output_categories(params, model_input)
    model = factory.create_model(params, model_input)
    solution = model.run()
    codes = {name: code for code, name in
             model_input.DMU_code_to_user_name.items()}
    return model_input, solution, model, codes


def _load(file_name):
    categories, xls_data, _, _ = read_data(file_name)
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    assert has_same_dmus is False
    return categories, coefficients


def _reference(categories, data, inputs, outputs, orientation, rts,
               weakly=(), non_discretionary=(), reference_set=None):
    ''' Independent SBM scores, written directly with PuLP from Tone's
        model. Categories that are weakly disposable have no slack;
        non-discretionary categories and categories with a zero value for
        the DMU under consideration are left out of the averages.

        Returns:
            dict of str to double: DMU name to score.
    '''
    def value(dmu, category):
        return data[dmu][categories.index(category)]

    scores = {}
    for dmu_o in data:
        dmus = list(data) if reference_set is None else reference_set(dmu_o)
        problem = pulp.LpProblem('reference', pulp.LpMinimize)
        lambdas = {dmu: problem.add_variable('l_{0}'.format(dmu), 0)
                   for dmu in dmus}
        s_in = {i: problem.add_variable('sin_{0}'.format(i), 0) for i in inputs
                if i not in weakly}
        s_out = {r: problem.add_variable('sout_{0}'.format(r), 0)
                 for r in outputs if r not in weakly}
        avg_in = [i for i in s_in if i not in non_discretionary and
                  value(dmu_o, i) != 0]
        avg_out = [r for r in s_out if r not in non_discretionary and
                   value(dmu_o, r) != 0]
        if orientation == 'non':
            t = problem.add_variable('t', 0)
            scale = t
        else:
            t = None
            scale = 1
        for i in inputs:
            row = pulp.lpSum(lambdas[d] * value(d, i) for d in dmus)
            if i in s_in:
                row += s_in[i]
            problem += row == scale * value(dmu_o, i)
        for r in outputs:
            row = pulp.lpSum(lambdas[d] * value(d, r) for d in dmus)
            if r in s_out:
                row -= s_out[r]
            problem += row == scale * value(dmu_o, r)
        if rts == 'VRS':
            problem += pulp.lpSum(lambdas.values()) == scale
        input_term = pulp.lpSum(s_in[i] * (1 / (len(avg_in) *
                                                value(dmu_o, i)))
                                for i in avg_in)
        output_term = pulp.lpSum(s_out[r] * (1 / (len(avg_out) *
                                                  value(dmu_o, r)))
                                 for r in avg_out)
        if orientation == 'input':
            problem += 1 - input_term
        elif orientation == 'output':
            problem.sense = pulp.LpMaximize
            problem += output_term + 0
        else:
            problem += t - input_term
            problem += t + output_term == 1
        assert solve_lp(problem) == LP_STATUS_OPTIMAL, dmu_o
        objective = pulp.value(problem.objective)
        if orientation == 'output':
            scores[dmu_o] = 1 / (1 + objective)
        else:
            scores[dmu_o] = objective
    return scores


def _assert_scores(solution, codes, expected, tol=TOL):
    for name, score in expected.items():
        code = codes[name]
        assert solution.lp_status[code] == LP_STATUS_OPTIMAL, name
        assert abs(solution.get_efficiency_score(code) - score) < tol, (
            name, solution.get_efficiency_score(code), score)


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
def test_sbm_small_hand_checked(orientation):
    _, solution, _, codes = _run(SMALL_CATEGORIES, SMALL_DATA,
                                 ['I1', 'I2'], ['O1', 'O2'],
                                 orientation, 'CRS')
    _assert_scores(solution, codes, EXPECTED_SMALL_CRS[orientation])


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_matches_reference(orientation, rts):
    for categories, data in [(SMALL_CATEGORIES, SMALL_DATA),
                             _load('tests/DEA_example_data.xlsx')]:
        _, solution, _, codes = _run(categories, data, ['I1', 'I2'],
                                     ['O1', 'O2'], orientation, rts)
        _assert_scores(solution, codes, _reference(
            categories, data, ['I1', 'I2'], ['O1', 'O2'], orientation, rts))


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_strong_duality(orientation, rts):
    ''' The score equals 1 - sum(v * x_o) + sum(u * y_o) (+ the VRS dual),
        and the weights are bounded below as in Tone's dual.
    '''
    categories, data = _load('tests/DEA_example_data.xlsx')
    model_input, solution, _, codes = _run(categories, data, ['I1', 'I2'],
                                           ['O1', 'O2'], orientation, rts)
    for code in codes.values():
        score = solution.get_efficiency_score(code)
        x_term = sum(solution.get_input_dual(code, i) *
                     model_input.coefficients[code, i] for i in ['I1', 'I2'])
        y_term = sum(solution.get_output_dual(code, r) *
                     model_input.coefficients[code, r] for r in ['O1', 'O2'])
        vrs_term = solution.get_VRS_dual(code) if rts == 'VRS' else 0
        assert abs(1 - x_term + y_term + vrs_term - score) < 1e-5, code
        if orientation != 'output':
            for i in ['I1', 'I2']:
                assert solution.get_input_dual(code, i) * 2 * \
                    model_input.coefficients[code, i] > 1 - 1e-5


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_units_invariance(orientation, rts):
    categories, data = _load('tests/DEA_example_data.xlsx')
    scaled = {dmu: [value * 1000 if index == categories.index('I1') else
                    value for index, value in enumerate(values)]
              for dmu, values in data.items()}
    _, solution, _, codes = _run(categories, data, ['I1', 'I2'],
                                 ['O1', 'O2'], orientation, rts)
    _, scaled_solution, _, scaled_codes = _run(
        categories, scaled, ['I1', 'I2'], ['O1', 'O2'], orientation, rts)
    for name, code in codes.items():
        assert abs(solution.get_efficiency_score(code) -
                   scaled_solution.get_efficiency_score(
                       scaled_codes[name])) < 1e-6, name


@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_properties_against_radial(rts):
    ''' SBM scores never exceed radial scores of the same orientation, the
        non-oriented score never exceeds either oriented score, VRS scores
        are never below CRS scores, and a DMU is SBM efficient exactly when
        the two-phase model gives theta = 1 and zero slacks.
    '''
    categories, data = _load('tests/DEA_example_data.xlsx')
    args = (categories, data, ['I1', 'I2'], ['O1', 'O2'])
    sbm = {o: _run(*args, o, rts)[1] for o in ['input', 'output', 'non']}
    _, _, _, codes = _run(*args, 'non', rts)
    for orientation in ['input', 'output']:
        model_input, radial, _, _ = _run(*args, orientation, rts,
                                         model_type='radial')
        for code in codes.values():
            assert sbm[orientation].get_efficiency_score(code) <= \
                radial.get_efficiency_score(code) + TOL
            assert sbm['non'].get_efficiency_score(code) <= \
                sbm[orientation].get_efficiency_score(code) + TOL
    if rts == 'VRS':
        crs = _run(*args, 'non', 'CRS')[1]
        for code in codes.values():
            assert sbm['non'].get_efficiency_score(code) >= \
                crs.get_efficiency_score(code) - TOL

    two_phase_input = construct_input_data_instance(categories, data)
    params = _make_params(['I1', 'I2'], ['O1', 'O2'], 'input', rts,
                          model_type='radial', MAXIMIZE_SLACKS='yes')
    factory.add_input_and_output_categories(params, two_phase_input)
    model = factory.create_model(params, two_phase_input)
    first = model.run()
    second = model.second_solution
    for code in codes.values():
        lambdas = second.get_lambda_variables(code)
        theta = first.get_efficiency_score(code)
        coeff = two_phase_input.coefficients
        slack_total = sum(
            abs(theta * coeff[code, i] - sum(v * coeff[d, i] for d, v in
                                             lambdas.items()))
            for i in ['I1', 'I2']) + sum(
            abs(sum(v * coeff[d, r] for d, v in lambdas.items()) -
                coeff[code, r]) for r in ['O1', 'O2'])
        strongly_efficient = abs(theta - 1) < TOL and slack_total < 1e-4
        assert (abs(sbm['non'].get_efficiency_score(code) - 1) < TOL) == \
            strongly_efficient, code


def test_sbm_lambdas_and_slacks():
    ''' Lambda variables are L / t: their targets equal x - s- and y + s+,
        so no target exceeds the input or falls short of the output.
    '''
    model_input, solution, _, codes = _run(SMALL_CATEGORIES, SMALL_DATA,
                                           ['I1', 'I2'], ['O1', 'O2'],
                                           'non', 'CRS')
    # E is projected onto B, but the optimum is not unique: with lambda_B = k
    # for any k in [1, 2] the score is 3k/8 / k = 3/8 (CBC returns k = 1,
    # HiGHS k = 2), so check the range rather than one vertex
    lambdas = solution.get_lambda_variables(codes['E'])
    assert set(lambdas) == {codes['B']}
    assert 1 - TOL <= lambdas[codes['B']] <= 2 + TOL
    for code in codes.values():
        lambdas = solution.get_lambda_variables(code)
        for category in ['I1', 'I2', 'O1', 'O2']:
            target = sum(value * model_input.coefficients[dmu, category]
                         for dmu, value in lambdas.items())
            original = model_input.coefficients[code, category]
            if category.startswith('I'):
                assert target <= original + TOL
            else:
                assert target >= original - TOL


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_does_not_depend_on_previous_dmu(orientation, rts):
    ''' The LP is updated for each DMU: solving each DMU on a fresh LP must
        give the same scores as solving all DMUs in a row.
    '''
    categories, data = _load('tests/DEA_example_data.xlsx')
    model_input, solution, model, codes = _run(
        categories, data, ['I1', 'I2'], ['O1', 'O2'], orientation, rts)
    for code in sorted(codes.values(), reverse=True):
        fresh = model._create_solution()
        model._create_lp()
        model.run_for_one_DMU(code, fresh)
        assert abs(fresh.get_efficiency_score(code) -
                   solution.get_efficiency_score(code)) < TOL, code


@pytest.mark.parametrize('orientation', ['output', 'non'])
def test_sbm_weakly_disposable(orientation):
    _, solution, _, codes = _run(SMALL_CATEGORIES, SMALL_DATA,
                                 ['I1', 'I2'], ['O1', 'O2'], orientation,
                                 'CRS', WEAKLY_DISPOSAL_CATEGORIES='O2')
    expected = _reference(SMALL_CATEGORIES, SMALL_DATA, ['I1', 'I2'],
                          ['O1', 'O2'], orientation, 'CRS', weakly={'O2'})
    _assert_scores(solution, codes, expected)
    # without a slack on O2, D's shortfall in O2 is no longer counted
    assert abs(solution.get_efficiency_score(codes['D']) - 1) < TOL


@pytest.mark.parametrize('orientation, category', [
    ('input', 'I1'), ('output', 'O2'), ('non', 'I1'), ('non', 'O2')])
def test_sbm_non_discretionary(orientation, category):
    categories, data = _load('tests/DEA_example_data.xlsx')
    _, solution, _, codes = _run(categories, data, ['I1', 'I2'],
                                 ['O1', 'O2'], orientation, 'VRS',
                                 NON_DISCRETIONARY_CATEGORIES=category)
    _assert_scores(solution, codes, _reference(
        categories, data, ['I1', 'I2'], ['O1', 'O2'], orientation, 'VRS',
        non_discretionary={category}))


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
def test_sbm_zero_data(orientation):
    ''' A zero value leaves that category out of the averages of that DMU
        only, and a warning names the category.
    '''
    data = dict(SMALL_DATA)
    data['F'] = [0, 2, 1, 0]
    data['G'] = [3, 3, 1, 0.5]
    _, solution, model, codes = _run(SMALL_CATEGORIES, data, ['I1', 'I2'],
                                     ['O1', 'O2'], orientation, 'CRS')
    _assert_scores(solution, codes, _reference(
        SMALL_CATEGORIES, data, ['I1', 'I2'], ['O1', 'O2'], orientation,
        'CRS'))
    warnings = solution.get_numerical_warnings(codes['F'])
    assert (any('I1' in warning for warning in warnings) ==
            (orientation != 'output'))
    assert (any('O2' in warning for warning in warnings) ==
            (orientation != 'input'))
    assert solution.get_numerical_warnings(codes['G']) == []


@pytest.mark.parametrize('orientation', ['output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'NDRS'])
def test_sbm_zero_input_dmu_gives_unbounded_status(orientation, rts):
    ''' Under CRS or NDRS, a DMU with zero inputs and positive outputs
        lets outputs grow without bound for no inputs, so t = 0 is optimal
        for every DMU. The run must not divide by t: each DMU gets the
        unbounded status and a warning, and the results can be written.
    '''
    categories = ['I1', 'O1']
    data = {'A': [0, 1], 'B': [1, 1], 'C': [2, 1]}
    _, solution, _, codes = _run(categories, data, ['I1'], ['O1'],
                                 orientation, rts)
    for code in codes.values():
        assert solution.lp_status[code] == LP_STATUS_UNBOUNDED
        assert code not in solution.efficiency_scores
        warnings = solution.get_numerical_warnings(code)
        assert any('t = 0' in warning for warning in warnings), warnings

    params = _make_params(['I1'], ['O1'], orientation, rts)

    class Sheet:
        def write(self, row, column, value):
            pass

    class Writer:
        def add_sheet(self, name):
            return Sheet()

    FileWriter(params, Writer(), datetime.datetime.today(), 0).write_data(
        solution, 'SBM')


@pytest.mark.parametrize('orientation', ['output', 'non'])
def test_sbm_zero_input_dmu_under_vrs_is_solved(orientation):
    # under VRS the sum of lambda variables equals t, so t = 0 is not
    # feasible and every DMU has an optimal solution
    categories = ['I1', 'O1']
    data = {'A': [0, 1], 'B': [1, 1], 'C': [2, 1]}
    _, solution, _, codes = _run(categories, data, ['I1'], ['O1'],
                                 orientation, 'VRS')
    for code in codes.values():
        assert solution.lp_status[code] == LP_STATUS_OPTIMAL


def _fill_with(t_value, peer_value):
    ''' Solves SMALL_DATA, then fills a fresh solution for D after setting
        t and the lambda variable of B to the given values.
    '''
    _, _, model, codes = _run(SMALL_CATEGORIES, SMALL_DATA, ['I1', 'I2'],
                              ['O1', 'O2'], 'output', 'CRS')
    model._variables['t'].varValue = t_value
    model._variables[codes['B']].varValue = peer_value
    solution = model._create_solution()
    model._fill_solution(codes['D'], solution)
    return solution, codes


def test_sbm_solver_noise_in_lambda_is_not_a_peer():
    # with t = 0.01, noise L = 5e-12 would become lambda = 5e-10, above
    # ZERO_TOLERANCE, if the tolerance were applied after dividing by t
    solution, codes = _fill_with(0.01, 5e-12)
    assert solution.lp_status[codes['D']] == LP_STATUS_OPTIMAL
    assert codes['B'] not in solution.get_lambda_variables(codes['D'])


def test_sbm_lambda_above_noise_is_divided_by_t():
    solution, codes = _fill_with(0.5, 0.25)
    assert solution.get_lambda_variables(codes['D'])[codes['B']] == 0.5


@pytest.mark.parametrize('t_value', [0, 3e-10, 1e-7])
def test_sbm_t_near_zero_counts_as_zero(t_value):
    # solver noise can leave t slightly above 0 in the degenerate case,
    # which would give lambda variables of about 1 / t
    solution, codes = _fill_with(t_value, 0.25)
    assert solution.lp_status[codes['D']] == LP_STATUS_UNBOUNDED
    assert codes['D'] not in solution.efficiency_scores


def test_sbm_categorical():
    ''' Each DMU is compared with the DMUs of its own and lower categories.
    '''
    categories, data = _load('tests/categorical_test_from_book.xlsx')
    inputs, outputs = ['Area', 'Books', 'Staff'], ['Regist', 'Borrow']
    _, solution, _, codes = _run(categories, data, inputs, outputs, 'non',
                                 'VRS', CATEGORICAL_CATEGORY='Category')
    index = categories.index('Category')

    def reference_set(dmu_o):
        return [dmu for dmu in data
                if int(data[dmu][index]) <= int(data[dmu_o][index])]
    _assert_scores(solution, codes, _reference(
        categories, data, inputs, outputs, 'non', 'VRS',
        reference_set=reference_set))


@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_sbm_peel_the_onion(rts):
    ''' Peel tiers are strong-efficiency tiers: DMUs whose reference SBM
        score is 1 among the DMUs still in play.
    '''
    categories, data = _load('tests/DEA_example_data.xlsx')
    model_input = construct_input_data_instance(categories, data)
    params = _make_params(['I1', 'I2'], ['O1', 'O2'], 'non', rts,
                          PEEL_THE_ONION='yes')
    factory.add_input_and_output_categories(params, model_input)
    model = factory.create_model(params, model_input)
    _, ranks, state = peel_the_onion_method(model)
    assert state is True
    remaining = set(data)
    tier = 1
    while remaining:
        scores = _reference(categories, {d: data[d] for d in remaining},
                            ['I1', 'I2'], ['O1', 'O2'], 'non', rts)
        tier_dmus = {d for d, score in scores.items()
                     if abs(score - 1) < TOL} or set(remaining)
        for dmu in tier_dmus:
            code = model_input._DMU_user_name_to_code[dmu]
            assert ranks[code] == tier, (dmu, ranks[code], tier)
        remaining -= tier_dmus
        tier += 1


# end-to-end output of SBM runs, through the terminal routine and the
# written xlsx file

PAGE181 = 'tests/dataFromDEAbook_page181.xlsx'


def _terminal_params(rts, orientation, **extra):
    params = _make_params(['Doctors', 'Nurses'],
                          ['Outpatients', 'Inpatients'], orientation, rts,
                          **extra)
    params.update_parameter('DATA_FILE', PAGE181)
    return params


def _run_terminal(params, output_dir, output_format='xlsx'):
    ''' Runs the terminal routine and returns the rows of every sheet of
        the written xlsx file, or the names of the written files for csv.
    '''
    output_dir.mkdir()
    RunMethodTerminal(params, '', output_format, str(output_dir)).run(params)
    if output_format != 'xlsx':
        return sorted(path.name for path in output_dir.iterdir())
    output_files = list(output_dir.glob('*.xlsx'))
    assert len(output_files) == 1, 'no output file was written'
    workbook = load_workbook(output_files[0], data_only=True)
    try:
        return {sheet.title: list(sheet.values)
                for sheet in workbook.worksheets}
    finally:
        workbook.close()


def test_sbm_output_sheets(tmp_path):
    sheets = _run_terminal(_terminal_params('CRS', 'non'), tmp_path / 'out')
    assert 'WeightedData' not in sheets
    assert {'EfficiencyScores', 'Peers', 'PeerCount', 'InputOutputWeights',
            'Targets', 'Parameters'} <= set(sheets)
    assert sheets['EfficiencyScores'][0][0] == 'SBM non-oriented, CRS'
    parameters = {row[0]: row[1] for row in sheets['Parameters'][3:]}
    assert parameters['MODEL_TYPE'] == 'SBM'

    categories, data = _load(PAGE181)
    model_input, solution, _, codes = _run(
        categories, data, ['Doctors', 'Nurses'],
        ['Outpatients', 'Inpatients'], 'non', 'CRS')
    rows = sheets['Targets']
    header = next(count for count, row in enumerate(rows)
                  if row[0] == 'DMU')
    assert rows[header][:6] == ('DMU', 'Category', 'Original', 'Target',
                                'Radial', 'Non-radial')
    dmu = None
    checked = 0
    for row in rows[header + 1:]:
        if isinstance(row[0], str):
            dmu = row[0]  # the row below a DMU's name holds its score
        if row[1] is None:
            continue
        original, target, radial, non_radial = row[2:6]
        # all of the gap is non-radial in SBM
        assert radial == 0
        assert abs(target - original - non_radial) < 1e-9
        # CBC reports about 8 significant digits, so compare relative to
        # the size of the data
        tol = 1e-7 * max(1, abs(original))
        if row[1] in ('Doctors', 'Nurses'):
            assert target <= original + tol
        else:
            assert target >= original - tol
        checked += 1
        assert abs(solution.get_efficiency_score(codes[dmu]) -
                   dict((r[0], r[1]) for r in sheets['EfficiencyScores'][2:]
                        if r[0] is not None)[dmu]) < 1e-9
    assert checked == 4 * len(data)


def test_sbm_output_zero_data_note(tmp_path):
    # a zero value is reported on the Targets sheet of the DMU it belongs to
    params = _make_params(['I1', 'I2'], ['O1', 'O2'], 'non', 'CRS')
    data = dict(SMALL_DATA)
    data['F'] = [0, 2, 1, 1]
    _, solution, _, codes = _run(SMALL_CATEGORIES, data, ['I1', 'I2'],
                                 ['O1', 'O2'], 'non', 'CRS')
    writer_sheets = {}

    class Sheet:
        def __init__(self, name):
            self.name = name
            self.cells = {}

        def write(self, row, column, value):
            self.cells[row, column] = value

    class Writer:
        def add_sheet(self, name):
            sheet = Sheet(name)
            writer_sheets[name] = sheet
            return sheet

    file_writer = FileWriter(params, Writer(), datetime.datetime.today(), 0)
    file_writer.write_data(solution, 'SBM non-oriented, CRS')
    targets = next(sheet for sheet in writer_sheets.values()
                   if sheet.name == 'Targets')
    notes = [value for (row, column), value in targets.cells.items()
             if column == 0 and isinstance(value, str) and
             'left out of the average' in value]
    assert notes == ['F: SBM: I1 is zero and is left out of the average of '
                     'slack ratios of this DMU']


@pytest.mark.parametrize('orientation', ['both', 'non'])
def test_sbm_no_returns_to_scale_labels(orientation, tmp_path):
    ''' SBM runs with RTS = both get no returns-to-scale labels, so the
        Peers sheet has no classification column; the CRS and VRS blocks
        are both written.
    '''
    sheets = _run_terminal(_terminal_params('both', orientation),
                           tmp_path / 'out')
    headings = [row[0] for row in sheets['EfficiencyScores']
                if isinstance(row[0], str) and row[0].startswith('SBM')]
    expected = 4 if orientation == 'both' else 2
    assert len(headings) == expected
    for row in sheets['Peers']:
        assert 'Classification' not in row


def test_sbm_everything_supported_together(tmp_path):
    ''' Peel the onion, categorical DMUs, weakly disposable and
        non-discretionary categories and RTS = both in one SBM run, written
        to xlsx and to csv.
    '''
    params = _make_params(['Area', 'Books', 'Staff'], ['Regist', 'Borrow'],
                          'non', 'both', PEEL_THE_ONION='yes',
                          CATEGORICAL_CATEGORY='Category',
                          WEAKLY_DISPOSAL_CATEGORIES='Staff',
                          NON_DISCRETIONARY_CATEGORIES='Area')
    params.update_parameter('DATA_FILE',
                            'tests/categorical_test_from_book.xlsx')
    sheets = _run_terminal(params, tmp_path / 'xlsx')
    assert 'OnionRank' in sheets
    assert 'WeightedData' not in sheets
    files = _run_terminal(params, tmp_path / 'csv', 'csv')
    assert files


def _status_or_score(solution, code):
    if solution.lp_status[code] != LP_STATUS_OPTIMAL:
        return solution.lp_status[code]
    return round(solution.get_efficiency_score(code), 9)


@pytest.mark.parametrize('orientation', ['input', 'output', 'non'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
@pytest.mark.parametrize('order', ['ABC', 'BAC', 'ACB'])
@pytest.mark.parametrize('value', [1e-310, 1e-200, 1e-20, 1e-16, 1e-15,
                                   1e-14, 1e-12, 1e-10])
def test_sbm_value_close_to_zero_acts_as_zero(orientation, rts, order,
                                               value):
    ''' Issue 7: a positive value close to 0 gave the DMU a solver error
        and wrong scores to the DMUs solved after it (C scored 1.0 instead
        of 0, or the run stopped). Such a value is now left out of the
        averages like a zero, so every DMU gets the result it gets with an
        exact zero, whatever the order of the DMUs.
    '''
    rows = {'A': [2, 3], 'B': [value, 2], 'C': [3, 5]}
    zero_rows = dict(rows, B=[0, 2])

    def solve(data_rows):
        data = {name: data_rows[name] for name in order}
        _, solution, _, codes = _run(['I1', 'O1'], data, ['I1'], ['O1'],
                                     orientation, rts)
        return solution, codes

    solution, codes = solve(rows)
    zero_solution, zero_codes = solve(zero_rows)
    for name in 'ABC':
        assert (_status_or_score(solution, codes[name]) ==
                _status_or_score(zero_solution, zero_codes[name])), name
    if (orientation != 'output' and
            solution.lp_status[codes['B']] == LP_STATUS_OPTIMAL):
        assert ('SBM: I1 is close to 0 ({0}) and is left out of the average '
                'of slack ratios of this DMU'.format(value) in
                solution.get_numerical_warnings(codes['B']))


def test_sbm_value_close_to_zero_input_oriented_scores():
    ''' With B's input close to 0, B is efficient and A and C, which can
        scale B up for (almost) no input, score about 0.
    '''
    for order in ('ABC', 'BAC', 'CBA'):
        rows = {'A': [2, 3], 'B': [1e-200, 2], 'C': [3, 5]}
        data = {name: rows[name] for name in order}
        _, solution, _, codes = _run(['I1', 'O1'], data, ['I1'], ['O1'],
                                     'input', 'CRS')
        assert solution.get_efficiency_score(codes['B']) == pytest.approx(1)
        assert solution.get_efficiency_score(codes['A']) == pytest.approx(
            0, abs=TOL)
        assert solution.get_efficiency_score(codes['C']) == pytest.approx(
            0, abs=TOL)
