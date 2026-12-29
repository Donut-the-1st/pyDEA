''' Tests of the scales that inputs and outputs are divided by before the
    models are solved (see pyDEA.core.data_processing.data_scales). HiGHS
    works with absolute tolerances, so data in extreme units gave wrong
    scores without them (issues #20 and #21).
'''
from collections import namedtuple
import random

import pulp
import pytest

from pyDEA.core.data_processing.data_scales import (
    DataScales, get_ratio_multiplier, nearest_power_of_two, scaled_bounds)
from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.models.peel_the_onion import peel_the_onion_method
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE, LP_STATUS_OPTIMAL,
                                      LP_STATUS_UNBOUNDED, list_constraints)
from pyDEA.core.utils.model_builder import build_models

INPUTS = ('I1', 'I2')
OUTPUTS = ('O1', 'O2')
CATEGORIES = INPUTS + OUTPUTS

_numbers = random.Random(5)
DATA = {'D{0:02d}'.format(count): {category: _numbers.randint(10, 100)
                                   for category in CATEGORIES}
        for count in range(1, 13)}
FACTORS = {'I1': 1e6, 'I2': 1e-4, 'O1': 1e9, 'O2': 1e-6}

RESTRICTIONS = ('ABS_WEIGHT_RESTRICTIONS', 'VIRTUAL_WEIGHT_RESTRICTIONS',
                'PRICE_RATIO_RESTRICTIONS')

Result = namedtuple('Result', 'data options solution second_solution ranks '
                    'codes status scores')


# ------------------------------------------------------------ the scales

@pytest.mark.parametrize('largest, scale', [
    (0, 1), (1, 1), (1.4, 1), (1.5, 2), (3, 4), (1e6, 2.0 ** 20),
    (2.02e9, 2.0 ** 31), (1e10, 2.0 ** 33), (1e-310, 2.0 ** -1022),
    (1.7e308, 2.0 ** 1023)])
def test_nearest_power_of_two(largest, scale):
    assert nearest_power_of_two(largest) == scale


def _input_data(rows, inputs, outputs):
    ''' Returns InputData. None in rows is a missing value, coded by a dummy
        value of 1000 for an input and 0 for an output.
    '''
    input_data = InputData()
    for dmu, values in rows.items():
        for category, value in values.items():
            if value is None:
                input_data.add_coefficient(
                    dmu, category, 1000 if category in inputs else 0)
                input_data.mark_missing(dmu, category)
            else:
                input_data.add_coefficient(dmu, category, value)
    return input_data


def test_dummy_values_and_other_columns_do_not_set_a_scale():
    input_data = _input_data({'A': {'x': 3, 'y': -6, 'category': 100},
                              'B': {'x': None, 'y': 5, 'category': 200}},
                             ['x'], ['y'])
    input_data.add_input_category('x')
    input_data.add_output_category('y')
    scales = DataScales(input_data)
    assert scales.of('x') == 4
    assert scales.of('y') == 8
    assert scales.of('category') == 1


def test_scales_follow_the_data():
    input_data = InputData()
    input_data.add_coefficient('A', 'x', 3)
    input_data.add_coefficient('A', 'y', 5)
    assert input_data.scales.of('x') == 1  # not chosen yet
    input_data.add_input_category('x')
    assert input_data.scales.of('x') == 4
    assert input_data.scales is input_data.scales
    input_data.add_output_category('y')
    assert input_data.scales.of('y') == 4
    input_data.add_coefficient('B', 'x', 1000)
    assert input_data.scales.of('x') == 1024
    code = input_data._DMU_user_name_to_code['B']
    assert input_data.model_value(code, 'x') == 1000 / 1024
    assert input_data.own_value(code, 'x') == 1000 / 1024
    # DMUs that are out of play, as when peeling, still count
    input_data.DMU_codes.remove(code)
    assert input_data.scales.of('x') == 1024
    input_data.mark_missing('B', 'x')
    assert input_data.scales.of('x') == 4
    assert input_data.own_value(code, 'x') == 0


def test_scaled_bounds():
    input_data = _input_data({'A': {'x': 4, 'y': 0.5}}, ['x'], ['y'])
    input_data.add_input_category('x')
    input_data.add_output_category('y')
    scales = input_data.scales
    assert scaled_bounds(scales, {'x': (3, None), 'y': (None, 3)}) == {
        'x': (12, None), 'y': (None, 1.5)}
    ratios = [(('x', 'y'), (0, 3)), (('y', 'x'), (None, 3))]
    scaled = [(('x', 'y'), (0, 24)), (('y', 'x'), (None, 0.375))]
    assert scaled_bounds(scales, dict(ratios)) == dict(scaled)
    assert scaled_bounds(scales, ratios) == scaled


# --------------------------------------------------- the issues' examples

def _run(rows, options, inputs=INPUTS, outputs=OUTPUTS):
    ''' Runs the model chosen by options (parameters by name) with multiplier
        tolerance 0, unless options say otherwise.
    '''
    input_data = _input_data(rows, inputs, outputs)
    params = Parameters()
    for name, value in dict(dict(
            INPUT_CATEGORIES=';'.join(inputs),
            OUTPUT_CATEGORIES=';'.join(outputs), DEA_FORM='env',
            RETURN_TO_SCALE='CRS', ORIENTATION='input',
            MULTIPLIER_MODEL_TOLERANCE='0'), **options).items():
        params.update_parameter(name, value)
    (model,), _ = build_models(params, input_data)
    ranks = None
    if options.get('PEEL_THE_ONION'):
        solution, ranks, is_ok = peel_the_onion_method(model)
        assert is_ok
    else:
        solution = model.run()
    codes = {dmu: input_data._DMU_user_name_to_code[dmu] for dmu in rows}
    status = {dmu: solution.lp_status[code] for dmu, code in codes.items()}
    scores = {dmu: solution.get_efficiency_score(code)
              if status[dmu] == LP_STATUS_OPTIMAL else None
              for dmu, code in codes.items()}
    return Result(rows, options, solution,
                  getattr(model, 'second_solution', None), ranks, codes,
                  status, scores)


def test_sbm_with_large_outputs():
    rows = {'A': {'I': 1, 'O': 1.01e9}, 'B': {'I': 1, 'O': 2.02e9}}
    result = _run(rows, {'MODEL_TYPE': 'SBM', 'ORIENTATION': 'output'},
                  ['I'], ['O'])
    assert result.scores == pytest.approx({'A': 0.5, 'B': 1})


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_price_ratio_with_a_small_bound(dea_form):
    rows = {'D1': {'I1': 0.002, 'I2': 9000000, 'O1': 10},
            'D2': {'I1': 0.004, 'I2': 2000000, 'O1': 10},
            'D3': {'I1': 0.008, 'I2': 1000000, 'O1': 10}}
    result = _run(rows, {'DEA_FORM': dea_form,
                         'PRICE_RATIO_RESTRICTIONS': 'I2/I1 >= 5e-10'},
                  INPUTS, ['O1'])
    assert result.scores['D1'] == pytest.approx(0.0050 / 0.0065)


def test_price_ratios_on_large_values():
    rows = {'P': {'I1': 91920600000, 'I2': 10950000000, 'I3': 36000,
                  'O1': 184365200000, 'O2': 346200000},
            'Q': {'I1': 91296000000, 'I2': 40436000000, 'I3': 82000,
                  'O1': 110009000000, 'O2': 6470000000}}
    result = _run(rows, {
        'RETURN_TO_SCALE': 'VRS', 'ORIENTATION': 'output',
        'PRICE_RATIO_RESTRICTIONS':
            'I1/I2 >= 0.2; I1/I2 <= 5; O1/O2 >= 0.1'}, ['I1', 'I2', 'I3'])
    assert result.scores['Q'] == pytest.approx(0.930158, abs=1e-6)


def test_virtual_restriction_that_cannot_be_met():
    rows = {'D1': {'I1': 4000000, 'O1': 200, 'O2': 4000000},
            'D2': {'I1': 4000000, 'O1': 800, 'O2': 6000000}}
    result = _run(rows, {
        'VIRTUAL_WEIGHT_RESTRICTIONS': 'I1 >= 0.16; O1 >= 0.3'}, ['I1'])
    assert result.scores['D1'] is None
    assert result.scores['D2'] == pytest.approx(1)


# ------------------------------------------------ the units do not matter

def _times(rows, factors):
    return {dmu: {category: value if value is None
                  else value * factors.get(category, 1)
                  for category, value in values.items()}
            for dmu, values in rows.items()}


def _convert(options, factors):
    ''' Converts the bounds of weight restrictions to data multiplied by
        factors.
    '''
    converted = dict(options)
    for name in RESTRICTIONS:
        if name == 'VIRTUAL_WEIGHT_RESTRICTIONS' or name not in options:
            continue
        texts = []
        for text in options[name].split(';'):
            left, sign, bound = text.split()
            numerator, _, denominator = left.partition('/')
            factor = (factors[denominator] if denominator else 1) / factors[
                numerator]
            texts.append('{0} {1} {2!r}'.format(left, sign,
                                                float(bound) * factor))
        converted[name] = '; '.join(texts)
    return converted


def _options():
    ''' Returns the options that the tests of units run, by test id.
    '''
    options = dict()
    for form in ('env', 'multi'):
        def add(name, _form=form, **more):
            options['{0} {1}'.format(_form, name)] = dict(more,
                                                          DEA_FORM=_form)

        for orientation in ('input', 'output'):
            for rts in ('CRS', 'VRS', 'NIRS', 'NDRS'):
                add('{0} {1}'.format(rts, orientation), RETURN_TO_SCALE=rts,
                    ORIENTATION=orientation)
            for rts in ('CRS', 'VRS'):
                def add_both(name, _rts=rts, _orientation=orientation,
                             **more):
                    add('{0} {1} {2}'.format(name, _rts, _orientation),
                        RETURN_TO_SCALE=_rts, ORIENTATION=_orientation,
                        **more)

                add_both('absolute',
                         ABS_WEIGHT_RESTRICTIONS='I1 >= 0.004; I2 <= 0.02; '
                                                 'O1 >= 0.002; O2 <= 0.012')
                add_both('virtual',
                         VIRTUAL_WEIGHT_RESTRICTIONS='I1 >= 0.3; I2 <= 0.9; '
                                                     'O1 >= 0.2; O2 <= 0.7')
                add_both('ratio',
                         PRICE_RATIO_RESTRICTIONS='I1/I2 >= 0.5; I1/I2 <= 2; '
                                                  'O1/O2 >= 0.8')
                add_both('ratio of an output and an input',
                         PRICE_RATIO_RESTRICTIONS='O1/I1 >= 0.3')
                add_both('two bounds, weakly disposable',
                         WEAKLY_DISPOSAL_CATEGORIES='I2',
                         PRICE_RATIO_RESTRICTIONS='I1/I2 <= 3; I1/I2 <= 0.5')
                add_both('weakly disposable',
                         WEAKLY_DISPOSAL_CATEGORIES='I2;O2')
                add_both('non-discretionary', NON_DISCRETIONARY_CATEGORIES=(
                    'I2' if orientation == 'input' else 'O2'))
                add_both('super efficiency', USE_SUPER_EFFICIENCY='yes')
                add_both('peel', PEEL_THE_ONION='yes')
                add_both('categorical', CATEGORICAL_CATEGORY='level')
                add_both('dummy values', missing=True)
                add_both('dummy values, absolute', missing=True,
                         ABS_WEIGHT_RESTRICTIONS='I1 >= 0.004; O2 <= 0.012')
                add_both('dummy values, virtual', missing=True,
                         VIRTUAL_WEIGHT_RESTRICTIONS='I1 >= 0.3; O2 <= 0.7')
                add_both('dummy values, ratio', missing=True,
                         PRICE_RATIO_RESTRICTIONS='I1/I2 >= 0.5; O1/O2 >= 0.8')
                if form == 'env':
                    add_both('two phase', MAXIMIZE_SLACKS='yes')
                    add_both('two phase, ratio', MAXIMIZE_SLACKS='yes',
                             PRICE_RATIO_RESTRICTIONS='I1/I2 >= 0.5')
    for orientation in ('input', 'output', 'non'):
        for rts in ('CRS', 'VRS', 'NIRS', 'NDRS'):
            for name, more in (
                    ('', {}), (' dummy values', {'missing': True}),
                    (' weakly disposable', {
                        'WEAKLY_DISPOSAL_CATEGORIES': 'I2'}),
                    (' peel', {'PEEL_THE_ONION': 'yes'}),
                    (' categorical', {'CATEGORICAL_CATEGORY': 'level'})):
                options['SBM {0} {1}{2}'.format(rts, orientation, name)] = (
                    dict(more, MODEL_TYPE='SBM', RETURN_TO_SCALE=rts,
                         ORIENTATION=orientation))
    return options


OPTIONS = _options()


def _rows(options):
    ''' Returns DATA with what the options need: a level of 1 to 3 for each
        DMU, or missing values.
    '''
    rows = {dmu: dict(values) for dmu, values in DATA.items()}
    if 'CATEGORICAL_CATEGORY' in options:
        for count, values in enumerate(rows.values()):
            values['level'] = 1 + count % 3
    if options.get('missing'):
        rows['D02']['I1'] = None
        rows['D05']['I1'] = None
        rows['D07']['I2'] = None
        rows['D07']['O1'] = None
        rows['D09']['O2'] = None
    return rows


def _run_options(options, factors=None):
    ''' Runs options on DATA, or on DATA multiplied by factors with the
        bounds of weight restrictions converted.
    '''
    rows = _rows(options)
    params = {name: value for name, value in options.items()
              if name != 'missing'}
    if factors is not None:
        rows, params = _times(rows, factors), _convert(params, factors)
    return _run(rows, params)


def _weighted_sums(result, dmu):
    ''' Returns the weighted inputs and weighted outputs of a DMU.
    '''
    code = result.codes[dmu]
    duals = dict(result.solution.input_duals[code],
                 **result.solution.output_duals[code])
    return [sum(duals[category] * (result.data[dmu][category] or 0)
                for category in side) for side in (INPUTS, OUTPUTS)]


def _has_score_from_weights(options):
    return (options.get('MODEL_TYPE') != 'SBM' and
            options.get('RETURN_TO_SCALE') == 'CRS' and
            'NON_DISCRETIONARY_CATEGORIES' not in options and
            not any(name in options for name in RESTRICTIONS))


def _score_from_weights(result, dmu):
    ''' Weighted outputs over weighted inputs: the score of a radial model
        with constant returns to scale and no restrictions.
    '''
    weighted_input, weighted_output = _weighted_sums(result, dmu)
    return weighted_output / weighted_input


@pytest.mark.parametrize('name, factors', [(name, FACTORS) for name in OPTIONS] + [
    (name, factors) for name, options in OPTIONS.items()
    if 'PRICE_RATIO_RESTRICTIONS' in options
    for factors in ({'I1': 1e12, 'I2': 1e-8, 'O1': 1, 'O2': 1},
                    {'I1': 1e-8, 'I2': 1e11, 'O1': 1, 'O2': 1})])
def test_units_do_not_matter(name, factors):
    options = OPTIONS[name]
    plain, changed = _run_options(options), _run_options(options, factors)
    assert LP_STATUS_OPTIMAL in plain.status.values()
    for dmu in DATA:
        assert changed.status[dmu] == plain.status[dmu]
        assert changed.scores[dmu] == pytest.approx(plain.scores[dmu],
                                                    abs=1e-9)
        if (plain.scores[dmu] is not None and
                _has_score_from_weights(options)):
            # weights are in the user's units: they still price the DMU's
            # data correctly
            assert _score_from_weights(changed, dmu) == pytest.approx(
                plain.scores[dmu], abs=1e-7)
    if plain.ranks is not None:
        assert max(plain.ranks.values()) > 1
        assert ({dmu: changed.ranks[code]
                 for dmu, code in changed.codes.items()} ==
                {dmu: plain.ranks[code] for dmu, code in plain.codes.items()})


@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_restricted_weights_are_in_the_users_units(dea_form, orientation):
    options = _convert({
        'DEA_FORM': dea_form, 'ORIENTATION': orientation,
        'ABS_WEIGHT_RESTRICTIONS': 'I1 >= 0.004; O2 <= 0.012',
        'PRICE_RATIO_RESTRICTIONS': 'O1/O2 >= 0.8'}, FACTORS)
    result = _run(_times(DATA, FACTORS), options)
    met = 0
    for dmu, code in result.codes.items():
        if result.status[dmu] != LP_STATUS_OPTIMAL:
            continue
        # back to the units of DATA
        weights = {category: weight * FACTORS[category]
                   for duals in (result.solution.input_duals[code],
                                 result.solution.output_duals[code])
                   for category, weight in duals.items()}
        assert weights['I1'] >= 0.004 - 1e-9
        assert weights['O2'] <= 0.012 + 1e-9
        assert weights['O1'] >= 0.8 * weights['O2'] - 1e-9
        met += 1
    assert met > 0


@pytest.mark.parametrize('missing', [False, True])
def test_sbm_weights_are_in_the_users_units(missing):
    options = {'MODEL_TYPE': 'SBM', 'ORIENTATION': 'non', 'missing': missing}
    result = _run_options(options, FACTORS)
    for dmu, score in result.scores.items():
        weighted_input, weighted_output = _weighted_sums(result, dmu)
        assert 1 - weighted_input + weighted_output == pytest.approx(
            score, abs=1e-7)


def _largest_total_slack(dmu, theta, rts, factors):
    ''' Independent LP: the largest sum of slacks of DATA multiplied by
        factors, for a radial input-oriented score of theta, within the same
        1e-7 as in the second phase. It is solved on DATA itself, each slack
        counted as often as its factor says.
    '''
    lp = pulp.LpProblem('slacks', pulp.LpMaximize)
    lambdas = {other: lp.add_variable('lambda_' + other, 0) for other in DATA}
    slacks = {category: lp.add_variable('slack_' + category, 0)
              for category in CATEGORIES}
    score = lp.add_variable('score', theta - 1e-7, theta + 1e-7)
    largest = max(factors.values())
    lp += pulp.lpSum(factors[category] / largest * slack
                     for category, slack in slacks.items())
    for category, slack in slacks.items():
        total = pulp.lpSum(DATA[other][category] * variable
                           for other, variable in lambdas.items())
        if category in INPUTS:
            lp += total + slack == DATA[dmu][category] * score
        else:
            lp += total - slack == DATA[dmu][category]
    if rts == 'VRS':
        lp += pulp.lpSum(lambdas.values()) == 1
    lp.solve(pulp.HiGHS(msg=False))
    return pulp.value(lp.objective) * largest


@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
@pytest.mark.parametrize('factors', [
    dict.fromkeys(CATEGORIES, 1), dict.fromkeys(CATEGORIES, 1e9), FACTORS,
    {'I1': 1, 'I2': 1, 'O1': 1e9, 'O2': 1},
    {'I1': 100, 'I2': 1, 'O1': 1, 'O2': 1},
    {'I1': 1, 'I2': 100, 'O1': 1, 'O2': 1},
    {'I1': 1, 'I2': 1, 'O1': 100, 'O2': 1},
    {'I1': 1, 'I2': 1, 'O1': 1, 'O2': 100}])
def test_two_phase_maximises_the_slacks_in_the_users_units(rts, factors):
    result = _run_options({'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': rts},
                          factors)
    second = result.second_solution
    for dmu, code in result.codes.items():
        assert second.lp_status[code] == LP_STATUS_OPTIMAL
        theta = result.scores[dmu]
        total = 0
        for category in CATEGORIES:
            target = sum(value * second._input_data.coefficients[
                peer, category] for peer, value in
                second.get_lambda_variables(code).items())
            value = result.data[dmu][category]
            total += (theta * value - target if category in INPUTS
                      else target - value)
        size = max(factors.values()) * 100
        assert total / size == pytest.approx(
            _largest_total_slack(dmu, theta, rts, factors) / size, abs=1e-6)


@pytest.mark.parametrize('factor, peer', [(1, 'B'), (1e6, 'A')])
def test_two_phase_counts_slacks_in_the_users_units(factor, peer):
    # C can gain 8 of O1 with A as its peer, or 20 of O2 with B. O1 has the
    # larger slack as a share of its scale, O2 in the user's units, until
    # O1 is given in smaller units
    rows = {'A': {'I1': 1, 'O1': 9 * factor, 'O2': 100},
            'B': {'I1': 1, 'O1': 1 * factor, 'O2': 120},
            'C': {'I1': 1, 'O1': 1 * factor, 'O2': 100}}
    result = _run(rows, {'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': 'VRS'},
                  ['I1'])
    assert result.scores['C'] == pytest.approx(1)
    peers = result.second_solution.get_lambda_variables(result.codes['C'])
    assert peers == {result.codes[peer]: pytest.approx(1)}


@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_two_phase_finds_a_slack_in_a_very_small_column(rts, orientation):
    # the only slack of B is 2 of I2, next to outputs of 1e11
    rows = {'A': {'I1': 1, 'I2': 1, 'O1': 1e11},
            'B': {'I1': 1, 'I2': 3, 'O1': 1e11},
            'C': {'I1': 2, 'I2': 2, 'O1': 1.5e11}}
    result = _run(rows, {'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': rts,
                         'ORIENTATION': orientation}, outputs=['O1'])
    assert result.scores['B'] == pytest.approx(1)
    peers = result.second_solution.get_lambda_variables(result.codes['B'])
    assert peers == {result.codes['A']: pytest.approx(1)}


@pytest.mark.parametrize('largest_output, gaps', [
    (1e7, (0.002, 0.005, 0.01, 0.03, 0.05)),
    (1e6, (1e-5, 3e-5, 1e-4, 3e-4, 1e-3))])
def test_two_phase_finds_small_slacks_in_a_small_column(largest_output, gaps):
    # each E is one of the D with a little more of I2, so if it has score 1,
    # its second phase must find that slack and not leave E its own peer
    numbers = random.Random(100)
    dominated = 0
    for _ in range(10):
        rows = {'D{0}'.format(count): {
            'I1': numbers.randint(10, 100), 'I2': numbers.randint(10, 100) / 10,
            'O1': numbers.randint(10, 100) * largest_output / 100}
                for count in range(10)}
        for count in range(5):
            row = rows['D{0}'.format(count)]
            rows['E{0}'.format(count)] = dict(
                row, I2=row['I2'] * (1 + numbers.choice(gaps)))
        result = _run(rows, {'MAXIMIZE_SLACKS': 'yes',
                             'RETURN_TO_SCALE': 'VRS'}, outputs=['O1'])
        for dmu, code in result.codes.items():
            assert result.second_solution.lp_status[code] == LP_STATUS_OPTIMAL
            if dmu[0] == 'E' and result.scores[dmu] == pytest.approx(
                    1, abs=1e-9):
                dominated += 1
                peers = result.second_solution.get_lambda_variables(code)
                assert peers.get(code, 0) == pytest.approx(0, abs=1e-6)
    assert dominated > 0


@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('factors', [
    FACTORS, {'I1': 0.5, 'I2': 1e-4, 'O1': 1e-3, 'O2': 1e-6}])
def test_the_tolerance_is_in_the_users_units(factors, orientation):
    options = {'DEA_FORM': 'multi', 'ORIENTATION': orientation}
    rows = _times(DATA, factors)
    result = _run(rows, dict(options, MULTIPLIER_MODEL_TOLERANCE='0.001'))
    # the same as a restriction on each weight
    restricted = _run(rows, dict(
        options, ABS_WEIGHT_RESTRICTIONS='; '.join(
            category + ' >= 0.001' for category in CATEGORIES)))
    assert result.status == restricted.status
    assert result.scores == pytest.approx(restricted.scores, abs=1e-9)
    # with FACTORS, no DMU can meet it: 0.001 of I1 alone costs too much
    assert (LP_STATUS_OPTIMAL in result.status.values()) == (
        factors is not FACTORS)
    for dmu, code in result.codes.items():
        if result.status[dmu] != LP_STATUS_OPTIMAL:
            continue
        for duals in (result.solution.input_duals[code],
                      result.solution.output_duals[code]):
            assert min(duals.values()) >= 0.001 - 1e-9


# ------------------------------------------- DMUs of very different sizes

SIZES = {  # inputs, outputs. Checked in exact fractions
    'D0': (470669000, 1384320000, 415296000, 1190510000),
    'D1': (124.844, 139.751, 52.1738, 68.9439),
    'D2': (546.62, 1661.72, 918.321, 1049.51),
    'D3': (768.007, 3040.03, 928.008, 3040.03),
    'D4': (99.4569, 92.0348, 95.0036, 138.052),
    'D5': (103.335, 107.414, 70.703, 92.4578)}
SIZES = {dmu: dict(zip(CATEGORIES, values)) for dmu, values in SIZES.items()}
SIZES_OPTIONS = {'RETURN_TO_SCALE': 'VRS', 'ORIENTATION': 'output'}


def _sized_data(*values, outputs=None):
    ''' Returns InputData with input x, one DMU for each of the values, and
        output y: 1 for each DMU unless outputs are given.
    '''
    outputs = outputs or [1] * len(values)
    input_data = _input_data(
        {'D{0}'.format(count): {'x': value, 'y': output}
         for count, (value, output) in enumerate(zip(values, outputs))},
        ['x'], ['y'])
    input_data.add_input_category('x')
    input_data.add_output_category('y')
    return input_data


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_dmus_of_very_different_sizes(dea_form):
    # envelopment form, VRS, output orientation; by column alone D5 gets
    # 0.685970
    expected = {'D0': 1, 'D1': 0.4346684, 'D2': 1, 'D3': 1, 'D4': 1,
                'D5': 0.6921897}
    result = _run(SIZES, dict(SIZES_OPTIONS, DEA_FORM=dea_form))
    assert result.scores == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize('values, differ', [
    ((1, 10000), False), ((1, 10001), True), ((-1, 10001), True),
    ((3, 5, 40000), True)])
def test_limit_of_10000(values, differ):
    assert _sized_data(*values).scales.differ_greatly is differ


@pytest.mark.parametrize('value', [0, None, 1e-310, 1e-16, 1e-10])
def test_zeros_gaps_and_values_close_to_0_do_not_count(value):
    assert _sized_data(value, 3, 5).scales.differ_greatly is False


@pytest.mark.parametrize('largest, differ', [(0.99e14, True), (1.01e14, False)])
def test_a_value_counts_above_1e_minus_14_of_the_largest(largest, differ):
    # a DMU that is small in every column: next to the largest value, 1 is
    # the only other size
    values = (1, largest)
    assert _sized_data(
        *values, outputs=values).scales.differ_greatly is differ


@pytest.mark.parametrize('value, differ, scale', [
    (4e-10, False, 0.5), (6e-10, True, 2.0 ** -31)])
def test_a_value_counts_above_1e_minus_9_of_the_dmus_size(value, differ,
                                                          scale):
    # the DMU's size is half of the largest one, so its x counts above 5e-10
    input_data = _sized_data(value, 1, outputs=(0.5, 1))
    assert input_data.scales.differ_greatly is differ
    assert _own_scales(input_data, 'D0') == [scale, 0.5]


def test_sizes_are_those_of_all_dmus_and_only_of_inputs_and_outputs():
    input_data = _sized_data(1, 2, 100000)
    input_data.DMU_codes.remove(input_data._DMU_user_name_to_code['D2'])
    assert input_data.scales.differ_greatly
    input_data = _sized_data(1, 2)
    input_data.add_coefficient('D0', 'level', 1)
    input_data.add_coefficient('D1', 'level', 100000)
    assert not input_data.scales.differ_greatly


def _own_scales(input_data, dmu):
    scales = input_data.scales
    scales.use_dmu(input_data._DMU_user_name_to_code[dmu])
    return [scales.of(category) for category in sorted(
        input_data.categories)]


def test_own_scales():
    input_data = _input_data(
        {'A': {'x1': 3, 'x2': 0, 'x3': None, 'x4': 1e-310, 'y': 5},
         'B': {'x1': 1e6, 'x2': 60, 'x3': 500, 'x4': 9, 'y': 1000},
         'C': {'x1': 0, 'x2': 0, 'x3': 0, 'x4': 0, 'y': 0}},
        ['x1', 'x2', 'x3', 'x4'], ['y'])
    for category in ('x1', 'x2', 'x3', 'x4'):
        input_data.add_input_category(category)
    input_data.add_output_category('y')
    scales = input_data.scales

    def of_all():
        return [scales.of(category) for category in (
            'x1', 'x2', 'x3', 'x4', 'y', 'other')]

    columns = [2 ** 20, 64, 512, 8, 1024, 1]
    assert of_all() == columns
    assert scales.dmu_code is None
    code = input_data._DMU_user_name_to_code['A']
    scales.use_dmu(code)
    assert scales.dmu_code == code
    # A's relative size is 5 / 1000, so x2, x3 and x4 count as 0.3, 2.5 and
    # 0.045
    assert of_all() == [4, 0.25, 2, 0.0625, 4, 1]
    assert input_data.own_value(code, 'x1') == 0.75
    scales.use_dmu(None)
    assert scales.dmu_code is None
    assert of_all() == columns
    # a DMU without any value that counts has relative size 1. The scale of
    # x1 is at most 3 * 2 ** 26, which is more than 1e6
    assert _own_scales(input_data, 'C') == columns[:-1]


@pytest.mark.parametrize('value, differ', [(0.9e-9, False), (1.1e-9, True)])
def test_a_value_above_1e_minus_9_always_counts(value, differ):
    # HiGHS would keep it without any scaling
    assert _sized_data(value, 10, 20).scales.differ_greatly is differ


def test_own_scales_are_limited_by_the_smallest_value():
    # so that the smallest value stays above 1e-9, which HiGHS takes as 0
    rows = {'A': {'x': 1, 'y': 1}, 'B': {'x': 3e7, 'y': 3e7},
            'C': {'x': 1e13, 'y': 1e13}, 'D': {'x': 0, 'y': 1e13}}
    input_data = _input_data(rows, ['x'], ['y'])
    input_data.add_input_category('x')
    input_data.add_output_category('y')
    assert [_own_scales(input_data, dmu)[0] for dmu in rows] == [
        1, 2 ** 25, 2 ** 26, 2 ** 26]


def test_a_column_without_values_keeps_the_scale_1():
    input_data = _input_data({'A': {'x': 1, 'y': 0}, 'B': {'x': 1e6, 'y': 0}},
                             ['x'], ['y'])
    input_data.add_input_category('x')
    input_data.add_output_category('y')
    assert input_data.scales.differ_greatly
    assert _own_scales(input_data, 'A') == [1, 1]
    assert _own_scales(input_data, 'B') == [2 ** 20, 1]


# from ratios of about 1e9 on, the values of A to D were taken as 0
@pytest.mark.parametrize('size', [1e6, 1e8, 3e9, 1e10, 1e11, 1e12])
@pytest.mark.parametrize('dea_form, rts, expected', [
    ('env', 'CRS', (0.9, 0.45, 1, 0.48, 0.6)),
    ('multi', 'CRS', (0.9, 0.45, 1, 0.48, 0.6)),
    # A and C are on the frontier, B and D are compared with A alone and
    # with the middle of A and C. Z has the largest output
    ('env', 'VRS', (1, 0.5, 1, 0.5, 1)),
    ('multi', 'VRS', (1, 0.5, 1, 0.5, 1))])
def test_one_dmu_that_is_far_larger(dea_form, rts, expected, size):
    rows = {dmu: {'I': values[0], 'O': values[1]} for dmu, values in zip(
        'ABCDZ', [(2, 3), (4, 3), (3, 5), (5, 4), (size, size)])}
    result = _run(rows, {'DEA_FORM': dea_form, 'RETURN_TO_SCALE': rts},
                  ['I'], ['O'])
    assert result.scores == pytest.approx(dict(zip(rows, expected)), abs=1e-6)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('rows, expected', [
    ([(10, 2, 10), (20, 1, 10), (15, 2e10, 10)], (1, 1, 2 / 3)),
    ([(4, 2, 3), (5, 3, 5), (2, 6, 4), (7, 2, 6), (9e9, 4, 5)],
     (11 / 14, 1, 1, 1, 5 / 12)),
    ([(4, 2, 3), (5, 3, 5), (2, 6, 4), (7, 2, 6), (1e12, 4, 5)],
     (11 / 14, 1, 1, 1, 5 / 12))])
def test_one_value_that_is_far_larger(rows, expected, orientation, dea_form):
    # the other values of its column must still count
    rows = {'D{0}'.format(count): dict(zip(('I1', 'I2', 'O'), values))
            for count, values in enumerate(rows)}
    result = _run(rows, {'DEA_FORM': dea_form, 'ORIENTATION': orientation},
                  outputs=['O'])
    assert result.scores == pytest.approx(dict(zip(rows, expected)), abs=1e-6)


@pytest.mark.parametrize('size', [None, 9e6, 3e7, 9e8])
@pytest.mark.parametrize('own_k, own_p', [(None, 10), (5, 0)])
def test_two_phase_with_a_gap_or_a_zero_and_a_far_larger_dmu(
        own_k, own_p, size):
    # A gains 1000 of J with B as its peer, or 30 of O with C
    rows = {'A': {'I': 10, 'J': 3000, 'K': own_k, 'O': 10, 'P': own_p},
            'B': {'I': 10, 'J': 2000, 'K': 5, 'O': 10, 'P': 10},
            'C': {'I': 10, 'J': 3000, 'K': 5, 'O': 40, 'P': 10}}
    if size is not None:
        rows['Z'] = dict.fromkeys('IJKOP', size)
    result = _run(rows, {'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': 'VRS'},
                  ['I', 'J', 'K'], ['O', 'P'])
    peers = result.second_solution.get_lambda_variables(result.codes['A'])
    assert peers == {result.codes['B']: pytest.approx(1)}


def test_two_phase_ignores_the_scale_of_a_missing_category():
    # K is far larger than the other columns, but no DMU's size differs
    # greatly. A has no value for it, so it does not change A's second phase
    rows = {'A': {'I': 10, 'J': 3000, 'K': None, 'O': 10},
            'B': {'I': 10, 'J': 2000, 'K': 5e11, 'O': 10},
            'C': {'I': 10, 'J': 3000, 'K': 5e11, 'O': 40}}
    result = _run(rows, {'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': 'VRS'},
                  ['I', 'J', 'K'], ['O'])
    assert not result.solution._input_data.scales.differ_greatly
    peers = result.second_solution.get_lambda_variables(result.codes['A'])
    assert peers == {result.codes['B']: pytest.approx(1)}


INFEASIBLE, UNBOUNDED = LP_STATUS_INFEASIBLE, LP_STATUS_UNBOUNDED


@pytest.mark.parametrize('value', [1e-310, 1e-16, 1e-11])
# the score, or else the status, of each DMU by column alone, before DMUs had
# scales of their own
@pytest.mark.parametrize('form, orientation, constant, variable', [
    # CRS and NDRS, then VRS and NIRS
    ('env', 'input', (0, 0, 0), (0.5, 0, 1)),
    ('env', 'output', (UNBOUNDED, UNBOUNDED, UNBOUNDED), (0.75, 1, 1)),
    ('multi', 'input', (0, INFEASIBLE, 0), (0.5, INFEASIBLE, 1)),
    ('multi', 'output', (INFEASIBLE, INFEASIBLE, INFEASIBLE), (0.75, 1, 1)),
    ('SBM', 'input', (0, 1, 0), (0.5, 1, 1)),
    ('SBM', 'output', (UNBOUNDED, UNBOUNDED, UNBOUNDED), (0.75, 1, 1)),
    ('SBM', 'non', None, (0.5, 1, 1))])
def test_a_value_close_to_0_does_not_stop_the_run(form, orientation, constant,
                                                  variable, value):
    rows = {'A': {'I': 2, 'O': 3}, 'B': {'I': value, 'O': 2},
            'C': {'I': 3, 'O': 5}}
    options = {'ORIENTATION': orientation}
    options['MODEL_TYPE' if form == 'SBM' else 'DEA_FORM'] = form
    for rts, expected in (('CRS', constant), ('NDRS', constant),
                          ('VRS', variable), ('NIRS', variable)):
        result = _run(rows, dict(options, RETURN_TO_SCALE=rts), ['I'], ['O'])
        assert not result.solution._input_data.scales.differ_greatly
        if expected is None:
            # non-oriented SBM: the score of a DMU can tend to 0 without a
            # solution that has it
            expected = ((0, UNBOUNDED, UNBOUNDED) if rts == 'CRS' else
                        (UNBOUNDED, UNBOUNDED, UNBOUNDED))
        assert [result.status[dmu] if result.scores[dmu] is None else
                result.scores[dmu] for dmu in rows] == pytest.approx(
                    list(expected), abs=1e-9)


@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_targets_of_very_different_sizes_are_in_the_users_units(
        rts, orientation):
    result = _run(SIZES, {'MAXIMIZE_SLACKS': 'yes', 'RETURN_TO_SCALE': rts,
                          'ORIENTATION': orientation})
    second = result.second_solution
    for dmu, code in result.codes.items():
        assert second.lp_status[code] == LP_STATUS_OPTIMAL
        score = result.scores[dmu]
        lambdas = second.get_lambda_variables(code)
        targets = {category: sum(
            value * second._input_data.coefficients[peer, category]
            for peer, value in lambdas.items()) for category in CATEGORIES}
        for category in CATEGORIES:
            value = SIZES[dmu][category]
            if category in INPUTS:
                slack = value * (score if orientation == 'input' else 1
                                 ) - targets[category]
            else:
                slack = targets[category] - value / (
                    score if orientation == 'output' else 1)
            assert slack >= -1e-6 * value
        if rts == 'VRS':
            assert sum(lambdas.values()) == pytest.approx(1, abs=1e-6)
        # the targets are efficient: no slack is left
        again = _run(dict(SIZES, target=targets), result.options)
        assert again.scores['target'] == pytest.approx(1, abs=1e-6)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
def test_weights_of_very_different_sizes_are_in_the_users_units(
        rts, orientation, dea_form):
    result = _run(SIZES, {'DEA_FORM': dea_form, 'RETURN_TO_SCALE': rts,
                          'ORIENTATION': orientation})
    for dmu, code in result.codes.items():
        weighted_input, weighted_output = _weighted_sums(result, dmu)
        # the side of the orientation is 1; with the dual of the sum of
        # lambda variables, the other gives the score
        if orientation == 'input':
            one, value = weighted_input, weighted_output
            expected = result.scores[dmu]
        else:
            one, value = weighted_output, weighted_input
            expected = 1 / result.scores[dmu]
        assert one == pytest.approx(1, rel=1e-6)
        if rts == 'VRS':
            dual = result.solution.get_VRS_dual(code)
            assert min(abs(value + dual - expected),
                       abs(value - dual - expected)) <= 1e-6 * max(
                           1, expected)
        else:
            assert value == pytest.approx(expected, rel=1e-6)


def _with_sizes(rows):
    ''' Multiplies the inputs and outputs of the DMUs by 1, 10, ..., 100000,
        1, 10, ... With constant returns to scale this changes no score.
    '''
    return {dmu: {category: value if value is None or category == 'level'
                  else value * 10 ** (count % 6)
                  for category, value in values.items()}
            for count, (dmu, values) in enumerate(rows.items())}


@pytest.mark.parametrize('name', [
    name for name, options in OPTIONS.items()
    if options['RETURN_TO_SCALE'] == 'CRS' and
    'ABS_WEIGHT_RESTRICTIONS' not in options])
def test_categorical_and_peel_with_very_different_sizes(name):
    # and every other option whose scores do not depend on the DMUs' sizes
    options = OPTIONS[name]
    params = {key: value for key, value in options.items()
              if key != 'missing'}
    plain = _run_options(options)
    changed = _run(_with_sizes(_rows(options)), params)
    assert changed.solution._input_data.scales.differ_greatly
    assert changed.status == plain.status
    assert LP_STATUS_OPTIMAL in plain.status.values()
    assert changed.scores == pytest.approx(plain.scores, abs=1e-9)
    if plain.second_solution is not None:
        assert (list(changed.second_solution.lp_status.values()) ==
                list(plain.second_solution.lp_status.values()))
    if plain.ranks is not None:
        assert max(plain.ranks.values()) > 1
        assert ({dmu: changed.ranks[code]
                 for dmu, code in changed.codes.items()} ==
                {dmu: plain.ranks[code] for dmu, code in plain.codes.items()})


@pytest.mark.parametrize('orientation', ['input', 'output'])
def test_absolute_restrictions_with_very_different_sizes(orientation):
    options = {'ORIENTATION': orientation, 'RETURN_TO_SCALE': 'VRS',
               'ABS_WEIGHT_RESTRICTIONS': 'I1 >= 0.0001; O2 <= 0.005'}
    results = [_run(SIZES, dict(options, DEA_FORM=form))
               for form in ('env', 'multi')]
    assert results[0].scores == pytest.approx(results[1].scores, abs=1e-6)
    met = 0
    for result in results:
        for dmu, code in result.codes.items():
            if result.status[dmu] == LP_STATUS_OPTIMAL:
                met += 1
                assert (result.solution.input_duals[code]['I1'] >=
                        0.0001 - 1e-9)
                assert result.solution.output_duals[code]['O2'] <= 0.005 + 1e-9
    assert met > 0


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_super_efficiency_of_a_last_dmu_with_very_different_sizes(dea_form):
    # level 1 has one DMU, which is solved without an LP
    rows = {'A': {'I': 1, 'O': 1, 'level': 1},
            'B': {'I': 20000, 'O': 40000, 'level': 2},
            'C': {'I': 10, 'O': 5, 'level': 2}}
    result = _run(rows, {'DEA_FORM': dea_form, 'USE_SUPER_EFFICIENCY': 'yes',
                         'CATEGORICAL_CATEGORY': 'level'}, ['I'], ['O'])
    assert result.scores == pytest.approx({'A': 1, 'B': 2, 'C': 0.25})


def _sizes_model(categorical, **options):
    ''' Returns the model of SIZES, with a level for each DMU if
        categorical.
    '''
    input_data = _input_data(
        {dmu: dict(values, level=1 + count % 2)
         for count, (dmu, values) in enumerate(SIZES.items())}, INPUTS,
        OUTPUTS)
    params = Parameters()
    for name, value in dict(dict(
            SIZES_OPTIONS, INPUT_CATEGORIES='I1;I2',
            OUTPUT_CATEGORIES='O1;O2', DEA_FORM='env',
            CATEGORICAL_CATEGORY='level' if categorical else '',
            MULTIPLIER_MODEL_TOLERANCE='0'), **options).items():
        params.update_parameter(name, value)
    (model,), _ = build_models(params, input_data)
    return model


@pytest.mark.parametrize('categorical', [False, True])
def test_scales_are_restored(categorical):
    model = _sizes_model(categorical)
    scales = model.input_data.scales
    columns = [scales.of(category) for category in CATEGORIES]
    used = []

    def count_dmu():
        used.append([scales.of(category) for category in CATEGORIES])

    model.update_dmu_str_var = count_dmu
    model.run()
    assert len(used) == len(SIZES)  # progress moves once for each DMU
    assert len(set(map(tuple, used))) > 1
    assert [scales.of(category) for category in CATEGORIES] == columns

    def stop():
        assert [scales.of(category) for category in CATEGORIES] != columns
        raise RuntimeError('stopped')

    model = _sizes_model(categorical)
    scales = model.input_data.scales
    model.update_dmu_str_var = lambda: (
        stop() if scales.of('I1') < 1000 else None)
    with pytest.raises(RuntimeError, match='stopped'):
        model.run()
    assert [scales.of(category) for category in CATEGORIES] == columns


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_an_lp_with_own_scales_is_created_for_its_dmu(dea_form):
    # not for the DMU that a set gives first, so that the LP does not depend
    # on the order of a set
    model = _sizes_model(
        False, DEA_FORM=dea_form, NON_DISCRETIONARY_CATEGORIES='O2',
        VIRTUAL_WEIGHT_RESTRICTIONS='I1 <= 0.9')

    def lp_values():
        constraints = {constraint.name: sorted(
            (variable.name, value) for variable, value in constraint.items())
            for constraint in list_constraints(model.lp_model)}
        return constraints, sorted((variable.name, value) for variable, value
                                   in model.lp_model.objective.items())

    for dmu_code in sorted(model.input_data.DMU_codes):
        model.input_data.scales.use_dmu(dmu_code)
        model._create_lp()
        created = lp_values()
        model._update_lp(dmu_code)
        assert lp_values() == created


def test_ordinary_data_creates_one_lp(monkeypatch):
    created = []
    create_lp = EnvelopmentModelBase._create_lp
    monkeypatch.setattr(EnvelopmentModelBase, '_create_lp',
                        lambda self: created.append(1) or create_lp(self))
    _run(DATA, {})
    assert len(created) == 1
    _run(_with_sizes(DATA), {})
    assert len(created) == 1 + len(DATA)


# -------------------------- price ratios of columns in very different units

@pytest.mark.parametrize('bound, exponent', [
    (0, 0), (1, 0), (2.0 ** 20, 0), (2.0 ** -20, 0), (-2.0 ** 20, 0),
    (2.0 ** 21, -1), (-2.0 ** 21, -1), (1.4 * 2.0 ** 21, -1),
    (1.5 * 2.0 ** 21, -2), (2.0 ** 49, -29), (1.4 * 2.0 ** 49, -29),
    (2.0 ** -21, 20), (-2.0 ** -21, 20), (2.0 ** -49, 20)])
def test_ratio_multiplier(bound, exponent):
    assert get_ratio_multiplier(bound) == 2.0 ** exponent


@pytest.mark.parametrize('bound', [
    1.5 * 2.0 ** 49, 2.0 ** 50, -2.0 ** 50, 2.0 ** 70, float('inf'),
    0.99 * 2.0 ** -49, -2.0 ** -50, 2.0 ** -70])
def test_ratio_multiplier_beyond_the_limit(bound):
    assert get_ratio_multiplier(bound) is None


FREE = (11 / 14, 1, 1, 1)  # scores without restrictions
ONLY_A = (3 / 8, 1 / 2, 1, 3 / 7)
ONLY_B = (1 / 2, 5 / 9, 2 / 9, 1)

both_forms = pytest.mark.parametrize('dea_form', ['env', 'multi'])
both_orientations = pytest.mark.parametrize('orientation',
                                            ['input', 'output'])


def _ratio_rows(a_unit, b_unit, first=()):
    values = [*first, (4, 2, 3), (5, 3, 5), (2, 6, 4), (7, 2, 6)]
    return {'D{0}'.format(count): {
        'A': None if a is None else a * a_unit,
        'B': None if b is None else b * b_unit, 'O': output}
            for count, (a, b, output) in enumerate(values)}


def _run_ratios(rows, restrictions, dea_form, orientation, **options):
    result = _run(rows, dict(
        options, DEA_FORM=dea_form, ORIENTATION=orientation,
        PRICE_RATIO_RESTRICTIONS=restrictions), ['A', 'B'], ['O'])
    return tuple(result.scores.values())


def _ratio_message(restriction):
    return ("Price ratio restriction <{0}> can't be used, because its bound "
            'is far too large or far too small for the values of A and B. '
            'Check that the bound is in the units of the data, then correct '
            'it or remove the restriction.'.format(restriction))


def _assert_stops(restriction, *args, **options):
    with pytest.raises(ValueError) as error:
        _run_ratios(*args, **options)
    assert str(error.value) == _ratio_message(restriction)


# The scales of A and B are 8 times their units. So with units that are powers
# of 2, a bound of 1 becomes the first unit divided by the second one. The
# units are so far apart that this bound makes one of the inputs worthless or
# has no effect
FAR = 2.0 ** 24, 2.0 ** -25  # just inside the limit
FAR_REVERSED = FAR[1], FAR[0]
TOO_FAR = 2.0 ** 25, 2.0 ** -25  # just outside
TOO_FAR_REVERSED = TOO_FAR[1], TOO_FAR[0]


@both_orientations
@both_forms
@pytest.mark.parametrize('units, restrictions, expected', [
    (FAR, 'A/B <= 1', FREE), (FAR, 'A/B >= 1', ONLY_A),
    (FAR, 'A/B >= 1; A/B <= 1.2', ONLY_A),
    (FAR_REVERSED, 'A/B >= 1', FREE), (FAR_REVERSED, 'A/B <= 1', ONLY_B),
    (FAR_REVERSED, 'A/B >= 1; A/B <= 1.2', ONLY_B),
    ((1e9, 1e-3), 'A/B >= 5', ONLY_A), ((1, 1e10), 'A/B <= 5', ONLY_B)])
def test_price_ratios_of_very_different_units(units, restrictions, expected,
                                              dea_form, orientation):
    assert _run_ratios(_ratio_rows(*units), restrictions, dea_form,
                       orientation) == pytest.approx(expected, abs=1e-6)


@both_orientations
@both_forms
@pytest.mark.parametrize('units, restriction', [
    (TOO_FAR, 'A/B <= 1'), (TOO_FAR, 'A/B >= 1'), (TOO_FAR, '1 >= A/B'),
    (TOO_FAR_REVERSED, 'A/B <= 1'), (TOO_FAR_REVERSED, 'A/B >= 1'),
    ((1e12, 1e-4), 'A/B <= 5'), ((1e12, 1e-4), 'A/B >= 5'),
    ((1e-4, 1e12), 'A/B <= 5'), ((1e200, 1e-200), 'A/B <= 5'),
    ((1e-200, 1e200), 'A/B <= 5')])
def test_price_ratio_of_units_too_far_apart_stops_the_run(
        units, restriction, dea_form, orientation):
    _assert_stops(restriction, _ratio_rows(*units), restriction, dea_form,
                  orientation)


@both_orientations
@both_forms
def test_further_price_ratios_of_very_different_units(dea_form, orientation):
    # B's weight is free in sign, and the bounds make it 0 or more
    options = {'WEAKLY_DISPOSAL_CATEGORIES': 'B'}
    assert _run_ratios(
        _ratio_rows(*FAR), 'A/B <= 1; A/B <= 0.5', dea_form, orientation,
        **options) == pytest.approx(FREE, abs=1e-6)
    # only the further bound is beyond the limit
    _assert_stops('A/B <= 2', _ratio_rows(*FAR), 'A/B <= 2; A/B <= 1',
                  dea_form, orientation, **options)
    _assert_stops('A/B >= 0.5', _ratio_rows(*FAR_REVERSED),
                  'A/B >= 1; A/B >= 0.5', dea_form, orientation, **options)


@both_orientations
@both_forms
@pytest.mark.parametrize('units, too_far, restriction, expected', [
    (FAR, TOO_FAR, 'A/B >= 1', ONLY_A), (FAR, TOO_FAR, 'A/B <= 1', FREE),
    (FAR_REVERSED, TOO_FAR_REVERSED, 'A/B <= 1', ONLY_B)])
def test_price_ratios_of_different_units_and_sizes(
        units, too_far, restriction, expected, dea_form, orientation):
    # D1 is made 2 ** 17 times larger, which changes no score with CRS, but
    # gives each DMU its own scales. Its A is 2 times its B in these units,
    # and D2's is about 1/4 times, so the limit is reached earlier
    def rows(a_unit, b_unit):
        data = _ratio_rows(a_unit, b_unit)
        data['D1'] = {category: value * 2.0 ** 17
                      for category, value in data['D1'].items()}
        return data
    near = [unit * (1 / 8 if unit > 1 else 1) for unit in units]
    assert _run_ratios(rows(*near), restriction, dea_form,
                       orientation) == pytest.approx(expected, abs=1e-6)
    _assert_stops(restriction, rows(*[unit * (8 if unit > 1 else 1)
                                      for unit in too_far]),
                  restriction, dea_form, orientation)


@both_forms
def test_one_dmu_with_values_too_far_apart_for_a_price_ratio(dea_form):
    # the units are the same, but D1's own scales are 2 ** 50 times apart
    rows = _ratio_rows(1, 1)
    rows['D1'] = {'A': 2.0 ** 27, 'B': 2.0 ** -23, 'O': 3}
    _assert_stops('A/B <= 1', rows, 'A/B <= 1', dea_form, 'input')
    # B is worth at least as much as A, so the others can't compete with D1
    rows['D1']['B'] = 2.0 ** -22
    scores = _run_ratios(rows, 'A/B <= 1', dea_form, 'input')
    assert scores == pytest.approx((0.75, 1, 0.75, 1), abs=1e-6)


@both_orientations
@both_forms
@pytest.mark.parametrize('units, too_far, restriction, expected', [
    (FAR, TOO_FAR, 'A/B >= 1', ONLY_A),
    (FAR_REVERSED, TOO_FAR_REVERSED, 'A/B <= 1', ONLY_B)])
def test_price_ratios_of_very_different_units_with_a_gap(
        units, too_far, restriction, expected, dea_form, orientation):
    # D0 is solved first. It has no value for A, so its restriction is
    # relaxed, and must be put back for the other DMUs. Its score is 5 / 4
    # over 6 / 2
    gap = [(None, 4, 5)]
    scores = _run_ratios(_ratio_rows(*units, first=gap), restriction,
                         dea_form, orientation)
    assert scores == pytest.approx(
        (5 / 12,) + expected, abs=1e-6)
    _assert_stops(restriction, _ratio_rows(*too_far, first=gap), restriction,
                  dea_form, orientation)


@both_forms
def test_price_ratio_with_a_zero_and_a_large_unit(dea_form):
    # D1 has no B, so it can only use A, and B is worth at least twice as much
    # as A. The others have no use for A
    rows = _ratio_rows(1, 1e9)
    rows['D1']['B'] = 0
    assert _run_ratios(rows, 'A/B <= 0.5', dea_form,
                       'input') == pytest.approx((0, 1, 0, 0), abs=1e-6)


@both_orientations
def test_two_phase_with_price_ratios_of_very_different_units(orientation):
    # B is worth almost nothing, so D4, which is D2 with more B, has score 1
    # too, and the second phase must solve every DMU
    def run(units):
        rows = _ratio_rows(*units)
        rows['D4'] = dict(rows['D2'], B=rows['D2']['B'] * 1.25)
        return _run(rows, {
            'MAXIMIZE_SLACKS': 'yes', 'ORIENTATION': orientation,
            'PRICE_RATIO_RESTRICTIONS': 'A/B >= 1'}, ['A', 'B'], ['O'])
    # closer to the limit, slacks can be too large for the solver
    result = run((2.0 ** 20, 2.0 ** -20))
    assert result.scores['D4'] == pytest.approx(1, abs=1e-6)
    second = result.second_solution
    assert set(second.lp_status.values()) == {LP_STATUS_OPTIMAL}
    with pytest.raises(ValueError) as error:
        run(TOO_FAR)
    assert str(error.value) == _ratio_message('A/B >= 1')
