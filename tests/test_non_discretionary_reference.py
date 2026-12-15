''' Non-discretionary (ND) variables checked against values computed with
    an independent implementation of the Banker & Morey (1986) model
    (scipy/HiGHS, which does not import pyDEA). The reference script,
    nd_reference.py, is kept with the ND research notes
    (research_notes/Nondiscretionary variables in pyDEA), outside the
    repository.

    Data: tests/DEA_example_data.xlsx (inputs I1, I2, ND1; outputs O1, O2),
    copied inline so that the tests do not depend on file reading.
    Expected scores: computed by that reference model, rounded to 10
    decimals. They are not taken from a published table.

    Two phase follows Banker & Morey / Cooper, Seiford & Tone and deaR:
    phase 2 maximises discretionary slacks only. The Targets sheet gives ND
    categories no radial movement.
'''
import datetime

import pytest

import pyDEA.core.utils.model_factory as factory
from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.targets_and_slacks import (
    calculate_radial_reduction, calculate_target)
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL

TOL = 1e-8

DATA = {'A': (5, 13, 3, 12, 34), 'B': (16, 12, 6, 14, 13),
        'C': (16, 26, 4, 25, 56), 'D': (17, 15, 5, 26, 23),
        'E': (18, 14, 2, 8, 18), 'F': (23, 6, 2, 9, 39),
        'G': (25, 10, 8, 27, 21), 'H': (27, 22, 5, 30, 10),
        'I': (37, 14, 3, 31, 25), 'J': (42, 25, 5, 26.5, 17),
        'K': (5, 17, 1, 12, 37)}
CATEGORIES = ('I1', 'I2', 'ND1', 'O1', 'O2')
INPUTS = ('I1', 'I2', 'ND1')
OUTPUTS = ('O1', 'O2')

# Banker-Morey scores from the independent reference model. Only the DMUs
# whose score differs from 1 are listed; all other DMUs have score 1.
EXPECTED = {
    ('input', 'CRS'): {'B': 0.6293930365, 'C': 0.9509597131,
                       'E': 0.4252588924, 'H': 0.8267227373,
                       'J': 0.5338510607},
    ('input', 'VRS'): {'B': 0.8699861687, 'E': 0.7608695652,
                       'J': 0.5416106895},
    ('output', 'CRS'): {'B': 0.6222896791, 'C': 0.9370771313,
                        'E': 0.4129554656, 'H': 0.8836552654,
                        'J': 0.6212523622},
    ('output', 'VRS'): {'B': 0.6633416459, 'E': 0.4518272425,
                        'J': 0.8548387097},
}
# the same models with all variables discretionary: the ND variable is
# binding, so these differ from EXPECTED (the test is not vacuous)
EXPECTED_ALL_DISCRETIONARY = {
    ('input', 'CRS'): {'C': 0.9588859416, 'E': 0.485967558,
                       'H': 0.8836552654, 'J': 0.6212523622},
    ('output', 'CRS'): {'B': 0.6293930365, 'C': 0.9588859416,
                        'E': 0.485967558},
}
ND_CATEGORY = {'input': 'ND1', 'output': 'O2'}

# VRS, input orientation, Z non-discretionary. O has theta = 0.5 with any
# convex combination of A and C. Maximising discretionary slacks only
# selects C (output slack 0.5, ND slack 0); maximising all slacks would
# select A (ND slack 9, output slack 0).
PHASE_TWO_DATA = {'A': (2, 1, 1), 'C': (2, 10, 1.5), 'O': (4, 10, 1)}


@pytest.fixture(autouse=True)
def remove_pickled_files(request):
    request.addfinalizer(clean_up_pickled_files)


def _input_data(data=DATA, categories=CATEGORIES, inputs=INPUTS,
                outputs=OUTPUTS):
    input_data = InputData()
    for dmu, values in data.items():
        for category, value in zip(categories, values):
            input_data.add_coefficient(dmu, category, value)
    for category in inputs:
        input_data.add_input_category(category)
    for category in outputs:
        input_data.add_output_category(category)
    return input_data


def _params(form, orientation, rts, non_disc, maximize_slacks='',
            weakly_disposable='', model_type='', inputs=INPUTS,
            outputs=OUTPUTS):
    params = Parameters()
    params.update_parameter('DEA_FORM', form)
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('RETURN_TO_SCALE', rts)
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', non_disc)
    params.update_parameter('MAXIMIZE_SLACKS', maximize_slacks)
    params.update_parameter('WEAKLY_DISPOSAL_CATEGORIES', weakly_disposable)
    params.update_parameter('MODEL_TYPE', model_type)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('INPUT_CATEGORIES', ';'.join(inputs))
    params.update_parameter('OUTPUT_CATEGORIES', ';'.join(outputs))
    for name in ('USE_SUPER_EFFICIENCY', 'ABS_WEIGHT_RESTRICTIONS',
                 'VIRTUAL_WEIGHT_RESTRICTIONS', 'PRICE_RATIO_RESTRICTIONS',
                 'CATEGORICAL_CATEGORY', 'PEEL_THE_ONION'):
        params.update_parameter(name, '')
    return params


def _codes(input_data):
    return {input_data.get_dmu_user_name(code): code
            for code in input_data.DMU_codes}


def _scores(solution, input_data):
    scores = {}
    for code in input_data.DMU_codes:
        assert solution.lp_status[code] == LP_STATUS_OPTIMAL
        scores[input_data.get_dmu_user_name(code)] = (
            solution.get_efficiency_score(code))
    return scores


@pytest.mark.parametrize('form', ['env', 'multi'])
@pytest.mark.parametrize('orientation,rts', sorted(EXPECTED))
def test_non_discretionary_scores_match_banker_morey(form, orientation, rts):
    input_data = _input_data()
    model = factory.create_model(
        _params(form, orientation, rts, ND_CATEGORY[orientation]),
        input_data)
    scores = _scores(model.run(), input_data)
    for dmu in DATA:
        expected = EXPECTED[orientation, rts].get(dmu, 1.0)
        assert scores[dmu] == pytest.approx(expected, abs=TOL), dmu


@pytest.mark.parametrize('orientation,rts',
                         sorted(EXPECTED_ALL_DISCRETIONARY))
def test_non_discretionary_variable_is_binding(orientation, rts):
    input_data = _input_data()
    model = factory.create_model(_params('env', orientation, rts, ''),
                                 input_data)
    scores = _scores(model.run(), input_data)
    for dmu, expected in EXPECTED_ALL_DISCRETIONARY[orientation, rts].items():
        assert scores[dmu] == pytest.approx(expected, abs=TOL)
        assert abs(expected - EXPECTED[orientation, rts][dmu]) > 1e-3


# ---- every category on the oriented side non-discretionary ----

@pytest.mark.parametrize('form', ['env', 'multi'])
@pytest.mark.parametrize('orientation,non_disc,message', [
    ('input', 'I1;I2;ND1', 'At least one input must be discretionary'),
    ('output', 'O1;O2', 'At least one output must be discretionary')])
def test_all_oriented_categories_non_discretionary_is_refused(
        form, orientation, non_disc, message):
    # the radial factor would appear in no constraint: the envelopment
    # form used to return efficiency 0 (input) or unbounded LPs (output)
    with pytest.raises(ValueError) as excinfo:
        factory.create_model(_params(form, orientation, 'CRS', non_disc),
                             _input_data())
    assert str(excinfo.value) == (
        'Too many non-discretionary categories. ' + message)


@pytest.mark.parametrize('orientation,non_disc,message', [
    ('input', 'I1;I2;ND1', 'At least one input must be discretionary'),
    ('output', 'O1;O2', 'At least one output must be discretionary'),
    ('non', 'I1;I2;ND1;O1;O2',
     'At least one input or output must be discretionary')])
def test_sbm_all_averaged_categories_non_discretionary_is_refused(
        orientation, non_disc, message):
    # the averages of SBM would be empty, so every score would be 1
    with pytest.raises(ValueError) as excinfo:
        factory.create_model(_params('env', orientation, 'VRS', non_disc,
                                     model_type='SBM'),
                             _input_data())
    assert str(excinfo.value) == (
        'Too many non-discretionary categories. ' + message)


def test_sbm_non_oriented_with_all_inputs_non_discretionary_runs():
    # the output slacks still enter the average
    input_data = _input_data()
    model = factory.create_model(_params('env', 'non', 'VRS', 'I1;I2;ND1',
                                         model_type='SBM'), input_data)
    scores = _scores(model.run(), input_data)
    assert min(scores.values()) < 1


@pytest.mark.parametrize('form', ['env', 'multi'])
def test_one_discretionary_input_left_is_accepted(form):
    input_data = _input_data()
    model = factory.create_model(_params(form, 'input', 'CRS', 'I2;ND1'),
                                 input_data)
    scores = _scores(model.run(), input_data)
    assert min(scores.values()) > 0


# ---- two phase ----

def _run_phase_two(data, inputs, outputs, non_disc, orientation='input',
                   categories=('X', 'Z', 'Y'), rts='VRS'):
    input_data = _input_data(data, categories, inputs, outputs)
    model = factory.create_model(
        _params('env', orientation, rts, non_disc, maximize_slacks='yes',
                inputs=inputs, outputs=outputs),
        input_data)
    first = model.run()
    return input_data, first, model.second_solution


def test_two_phase_does_not_maximise_non_discretionary_slack():
    input_data, first, second = _run_phase_two(
        PHASE_TWO_DATA, ('X', 'Z'), ('Y',), 'Z')
    code = _codes(input_data)
    assert first.get_efficiency_score(code['O']) == pytest.approx(0.5)
    assert second.get_efficiency_score(code['O']) == pytest.approx(0.5)
    lambdas = second.get_lambda_variables(code['O'])
    assert set(lambdas) == {code['C']}
    output_target = calculate_target('Y', lambdas, input_data.coefficients)
    assert output_target - 1 == pytest.approx(0.5, abs=1e-6)
    # the ND slack is still there and reported through the target:
    # x_Z,O - sum(lambda * x_Z) = 10 - 10
    nd_target = calculate_target('Z', lambdas, input_data.coefficients)
    assert nd_target == pytest.approx(10, abs=1e-6)


def test_two_phase_without_non_discretionary_maximises_all_slacks():
    # control: with Z discretionary the radial model and the slack sum
    # differ, and phase 2 still maximises the slack of every category
    input_data, _, second = _run_phase_two(
        PHASE_TWO_DATA, ('X', 'Z'), ('Y',), '')
    code = _codes(input_data)
    lambdas = second.get_lambda_variables(code['O'])
    total = sum(
        input_data.coefficients[code['O'], c] *
        second.get_efficiency_score(code['O']) -
        calculate_target(c, lambdas, input_data.coefficients)
        for c in ('X', 'Z'))
    total += calculate_target('Y', lambdas, input_data.coefficients) - 1
    assert second.lp_status[code['O']] == LP_STATUS_OPTIMAL
    assert total > 0


def test_two_phase_output_orientation_ignores_non_discretionary_slack():
    # mirror of the input-oriented case: X input, Y discretionary output,
    # W non-discretionary output, VRS. O has phi = 2 with any convex
    # combination of A and C. Discretionary slacks only: C (input slack
    # 0.5, ND output slack 0). All slacks: A (ND output slack 9).
    data = {'A': (1, 2, 10), 'C': (0.5, 2, 1), 'O': (1, 1, 1)}
    input_data, first, second = _run_phase_two(
        data, ('X',), ('Y', 'W'), 'W', orientation='output',
        categories=('X', 'Y', 'W'))
    code = _codes(input_data)
    assert first.get_efficiency_score(code['O']) == pytest.approx(0.5)
    lambdas = second.get_lambda_variables(code['O'])
    assert set(lambdas) == {code['C']}
    input_target = calculate_target('X', lambdas, input_data.coefficients)
    assert 1 - input_target == pytest.approx(0.5, abs=1e-6)


# ---- Targets sheet ----

def test_radial_reduction_is_zero_for_non_discretionary_input():
    input_data = _input_data()
    model = factory.create_model(_params('env', 'input', 'CRS', 'ND1'),
                                 input_data)
    solution = model.run()
    code = _codes(input_data)
    # J: theta = 0.5338510607, ND1 target equals its original value 5
    score = solution.get_efficiency_score(code['J'])
    radial = calculate_radial_reduction(code['J'], 'ND1', input_data,
                                        score, 'input', {'ND1'})
    assert radial == 0
    # discretionary inputs keep their radial movement
    radial = calculate_radial_reduction(code['J'], 'I1', input_data,
                                        score, 'input', {'ND1'})
    assert radial == pytest.approx((score - 1) * 42)


def test_radial_reduction_is_zero_for_non_discretionary_output():
    input_data = _input_data()
    code = _codes(input_data)
    radial = calculate_radial_reduction(code['B'], 'O2', input_data, 0.5,
                                        'output', {'O2'})
    assert radial == 0
    radial = calculate_radial_reduction(code['B'], 'O1', input_data, 0.5,
                                        'output', {'O2'})
    assert radial == pytest.approx(14)


class _Sheet:
    def __init__(self):
        self.cells = {}
        self.name = ''

    def write(self, row, column, value):
        self.cells[row, column] = value


class _Writer:
    def __init__(self):
        self.sheets = []

    def add_sheet(self, name):
        sheet = _Sheet()
        self.sheets.append(sheet)
        return sheet


def _targets_rows(orientation, non_disc):
    ''' Runs the model and returns the Targets sheet as
        {(DMU, category): (original, target, radial, non-radial)}.
    '''
    input_data = _input_data()
    params = _params('env', orientation, 'CRS', non_disc)
    solution = factory.create_model(params, input_data).run()
    writer = _Writer()
    FileWriter(params, writer, datetime.datetime.today(), 0).write_data(
        solution, 'params')
    sheet = next(s for s in writer.sheets if s.name == 'Targets')
    rows = {}
    dmu = None
    for row in sorted({r for r, _ in sheet.cells}):
        if sheet.cells.get((row, 0)) in DATA:
            dmu = sheet.cells[row, 0]
        category = sheet.cells.get((row, 1))
        if category in CATEGORIES and dmu is not None:
            rows[dmu, category] = tuple(sheet.cells[row, col]
                                        for col in range(2, 6))
    return rows


@pytest.mark.parametrize('orientation', ['input', 'output'])
def test_targets_sheet_gives_non_discretionary_no_radial_part(orientation):
    nd = ND_CATEGORY[orientation]
    rows = _targets_rows(orientation, nd)
    assert len(rows) == len(DATA) * len(CATEGORIES)
    for (dmu, category), (original, target, radial, non_radial) in (
            rows.items()):
        assert target - original == pytest.approx(radial + non_radial,
                                                   abs=1e-9)
        if category == nd:
            assert radial == 0
    if orientation == 'input':
        # J: the ND1 constraint binds, so its target is its original value
        original, target, radial, non_radial = rows['J', 'ND1']
        assert (original, radial, non_radial) == (5, 0, 0)
        assert target == pytest.approx(5)
        # B: the whole ND1 gap is slack
        original, target, radial, non_radial = rows['B', 'ND1']
        assert non_radial == pytest.approx(target - original)
        assert non_radial < 0
    else:
        original, target, radial, non_radial = rows['E', 'O2']
        assert non_radial == pytest.approx(target - original)


# ---- non-discretionary and weakly disposable: non-controllable model ----

@pytest.mark.parametrize('orientation,rts', [
    ('input', 'CRS'), ('input', 'VRS'), ('output', 'CRS'),
    ('output', 'VRS')])
def test_non_discretionary_and_weakly_disposable_forms_agree(orientation,
                                                             rts):
    # the row of a category that is both is an equality without the
    # radial factor (non-controllable, CST section 7.3.1); its multiplier
    # weight is free in sign
    category = ND_CATEGORY[orientation]
    scores = {}
    for form in ('env', 'multi'):
        input_data = _input_data()
        model = factory.create_model(
            _params(form, orientation, rts, category,
                    weakly_disposable=category), input_data)
        scores[form] = _scores(model.run(), input_data)
    for dmu in DATA:
        assert scores['multi'][dmu] == pytest.approx(scores['env'][dmu],
                                                     abs=1e-7), dmu


def test_non_controllable_input_differs_from_banker_morey():
    # B has more ND1 than any efficient combination needs; with an
    # equality row it can only be compared with DMUs that match ND1
    scores = {}
    for weakly_disposable in ('ND1', ''):
        input_data = _input_data()
        model = factory.create_model(
            _params('multi', 'input', 'CRS', 'ND1',
                    weakly_disposable=weakly_disposable), input_data)
        scores[weakly_disposable] = _scores(model.run(), input_data)
    assert scores['ND1']['B'] == pytest.approx(1.0, abs=1e-7)
    assert scores['']['B'] == pytest.approx(EXPECTED['input', 'CRS']['B'],
                                            abs=TOL)


@pytest.mark.parametrize('orientation,non_disc', [('input', 'I1;O1'),
                                                  ('output', 'O1;I1')])
def test_multiplier_decorator_refuses_category_of_other_side(orientation,
                                                             non_disc):
    from pyDEA.core.models.multiplier_model import (
        MultiplierInputOrientedModel, MultiplierOutputOrientedModel)
    from pyDEA.core.models.multiplier_model_base import MultiplierModelBase
    from pyDEA.core.models.multiplier_model_decorators import (
        MultiplierModelInputOrientedWithNonDiscVars,
        MultiplierModelOutputOrientedWithNonDiscVars)
    input_data = _input_data(
        {'A': (1, 2, 3), 'B': (2, 1, 3)}, ('I1', 'I2', 'O1'), ('I1', 'I2'),
        ('O1',)) if orientation == 'input' else _input_data(
        {'A': (1, 2, 3), 'B': (2, 1, 3)}, ('I1', 'O1', 'O2'), ('I1',),
        ('O1', 'O2'))
    if orientation == 'input':
        base = MultiplierModelBase(input_data, 0,
                                   MultiplierInputOrientedModel())
        decorator = MultiplierModelInputOrientedWithNonDiscVars
    else:
        base = MultiplierModelBase(input_data, 0,
                                   MultiplierOutputOrientedModel())
        decorator = MultiplierModelOutputOrientedWithNonDiscVars
    with pytest.raises(ValueError):
        decorator(base, set(non_disc.split(';')))
