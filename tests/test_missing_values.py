''' Tests of parameter MISSING_VALUES = dummy values: a missing output
    counts as 0, and a missing input is left out of the model of the DMU
    that lacks it (see pyDEA.core.models.missing_inputs).
'''
import random

import pulp
import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    code_missing_values, construct_input_data_instance, describe_missing_values)
from pyDEA.core.utils import model_builder
from pyDEA.core.utils.dea_utils import (
    MISSING_DUMMY_VALUES, MISSING_LEAVE_OUT, parse_missing_values)
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL
from pyDEA.core.utils.run_routine import RunMethodTerminal


def _run_models(data, inputs, outputs, **options):
    ''' Runs the models chosen by options on data with missing values
        (None) coded by dummy values. Returns the solutions and InputData.
    '''
    categories = list(inputs) + list(outputs)
    coefficients = {dmu: [values.get(category) for category in categories]
                    for dmu, values in data.items()}
    categories, coefficients, missing, left_out = code_missing_values(
        categories, coefficients, inputs, outputs)
    assert left_out == []
    input_data = construct_input_data_instance(categories, coefficients)
    for dmu, category in missing:
        input_data.mark_missing(dmu, category)
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', ';'.join(inputs))
    params.update_parameter('OUTPUT_CATEGORIES', ';'.join(outputs))
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    for name, value in options.items():
        params.update_parameter(name, value)
    models, _ = model_builder.build_models(params, input_data)
    return [model.run() for model in models], input_data


def _scores(data, inputs, outputs, **options):
    ''' Returns {DMU name: score or None if the LP is not optimal} of the
        first model chosen by options.
    '''
    (solution, *_), input_data = _run_models(data, inputs, outputs, **options)
    scores = {}
    for dmu in data:
        code = input_data._DMU_user_name_to_code[dmu]
        if solution.lp_status[code] == LP_STATUS_OPTIMAL:
            scores[dmu] = solution.get_efficiency_score(code)
        else:
            scores[dmu] = None
    return scores


def _limit_score(data, inputs, outputs, dmu, rts, orientation, ratios=()):
    ''' Independent multiplier LP with missing values, written from the
        definition: a DMU with no value for an input that dmu has gives no
        constraint; an input that dmu has no value for counts 0 for every
        DMU, so it is left out; a missing output is 0. Ratio
        restrictions (a, b, lower bound) are left out if dmu has no value
        for a or b. Returns None if the LP has no optimal solution.
    '''
    own_missing = {i for i in inputs if data[dmu].get(i) is None}

    def x(other, category):
        if category in own_missing:
            return 0.0
        return data[other][category]

    lp = pulp.LpProblem('limit', pulp.LpMaximize if orientation == 'input'
                        else pulp.LpMinimize)
    u = {r: lp.add_variable('u_' + r, 0) for r in outputs}
    v = {i: lp.add_variable('v_' + i, 0) for i in inputs}
    w = lp.add_variable('w', None, None) if rts == 'VRS' else 0
    weights = dict(u, **v)

    def virtual_input(other):
        return pulp.lpSum(x(other, i) * v[i] for i in inputs)

    def virtual_output(other):
        return pulp.lpSum((data[other].get(r) or 0) * u[r] for r in outputs)

    if orientation == 'input':
        lp += virtual_output(dmu) + w
        lp += virtual_input(dmu) == 1
    else:
        lp += virtual_input(dmu) + w
        lp += virtual_output(dmu) == 1
    for other in data:
        if any(data[other].get(i) is None for i in inputs
               if i not in own_missing):
            continue
        if orientation == 'input':
            lp += virtual_output(other) - virtual_input(other) + w <= 0
        else:
            lp += virtual_input(other) - virtual_output(other) + w >= 0
    for a, b, lower_bound in ratios:
        if data[dmu].get(a) is not None and data[dmu].get(b) is not None:
            lp += weights[a] >= lower_bound * weights[b]
    result = lp.solve(pulp.HiGHS(msg=False))
    if int(result.status) != 1:
        return None
    value = pulp.value(lp.objective)
    return value if orientation == 'input' else 1 / value


def _random_data(seed, count, spread, gap_share):
    ''' Data with two inputs and two outputs, values over a given number
        of orders of magnitude, and a given share of gaps. Every DMU keeps
        at least one input and one output.
    '''
    generator = random.Random(seed)
    data = {}
    for number in range(count):
        values = {
            'I1': 10 ** generator.uniform(1, 1 + spread),
            'I2': generator.uniform(10, 1000)}
        values['O1'] = (values['I1'] ** 0.5 * values['I2'] ** 0.3 *
                        generator.uniform(0.4, 1))
        values['O2'] = (values['I1'] ** 0.3 * values['I2'] ** 0.4 *
                        generator.uniform(0.4, 1))
        for pair in (('I1', 'I2'), ('O1', 'O2')):
            gap = [category for category in pair
                   if generator.random() < gap_share]
            for category in gap[:1]:
                values[category] = None
        data['D{0:02d}'.format(number)] = values
    return data


def test_parse_missing_values():
    assert parse_missing_values('') == MISSING_LEAVE_OUT
    assert parse_missing_values(' leave out ') == MISSING_LEAVE_OUT
    assert parse_missing_values('dummy values') == MISSING_DUMMY_VALUES
    with pytest.raises(ValueError) as excinfo:
        parse_missing_values('zero')
    assert 'MISSING_VALUES' in str(excinfo.value)


def test_code_missing_values():
    categories, coefficients, missing, left_out = code_missing_values(
        ['I1', 'I2', 'O1', 'X', 'O2'],
        {'A': [2, 1, 3, 1, 1], 'B': [None, 2, 4, None, 2],
         'C': [8, 1, None, 2, 5], 'D': [None, 3, None, 1, 3],
         'E': [9, 1, None, 1, None]},
        ['I1', 'I2'], ['O1', 'O2'])
    # X is not used and has a gap; E has no output at all; the dummy
    # value of I1 is a placeholder: the largest value of the DMUs kept
    assert categories == ['I1', 'I2', 'O1', 'O2']
    assert dict(coefficients) == {'A': [2, 1, 3, 1], 'B': [8, 2, 4, 2],
                                  'C': [8, 1, 0, 5], 'D': [8, 3, 0, 3]}
    assert missing == [('B', 'I1'), ('C', 'O1'), ('D', 'I1'), ('D', 'O1')]
    assert left_out == [('E', ['O1', 'O2'])]
    assert describe_missing_values(missing) == (
        'B (no value for I1); C (no value for O1); D (no value for I1, O1)')


def test_code_missing_values_errors():
    with pytest.raises(ValueError) as excinfo:
        code_missing_values(['I1', 'C', 'O1'],
                            {'A': [1, 1, 2], 'B': [2, None, 3]},
                            ['I1'], ['O1'], ['C'])
    assert str(excinfo.value) == (
        'DMU <B> has no value for category <C>. Dummy values for missing '
        'data cannot be used for this category')
    with pytest.raises(ValueError) as excinfo:
        code_missing_values(['I1', 'I2', 'O1'],
                            {'A': [1, None, 2], 'B': [2, None, 3]},
                            ['I1', 'I2'], ['O1'])
    assert str(excinfo.value) == 'Category <I2> has no values'


def test_every_dmu_without_outputs_is_left_out():
    _, coefficients, missing, left_out = code_missing_values(
        ['I1', 'O1'], {'A': [1, None], 'B': [2, None]}, ['I1'], ['O1'])
    assert not coefficients
    assert missing == []
    assert left_out == [('A', ['O1']), ('B', ['O1'])]


DATA_WITH_ONE_INCOMPLETE_DMU = {
    'A': {'I1': 2, 'I2': 5, 'O1': 3, 'O2': 1},
    'B': {'I1': 4, 'I2': 2, 'O1': 4, 'O2': 2},
    'C': {'I1': 3, 'I2': 2, 'O1': 5, 'O2': 2},
    'D': {'I1': 4, 'I2': 3, 'O1': 2, 'O2': 3},
    'E': {'I1': 5, 'I2': 6, 'O1': 6, 'O2': 4},
    'F': {'I1': 1, 'I2': 7, 'O1': 2, 'O2': 2},
}


@pytest.mark.parametrize('missing', [('I1',), ('O2',), ('I1', 'O1'),
                                     ('I2', 'O2')])
@pytest.mark.parametrize('options', [
    dict(DEA_FORM='env', RETURN_TO_SCALE='CRS', ORIENTATION='input'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='VRS', ORIENTATION='output'),
    dict(DEA_FORM='multi', RETURN_TO_SCALE='CRS', ORIENTATION='output'),
    dict(DEA_FORM='multi', RETURN_TO_SCALE='VRS', ORIENTATION='input'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='NIRS', ORIENTATION='input'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='CRS', ORIENTATION='input',
         MAXIMIZE_SLACKS='yes'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='VRS', ORIENTATION='input',
         USE_SUPER_EFFICIENCY='yes'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='CRS', ORIENTATION='non',
         MODEL_TYPE='SBM'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='VRS', ORIENTATION='input',
         MODEL_TYPE='SBM'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='CRS', ORIENTATION='input',
         PRICE_RATIO_RESTRICTIONS='I1/I2 >= 0.5; O2/O1 <= 2'),
    dict(DEA_FORM='multi', RETURN_TO_SCALE='CRS', ORIENTATION='input',
         ABS_WEIGHT_RESTRICTIONS='I1 >= 0.01; O1 <= 1'),
    dict(DEA_FORM='env', RETURN_TO_SCALE='VRS', ORIENTATION='output',
         VIRTUAL_WEIGHT_RESTRICTIONS='I1 >= 0.1; O2 >= 0.1'),
])
def test_score_is_the_score_without_the_missing_values(missing, options):
    ''' The score of a DMU with missing values is its score with those
        categories left out of the data (the restrictions on them do not
        apply either). It is Theorem 1 of Kuosmanen (2009) when only DMU E
        has missing values, and it also holds when F lacks the same values.
    '''
    inputs = ['I1', 'I2']
    outputs = ['O1', 'O2']
    incomplete_dmus = [['E']]
    if 'USE_SUPER_EFFICIENCY' not in options:
        incomplete_dmus.append(['E', 'F'])

    kept_inputs = [i for i in inputs if i not in missing]
    kept_outputs = [r for r in outputs if r not in missing]
    reduced_options = dict(options)
    for name in ('PRICE_RATIO_RESTRICTIONS', 'ABS_WEIGHT_RESTRICTIONS',
                 'VIRTUAL_WEIGHT_RESTRICTIONS'):
        if name in options:
            kept = [restriction.strip()
                    for restriction in options[name].split(';')
                    if not any(category in restriction
                               for category in missing)]
            reduced_options[name] = ';'.join(kept)
    reduced = {dmu: {category: value for category, value in values.items()
                     if category not in missing}
               for dmu, values in DATA_WITH_ONE_INCOMPLETE_DMU.items()}
    without = _scores(reduced, kept_inputs, kept_outputs, **reduced_options)
    for incomplete in incomplete_dmus:
        data = {dmu: dict(values) for dmu, values in
                DATA_WITH_ONE_INCOMPLETE_DMU.items()}
        for dmu in incomplete:
            for category in missing:
                data[dmu][category] = None
        with_gaps = _scores(data, inputs, outputs, **options)
        for dmu in incomplete:
            assert with_gaps[dmu] == pytest.approx(without[dmu], abs=1e-9)


@pytest.mark.parametrize('rts', ['CRS', 'VRS'])
@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('seed, spread', [(3, 2), (7, 5)])
def test_scores_match_the_limit_model(rts, orientation, dea_form, seed,
                                      spread):
    ''' Scores agree with an independent LP (see _limit_score), also on
        data whose first input spans five orders of magnitude.
    '''
    data = _random_data(seed, 30, spread, 0.15)
    ratios = (('I1', 'I2', 0.5),)
    scores = _scores(data, ['I1', 'I2'], ['O1', 'O2'], DEA_FORM=dea_form,
                     RETURN_TO_SCALE=rts, ORIENTATION=orientation,
                     PRICE_RATIO_RESTRICTIONS='I1/I2 >= 0.5')
    assert sum(values[category] is None for values in data.values()
               for category in values) >= 5
    for dmu in data:
        expected = _limit_score(data, ['I1', 'I2'], ['O1', 'O2'], dmu, rts,
                                orientation, ratios)
        if expected is None:
            assert scores[dmu] is None, dmu
        else:
            assert scores[dmu] == pytest.approx(expected, abs=1e-7), dmu


def test_dmu_without_an_input_is_no_peer_of_dmus_with_it():
    ''' G has no value for I2 and outputs that would make it the only
        peer; it cannot be a peer of the DMUs that have I2, but it can be
        a peer of H, which has no value for I2 either.
    '''
    data = {dmu: dict(values) for dmu, values in
            DATA_WITH_ONE_INCOMPLETE_DMU.items()}
    data['G'] = {'I1': 1, 'I2': None, 'O1': 50, 'O2': 50}
    data['H'] = {'I1': 2, 'I2': None, 'O1': 3, 'O2': 3}
    for dea_form in ('env', 'multi'):
        (solution,), input_data = _run_models(
            data, ['I1', 'I2'], ['O1', 'O2'], DEA_FORM=dea_form,
            RETURN_TO_SCALE='CRS', ORIENTATION='input')
        code = input_data._DMU_user_name_to_code
        for dmu in DATA_WITH_ONE_INCOMPLETE_DMU:
            assert code['G'] not in solution.get_lambda_variables(code[dmu])
        assert code['G'] in solution.get_lambda_variables(code['H'])
        assert solution.get_efficiency_score(code['H']) == pytest.approx(
            _limit_score(data, ['I1', 'I2'], ['O1', 'O2'], 'H', 'CRS',
                         'input'))


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_a_gap_shared_with_another_dmu_does_not_count(dea_form):
    data = {'D1': dict(I1=1, I2=None, O1=10), 'D2': dict(I1=2, I2=None, O1=4),
            'D3': dict(I1=1, I2=5, O1=1)}
    scores = _scores(data, ['I1', 'I2'], ['O1'], DEA_FORM=dea_form,
                     RETURN_TO_SCALE='CRS', ORIENTATION='input')
    assert scores == pytest.approx({'D1': 1, 'D2': 0.2, 'D3': 1})


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_example_2_of_kuosmanen(dea_form):
    data = {'A': dict(x1=10, x2=None, y=1), 'B': dict(x1=20, x2=20, y=1),
            'C': dict(x1=50, x2=10, y=1), 'D': dict(x1=30, x2=40, y=1),
            'E': dict(x1=40, x2=None, y=1)}
    scores = _scores(data, ['x1', 'x2'], ['y'], DEA_FORM=dea_form,
                     RETURN_TO_SCALE='CRS', ORIENTATION='input')
    assert scores == pytest.approx({'A': 1, 'B': 1, 'C': 1, 'D': 2 / 3, 'E': 0.25})


def test_score_of_a_dmu_with_a_gap_with_a_tolerance():
    results = []
    for value in (40, 90, 200):
        data = {'A': dict(I1=2, I2=5, O1=3, O2=1), 'B': dict(I1=None, I2=2, O1=4, O2=2),
                'C': dict(I1=3, I2=2, O1=5, O2=2), 'D': dict(I1=value, I2=30, O1=20, O2=9)}
        (solution,), input_data = _run_models(
            data, ['I1', 'I2'], ['O1', 'O2'], DEA_FORM='multi', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', MULTIPLIER_MODEL_TOLERANCE='0.01')
        code = input_data._DMU_user_name_to_code
        results.append(solution.get_efficiency_score(code['B']))
        assert solution.get_input_dual(code['B'], 'I1') == 0
        # C comes after B: its weight has its lower bound again
        assert solution.get_input_dual(code['C'], 'I1') >= 0.01 - 1e-9
    assert results == pytest.approx([0.99] * 3)


def test_non_discretionary_weight_after_a_dmu_with_a_gap():
    ''' The lower bound of a non-discretionary weight is 0, not the
        tolerance, also after B, which has no value for I2. D is compared
        with C on I1 and O1, 1 to 2; any weight of I2 would lower its score.
    '''
    data = {'A': dict(I1=2, I2=5, O1=3), 'B': dict(I1=4, I2=None, O1=4),
            'C': dict(I1=3, I2=50, O1=6), 'D': dict(I1=4, I2=60, O1=4)}
    (solution,), input_data = _run_models(
        data, ['I1', 'I2'], ['O1'], DEA_FORM='multi', RETURN_TO_SCALE='CRS',
        ORIENTATION='input', NON_DISCRETIONARY_CATEGORIES='I2',
        MULTIPLIER_MODEL_TOLERANCE='0.01')
    code = input_data._DMU_user_name_to_code['D']
    assert solution.get_efficiency_score(code) == pytest.approx(0.5)
    assert solution.get_input_dual(code, 'I2') == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('names', [('S1', 'S2'), ('Staff cost', 'Staff_cost')])
def test_inputs_whose_names_differ_only_in_a_space(dea_form, names):
    ''' PuLP gives the weights of the two inputs the same name. D has no
        value for the first, so the others are compared without D: B has
        the largest O1 / S1, 3 / 4, and C's 2 / 3 is 8 / 9 of it.
    '''
    rows = {'A': (2, 5, 1), 'B': (4, 2, 3), 'C': (3, 3, 2), 'D': (None, 1, 4)}
    data = {dmu: dict(zip(names + ('O1',), row)) for dmu, row in rows.items()}
    scores = _scores(data, names, ['O1'], DEA_FORM=dea_form,
                     RETURN_TO_SCALE='CRS', ORIENTATION='input')
    assert scores == pytest.approx({'A': 2 / 3, 'B': 1, 'C': 8 / 9, 'D': 1})


def test_dummy_values_run_writes_missing_values(tmp_path, capsys):
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,I2,O1,O2\nA,2,1,3,1\nB,,1,4,2\nC,3,1,5,\n'
                         'D,4,2,2,3\nE,1,1,,\nF,,,3,3\n')
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1;I2',
            OUTPUT_CATEGORIES='O1;O2', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', MISSING_VALUES='dummy values').items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Warning: 2 DMU(s) left out because of no value for any input '
            'or for any output: E (no value for O1, O2); F (no value for I1, '
            'I2)' in output)
    assert ('Warning: 2 missing value(s) replaced by dummy values, which '
            'the models leave out (Kuosmanen 2009): B (no value for I1); C '
            '(no value for O2)' in output)
    assert 'Successfully solved given DEA models.' in output
    (result_dir,) = list(out_dir.iterdir())
    scores = (result_dir / 'EfficiencyScores.csv').read_text()
    assert '\nB,' in scores
    assert '\nE,' not in scores and '\nF,' not in scores
    parameters = (result_dir / 'Parameters.csv').read_text()
    assert ('Missing values replaced by dummy values,No value for\n'
            'B,I1\nC,O2\n' in parameters)
    assert ('DMUs left out because of no value for any input or for any '
            'output' not in parameters)
    targets = (result_dir / 'Targets.csv').read_text()
    assert 'B,I1,missing,missing,missing,missing' in targets
    assert ',I2,1.000000,' in targets
    assert ',O2,missing,missing,missing,missing' in targets
    weights = (result_dir / 'InputOutputWeights.csv').read_text()
    weight_rows = {row.split(',')[0]: row.split(',')
                   for row in weights.splitlines()}
    # columns: DMU, Efficiency, I1, I2, O1, O2
    assert weight_rows['B'][2] == 'missing'
    assert 'missing' not in weight_rows['B'][3:]
    assert weight_rows['C'][5] == 'missing'
    assert 'missing' not in weight_rows['A']


def test_categorical_gap_is_refused_with_dummy_values(tmp_path, capsys):
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,O1,K\nA,2,3,1\nB,1,4,\nC,3,5,2\n')
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1',
            OUTPUT_CATEGORIES='O1', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', CATEGORICAL_CATEGORY='K',
            MISSING_VALUES='dummy values').items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('DMU <B> has no value for category <K>. Dummy values for '
            'missing data cannot be used for this category' in output)
    assert list(out_dir.iterdir()) == []


def test_invalid_missing_values_parameter(tmp_path, capsys):
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,O1\nA,2,3\nB,1,4\n')
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1',
            OUTPUT_CATEGORIES='O1', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', MISSING_VALUES='zero').items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Parameter MISSING_VALUES must be leave out or dummy values, '
            'not <zero>' in output)
    assert list(out_dir.iterdir()) == []


@pytest.mark.parametrize('orientation, non_discretionary, text, left_out', [
    ('input', 'I2',
     'DMU,I1,I2,O1,O2\nA,2,1,3,1\nB,,2,4,2\nC,3,1,5,2\nD,4,2,2,3\n',
     'B (no value for I1)'),
    ('output', 'O2',
     'DMU,I1,I2,O1,O2\nA,2,1,3,1\nB,1,2,,2\nC,3,1,5,2\nD,4,2,2,3\n',
     'B (no value for O1)'),
])
def test_dmu_without_discretionary_values_is_left_out(
        tmp_path, capsys, orientation, non_discretionary, text, left_out):
    ''' B has no value for any discretionary input (input orientation) or
        output (output orientation): nothing is left to scale.
    '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text(text)
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1;I2',
            OUTPUT_CATEGORIES='O1;O2', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION=orientation,
            NON_DISCRETIONARY_CATEGORIES=non_discretionary,
            MISSING_VALUES='dummy values').items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Warning: 1 DMU(s) left out because of no value for any '
            'discretionary input or for any discretionary output: ' +
            left_out in output)
    assert 'Successfully solved given DEA models.' in output
    (result_dir,) = list(out_dir.iterdir())
    assert '\nB,' not in (result_dir / 'EfficiencyScores.csv').read_text()


@pytest.mark.parametrize('values, non_discretionary, expected', [
    # I1, I2, I3, O1 of DMU B
    ([None, 0, 0, 4], (), ['I1']),
    ([None, 0, None, 4], (), ['I1', 'I3']),
    # one input above 0 is enough, however small
    ([None, 0, 1e-12, 4], (), None),
    # no gap in an input: a DMU with only zero inputs stays
    ([0, 0, 0, 4], (), None),
    # only the discretionary inputs count
    ([None, 0, 5, 4], ('I3',), ['I1']),
    ([0, 0, None, 4], ('I3',), ['I3']),
    ([None, 5, 0, 4], ('I3',), None),
    # with no discretionary input, any value is enough
    ([None, 0, 0, 4], ('I1', 'I2', 'I3'), None),
])
def test_dmu_with_a_gap_and_only_zero_inputs_is_left_out(
        values, non_discretionary, expected):
    _, coefficients, _, left_out = code_missing_values(
        ['I1', 'I2', 'I3', 'O1'],
        {'A': [2, 1, 3, 3], 'B': values, 'C': [3, 1, 2, 5]},
        ['I1', 'I2', 'I3'], ['O1'], (), non_discretionary)
    assert left_out == ([] if expected is None else [('B', expected)])
    assert list(coefficients) == (['A', 'B', 'C'] if expected is None
                                  else ['A', 'C'])


@pytest.mark.parametrize('values, non_discretionary, expected', [
    # I1, O1, O2, O3 of DMU B
    ([4, None, 0, 0], (), ['O1']),
    ([4, None, 0, None], (), ['O1', 'O3']),
    ([4, None, 0, 1e-12], (), None),
    ([4, 0, 0, 0], (), None),
    ([4, None, 0, 5], ('O3',), ['O1']),
    ([4, 0, 0, None], ('O3',), ['O3']),
    ([4, None, 0, 0], ('O1', 'O2', 'O3'), None),
])
def test_dmu_with_a_gap_and_only_zero_outputs_is_left_out(
        values, non_discretionary, expected):
    _, coefficients, _, left_out = code_missing_values(
        ['I1', 'O1', 'O2', 'O3'],
        {'A': [2, 1, 3, 3], 'B': values, 'C': [3, 1, 2, 5]},
        ['I1'], ['O1', 'O2', 'O3'], (), non_discretionary)
    assert left_out == ([] if expected is None else [('B', expected)])
    assert list(coefficients) == (['A', 'B', 'C'] if expected is None
                                  else ['A', 'C'])


def test_run_names_dmus_with_a_gap_and_only_zero_outputs(tmp_path, capsys):
    ''' B and D lack an output and have 0 for the other. C lacks an input
        and an output, and has 0 for the others: it is named once.
    '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,I2,O1,O2\nA,2,1,3,1\nB,1,2,,0\nC,,0,0,\n'
                         'D,3,1,0,\nE,3,2,5,0\n')
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1;I2',
            OUTPUT_CATEGORIES='O1;O2', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='output', MISSING_VALUES='dummy values').items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Warning: 1 DMU(s) left out because an input has no value and '
            'every other input is 0: C (no value for I1, O2)' in output)
    assert ('Warning: 2 DMU(s) left out because an output has no value and '
            'every other output is 0: B (no value for O1); D (no value for '
            'O2)' in output)
    assert 'left out because of' not in output
    (result_dir,) = list(out_dir.iterdir())
    scores = (result_dir / 'EfficiencyScores.csv').read_text()
    assert '\nA,' in scores and '\nE,' in scores
    assert not any('\n{0},'.format(dmu) in scores for dmu in 'BCD')


@pytest.mark.parametrize('non_discretionary, kind', [
    ('', ''), ('I3', 'discretionary ')])
def test_run_names_dmus_with_a_gap_and_only_zero_inputs(
        tmp_path, capsys, non_discretionary, kind):
    ''' B and E each lack an input and have 0 for the others. D has no
        input at all, which has its own warning.
    '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,I2,I3,O1\nA,2,1,1,3\nB,,0,0,4\nC,3,1,2,5\n'
                         'D,,,,5\nE,0,,0,2\n')
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1;I2;I3',
            OUTPUT_CATEGORIES='O1', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', MISSING_VALUES='dummy values',
            NON_DISCRETIONARY_CATEGORIES=non_discretionary).items():
        params.update_parameter(name, value)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert ('Warning: 1 DMU(s) left out because of no value for any {0}input '
            'or for any {0}output: D (no value for I1, I2, I3)'.format(kind)
            in output)
    assert ('Warning: 2 DMU(s) left out because an input has no value and '
            'every other {0}input is 0: B (no value for I1); E (no value for '
            'I2)'.format(kind) in output)
    assert 'Successfully solved given DEA models.' in output
    (result_dir,) = list(out_dir.iterdir())
    scores = (result_dir / 'EfficiencyScores.csv').read_text()
    assert '\nA,' in scores and '\nC,' in scores
    assert not any('\n{0},'.format(dmu) in scores for dmu in 'BDE')
    assert ('DMUs left out because of missing values,No value for\n'
            'B,I1\nD,"I1, I2, I3"\nE,I2' in
            (result_dir / 'Parameters.csv').read_text())


def test_super_efficiency_with_virtual_restriction_on_a_rare_input():
    ''' Only A has a value for I2: under super efficiency A's LP has no
        other value of I2 to compare with, which must not stop the run.
    '''
    data = {'A': {'I1': 2, 'I2': 5, 'O1': 3},
            'B': {'I1': 4, 'I2': None, 'O1': 4},
            'C': {'I1': 3, 'I2': None, 'O1': 5}}
    for dea_form in ('env', 'multi'):
        (solution,), input_data = _run_models(
            data, ['I1', 'I2'], ['O1'], DEA_FORM=dea_form,
            RETURN_TO_SCALE='VRS', ORIENTATION='input',
            USE_SUPER_EFFICIENCY='yes',
            VIRTUAL_WEIGHT_RESTRICTIONS='I2 >= 0.2')
        assert set(solution.lp_status) == set(input_data.DMU_codes)


def test_description_of_a_number_name_has_no_decimals():
    assert describe_missing_values([(2019.0, 'O1'), (2.5, 'I1')]) == (
        '2019 (no value for O1); 2.5 (no value for I1)')


def _run_categorical(tmp_path, capsys, data, heading, mode):
    ''' Runs the command line with the last column before any 'a' and 'b'
        as the categorical variable. Returns the output and the scores.
    '''
    data_file = tmp_path / (heading + '.csv')
    data_file.write_text(data.format(heading))
    params = Parameters()
    for name, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='I1',
            OUTPUT_CATEGORIES='O1', DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', CATEGORICAL_CATEGORY=heading,
            MISSING_VALUES=mode).items():
        params.update_parameter(name, value)
    out_dir = tmp_path / ('out ' + heading)
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    scores = {}
    for result_dir in out_dir.iterdir():
        text = (result_dir / 'EfficiencyScores.csv').read_text()
        for line in text.splitlines():
            cells = line.split(',')
            if cells[0] in ('A', 'B', 'C', 'D'):
                scores[cells[0]] = float(cells[1])
    return output, scores


CATEGORICAL_GAP = 'DMU,I1,O1,{0}\nA,2,3,1\nB,4,3,\nC,3,5,2\nD,5,6,2\n'
# the columns a and b are not used by the model
OTHER_GAP = ('DMU,I1,O1,{0},a,b\nA,2,3,1,1,1\nB,4,3,2,1,1\nC,3,5,2,,1\n'
             'D,5,6,2,2,1\n')


def test_categorical_name_with_semicolon_and_a_gap(tmp_path, capsys):
    output, scores = _run_categorical(tmp_path, capsys, CATEGORICAL_GAP,
                                      'a;b', 'leave out')
    assert ('Warning: 1 DMU(s) left out because of missing values: B (no '
            'value for a;b)' in output)
    _, expected = _run_categorical(tmp_path, capsys, CATEGORICAL_GAP, 'ab',
                                   'leave out')
    assert sorted(scores) == ['A', 'C', 'D']
    assert scores == expected


@pytest.mark.parametrize('mode', ['leave out', 'dummy values'])
def test_gaps_in_columns_named_like_parts_of_the_categorical_name(
        tmp_path, capsys, mode):
    output, scores = _run_categorical(tmp_path, capsys, OTHER_GAP, 'a;b',
                                      mode)
    assert 'Warning' not in output
    assert scores == {'A': 1, 'B': 0.45, 'C': 1, 'D': 0.72}


def test_categorical_name_with_semicolon_and_a_gap_with_dummy_values(
        tmp_path, capsys):
    output, scores = _run_categorical(tmp_path, capsys, CATEGORICAL_GAP,
                                      'a;b', 'dummy values')
    assert ('DMU <B> has no value for category <a;b>. Dummy values for '
            'missing data cannot be used for this category' in output)
    assert scores == {}


DATA_WITH_GAPS = ('DMU,x1,x2,y,z,level\nA,10,,1,1,1\nB,20,20,1,1,1\n'
                  'C,50,10,,2,1\nF,,,1,1,1\nG,30,,,3,1\n')


def _run_workbook(tmp_path, name, data=DATA_WITH_GAPS, outputs='y;z',
                  **options):
    ''' Runs the command line on data and returns the xlsx workbook it
        writes.
    '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text(data)
    params = Parameters()
    for parameter, value in dict(
            DATA_FILE=str(data_file), INPUT_CATEGORIES='x1;x2',
            OUTPUT_CATEGORIES=outputs, DEA_FORM='env', RETURN_TO_SCALE='CRS',
            ORIENTATION='input', OUTPUT_FILE=str(tmp_path / name),
            **options).items():
        params.update_parameter(parameter, value)
    RunMethodTerminal(params, '', 'xlsx', '').run(params)
    return load_workbook(tmp_path / name)


def test_efficiency_sheet_marks_dmus_with_gaps(tmp_path):
    for name, options in (('plain.xlsx', {}),
                          ('categorical.xlsx',
                           {'CATEGORICAL_CATEGORY': 'level'})):
        book = _run_workbook(tmp_path, name, MISSING_VALUES='dummy values',
                             **options)
        rows = list(book['EfficiencyScores'].values)
        header = rows[1]
        assert header[-1] == 'Missing values'
        notes = {row[0]: row[-1] for row in rows[2:]}
        assert notes == {'A': 'No value for x2', 'B': None,
                         'C': 'No value for y', 'G': 'No value for x2, y'}
        parameters_sheet_names = [row[0] for row in book['Parameters'].values]
        assert 'F' in parameters_sheet_names


def test_efficiency_sheet_without_dummy_values_has_no_extra_column(tmp_path):
    book = _run_workbook(tmp_path, 'out.xlsx', MISSING_VALUES='leave out')
    rows = list(book['EfficiencyScores'].values)
    assert list(rows[1]) == ['DMU', 'Efficiency']


def test_efficiency_sheet_of_complete_data_has_no_extra_column(tmp_path):
    book = _run_workbook(
        tmp_path, 'out.xlsx', data='DMU,x1,x2,y,z\nA,10,5,1,1\nB,20,20,1,1\n',
        MISSING_VALUES='dummy values')
    rows = list(book['EfficiencyScores'].values)
    assert list(rows[1]) == ['DMU', 'Efficiency']


def test_efficiency_sheet_sorts_the_missing_categories(tmp_path):
    # x2 comes before O1 in the data. Several DMUs lack both, because the
    # order of InputData.missing_values, a set, differs from DMU to DMU
    names = ['D{0}'.format(number) for number in range(12)]
    data = ('DMU,x2,O1,x1,y\nA,5,1,10,1\n' +
            ''.join('{0},,,20,1\n'.format(name) for name in names))
    book = _run_workbook(tmp_path, 'out.xlsx', data=data, outputs='O1;y',
                         MISSING_VALUES='dummy values')
    rows = list(book['EfficiencyScores'].values)
    notes = {row[0]: row[-1] for row in rows[2:]}
    assert [notes[name] for name in names] == (
        ['No value for O1, x2'] * len(names))
