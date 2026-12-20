from tkinter import Tk, DISABLED, NORMAL
import pytest

from pyDEA.core.gui_modules.options_frame_gui import OptionsFrame
from pyDEA.core.data_processing.parameters import Parameters

from tests.test_gui_data_tab_frame import CategoryFrameMock


class OptionsFrameMock(OptionsFrame):

    def __init__(self, parent, params, current_categories,
                 input_categories_frame,
                 output_categories_frame, name='Options', *args, **kw):
        super().__init__(parent, params, current_categories,
                         input_categories_frame,
                         output_categories_frame, name, *args, **kw)
        self.warning_was_called = False
        self.count_warning = 0
        self.combobox_warning_called = False
        self.multi_tol_warning_called = False

    def _show_warning(self, param_name):
        self.warning_was_called = True
        self.count_warning += 1

    def _show_warning_combobox(self, categorical_param):
        self.combobox_warning_called = True

    def _show_multi_tol_warning(self, tol_str):
        self.multi_tol_warning_called = True


@pytest.fixture
def options_frame(request):
    parent = Tk()
    params = Parameters()
    current_categories = []
    options_frame = OptionsFrameMock(parent, params, current_categories,
                                     CategoryFrameMock(),
                                     CategoryFrameMock())
    request.addfinalizer(parent.destroy)
    return options_frame


def test_creation(options_frame):
    assert options_frame.options['MAXIMIZE_SLACKS'].get() == 0
    assert options_frame.options['USE_SUPER_EFFICIENCY'].get() == 0
    assert options_frame.options['PEEL_THE_ONION'].get() == 0
    assert 'RETURN_TO_SCALE' not in options_frame.options
    assert options_frame.get_returns_to_scale() == ['VRS']
    assert options_frame.params.get_parameter_value('RETURN_TO_SCALE') == 'VRS'
    assert options_frame.options['ORIENTATION'].get() == 1
    assert options_frame.options['DEA_FORM'].get() == 1


def _click_rts(options_frame, rts):
    var = options_frame.rts_vars[rts]
    var.set(1 - var.get())  # what the Checkbutton does before its command
    options_frame.on_rts_check_box_click(rts)


def test_rts_check_boxes(options_frame):
    assert list(options_frame.rts_vars) == ['CRS', 'VRS', 'NIRS', 'NDRS']
    _click_rts(options_frame, 'CRS')
    assert options_frame.params.get_parameter_value(
        'RETURN_TO_SCALE') == 'CRS;VRS'
    _click_rts(options_frame, 'NDRS')
    _click_rts(options_frame, 'NIRS')
    assert options_frame.params.get_parameter_value(
        'RETURN_TO_SCALE') == 'CRS;VRS;NIRS;NDRS'
    _click_rts(options_frame, 'VRS')
    _click_rts(options_frame, 'CRS')
    assert options_frame.get_returns_to_scale() == ['NIRS', 'NDRS']
    assert options_frame.params.get_parameter_value(
        'RETURN_TO_SCALE') == 'NIRS;NDRS'


def test_last_rts_check_box_cannot_be_unchecked(options_frame):
    _click_rts(options_frame, 'VRS')
    assert options_frame.rts_vars['VRS'].get() == 1
    assert options_frame.params.get_parameter_value('RETURN_TO_SCALE') == 'VRS'


def test_radio_btn_change_with_max_slack_on(options_frame):
    options_frame.options['MAXIMIZE_SLACKS'].set(1)
    options_frame.on_check_box_click(
        options_frame.options['MAXIMIZE_SLACKS'], 'MAXIMIZE_SLACKS')
    assert options_frame.params.get_parameter_value('MAXIMIZE_SLACKS') == 'yes'
    options_frame.options['DEA_FORM'].set(2)
    options_frame.radio_btn_change('DEA_FORM')
    assert options_frame.params.get_parameter_value('MAXIMIZE_SLACKS') == ''
    assert options_frame.params.get_parameter_value('DEA_FORM') == 'multi'
    assert str(options_frame.max_slack_box.cget('state')) == DISABLED
    options_frame.options['DEA_FORM'].set(1)
    options_frame.radio_btn_change('DEA_FORM')
    assert options_frame.params.get_parameter_value('MAXIMIZE_SLACKS') == 'yes'
    assert options_frame.params.get_parameter_value('DEA_FORM') == 'env'
    assert str(options_frame.max_slack_box.cget('state')) == NORMAL



@pytest.mark.parametrize('orientation', [1, 2, 3])
def test_orientation_change_keeps_two_phase_off_with_multiplier(
        options_frame, orientation):
    # Only the DEA form decides whether two phase is available: changing
    # the orientation with the multiplier form chosen must not turn it on.
    options_frame.options['MAXIMIZE_SLACKS'].set(1)
    options_frame.on_check_box_click(
        options_frame.options['MAXIMIZE_SLACKS'], 'MAXIMIZE_SLACKS')
    options_frame.options['DEA_FORM'].set(2)
    assert str(options_frame.max_slack_box.cget('state')) == DISABLED
    options_frame.options['ORIENTATION'].set(orientation)
    options_frame.radio_btn_change('ORIENTATION')
    assert str(options_frame.max_slack_box.cget('state')) == DISABLED
    assert options_frame.params.get_parameter_value('MAXIMIZE_SLACKS') == ''
    assert options_frame.params.get_parameter_value('DEA_FORM') == 'multi'


def _set_categories(options_frame):
    options_frame.current_categories.extend(['I1', 'I2', 'I3', 'O1', 'O2'])
    options_frame.input_categories_frame.category_objects['I1'] = None
    options_frame.input_categories_frame.category_objects['O1'] = None


def test_change_categorical_box(options_frame):
    _set_categories(options_frame)
    options_frame.change_categorical_box()
    values = options_frame.categorical_box.cget('values')
    assert len(values) == 4
    assert 'I2' in values and 'I3' in values and 'O2' in values and '' in values


def test_on_categorical_box_change(options_frame):
    category = 'categorical'
    options_frame.combobox_text_var.set(category)
    assert options_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == category
    options_frame.combobox_text_var.set('')
    assert options_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''


def test_set_radio_btns_valid_values(options_frame):
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'CRS')
    options_frame.params.update_parameter('ORIENTATION', 'input')
    options_frame.params.update_parameter('DEA_FORM', 'multi')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is False
    assert options_frame.get_returns_to_scale() == ['CRS']
    assert options_frame.options['ORIENTATION'].get() == 1
    assert options_frame.options['DEA_FORM'].get() == 2


@pytest.mark.parametrize('value, expected, param_value', [
    ('NIRS', ['NIRS'], 'NIRS'),
    ('ndrs; CRS', ['CRS', 'NDRS'], 'CRS;NDRS'),
    ('CRS;VRS;NIRS;NDRS', ['CRS', 'VRS', 'NIRS', 'NDRS'],
     'CRS;VRS;NIRS;NDRS')])
def test_set_rts_check_btns(options_frame, value, expected, param_value):
    options_frame.params.update_parameter('RETURN_TO_SCALE', value)
    options_frame.set_rts_check_btns()
    assert options_frame.warning_was_called is False
    assert options_frame.get_returns_to_scale() == expected
    assert options_frame.params.get_parameter_value(
        'RETURN_TO_SCALE') == param_value


def test_set_radio_btns_both(options_frame):
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'both')
    options_frame.params.update_parameter('ORIENTATION', 'both')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is False
    # both, from older parameter files, means CRS and VRS
    assert options_frame.get_returns_to_scale() == ['CRS', 'VRS']
    assert options_frame.params.get_parameter_value(
        'RETURN_TO_SCALE') == 'CRS;VRS'
    assert options_frame.options['ORIENTATION'].get() == 3
    assert options_frame.options['DEA_FORM'].get() == 1


def test_set_radio_btns_invalid_values(options_frame):
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'haha')
    options_frame.params.update_parameter('ORIENTATION', 'both')
    options_frame.params.update_parameter('DEA_FORM', '')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is True
    assert options_frame.count_warning == 2
    assert options_frame.get_returns_to_scale() == ['VRS']
    assert options_frame.params.get_parameter_value('RETURN_TO_SCALE') == 'VRS'
    assert options_frame.options['ORIENTATION'].get() == 3
    assert options_frame.options['DEA_FORM'].get() == 1


def test_set_check_btns(options_frame):
    options_frame.params.update_parameter('MAXIMIZE_SLACKS', 'yes')
    options_frame.params.update_parameter('PEEL_THE_ONION', 'yes')
    options_frame.set_check_btns()
    assert options_frame.options['MAXIMIZE_SLACKS'].get() == 1
    assert options_frame.options['PEEL_THE_ONION'].get() == 1
    assert options_frame.options['USE_SUPER_EFFICIENCY'].get() == 0


def test_set_categorical_box(options_frame):
    _set_categories(options_frame)
    options_frame.change_categorical_box()
    options_frame.set_categorical_box('I2')
    assert options_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == 'I2'
    assert options_frame.combobox_text_var.get() == 'I2'


def test_set_categorical_box_invalid_value(options_frame):
    _set_categories(options_frame)
    options_frame.change_categorical_box()
    options_frame.set_categorical_box('I1')
    assert options_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''
    assert options_frame.combobox_text_var.get() == ''
    assert options_frame.combobox_warning_called is True


def test_set_multi_tol(options_frame):
    options_frame.params.update_parameter(
        'MULTIPLIER_MODEL_TOLERANCE', '0.001')
    options_frame.set_multi_tol()
    assert options_frame.multi_tol_strvar.get() == '0.001'
    options_frame.params.update_parameter(
        'MULTIPLIER_MODEL_TOLERANCE', '-0.001')
    options_frame.set_multi_tol()
    assert options_frame.multi_tol_strvar.get() == '0'
    assert options_frame.multi_tol_warning_called is True
    options_frame.multi_tol_warning_called = False
    options_frame.params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', 'abc')
    options_frame.set_multi_tol()
    assert options_frame.multi_tol_strvar.get() == '0'
    assert options_frame.multi_tol_warning_called is True
    options_frame.multi_tol_warning_called = False
    options_frame.params.update_parameter(
        'MULTIPLIER_MODEL_TOLERANCE', '1e-10')
    options_frame.set_multi_tol()
    assert options_frame.multi_tol_strvar.get() == '1e-10'
    assert options_frame.multi_tol_warning_called is False
    options_frame.multi_tol_warning_called = False
    options_frame.params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '1E-2')
    options_frame.set_multi_tol()
    assert options_frame.multi_tol_strvar.get() == '1E-2'
    assert options_frame.multi_tol_warning_called is False


def test_on_multi_tol_change(options_frame):
    options_frame.multi_tol_strvar.set('0.001')
    assert options_frame.params.get_parameter_value(
        'MULTIPLIER_MODEL_TOLERANCE') == '0.001'
    options_frame.multi_tol_strvar.set('abc')
    assert options_frame.params.get_parameter_value(
        'MULTIPLIER_MODEL_TOLERANCE') == 'abc'


def test_on_check_box_click(options_frame):
    options_frame.options['PEEL_THE_ONION'].set(1)
    options_frame.on_check_box_click(
        options_frame.options['PEEL_THE_ONION'], 'PEEL_THE_ONION')
    assert options_frame.params.get_parameter_value('PEEL_THE_ONION') == 'yes'
    options_frame.options['PEEL_THE_ONION'].set(0)
    options_frame.on_check_box_click(
        options_frame.options['PEEL_THE_ONION'], 'PEEL_THE_ONION')
    assert options_frame.params.get_parameter_value('PEEL_THE_ONION') == ''


def test_set_params_values(options_frame):
    _set_categories(options_frame)
    options_frame.change_categorical_box()
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'CRS')
    options_frame.params.update_parameter('ORIENTATION', 'both')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.params.update_parameter('PEEL_THE_ONION', 'yes')
    options_frame.params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0.01')
    options_frame.params.update_parameter('CATEGORICAL_CATEGORY', 'I2')
    options_frame.set_params_values()
    assert options_frame.get_returns_to_scale() == ['CRS']
    assert options_frame.options['ORIENTATION'].get() == 3
    assert options_frame.options['DEA_FORM'].get() == 1
    assert options_frame.options['PEEL_THE_ONION'].get() == 1
    assert options_frame.options['MAXIMIZE_SLACKS'].get() == 0
    assert options_frame.options['USE_SUPER_EFFICIENCY'].get() == 0
    assert options_frame.multi_tol_strvar.get() == '0.01'
    assert options_frame.combobox_text_var.get() == 'I2'


def test_sbm_disables_options_it_cannot_combine_with(options_frame):
    assert options_frame.params.get_parameter_value('MODEL_TYPE') == 'radial'
    assert str(options_frame.non_oriented_btn.cget('state')) == DISABLED
    for name in ('MAXIMIZE_SLACKS', 'USE_SUPER_EFFICIENCY'):
        options_frame.options[name].set(1)
        options_frame.on_check_box_click(options_frame.options[name], name)
    options_frame.options['DEA_FORM'].set(2)
    options_frame.options['MODEL_TYPE'].set(2)
    assert options_frame.params.get_parameter_value('MODEL_TYPE') == 'SBM'
    assert options_frame.params.get_parameter_value('DEA_FORM') == 'env'
    assert options_frame.params.get_parameter_value('MAXIMIZE_SLACKS') == ''
    assert options_frame.params.get_parameter_value(
        'USE_SUPER_EFFICIENCY') == ''
    assert options_frame.options['MAXIMIZE_SLACKS'].get() == 0
    assert options_frame.options['USE_SUPER_EFFICIENCY'].get() == 0
    assert str(options_frame.max_slack_box.cget('state')) == DISABLED
    assert str(options_frame.super_efficiency_box.cget('state')) == DISABLED
    assert str(options_frame.multiplier_btn.cget('state')) == DISABLED
    assert str(options_frame.non_oriented_btn.cget('state')) == NORMAL
    options_frame.options['ORIENTATION'].set(4)
    assert options_frame.params.get_parameter_value('ORIENTATION') == 'non'


def test_radial_resets_non_oriented(options_frame):
    options_frame.options['MODEL_TYPE'].set(2)
    options_frame.options['ORIENTATION'].set(4)
    options_frame.options['MODEL_TYPE'].set(1)
    assert options_frame.params.get_parameter_value('MODEL_TYPE') == 'radial'
    assert options_frame.params.get_parameter_value('ORIENTATION') == 'input'
    assert str(options_frame.max_slack_box.cget('state')) == NORMAL
    assert str(options_frame.super_efficiency_box.cget('state')) == NORMAL
    assert str(options_frame.multiplier_btn.cget('state')) == NORMAL
    assert str(options_frame.non_oriented_btn.cget('state')) == DISABLED


@pytest.mark.parametrize('model_type, orientation, expected', [
    ('SBM', 'non', (2, 4)), ('', 'output', (1, 2)),
    ('radial', 'both', (1, 3))])
def test_set_radio_btns_model_type(options_frame, model_type, orientation,
                                   expected):
    options_frame.params.update_parameter('MODEL_TYPE', model_type)
    options_frame.params.update_parameter('ORIENTATION', orientation)
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'CRS')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is False
    assert (options_frame.options['MODEL_TYPE'].get(),
            options_frame.options['ORIENTATION'].get()) == expected


def test_set_radio_btns_invalid_model_type(options_frame):
    options_frame.params.update_parameter('MODEL_TYPE', 'slacks')
    options_frame.params.update_parameter('ORIENTATION', 'non')
    options_frame.params.update_parameter('RETURN_TO_SCALE', 'CRS')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.count_warning == 1
    assert options_frame.params.get_parameter_value('MODEL_TYPE') == 'radial'
    assert options_frame.params.get_parameter_value('ORIENTATION') == 'input'


def test_missing_values_default(options_frame):
    # parameter files written before MISSING_VALUES existed leave it empty
    assert options_frame.options['MISSING_VALUES'].get() == 1
    options_frame.params.update_parameter('MISSING_VALUES', '')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is False
    assert options_frame.options['MISSING_VALUES'].get() == 1


def test_missing_values_radio_btns(options_frame):
    options_frame.options['MISSING_VALUES'].set(2)
    assert options_frame.params.get_parameter_value(
        'MISSING_VALUES') == 'dummy values'
    options_frame.options['MISSING_VALUES'].set(1)
    assert options_frame.params.get_parameter_value(
        'MISSING_VALUES') == 'leave out'


def test_set_radio_btns_missing_values(options_frame):
    options_frame.params.update_parameter('MISSING_VALUES', 'dummy values')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.warning_was_called is False
    assert options_frame.options['MISSING_VALUES'].get() == 2


def test_set_radio_btns_invalid_missing_values(options_frame):
    options_frame.params.update_parameter('MISSING_VALUES', 'zero')
    options_frame.params.update_parameter('DEA_FORM', 'env')
    options_frame.set_radio_btns()
    assert options_frame.count_warning == 1
    assert options_frame.options['MISSING_VALUES'].get() == 1
    assert options_frame.params.get_parameter_value(
        'MISSING_VALUES') == 'leave out'
