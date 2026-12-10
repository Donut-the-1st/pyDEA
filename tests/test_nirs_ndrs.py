''' Tests of the non-increasing (NIRS) and non-decreasing (NDRS) returns to
    scale models, and of RETURN_TO_SCALE holding several returns to scale.

    tests/LBNL_dishwashers.csv is Table 2 of H. Blum and E. O. Okwelum,
    "Estimating Returns to Scale and Scale Efficiency for Energy Consuming
    Appliances", LBNL-2001109, Lawrence Berkeley National Laboratory, 2016:
    the 23 standard-sized dishwashers that are efficient under VRS (price
    in 2015 $ and energy in kWh per cycle as inputs, capacity in place
    settings as output). Table 3 of that report gives the input-oriented
    CRS, VRS, NDRS and NIRS scores of the 13 of them that are not weakly
    efficient. The report scored them against all 372 dishwashers, but
    every DMU is dominated by a convex combination of VRS-efficient DMUs,
    so the CRS, VRS, NIRS and NDRS technologies of these 23 DMUs are the
    same as those of the full data set and the scores must agree.
'''
import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, convert_to_dictionary, read_data)
from pyDEA.core.utils.dea_utils import parse_returns_to_scale
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL
from pyDEA.core.utils.model_builder import build_models
from pyDEA.core.utils.model_factory import (
    add_input_and_output_categories, create_model)
from pyDEA.core.utils.run_routine import RunMethodTerminal

LBNL = 'tests/LBNL_dishwashers.csv'
PAGE181 = 'tests/dataFromDEAbook_page181.xlsx'
PAGE181_CATEGORIES = (['Doctors', 'Nurses'], ['Outpatients', 'Inpatients'])
ALL_RTS = 'CRS;VRS;NIRS;NDRS'
TOLERANCE = 1e-7

# Table 3 of LBNL-2001109: (CRS, VRS, NDRS, NIRS)
LBNL_TABLE_3 = {
    '734': (1, 1, 1, 1),
    '59': (0.89677, 1, 1, 0.89677),
    '670': (0.90945, 1, 1, 0.90945),
    '250': (1, 1, 1, 1),
    '674': (0.95865, 1, 1, 0.95865),
    '61': (0.96662, 1, 1, 0.96662),
    '16': (0.97683, 1, 1, 0.97683),
    '25': (0.97567, 1, 1, 0.97567),
    '687': (0.99349, 1, 1, 0.99349),
    '703': (1, 1, 1, 1),
    '98': (1, 1, 1, 1),
    '271': (1, 1, 1, 1),
    '87': (1, 1, 1, 1),
}
# Table 2 rounds energy to three decimals (e.g. 0.995 kWh per cycle), which
# moves the CRS scores by up to about 7e-4 (largest difference: model 16,
# 0.97749 here, 0.97683 in the report)
LBNL_TOLERANCE = 1e-3


def _model_input(data_file):
    categories, data, _, _ = read_data(data_file)
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert not has_same_dmus
    return construct_input_data_instance(categories, coefficients)


def _params(inputs, outputs, rts, orientation, dea_form='env',
            model_type='radial', **extra):
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', ';'.join(inputs))
    params.update_parameter('OUTPUT_CATEGORIES', ';'.join(outputs))
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('RETURN_TO_SCALE', rts)
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('MODEL_TYPE', model_type)
    for name, value in extra.items():
        params.update_parameter(name, value)
    return params


def _solve(data_file, params):
    ''' Returns {(rts, orientation): (solution, {dmu name: score})}. '''
    model_input = _model_input(data_file)
    models, all_params = build_models(params, model_input)
    results = dict()
    for model, model_params in zip(models, all_params):
        solution = model.run()
        key = (model_params.get_parameter_value('RETURN_TO_SCALE'),
               model_params.get_parameter_value('ORIENTATION'))
        assert key not in results
        results[key] = (solution, {
            model_input.DMU_code_to_user_name[dmu_code]: score
            for dmu_code, score in solution.efficiency_scores.items()})
    return results


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_lbnl_dishwasher_scores(dea_form):
    results = _solve(LBNL, _params(['Price', 'Energy'], ['Capacity'],
                                   ALL_RTS, 'input', dea_form))
    scores = {rts: results[rts, 'input'][1]
              for rts in ('CRS', 'VRS', 'NDRS', 'NIRS')}
    for dmu, expected in LBNL_TABLE_3.items():
        for rts, value in zip(('CRS', 'VRS', 'NDRS', 'NIRS'), expected):
            assert scores[rts][dmu] == pytest.approx(
                value, abs=LBNL_TOLERANCE), (rts, dmu)
        # the report's pattern holds exactly: these dishwashers lie on the
        # NDRS frontier, and their NIRS score is their CRS score
        assert scores['VRS'][dmu] == pytest.approx(1, abs=TOLERANCE)
        assert scores['NDRS'][dmu] == pytest.approx(1, abs=TOLERANCE)
        assert scores['NIRS'][dmu] == pytest.approx(scores['CRS'][dmu],
                                                    abs=TOLERANCE)
    # weakly efficient models of the same capacity and energy as model 87,
    # but more expensive, are on the NIRS but not on the NDRS frontier
    for dmu in ('104', '88', '93', '91', '110', '109', '94', '97'):
        assert scores['NIRS'][dmu] == pytest.approx(1, abs=TOLERANCE)
        assert scores['NDRS'][dmu] == pytest.approx(scores['CRS'][dmu],
                                                    abs=TOLERANCE)
        assert scores['NDRS'][dmu] < 1


@pytest.mark.parametrize('dea_form,model_type', [
    ('env', 'radial'), ('multi', 'radial'), ('env', 'SBM')])
@pytest.mark.parametrize('data_file,categories', [
    (PAGE181, PAGE181_CATEGORIES),
    (LBNL, (['Price', 'Energy'], ['Capacity']))])
def test_scores_lie_between_crs_and_vrs(dea_form, model_type, data_file,
                                        categories):
    ''' The CRS technology contains the NIRS and NDRS technologies, which
        contain the VRS technology, so CRS <= NIRS, NDRS <= VRS. An optimal
        CRS solution has a sum of lambdas <= 1 or >= 1, so it is feasible
        for NIRS or for NDRS: min(NIRS, NDRS) = CRS. This holds for radial
        and SBM scores and for both orientations.
    '''
    orientation = 'both'
    results = _solve(data_file, _params(*categories, ALL_RTS, orientation,
                                        dea_form, model_type))
    assert len(results) == 8
    for direction in ('input', 'output'):
        scores = {rts: results[rts, direction][1]
                  for rts in ('CRS', 'VRS', 'NIRS', 'NDRS')}
        for dmu, crs in scores['CRS'].items():
            vrs = scores['VRS'][dmu]
            nirs = scores['NIRS'][dmu]
            ndrs = scores['NDRS'][dmu]
            assert crs <= nirs + TOLERANCE <= vrs + 2 * TOLERANCE, (
                direction, dmu)
            assert crs <= ndrs + TOLERANCE <= vrs + 2 * TOLERANCE, (
                direction, dmu)
            assert min(nirs, ndrs) == pytest.approx(crs, abs=TOLERANCE), (
                direction, dmu)


@pytest.mark.parametrize('super_efficiency', ['', 'yes'])
def test_multiplier_scores_match_envelopment(super_efficiency):
    ''' The sign restriction of the VRS variable of the multiplier model
        must be the dual of the envelopment constraint on the sum of
        lambdas in both orientations.
    '''
    envelopment = _solve(PAGE181, _params(
        *PAGE181_CATEGORIES, 'NIRS;NDRS', 'both', 'env',
        USE_SUPER_EFFICIENCY=super_efficiency))
    multiplier = _solve(PAGE181, _params(
        *PAGE181_CATEGORIES, 'NIRS;NDRS', 'both', 'multi',
        USE_SUPER_EFFICIENCY=super_efficiency))
    assert set(envelopment) == set(multiplier)
    assert len(envelopment) == 4
    for key, (env_solution, env_scores) in envelopment.items():
        multi_solution, multi_scores = multiplier[key]
        assert multi_solution.get_numerical_warnings() == {}, key
        # a super efficiency LP that is infeasible in the envelopment form
        # is unbounded in the multiplier form, so only optimality is
        # compared
        assert ({dmu for dmu, status in multi_solution.lp_status.items()
                 if status == LP_STATUS_OPTIMAL} ==
                {dmu for dmu, status in env_solution.lp_status.items()
                 if status == LP_STATUS_OPTIMAL}), key
        assert set(multi_scores) == set(env_scores), key
        for dmu, score in env_scores.items():
            assert multi_scores[dmu] == pytest.approx(score, abs=1e-6), (
                key, dmu)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_scale_variable_sign(dea_form):
    ''' The value written in the NIRS / NDRS column of the weights sheet
        (the VRS variable of the multiplier model, the dual of the
        constraint on the sum of lambdas in the envelopment model) has the
        sign that this constraint allows: the scale intercept u0 of
        max u*y_o - u0 is >= 0 under NIRS and <= 0 under NDRS, and the
        VRS variable is -u0 in input orientation and u0 in output
        orientation (see MultiplierModelVRSDecorator).
    '''
    results = _solve(PAGE181, _params(*PAGE181_CATEGORIES, 'NIRS;NDRS',
                                      'both', dea_form))
    if dea_form == 'env':
        # duals of the envelopment model are not checked against the
        # multiplier variable here, only that they are stored
        for (rts, orientation), (solution, _) in results.items():
            assert solution.rts_label == rts
            assert set(solution.vrs_duals) == set(solution.efficiency_scores)
        return
    for (rts, orientation), (solution, _) in results.items():
        assert solution.rts_label == rts
        sign = 1 if orientation == 'input' else -1
        for dmu_code, value in solution.vrs_duals.items():
            if rts == 'NIRS':
                assert sign * value <= 1e-9, (orientation, dmu_code)
            else:
                assert sign * value >= -1e-9, (orientation, dmu_code)


@pytest.mark.parametrize('value,expected', [
    ('CRS', ['CRS']),
    ('VRS', ['VRS']),
    ('NIRS', ['NIRS']),
    ('NDRS', ['NDRS']),
    ('both', ['CRS', 'VRS']),
    ('Both', ['CRS', 'VRS']),
    ('ndrs; crs', ['CRS', 'NDRS']),
    ('NDRS;NIRS;VRS;CRS', ['CRS', 'VRS', 'NIRS', 'NDRS']),
    ('VRS; both; VRS;', ['CRS', 'VRS']),
])
def test_parse_returns_to_scale(value, expected):
    assert parse_returns_to_scale(value) == expected


@pytest.mark.parametrize('value', ['', ' ; ', 'IRS', 'CRS;DRS', 'all'])
def test_parse_returns_to_scale_rejects_invalid_values(value):
    with pytest.raises(ValueError, match='RETURN_TO_SCALE'):
        parse_returns_to_scale(value)


def test_build_models_order():
    model_input = _model_input(PAGE181)
    params = _params(*PAGE181_CATEGORIES, 'NDRS;CRS;NIRS', 'both')
    models, all_params = build_models(params, model_input)
    assert [(p.get_parameter_value('RETURN_TO_SCALE'),
             p.get_parameter_value('ORIENTATION')) for p in all_params] == [
        ('CRS', 'input'), ('CRS', 'output'), ('NIRS', 'input'),
        ('NIRS', 'output'), ('NDRS', 'input'), ('NDRS', 'output')]
    assert len(models) == 6


@pytest.mark.parametrize('rts', ['', 'IRS'])
def test_invalid_returns_to_scale_is_rejected(rts):
    model_input = _model_input(PAGE181)
    with pytest.raises(ValueError, match='RETURN_TO_SCALE'):
        build_models(_params(*PAGE181_CATEGORIES, rts, 'input'),
                     model_input)


def test_create_model_needs_one_returns_to_scale():
    model_input = _model_input(PAGE181)
    params = _params(*PAGE181_CATEGORIES, 'CRS;NIRS', 'input')
    add_input_and_output_categories(params, model_input)
    with pytest.raises(ValueError, match='one returns to scale'):
        create_model(params, model_input)


def _run_terminal(params, output_dir):
    output_dir.mkdir()
    RunMethodTerminal(params, '', 'xlsx', str(output_dir)).run(params)
    output_files = list(output_dir.glob('*.xlsx'))
    assert len(output_files) == 1
    workbook = load_workbook(output_files[0], data_only=True)
    try:
        return {sheet.title: list(sheet.values)
                for sheet in workbook.worksheets}
    finally:
        workbook.close()


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_output_sheets(dea_form, tmp_path):
    ''' Each chosen returns to scale gets its own block; the weights sheet
        names the scale variable after the returns to scale; only the CRS
        and VRS blocks get a returns-to-scale classification.
    '''
    params = _params(*PAGE181_CATEGORIES, 'NDRS;VRS;NIRS;CRS', 'input',
                     dea_form)
    params.update_parameter('DATA_FILE', PAGE181)
    sheets = _run_terminal(params, tmp_path / 'out')
    headings = [row[0] for row in sheets['EfficiencyScores']
                if isinstance(row[0], str) and 'orientation' in row[0]]
    assert headings == ['input orientation, CRS', 'input orientation, VRS',
                        'input orientation, NIRS', 'input orientation, NDRS']

    weights = sheets['InputOutputWeights']
    scale_headings = [row[6] for row in weights if len(row) > 6 and
                      row[6] in ('VRS', 'NIRS', 'NDRS')]
    assert scale_headings == ['VRS', 'NIRS', 'NDRS']

    peers = sheets['Peers']
    block_starts = [index for index, row in enumerate(peers)
                    if isinstance(row[0], str) and 'orientation' in row[0]]
    assert len(block_starts) == 4
    classified = ['Classification' in peers[start + 1]
                  for start in block_starts]
    assert classified == [True, True, False, False]


def test_super_efficiency_classification_ignores_nirs(tmp_path):
    ''' With super efficiency, the classification comes from separately
        solved standard CRS and VRS models; NIRS and NDRS are not solved
        for it, but are written.
    '''
    params = _params(*PAGE181_CATEGORIES, ALL_RTS, 'input',
                     USE_SUPER_EFFICIENCY='yes')
    params.update_parameter('DATA_FILE', PAGE181)
    sheets = _run_terminal(params, tmp_path / 'out')
    headings = [row[0] for row in sheets['EfficiencyScores']
                if isinstance(row[0], str) and 'orientation' in row[0]]
    assert len(headings) == 4
    peers = sheets['Peers']
    assert sum('Classification' in row for row in peers) == 2


def test_lp_status_of_lbnl_super_efficiency_nirs():
    ''' Super efficiency under NIRS and NDRS, as under VRS, can be
        infeasible for an efficient DMU; such DMUs get no score but the
        run completes.
    '''
    results = _solve(LBNL, _params(['Price', 'Energy'], ['Capacity'],
                                   'NIRS;NDRS', 'input',
                                   USE_SUPER_EFFICIENCY='yes'))
    for (rts, _), (solution, scores) in results.items():
        optimal = [dmu_code for dmu_code, status in
                   solution.lp_status.items()
                   if status == LP_STATUS_OPTIMAL]
        assert len(optimal) == len(scores), rts
        assert scores, rts
