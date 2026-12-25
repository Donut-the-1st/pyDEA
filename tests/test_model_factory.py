import pytest

import pyDEA.core.utils.model_factory as factory
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.models.bound_generators import generate_supper_efficiency_upper_bound
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.models.bound_generators import generate_supper_efficiency_lower_bound
from pyDEA.core.models.bound_generators import generate_lower_bound_for_efficiency_score
from pyDEA.core.models.peel_the_onion import peel_the_onion_method

from tests.utils_for_tests import DEA_example_data


def test_add_input_and_output_categories(DEA_example_data):
    allParams = Parameters()
    allParams.update_parameter('INPUT_CATEGORIES', 'I1; I2')
    allParams.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    factory.add_input_and_output_categories(allParams, DEA_example_data)
    assert 'I1' in DEA_example_data.input_categories
    assert 'I2' in DEA_example_data.input_categories
    assert 'O1' in DEA_example_data.output_categories
    assert 'O2' in DEA_example_data.output_categories


def test_add_empty_input_and_output_categories(DEA_example_data):
    allParams = Parameters()
    allParams.update_parameter('INPUT_CATEGORIES', '')
    allParams.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    with pytest.raises(ValueError) as excinfo:
        factory.add_input_and_output_categories(allParams, DEA_example_data)
    assert str(
        excinfo.value) == 'Both input and output categories must be specified'


@pytest.fixture
def params(request):
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'I1; I2')
    params.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    params.update_parameter('DEA_FORM', 'env')
    params.update_parameter('RETURN_TO_SCALE', 'CRS')
    params.update_parameter('ORIENTATION', 'input')
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', '')
    params.update_parameter('WEAKLY_DISPOSAL_CATEGORIES', '')
    params.update_parameter('USE_SUPER_EFFICIENCY', '')
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS', '')
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', '')
    params.update_parameter('PRICE_RATIO_RESTRICTIONS', '')
    params.update_parameter('MAXIMIZE_SLACKS', '')
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('CATEGORICAL_CATEGORY', '')
    params.update_parameter('PEEL_THE_ONION', '')

    return params


def test_create_model(params, DEA_example_data):
    factory.add_input_and_output_categories(params, DEA_example_data)
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'EnvelopmentModelBase'
    assert model._concrete_model.__class__.__name__ == 'EnvelopmentModelInputOriented'
    assert model._constraint_creator.__class__.__name__ == 'DefaultConstraintCreator'
    params.update_parameter('DEA_FORM', 'multi')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelBase'
    assert model._concrete_model.__class__.__name__ == 'MultiplierInputOrientedModel'


def test_create_model_VRS(params, DEA_example_data):
    params.update_parameter('RETURN_TO_SCALE', 'VRS')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'EnvelopmentModelVRSDecorator'
    params.update_parameter('DEA_FORM', 'multi')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelVRSDecorator'


def test_create_model_weigth_restrictions(params, DEA_example_data):
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                            'I1 >= 1; I2 <= 10; I1 <= 7')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'EnvelopmentModelWithAbsoluteWeightRestrictions'
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS',
                            'I1 >= 1; I2 <= 10; I1 <= 7')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'EnvelopmentModelWithVirtualWeightRestrictions'
    assert model.model.__class__.__name__ == 'EnvelopmentModelWithAbsoluteWeightRestrictions'
    params.update_parameter('PRICE_RATIO_RESTRICTIONS',
                            'I1/I2 >= 1; I2/I1 <= 10; I1/I2 <= 7')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'EnvelopmentModelWithPriceRatioConstraints'
    assert model.model.__class__.__name__ == 'EnvelopmentModelWithVirtualWeightRestrictions'
    params.update_parameter('DEA_FORM', 'multi')
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', '')
    params.update_parameter('PRICE_RATIO_RESTRICTIONS', '')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelWithAbsoluteWeightRestrictions'
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS',
                            'I1 >= 1; I2 <= 10; I1 <= 7')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelWithVirtualWeightRestrictions'
    assert model._model_to_decorate.__class__.__name__ == 'MultiplierModelWithAbsoluteWeightRestrictions'
    params.update_parameter('PRICE_RATIO_RESTRICTIONS',
                            'I1/I2 >= 1; I2/I1 <= 10; I1/I2 <= 7')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelWithPriceRatioConstraints'
    assert model._model_to_decorate.__class__.__name__ == 'MultiplierModelWithVirtualWeightRestrictions'


def test_orientation_and_non_disc_variables(params, DEA_example_data):
    factory.add_input_and_output_categories(params, DEA_example_data)
    params.update_parameter('ORIENTATION', 'output')
    model = factory.create_model(params, DEA_example_data)
    assert model._concrete_model.__class__.__name__ == 'EnvelopmentModelOutputOriented'
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', 'O1')
    model = factory.create_model(params, DEA_example_data)
    assert model._concrete_model.__class__.__name__ == 'EnvelopmentModelOutputOrientedWithNonDiscVars'
    params.update_parameter('ORIENTATION', 'input')
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', 'I2')
    model = factory.create_model(params, DEA_example_data)
    assert model._concrete_model.__class__.__name__ == 'EnvelopmentModelInputOrientedWithNonDiscVars'
    params.update_parameter('ORIENTATION', 'not valid value')
    with pytest.raises(ValueError) as excinfo:
        model = factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == 'Unexpected value of parameter <ORIENTATION>'


def test_orientation_and_non_disc_variables_multiplier_model(
        params, DEA_example_data):
    params.update_parameter('DEA_FORM', 'multi')
    factory.add_input_and_output_categories(params, DEA_example_data)
    params.update_parameter('ORIENTATION', 'output')
    model = factory.create_model(params, DEA_example_data)
    assert model._concrete_model.__class__.__name__ == 'MultiplierOutputOrientedModel'
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', 'O1')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelOutputOrientedWithNonDiscVars'
    params.update_parameter('ORIENTATION', 'input')
    params.update_parameter('NON_DISCRETIONARY_CATEGORIES', 'I2')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelInputOrientedWithNonDiscVars'
    params.update_parameter('ORIENTATION', 'not valid value')
    with pytest.raises(ValueError) as excinfo:
        model = factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == 'Unexpected value of parameter <ORIENTATION>'


def test_weakly_disposal_categories_creation(params, DEA_example_data):
    factory.add_input_and_output_categories(params, DEA_example_data)
    params.update_parameter('WEAKLY_DISPOSAL_CATEGORIES', 'I1; O2')
    model = factory.create_model(params, DEA_example_data)
    assert model._constraint_creator.__class__.__name__ == 'DisposableVarsConstraintCreator'
    params.update_parameter('DEA_FORM', 'multi')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MultiplierModelWithDisposableCategories'


def test_max_slacks_creation(params, DEA_example_data):
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MaximizeSlacksModel'


TWO_PHASE_MESSAGE = (
    "Two phase can't be used with absolute or virtual weight restrictions, "
    'because its peers and targets would be wrong. Turn off two phase, or '
    'remove the restrictions.')


@pytest.mark.parametrize('name, value', [
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 2'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', 'I1 >= 0.1')])
def test_two_phase_refuses_restrictions(params, DEA_example_data, name,
                                        value):
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    params.update_parameter(name, value)
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError) as excinfo:
        factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == TWO_PHASE_MESSAGE


def test_two_phase_allows_price_ratios(params, DEA_example_data):
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    params.update_parameter('PRICE_RATIO_RESTRICTIONS', 'I1/I2 <= 5')
    factory.add_input_and_output_categories(params, DEA_example_data)
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'MaximizeSlacksModel'


def test_two_phase_multiplier_message_comes_first(params, DEA_example_data):
    params.update_parameter('DEA_FORM', 'multi')
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 2')
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError) as excinfo:
        factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == (
        "Two phase model doesn't work with multiplier model")


def test_super_efficiency_creation(params, DEA_example_data):
    params.update_parameter('USE_SUPER_EFFICIENCY', 'yes')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'SupperEfficiencyModel'


def test_invalid_dea_form(params, DEA_example_data):
    params.update_parameter('DEA_FORM', 'invalid')
    with pytest.raises(ValueError) as excinfo:
        model = factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == 'Invalid value of parameter <DEA_FORM>'


def test_categorical_model_creation(params, DEA_example_data):
    params.update_parameter('CATEGORICAL_CATEGORY', 'I1')
    model = factory.create_model(params, DEA_example_data)
    assert model.__class__.__name__ == 'ModelWithCategoricalDMUs'


def test_peel_the_onion_creation(params, DEA_example_data):
    params.update_parameter('PEEL_THE_ONION', 'yes')
    factory.add_input_and_output_categories(params, DEA_example_data)
    model = factory.create_model(params, DEA_example_data)
    peel_the_onion_method(model)


@pytest.mark.parametrize('value, expected', [
    ('', factory.MODEL_TYPE_RADIAL), ('radial', factory.MODEL_TYPE_RADIAL),
    ('SBM', factory.MODEL_TYPE_SBM)])
def test_get_model_type(params, value, expected):
    params.update_parameter('MODEL_TYPE', value)
    assert factory.get_model_type(params) == expected


def test_invalid_model_type(params, DEA_example_data):
    params.update_parameter('MODEL_TYPE', 'slacks')
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError, match='MODEL_TYPE'):
        factory.create_model(params, DEA_example_data)


def test_non_orientation_needs_sbm(params, DEA_example_data):
    params.update_parameter('ORIENTATION', 'non')
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError, match='only available with'):
        factory.create_model(params, DEA_example_data)


@pytest.mark.parametrize('name, value, message', [
    ('DEA_FORM', 'multi', 'multiplier form'),
    ('MAXIMIZE_SLACKS', 'yes', 'two phase'),
    ('USE_SUPER_EFFICIENCY', 'yes', 'super efficiency'),
    ('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 2', 'weight restrictions'),
    ('VIRTUAL_WEIGHT_RESTRICTIONS', 'I1 >= 0.1', 'weight restrictions'),
    ('PRICE_RATIO_RESTRICTIONS', 'I1/I2 <= 5', 'weight restrictions')])
def test_sbm_blocked_options(params, DEA_example_data, name, value, message):
    params.update_parameter('MODEL_TYPE', 'SBM')
    params.update_parameter(name, value)
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError, match='SBM cannot be combined with') as \
            excinfo:
        factory.create_model(params, DEA_example_data)
    assert message in str(excinfo.value)


def test_sbm_message_comes_before_two_phase_message(params,
                                                    DEA_example_data):
    params.update_parameter('MODEL_TYPE', 'SBM')
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'I1 <= 2')
    factory.add_input_and_output_categories(params, DEA_example_data)
    with pytest.raises(ValueError) as excinfo:
        factory.create_model(params, DEA_example_data)
    assert str(excinfo.value) == (
        'SBM cannot be combined with two phase (SBM already maximises the '
        'slacks), weight restrictions')


def test_sbm_blocked_options_named_together(params):
    params.update_parameter('MODEL_TYPE', 'SBM')
    params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    params.update_parameter('USE_SUPER_EFFICIENCY', 'yes')
    with pytest.raises(ValueError) as excinfo:
        factory.check_sbm_options(params)
    assert 'two phase' in str(excinfo.value)
    assert 'super efficiency' in str(excinfo.value)
