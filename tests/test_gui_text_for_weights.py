from tkinter import END, Tk
import pytest

from pyDEA.core.gui_modules.text_for_weights_gui import TextForWeights
from pyDEA.core.data_processing.parameters import Parameters


@pytest.fixture
def text_frame(request):
    categories = ['I1', 'I2', 'O1', 'O2']
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'I1; I2')
    params.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    parent = Tk()
    text_frame = TextForWeights(parent, 'Absolute', 'Input <= 0.5', categories,
                                params, 'ABS_WEIGHT_RESTRICTIONS')
    request.addfinalizer(parent.destroy)
    return text_frame


@pytest.fixture
def text_frame_price_ratio(request):
    categories = ['I1', 'I2', 'O1', 'O2']
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'I1; I2')
    params.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    parent = Tk()
    text_frame = TextForWeights(parent, 'price ratio', 'Input <= 0.5', categories,
                                params, 'PRICE_RATIO_RESTRICTIONS', True)
    request.addfinalizer(parent.destroy)
    return text_frame    


def test_insert_weight(text_frame):
    text_frame.insert_weight('I1 <= 0.8')
    text_frame.insert_weight('I2 >= 0.01')
    for line in text_frame.text.get('1.0', 'end-1c').splitlines():
        assert line == 'I1 <= 0.8' or line == 'I2 >= 0.01'


def test_delete_weights(text_frame):
    text_frame.insert_weight('I1 <= 0.8')
    text_frame.insert_weight('I2 >= 0.01')
    text_frame.delete_weights()
    assert text_frame.error_tag_exists is False
    assert text_frame.text.get(1.0, END) == '\n'


def test_validate_weights_ok(text_frame):
    weights = ['I1 <= 0.8', 'I2 >= 0.01', 'O1 <= 4', 'O2 >= 0.1']
    for weight in weights:
        text_frame.insert_weight(weight)
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is False
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    for weight in weights:
        assert weight in param_vals


def test_validate_weights_wrong_categories(text_frame):
    text_frame.insert_weight('I1 <= 0.8')
    text_frame.insert_weight('I2 >= 0.01')
    text_frame.insert_weight('wrongCategory1 <= 4')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is True
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert param_vals == {'I1 <= 0.8', 'I2 >= 0.01', 'wrongCategory1 <= 4'}


def test_validate_weights_invalid_expression(text_frame):
    text_frame.insert_weight('I1 <= 0.8')
    text_frame.insert_weight('I2 == 0.01')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is True
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert param_vals == {'I1 <= 0.8', 'I2 == 0.01'}


def test_validate_weights_only_invalid_expressions(text_frame):
    text_frame.insert_weight('I1 0.8')
    text_frame.insert_weight('I2 == 0.01')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is True
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert param_vals == {'I1 0.8', 'I2 == 0.01'}
    text_frame.insert_weight('O2 >= 0.0003')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is True
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert param_vals == {'I1 0.8', 'I2 == 0.01', 'O2 >= 0.0003'}


def test_validate_weights_wrong_constraint_type(text_frame):
    text_frame.insert_weight('I1/I2 >= 2')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is True
    param_vals = text_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert param_vals == {'I1/I2 >= 2'}


def test_validate_weights_wrong_constraint_type_price_ratio(text_frame_price_ratio):
    text_frame_price_ratio.insert_weight('I1 >= 2')
    assert text_frame_price_ratio.validate_weights() is True
    assert text_frame_price_ratio.error_tag_exists is True
    param_vals = text_frame_price_ratio.params.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS')
    assert param_vals == {'I1 >= 2'}


@pytest.mark.parametrize('line, problem', [
    ('I1/I2 >= 2', 'This is a price ratio. Move it to the price ratio '
                   'restrictions.'),
    ('Staf <= 5', 'There is no column called Staf.'),
    ('I3 <= 5', 'I3 is not chosen as an input or output.'),
    # a column that cannot be used, so it is only among the headings
    ('Bad <= 5', 'Bad is not chosen as an input or output.')])
def test_validate_weights_says_why_and_marks_the_line(text_frame, line,
                                                      problem):
    text_frame.current_categories.append('I3')
    text_frame.get_headings = lambda: ['I1', 'I2', 'I3', 'O1', 'O2', 'Bad']
    text_frame.text.insert('1.0', '\n'.join(['I1 <= 0.8', '  ', line]))
    text_frame.validate_weights()
    assert text_frame.errors_strvar.get() == '\n* ' + problem + '\n'
    assert [str(index) for index in text_frame.text.tag_ranges('error')] == [
        '3.0', '3.' + str(len(line))]


def test_validate_weights_stores_every_line_in_order(text_frame):
    text_frame.text.insert('1.0', 'O2 <= 1\n  \nnonsense\n I1 >= 2\nA <= 1')
    assert text_frame.validate_weights() is True
    assert text_frame.params.get_parameter_value(
        'ABS_WEIGHT_RESTRICTIONS') == 'O2 <= 1; nonsense; I1 >= 2; A <= 1'
    text_frame.delete_weights()
    assert text_frame.validate_weights() is False
    assert text_frame.params.get_parameter_value(
        'ABS_WEIGHT_RESTRICTIONS') == ''


@pytest.mark.parametrize('empty', ['INPUT_CATEGORIES',
                                   'OUTPUT_CATEGORIES'])
def test_no_line_is_marked_as_not_chosen_before_all_are_chosen(text_frame,
                                                               empty):
    text_frame.params.update_parameter(empty, '')
    text_frame.insert_weight('I1 <= 5')
    text_frame.insert_weight('O1 <= 5')
    assert text_frame.validate_weights() is True
    assert text_frame.error_tag_exists is False
    text_frame.insert_weight('Staf <= 5')
    text_frame.validate_weights()
    assert text_frame.errors_strvar.get() == (
        '\n\n* There is no column called Staf.\n')


def test_a_line_with_several_restrictions(text_frame):
    text_frame.text.insert('1.0', ' I1 <= 0.8; I1 >= 0.1;\nI2 <= 1')
    text_frame.validate_weights()
    assert text_frame.error_tag_exists is False
    assert text_frame.params.get_list_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == ['I1 <= 0.8', 'I1 >= 0.1', 'I2 <= 1']
