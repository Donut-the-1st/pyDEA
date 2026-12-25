''' Tests of DMUs whose LP has a negative optimal value, which can happen
    under VRS with weight restrictions that are inconsistent with the data
    (Podinovski and Bouzdine-Chameeva, 2013, Weight restrictions and free
    production in data envelopment analysis, Operations Research 61(2)).

    Data: one input x and one output y, with the virtual weight
    restriction y >= 0.5 (u * y_k >= 0.5, input normalised to v * x_k = 1).

        DMU  x   y
        A    1  10
        B    4   1
        C    2   5

    Input-oriented VRS multiplier LP of DMU k:
        max u * y_k + u0
        s.t. v * x_k = 1, u * y_j - v * x_j + u0 <= 0 for all j,
             u * y_k >= 0.5, u, v >= 0, u0 free.
    The optimal value is max over u >= 0.5 / y_k of
    min_j (x_j / x_k + u * (y_k - y_j)):
        A: u >= 0.05, min(1, 4 + 9u, 2 + 5u) = 1                    -> 1
        B: u >= 0.5, min(1/4 - 9u, 1, 1/2 - 4u) at u = 0.5        -> -4.25
        C: u >= 0.1, min(1/2 - 5u, 2 + 4u, 1) at u = 0.1           -> 0
    B's value is not an efficiency score: B must get its own status, and
    A and C must still be solved and written.
'''
import csv

import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, convert_to_dictionary, read_data)
from pyDEA.core.data_processing.solution import Solution
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE,
                                      LP_STATUS_NEGATIVE_SCORE,
                                      LP_STATUS_OPTIMAL, LP_STATUS_UNBOUNDED,
                                      lp_status_text)
from pyDEA.core.models.peel_the_onion import (EXTREME_EFFICIENT,
                                             NOT_RANKED_NO_VALID_SCORE,
                                             NOT_RANKED_PEEL_STOPPED)
from pyDEA.core.utils.model_builder import build_models
from pyDEA.core.utils.run_routine import RunMethodTerminal


DATA = [('A', 1, 10), ('B', 4, 1), ('C', 2, 5)]
EXPECTED_VALUE_OF_B = -4.25


@pytest.fixture(autouse=True)
def remove_pickled_files(request):
    request.addfinalizer(clean_up_pickled_files)


@pytest.fixture
def data_file(tmp_path):
    path = tmp_path / 'free_production.csv'
    with open(path, 'w', newline='') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(['DMU', 'x', 'y'])
        writer.writerows(DATA)
    return str(path)


def _params(data_file, dea_form, rts='VRS', orientation='input',
            maximize_slacks='', super_efficiency='', peel=''):
    params = Parameters()
    params.update_parameter('DATA_FILE', data_file)
    params.update_parameter('INPUT_CATEGORIES', 'x')
    params.update_parameter('OUTPUT_CATEGORIES', 'y')
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('RETURN_TO_SCALE', rts)
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', 'y >= 0.5')
    params.update_parameter('MAXIMIZE_SLACKS', maximize_slacks)
    params.update_parameter('USE_SUPER_EFFICIENCY', super_efficiency)
    params.update_parameter('PEEL_THE_ONION', peel)
    return params


def _solve(params):
    categories, xls_data, dmu_name, sheet_name = read_data(
        params.get_parameter_value('DATA_FILE'))
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    input_data = construct_input_data_instance(categories, coefficients)
    models, _ = build_models(params, input_data)
    assert len(models) == 1
    solution = models[0].run()
    codes = {input_data.get_dmu_user_name(code): code
             for code in input_data.DMU_codes}
    return solution, codes


def _check_solution(solution, codes, expected_scores):
    b_code = codes['B']
    assert solution.lp_status[b_code] == LP_STATUS_NEGATIVE_SCORE
    assert b_code not in solution.efficiency_scores
    warnings = solution.get_numerical_warnings(b_code)
    assert len(warnings) == 1
    assert '{0:.6g}'.format(EXPECTED_VALUE_OF_B) in warnings[0]
    for name, score in expected_scores.items():
        assert solution.lp_status[codes[name]] == LP_STATUS_OPTIMAL
        assert solution.get_efficiency_score(codes[name]) == pytest.approx(
            score, abs=1e-7)
        assert solution.get_numerical_warnings(codes[name]) == []


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_negative_score_gets_own_status(dea_form, data_file):
    solution, codes = _solve(_params(data_file, dea_form))
    _check_solution(solution, codes, {'A': 1, 'C': 0})


def test_negative_score_with_two_phase(data_file):
    with pytest.raises(ValueError) as excinfo:
        _solve(_params(data_file, 'env', maximize_slacks='yes'))
    assert str(excinfo.value) == (
        "Two phase can't be used with absolute or virtual weight "
        'restrictions, because its peers and targets would be wrong. Turn '
        'off two phase, or remove the restrictions.')


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_negative_score_with_super_efficiency(dea_form, data_file):
    # without its own constraint, B's value is still min(1/4 - 9u,
    # 1/2 - 4u) at u = 0.5 and C's is min(1/2 - 5u, 2 + 4u) at u = 0.1.
    # A's value, min(4 + 9u, 2 + 5u), is unbounded: no optimal solution
    solution, codes = _solve(_params(data_file, dea_form,
                                     super_efficiency='yes'))
    _check_solution(solution, codes, {'C': 0})
    assert solution.lp_status[codes['A']] not in (LP_STATUS_OPTIMAL,
                                                  LP_STATUS_NEGATIVE_SCORE)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_output_orientation_is_not_affected(dea_form, data_file):
    # the output-oriented LP minimises v * x_k + v0 with u * y_k = 1,
    # and the DMU's own constraint keeps it >= 1: no negative values
    solution, codes = _solve(_params(data_file, dea_form,
                                     orientation='output'))
    for code in codes.values():
        assert solution.lp_status[code] == LP_STATUS_OPTIMAL
        assert 0 < solution.get_efficiency_score(code) <= 1


def _solve_ratio(tmp_path, dea_form, rts):
    ''' Solves A (x 1, y 1) and B (x 1, y 3) with y/x >= 1, input
        orientation. The input is normalised to v = 1, so u >= 1, and B
        needs 3 * u - v + u0 <= 0.
    '''
    path = tmp_path / 'price_ratio.csv'
    path.write_text('DMU,x,y\nA,1,1\nB,1,3\n')
    params = _params(str(path), dea_form, rts=rts)
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', '')
    params.update_parameter('PRICE_RATIO_RESTRICTIONS', 'y/x >= 1')
    return _solve(params)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_price_ratio_without_a_valid_score(dea_form, tmp_path):
    # CRS: u >= 1 and 3 * u <= 1 contradict each other, so no DMU has a
    # score. VRS: u0 = 1 - 3 * u, so B's value is 1, and A's is at most
    # u + u0 = 1 - 2 * u = -1
    for rts, valid in (('CRS', {}), ('VRS', {'B': 1})):
        solution, codes = _solve_ratio(tmp_path, dea_form, rts)
        scores = {name: solution.get_efficiency_score(code)
                  for name, code in codes.items()
                  if solution.lp_status[code] == LP_STATUS_OPTIMAL}
        assert scores == pytest.approx(valid)
        if rts == 'VRS':
            assert solution.lp_status[codes['A']] == LP_STATUS_NEGATIVE_SCORE


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_run_writes_other_dmus(dea_form, data_file, tmp_path):
    output_dir = tmp_path / 'output'
    output_dir.mkdir()
    params = _params(data_file, dea_form, rts='CRS;VRS')
    RunMethodTerminal(params, '', 'xlsx', str(output_dir)).run(params)
    output_files = list(output_dir.glob('*.xlsx'))
    assert len(output_files) == 1
    workbook = load_workbook(output_files[0], data_only=True)
    try:
        rows = list(workbook['EfficiencyScores'].values)
    finally:
        workbook.close()
    blocks = []
    for count, row in enumerate(rows):
        if row[0] == 'DMU':
            blocks.append({dmu_row[0]: dmu_row[1]
                           for dmu_row in rows[count + 1:count + 4]})
    assert len(blocks) == 2
    crs_scores, vrs_scores = blocks
    # CRS has no free variable u0, so no negative values. The CRS
    # multiplier LPs of B and C are infeasible (A's constraint gives
    # u * y_B <= 1 / 40 and u * y_C <= 1 / 4, both below 0.5)
    assert crs_scores['A'] == pytest.approx(1)
    for name in ('B', 'C'):
        assert crs_scores[name] in (lp_status_text(LP_STATUS_INFEASIBLE),
                                    lp_status_text(LP_STATUS_UNBOUNDED))
    assert vrs_scores['A'] == pytest.approx(1)
    assert vrs_scores['B'] == lp_status_text(LP_STATUS_NEGATIVE_SCORE)
    assert vrs_scores['C'] == pytest.approx(0, abs=1e-7)


def test_add_efficiency_score_if_valid():
    input_data = InputData()
    for name in ('d1', 'd2', 'd3', 'd4'):
        input_data.add_coefficient(name, 'x', 1)
    code = {input_data.get_dmu_user_name(dmu_code): dmu_code
            for dmu_code in input_data.DMU_codes}
    solution = Solution(input_data)
    assert solution.add_efficiency_score_if_valid(code['d1'], 0.5)
    assert solution.get_efficiency_score(code['d1']) == 0.5
    # roundoff below 0 is snapped to 0, not rejected
    assert solution.add_efficiency_score_if_valid(code['d2'], -1e-9)
    assert solution.get_efficiency_score(code['d2']) == 0
    assert not solution.add_efficiency_score_if_valid(code['d3'], -0.1)
    assert solution.lp_status[code['d3']] == LP_STATUS_NEGATIVE_SCORE
    assert code['d3'] not in solution.efficiency_scores
    assert '-0.1,' in solution.get_numerical_warnings(code['d3'])[0]
    # other invalid scores still raise
    with pytest.raises(ValueError):
        solution.add_efficiency_score_if_valid(code['d4'], 1.5)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_peel_the_onion_names_the_cause(dea_form, data_file, tmp_path,
                                        capsys):
    # A is efficient and forms tier 1; B has no valid score, so the peel
    # stops, and B and C get no tier. Every LP is optimal, so neither the
    # ranks nor the message may say infeasible or unbounded
    output_dir = tmp_path / 'output'
    output_dir.mkdir()
    params = _params(data_file, dea_form, peel='yes')
    RunMethodTerminal(params, '', 'xlsx', str(output_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Peel the onion stopped early because the weight restrictions '
            'are inconsistent with the data (a DMU has no valid score) in: '
            'input orientation, VRS') in output
    assert 'no optimal solution' not in output
    output_files = list(output_dir.glob('*.xlsx'))
    assert len(output_files) == 1
    workbook = load_workbook(output_files[0], data_only=True)
    try:
        rows = list(workbook['OnionRank'].values)
    finally:
        workbook.close()
    header = [count for count, row in enumerate(rows) if row[0] == 'DMU']
    assert len(header) == 1
    ranks = {row[0]: row[2] for row in rows[header[0] + 1:header[0] + 4]}
    # C has a valid score (0), so only B is blamed
    assert ranks == {'A': 1, 'B': NOT_RANKED_NO_VALID_SCORE,
                     'C': NOT_RANKED_PEEL_STOPPED}


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_peel_with_super_efficiency_keeps_within_tier_value(
        dea_form, data_file, tmp_path):
    # A keeps tier 1 when the peel stops, so it also gets its within-tier
    # super efficiency: its super efficiency LP has no optimal solution
    # (see test_negative_score_with_super_efficiency), so A is extreme
    # efficient
    output_dir = tmp_path / 'output'
    output_dir.mkdir()
    params = _params(data_file, dea_form, peel='yes', super_efficiency='yes')
    RunMethodTerminal(params, '', 'xlsx', str(output_dir)).run(params)
    workbook = load_workbook(list(output_dir.glob('*.xlsx'))[0],
                             data_only=True)
    try:
        rows = list(workbook['OnionRank'].values)
    finally:
        workbook.close()
    header = [count for count, row in enumerate(rows) if row[0] == 'DMU']
    assert len(header) == 1
    assert rows[header[0]][3] == 'Super efficiency within tier'
    values = {row[0]: (row[2], row[3])
              for row in rows[header[0] + 1:header[0] + 4]}
    assert values['A'] == (1, EXTREME_EFFICIENT)
    assert values['B'][0] == NOT_RANKED_NO_VALID_SCORE
    assert values['C'][0] == NOT_RANKED_PEEL_STOPPED
