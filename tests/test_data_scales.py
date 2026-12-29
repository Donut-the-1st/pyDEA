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
    DataScales, nearest_power_of_two, scaled_bounds)
from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.models.peel_the_onion import peel_the_onion_method
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL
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


@pytest.mark.parametrize('name', OPTIONS)
def test_units_do_not_matter(name):
    options = OPTIONS[name]
    plain, changed = _run_options(options), _run_options(options, FACTORS)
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
