import ast
import os
import subprocess
import sys

import pytest
from openpyxl import Workbook
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
import datetime

from pyDEA.core.data_processing.read_data import read_data
from pyDEA.core.data_processing.read_data import construct_input_data_instance
from pyDEA.core.data_processing.read_data import validate_data, convert_to_dictionary
from pyDEA.core.models.multiplier_model_base import MultiplierModelBase
from pyDEA.core.models.multiplier_model import MultiplierInputOrientedModel
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithAbsoluteWeightRestrictions
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithVirtualWeightRestrictions
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithPriceRatioConstraints
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithAbsoluteWeightRestrictions
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithVirtualWeightRestrictions
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithPriceRatioConstraints
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from pyDEA.core.data_processing.parameters import parse_parameters_from_file
from pyDEA.core.utils.model_builder import build_models
from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.models.envelopment_model import EnvelopmentModelInputOriented
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.models.envelopment_model_decorators import DefaultConstraintCreator

import tests.utils_for_tests as utils_for_tests
from tests.test_missing_values import _scores as scores_of
from tests.utils_for_tests import DEA_example_data


@pytest.fixture
def data(request, DEA_example_data):
    data = DEA_example_data
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_output_category('O1')
    data.add_output_category('O2')
    return data


def test_abs_weight_restrictions_multiplier_model(data):

    base_model = MultiplierModelBase(data, 0,
                                     MultiplierInputOrientedModel())

    bounds = {'I2': (0.01, 0.5)}
    model = MultiplierModelWithAbsoluteWeightRestrictions(base_model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_abs_weights_multi_output')

    bounds = {'I2': (None, 0.05)}
    model = MultiplierModelWithAbsoluteWeightRestrictions(base_model, bounds)

    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()

    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, bounds)

    work_book2 = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book2, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book2.save('tests/test_abs_weights_upper_bound_multi_output')


def test_virtual_weight_restrictions_multiplier_model(data):

    model = MultiplierModelBase(data, 0,
                                MultiplierInputOrientedModel())

    bounds = {'I1': (None, 0.5)}
    model = MultiplierModelWithVirtualWeightRestrictions(model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_virtual_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_virtual_weights_multi_output')


def test_abs_and_virtual_restrictions_multiplier_model(data):

    model = MultiplierModelBase(data, 0,
                                MultiplierInputOrientedModel())

    bounds = {'I1': (None, 0.4)}
    model = MultiplierModelWithVirtualWeightRestrictions(model, bounds)

    abs_bounds = {'I2': (None, 0.2)}
    model = MultiplierModelWithAbsoluteWeightRestrictions(model, abs_bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, abs_bounds)
    utils_for_tests.check_if_category_is_within_virtual_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_virtual_and_abs_weights_multi_output')


def test_price_ratio_multiplier_model(data):

    model = MultiplierModelBase(data, 0,
                                MultiplierInputOrientedModel())

    bounds = {('I1', 'I2'): (None, 0.4), ('O1', 'O2'): (0.01, None)}
    model = MultiplierModelWithPriceRatioConstraints(model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_price_ratio_constraints(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_price_ratio_multi_output')


def test_all_constraints_multiplier_model(data):

    model = MultiplierModelBase(data, 0,
                                MultiplierInputOrientedModel())

    bounds = {'I1': (None, 0.4)}
    model = MultiplierModelWithVirtualWeightRestrictions(model, bounds)

    abs_bounds = {'I2': (None, 0.2)}
    model = MultiplierModelWithAbsoluteWeightRestrictions(model, abs_bounds)

    ratio_bounds = {('I1', 'I2'): (None, 0.4), ('O1', 'O2'): (0.01, None)}
    model = MultiplierModelWithPriceRatioConstraints(model, ratio_bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, abs_bounds)
    utils_for_tests.check_if_category_is_within_virtual_limits(
        model_solution, bounds)
    utils_for_tests.check_if_category_is_within_price_ratio_constraints(
        model_solution, ratio_bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_all_constraints_multi_output')


def test_abs_restrictions_env_model(data):
    model = EnvelopmentModelBase(data,
                                 EnvelopmentModelInputOriented(
                                     generate_upper_bound_for_efficiency_score),
                                 DefaultConstraintCreator())

    bounds = {'I2': (0.01, 0.5)}
    model = EnvelopmentModelWithAbsoluteWeightRestrictions(model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_abs_constraints_env_output')


def test_abs_restrictions_env_model_output(data):
    filename = 'tests/DEA_Harish_parameters.txt'
    params = parse_parameters_from_file(filename)
    categories, data, dmu_name, sheet_name = read_data(
        params.get_parameter_value('DATA_FILE'))
    coefficients, has_same_dmus = convert_to_dictionary(data)
    model_input = construct_input_data_instance(categories, coefficients)
    models, all_params = build_models(params, model_input)
    assert len(models) == 1 and len(all_params) == 1
    model = models[0]

    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    bounds = {'Urban Roads (%)': (None, 0.003)}
    utils_for_tests.check_if_category_is_within_abs_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_abs_constraints_env_outoriented_output')


def test_virual_restrictions_env_model(data):
    model = EnvelopmentModelBase(data,
                                 EnvelopmentModelInputOriented(
                                     generate_upper_bound_for_efficiency_score),
                                 DefaultConstraintCreator())

    bounds = {'I2': (0.01, 0.5)}
    model = EnvelopmentModelWithVirtualWeightRestrictions(model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_virtual_limits(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_virtual_constraints_env_output')


def test_price_ratio_restrictions_env_model(data):
    model = EnvelopmentModelBase(data,
                                 EnvelopmentModelInputOriented(
                                     generate_upper_bound_for_efficiency_score),
                                 DefaultConstraintCreator())

    bounds = {('I1', 'I2'): (None, 0.4), ('O1', 'O2'): (0.01, None)}
    model = EnvelopmentModelWithPriceRatioConstraints(model, bounds)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_if_category_is_within_price_ratio_constraints(
        model_solution, bounds)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_price_ratio_env_output')


def test_price_ratio_restrictions_medium_env_model():
    categories, data, dmu_name, sheet_name = read_data(
        'tests/dataFromDEAbook_page181.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    data = construct_input_data_instance(categories, coefficients)
    print(data.categories)
    data.add_input_category('Doctors')
    data.add_input_category('Nurses')
    data.add_output_category('Outpatients')
    data.add_output_category('Inpatients')

    model = MultiplierModelBase(data, 0,
                                MultiplierInputOrientedModel())

    ratio_bounds = {('Nurses', 'Doctors'): (0.2, 5),
                    ('Inpatients', 'Outpatients'): (0.2, 5)}
    model = MultiplierModelWithPriceRatioConstraints(model, ratio_bounds)

    model_solution = model.run()
    utils_for_tests.check_if_category_is_within_price_ratio_constraints(
        model_solution, ratio_bounds)

    utils_for_tests.check_optimal_solution_status_and_sizes(
        model_solution, data)
    dmus = ['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'H7',
            'H8', 'H9', 'H10', 'H11', 'H12', 'H13', 'H14']
    utils_for_tests.check_efficiency_scores(dmus, [0.926, 1, 1, 0.634, 0.82, 1,
                                                   0.803, 0.872, 0.982, 1,
                                                   0.849,
                                                   0.93, 0.74, 0.929],
                                            model_solution, data, 1e-3)
    clean_up_pickled_files()


DATA = {
    'A': {'I1': 2, 'I2': 5, 'O1': 1},
    'B': {'I1': 4, 'I2': 2, 'O1': 3},
    'C': {'I1': 3, 'I2': 3, 'O1': 2},
    'D': {'I1': 6, 'I2': 1, 'O1': 4},
}
# O1 / I2 of each DMU, divided by D's, the largest
WITHOUT_I1 = {'A': 0.05, 'B': 0.375, 'C': 1 / 6, 'D': 1}

KINDS = ['ABS_WEIGHT_RESTRICTIONS', 'VIRTUAL_WEIGHT_RESTRICTIONS',
         'PRICE_RATIO_RESTRICTIONS']


def _scores(dea_form, data=DATA, **options):
    ''' Returns {DMU name: score or None if there is no valid score},
        for CRS, input orientation and tolerance 0. None in the data is a
        missing value, coded by a dummy value.
    '''
    inputs = [category for category in data['A'] if category != 'O1']
    return scores_of(data, inputs, ['O1'], DEA_FORM=dea_form,
                     RETURN_TO_SCALE='CRS', ORIENTATION='input', **options)


def _changed(dmu, first=None, **values):
    ''' Returns DATA with new values for one DMU. The order of the DMUs
        starts with first, because the LP is created for the first DMU.
    '''
    names = sorted(DATA, key=lambda name: (name != first, name))
    return {name: dict(DATA[name], **(values if name == dmu else {}))
            for name in names}


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('name, restriction', [
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 0'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', '0 >= I1'),
    ('PRICE_RATIO_RESTRICTIONS', 'I1/I2 <= 0')])
def test_an_upper_bound_of_0_leaves_the_input_out(dea_form, name, restriction):
    assert _scores(dea_form, **{name: restriction}) == pytest.approx(WITHOUT_I1)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('name, restriction', [
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 >= 0'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', 'I1 >= 0'),
    ('PRICE_RATIO_RESTRICTIONS', 'I1/I2 >= 0')])
def test_a_lower_bound_of_0_changes_nothing(dea_form, name, restriction):
    assert _scores(dea_form, **{name: restriction}) == pytest.approx(
        _scores(dea_form))


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('name', KINDS[:2])
def test_upper_bounds_of_0_on_every_input_leave_no_valid_score(dea_form,
                                                               name):
    scores = _scores(dea_form, **{name: 'I1 <= 0; I2 <= 0'})
    assert scores == dict.fromkeys(DATA)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('first', ['A', 'D'])
@pytest.mark.parametrize('name, restriction, score_of_d', [
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 0', None),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', 'I1 <= 0', None),
    ('PRICE_RATIO_RESTRICTIONS', 'I1/I2 <= 0', 8 / 9)])
def test_an_upper_bound_of_0_with_another_input_missing(
        dea_form, first, name, restriction, score_of_d):
    # D has no I2, so it is no peer of the others, and B has the largest
    # O1 / I2, 1.5. D itself has only I1. Its weight is 0, so no input is
    # left and D has no valid score, except with the price ratio, which is
    # relaxed for D: its O1 / I1 is 4 / 6, B's 3 / 4
    expected = {'A': 2 / 15, 'B': 1, 'C': 4 / 9, 'D': score_of_d}
    scores = _scores(dea_form, _changed('D', first, I2=None),
                     **{name: restriction})
    assert scores == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('first', ['A', 'D'])
@pytest.mark.parametrize('name, restriction', [
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 0'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', 'I1 <= 0'),
    ('PRICE_RATIO_RESTRICTIONS', 'I1/I2 <= 0')])
def test_an_upper_bound_of_0_is_relaxed_for_a_missing_value(
        dea_form, first, name, restriction):
    # D has no I1, so it is no peer of the others. D has the largest
    # O1 / I2 itself, so its score is 1
    expected = {'A': 2 / 15, 'B': 1, 'C': 4 / 9, 'D': 1}
    scores = _scores(dea_form, _changed('D', first, I1=None),
                     **{name: restriction})
    assert scores == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_an_upper_bound_of_0_when_the_first_dmu_has_the_value_0(dea_form):
    # the virtual weight of A's I1 is 0 at any weight, so the bound does
    # not hold A back. For the other DMUs the weight of I1 is 0
    scores = _scores(dea_form, _changed('A', 'A', I1=0),
                     VIRTUAL_WEIGHT_RESTRICTIONS='I1 <= 0')
    assert scores == pytest.approx(dict(WITHOUT_I1, A=1))


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# prints the score of C for both forms and both orders of the restrictions
REPEATED_BOUNDS_RUN = '''
from tests.test_missing_values import _scores
data = {'A': {'I1': 1, 'Out1': 1, 'Out2': 5},
        'B': {'I1': 1, 'Out1': 4, 'Out2': 1},
        'C': {'I1': 1, 'Out1': 2, 'Out2': 2}}
print([_scores(data, ['I1'], ['Out1', 'Out2'], DEA_FORM=dea_form,
               RETURN_TO_SCALE='CRS', ORIENTATION='input',
               ABS_WEIGHT_RESTRICTIONS=restrictions)['C']
       for dea_form in ('env', 'multi')
       for restrictions in ('Out1 >= 0.22; Out1 >= 0.01',
                            'Out1 >= 0.01; Out1 >= 0.22')])
'''


@pytest.mark.parametrize('hash_seed', range(5))
def test_repeated_bounds_do_not_depend_on_the_hash_seed(hash_seed):
    # restrictions are kept in a set, whose order follows the hash seed.
    # C's score is the largest 2 * u1 + 2 * u2 with u1 >= 0.22 and
    # 4 * u1 + u2 <= 1 (B): u2 = 0.12. With u1 >= 0.01 it is 0.736842
    result = subprocess.run(
        [sys.executable, '-c', REPEATED_BOUNDS_RUN], capture_output=True,
        text=True, timeout=120,
        env=dict(os.environ, PYTHONPATH=REPO_ROOT,
                 PYTHONHASHSEED=str(hash_seed)))
    assert result.returncode == 0, result.stderr
    assert ast.literal_eval(result.stdout) == pytest.approx([0.68] * 4)


def _renamed(new_names, data=DATA):
    ''' Returns the data with new names for some of the categories.
    '''
    return {dmu: {new_names.get(category, category): value
                  for category, value in values.items()}
            for dmu, values in data.items()}


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('missing', [{}, {'I1': None}, {'I2': None}])
@pytest.mark.parametrize('name, restriction', [
    ('ABS_WEIGHT_RESTRICTIONS', '{0} <= 0.1'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', '{0} >= 0.1'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', '{0} <= 0.5'),
    ('PRICE_RATIO_RESTRICTIONS', '{0}/I2 >= 0.5'),
    ('PRICE_RATIO_RESTRICTIONS', '{0}/I2 <= 0.5')])
def test_restriction_on_a_name_with_a_space(dea_form, missing, name,
                                            restriction):
    data = _changed('D', **missing)
    expected = _scores(dea_form, _renamed({'I1': 'Staff'}, data),
                       **{name: restriction.format('Staff')})
    if '<=' in restriction:
        # the upper bounds change scores, the lower bounds only weights
        assert expected != pytest.approx(_scores(dea_form, data))
    scores = _scores(dea_form, _renamed({'I1': 'Staff cost'}, data),
                     **{name: restriction.format('Staff cost')})
    assert scores == pytest.approx(expected)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('missing', [{}, {'I1': None}, {'I2': None}])
@pytest.mark.parametrize('name, restrictions', [
    ('ABS_WEIGHT_RESTRICTIONS', '{0} <= 0.1; {1} <= 0.5'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', '{0} >= 0.2; {1} >= 0.5'),
    ('PRICE_RATIO_RESTRICTIONS', '{0}/O1 >= 0.1; {1}/O1 >= 0.7')])
def test_names_that_differ_only_in_a_space(dea_form, missing, name,
                                           restrictions):
    # PuLP turns the space into an underscore, so both have the same name
    # in the LP
    data = _changed('D', **missing)
    expected = _scores(dea_form, _renamed({'I1': 'S1', 'I2': 'S2'}, data),
                       **{name: restrictions.format('S1', 'S2')})
    assert expected != pytest.approx(_scores(dea_form, data))
    names = ('Staff cost', 'Staff_cost')
    scores = _scores(dea_form, _renamed(dict(zip(('I1', 'I2'), names)), data),
                     **{name: restrictions.format(*names)})
    assert scores == pytest.approx(expected)


# with I2 weakly disposable, its weight can be negative. A larger upper bound
# or a smaller lower bound on I3/I2 is then the stricter one
RATIO_DATA = {
    'A': {'I1': 1, 'I2': 1, 'I3': 1, 'O1': 3},
    'B': {'I1': 2, 'I2': 6, 'I3': 6, 'O1': 3},
    'C': {'I1': 3, 'I2': 5, 'I3': 2, 'O1': 5},
}


def _ratio_scores(dea_form, restrictions, weakly_disposable='I2', **options):
    return _scores(dea_form, RATIO_DATA,
                   PRICE_RATIO_RESTRICTIONS=restrictions,
                   WEAKLY_DISPOSAL_CATEGORIES=weakly_disposable, **options)


def _ratio_lp(dea_form, restrictions, weakly_disposable='I2'):
    ''' Returns the text of the LP with the given price ratio restrictions.
    '''
    categories = ['I1', 'I2', 'I3', 'O1']
    data = construct_input_data_instance(
        categories, {dmu: [values[category] for category in categories]
                     for dmu, values in RATIO_DATA.items()})
    params = Parameters()
    for name, value in dict(
            INPUT_CATEGORIES='I1;I2;I3', OUTPUT_CATEGORIES='O1',
            DEA_FORM=dea_form, RETURN_TO_SCALE='CRS', ORIENTATION='input',
            MULTIPLIER_MODEL_TOLERANCE='0',
            WEAKLY_DISPOSAL_CATEGORIES=weakly_disposable,
            PRICE_RATIO_RESTRICTIONS=restrictions).items():
        params.update_parameter(name, value)
    (model,), _ = build_models(params, data)
    model._create_lp()
    return str(model.lp_model)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('restrictions', [
    'I3/I2 <= 0; I3/I2 <= 0.5', 'I3/I2 <= 0.5; I3/I2 <= 0'])
def test_every_upper_bound_on_a_ratio_with_a_weakly_disposable_denominator(
        dea_form, restrictions):
    # 0.5 keeps the weight of I2 from being negative, then 0 leaves out I3.
    # The best weight of I2 is 0, so the scores compare O1 / I1 with A's
    assert _ratio_scores(dea_form, restrictions) == pytest.approx(
        {'A': 1, 'B': 1 / 2, 'C': 5 / 9})
    # with 0 alone, I2 has a negative weight
    assert _ratio_scores(dea_form, 'I3/I2 <= 0') == pytest.approx(
        {'A': 1, 'B': 1, 'C': 2 / 3})


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('restrictions', [
    'I3/I2 >= -0.5; I3/I2 >= -2', 'I3/I2 >= -2; I3/I2 >= -0.5'])
def test_every_lower_bound_on_a_ratio_with_a_weakly_disposable_denominator(
        dea_form, restrictions):
    # -2 keeps the sum s of the weights of I2 and I3 from being negative. B
    # has 2 * w1 + 6 * s for the same output as A's w1 + s: 1 / 2 at most
    assert _ratio_scores(dea_form, restrictions) == pytest.approx(
        {'A': 1, 'B': 1 / 2, 'C': 1})
    assert _ratio_scores(dea_form, 'I3/I2 >= -0.5') == pytest.approx(
        {'A': 1, 'B': 1, 'C': 1})


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('repeated, single', [
    ('I3/I2 <= 0.5; I3/I2 <= 0.50; 0.5 >= I3/I2', 'I3/I2 <= 0.5'),
    ('I3/I2 >= -2; -2.0 <= I3/I2', 'I3/I2 >= -2')])
def test_equal_bounds_give_one_constraint(dea_form, repeated, single):
    assert _ratio_lp(dea_form, repeated) == _ratio_lp(dea_form, single)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('weakly_disposable', ['', 'I1', 'I3', 'I1;I3;O1'])
def test_the_stricter_bound_is_used_if_the_denominator_is_not_weakly_disposable(
        dea_form, weakly_disposable):
    repeated = 'I3/I2 <= 0.5; I3/I2 <= 0; I3/I2 >= -2; I3/I2 >= -0.5'
    assert (_ratio_lp(dea_form, repeated, weakly_disposable) ==
            _ratio_lp(dea_form, 'I3/I2 <= 0; I3/I2 >= -0.5',
                      weakly_disposable))


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_every_ratio_bound_is_relaxed_for_a_missing_value(dea_form):
    # D has no I3, so its own LP has no restriction left
    data = dict(RATIO_DATA, D={'I1': 2, 'I2': 3, 'I3': None, 'O1': 4})
    options = dict(MISSING_VALUES='dummy values',
                   WEAKLY_DISPOSAL_CATEGORIES='I2')
    scores = _scores(dea_form, data, **options, PRICE_RATIO_RESTRICTIONS=(
        'I3/I2 <= 0; I3/I2 <= 0.5'))
    assert scores['D'] == pytest.approx(
        _scores(dea_form, data, **options)['D'])
    # D is no peer of the others
    assert [scores[dmu] for dmu in 'ABC'] == pytest.approx([1, 1 / 2, 5 / 9])


@pytest.mark.parametrize('options', [
    {'MAXIMIZE_SLACKS': 'yes'}, {'USE_SUPER_EFFICIENCY': 'yes'},
    {'MAXIMIZE_SLACKS': 'yes', 'USE_SUPER_EFFICIENCY': 'yes'}])
def test_every_ratio_bound_with_two_phase_and_super_efficiency(options):
    # without itself, A is compared with C and B by I2 alone: 3 / 1 against
    # C's 5 / 5, the larger one
    expected = {'A': 3 if 'USE_SUPER_EFFICIENCY' in options else 1,
                'B': 1 / 2, 'C': 5 / 9}
    assert _ratio_scores('env', 'I3/I2 <= 0; I3/I2 <= 0.5',
                         **options) == pytest.approx(expected)


# prints the scores and the rows of the restrictions in the multiplier form
RATIO_BOUNDS_RUN = '''
from tests.test_weight_restrictions import _ratio_lp, _ratio_scores
restrictions = ('I3/I2 <= 0.5; I1/I2 <= 9; I3/I2 <= 0; I1/I2 <= 4; '
                'I3/I2 <= 3; I1/I2 <= 7')
print(([_ratio_scores(dea_form, 'I3/I2 <= 0; I3/I2 <= 0.5')
        for dea_form in ('env', 'multi')],
       [line for line in _ratio_lp('multi', restrictions).splitlines()
        if line.startswith('Price_ratio')]))
'''


@pytest.mark.parametrize('hash_seed', range(5))
def test_the_order_of_further_ratio_bounds_is_the_order_typed(hash_seed):
    result = subprocess.run(
        [sys.executable, '-c', RATIO_BOUNDS_RUN], capture_output=True,
        text=True, timeout=120,
        env=dict(os.environ, PYTHONPATH=REPO_ROOT,
                 PYTHONHASHSEED=str(hash_seed)))
    assert result.returncode == 0, result.stderr
    scores, rows = ast.literal_eval(result.stdout)
    assert scores == [pytest.approx({'A': 1, 'B': 1 / 2, 'C': 5 / 9})] * 2
    # the strictest bound of each ratio comes first, then the others. The
    # rows are for scaled data: I1 is divided by 4, I2 and I3 by 8, so a
    # bound on I1/I2 is halved
    assert len(rows) == 6
    assert [row.partition(':')[2].split() for row in rows[2:]] == [
        '- 0.5 eta_I2 + eta_I3 <= 0'.split(),
        'eta_I1 - 4.5 eta_I2 <= 0'.split(),
        '- 3 eta_I2 + eta_I3 <= 0'.split(),
        'eta_I1 - 3.5 eta_I2 <= 0'.split()]
