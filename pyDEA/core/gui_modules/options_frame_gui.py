''' This module contains OptionsFrame class used for displaying and modifying
    some of the parameters.

    Attributes:

        COUNT_TO_NAME_RADIO_BTN (dict of {(str, int) to str}): dictionary that
            maps parameter name and count to a valid value. This structure is
            used to identify parameter value used for display
            depending on parameter name and count. Count is simply a value of
            IntVar used in Radiobutton

    Warning:
        COUNT_TO_NAME_RADIO_BTN and all methods that use it must be modified if
        COUNT_TO_NAME_RADIO_BTN ever changes.
'''

from tkinter import W, N, DISABLED, NORMAL, StringVar, IntVar, TkVersion
from tkinter import Entry, END
from tkinter.ttk import LabelFrame, Label, Checkbutton, Radiobutton
from tkinter.ttk import Combobox, Frame
from tkinter.messagebox import showwarning

from pyDEA.core.utils.dea_utils import XPAD_VALUE, YPAD_VALUE
from pyDEA.core.utils.dea_utils import (RETURNS_TO_SCALE, RTS_VRS,
                                       parse_returns_to_scale)
from pyDEA.core.utils.dea_utils import (MISSING_DUMMY_VALUES,
                                       MISSING_LEAVE_OUT,
                                       MISSING_VALUES_OPTIONS,
                                       parse_missing_values)

# returns to scale chosen when the frame is created or when parameters hold
# an invalid value
DEFAULT_RTS = RTS_VRS

COUNT_TO_NAME_RADIO_BTN = {('ORIENTATION', 1): 'input',
                           ('ORIENTATION', 2): 'output',
                           ('ORIENTATION', 3): 'both',
                           ('ORIENTATION', 4): 'non',
                           ('DEA_FORM', 1): 'env', ('DEA_FORM', 2): 'multi',
                           ('MODEL_TYPE', 1): 'radial',
                           ('MODEL_TYPE', 2): 'SBM',
                           ('MISSING_VALUES', 1): MISSING_LEAVE_OUT,
                           ('MISSING_VALUES', 2): MISSING_DUMMY_VALUES}


def refused_categorical_message(categorical_param):
    ''' Returns the warning that a category cannot be the categorical
        variable.

        Args:
            categorical_param (str): name of the category.
    '''
    return ('Category: <{0}> cannot be chosen as a categorical variable'.
            format(categorical_param))


class OptionsFrame(LabelFrame):
    ''' This class creates Checkbuttons and Radiobuttons for displaying
        and modifying some of the parameters.

        Attributes:
            params (Parameters): object with all parameters. Some of the
                parameter values are modified in this class.
            current_categories (list of str): list of categories.
            input_categories_frame (CategoriesCheckBox): frame with input
                categories. It is needed in this class to read what
                categories are input.
            output_categories_frame (CategoriesCheckBox): frame with
                output categories. It is needed in this class to read what
                categories are output.
            categorical_box (Combobox): Combobox for choosing categorical
                category.
            combobox_text_var (StringVar): text variable of categorical_box.
            options (dict of str to IntVar): dictionary that stores IntVars
                of Radiobuttons and Checkbuttons.

                Example:
                    >>> options = {"DEA_FORM": IntVar(),
                    "ORIENTATION": IntVar()}

            rts_vars (dict of str to IntVar): maps each returns to scale
                (CRS, VRS, NIRS, NDRS) to the IntVar of its Checkbutton.
                Several can be chosen; at least one is always chosen.

            multi_tol_strvar (StringVar): StringVar object that stores
                tolerance of multiplier model.
            max_slack_box (Checkbutton): Checkbutton for the option "Two phase".
            super_efficiency_box (Checkbutton): Checkbutton for the option
                "Super efficiency".
            multiplier_btn (Radiobutton): Radiobutton for the multiplier
                form.
            non_oriented_btn (Radiobutton): Radiobutton for the
                non-oriented model, enabled only with SBM.

        Args:
            parent (Tk object): parent of this widget.
            params (Parameters): object with all parameters. Some of
                the parameter values are modified in this class.
            current_categories (list of str): list of categories.
            input_categories_frame (CategoriesCheckBox): frame with input
                categories. It is needed in this class to read what
                categories are input.
            output_categories_frame (CategoriesCheckBox): frame with output
                categories. It is needed in this class to read what
                categories are output.
            name (str, optional): name of the LabelFrame that this class
                represents, defaults to Options.
    '''
    def __init__(self, parent, params, current_categories,
                 input_categories_frame,
                 output_categories_frame, name='Options', *args, **kw):
        super().__init__(parent, text=name, *args, **kw)
        self.params = params
        self.current_categories = current_categories
        self.input_categories_frame = input_categories_frame
        self.output_categories_frame = output_categories_frame
        self.categorical_box = None
        self.combobox_text_var = StringVar()
        self.combobox_text_var.trace_add('write', self.on_categorical_box_change)
        self.options = dict()
        self.rts_vars = dict()
        self.multi_tol_strvar = StringVar()
        self.multi_tol_strvar.trace_add('write', self.on_multi_tol_change)
        self.max_slack_box = None
        self.super_efficiency_box = None
        self.multiplier_btn = None
        self.non_oriented_btn = None
        self.create_widgets()

    def create_widgets(self):
        ''' Creates all widgets.
        '''
        rts_lbl = Label(self, text='Return to scale:')
        rts_lbl.grid(row=0, column=0, padx=XPAD_VALUE, pady=YPAD_VALUE,
                     sticky=W)
        self._create_rts_check_btns(row_index=1, column_index=0)

        orientation_lbl = Label(self, text='Orientation:')
        orientation_lbl.grid(row=0, column=1, sticky=W, padx=XPAD_VALUE,
                             pady=YPAD_VALUE)
        orientation_frame, _ = self._create_frame_with_radio_btns(
            self, 'ORIENTATION', ['Input', 'Output'], row_index=1,
            column_index=1)
        # non-oriented models exist only for SBM
        self.non_oriented_btn = Radiobutton(
            orientation_frame, text='Non-oriented',
            variable=self.options['ORIENTATION'], value=4, state=DISABLED)
        self.non_oriented_btn.grid(row=4, column=0, sticky=W+N, padx=2)

        model_lbl = Label(self, text='Model:')
        model_lbl.grid(row=0, column=2, padx=XPAD_VALUE, pady=YPAD_VALUE,
                       sticky=W)
        _, dea_form_btns = self._create_frame_with_radio_btns(
            self, 'DEA_FORM', ['Envelopment', 'Multiplier'], row_index=1,
            column_index=2, add_both=False)
        self.multiplier_btn = dea_form_btns[1]

        other_lbl = Label(self, text='Others:')
        other_lbl.grid(row=0, column=3, sticky=W, padx=XPAD_VALUE)

        max_slacks = IntVar()
        self.options['MAXIMIZE_SLACKS'] = max_slacks
        frame_other_options = Frame(self)
        self.max_slack_box = max_slacks_check_btn = Checkbutton(
            frame_other_options, text='Two phase', variable=max_slacks,
            command=(lambda: self.on_check_box_click(
                max_slacks, 'MAXIMIZE_SLACKS')))
        max_slacks_check_btn.grid(row=1, column=0, sticky=W)
        super_efficiency = IntVar()
        self.options['USE_SUPER_EFFICIENCY'] = super_efficiency
        super_efficiency_check_btn = Checkbutton(frame_other_options,
                                                 text='Super efficiency',
                                                 variable=super_efficiency,
                                                 command=(
                                                 lambda: self.on_check_box_click(
                                                 super_efficiency,
                                                 'USE_SUPER_EFFICIENCY')))
        super_efficiency_check_btn.grid(row=2, column=0, sticky=W)
        self.super_efficiency_box = super_efficiency_check_btn
        peel_the_onion = IntVar()
        self.options['PEEL_THE_ONION'] = peel_the_onion
        peel_the_onion_check_btn = Checkbutton(
            frame_other_options, text='Peel the onion', variable=peel_the_onion,
            command=(lambda: self.on_check_box_click(peel_the_onion,
                     'PEEL_THE_ONION')))
        peel_the_onion_check_btn.grid(row=3, column=0, sticky=W)
        frame_other_options.grid(row=1, column=3, padx=XPAD_VALUE,
                                 pady=YPAD_VALUE, sticky=W)

        measure_lbl = Label(self, text='Measure:')
        measure_lbl.grid(row=0, column=4, padx=XPAD_VALUE, pady=YPAD_VALUE,
                         sticky=W)
        self._create_frame_with_radio_btns(self, 'MODEL_TYPE',
                                           ['Radial', 'SBM'],
                                           row_index=1, column_index=4,
                                           add_both=False)

        # what a run does with a DMU that has no value for a category the
        # model uses (see dea_utils.parse_missing_values)
        missing_lbl = Label(self, text='Missing values:')
        missing_lbl.grid(row=0, column=5, padx=XPAD_VALUE, pady=YPAD_VALUE,
                         sticky=W)
        self._create_frame_with_radio_btns(self, 'MISSING_VALUES',
                                           ['Leave DMU out', 'Dummy values'],
                                           row_index=1, column_index=5,
                                           add_both=False)

        frame_for_toleramce = Frame(self)
        tolerance_lbl = Label(frame_for_toleramce,
                              text='Multiplier model tolerance:')
        tolerance_lbl.grid(row=0, column=0, padx=XPAD_VALUE, pady=YPAD_VALUE,
                           sticky=W)
        tolerance_ent = Entry(frame_for_toleramce, width=5,
                              textvariable=self.multi_tol_strvar)
        tolerance_ent.insert(END, 0)
        tolerance_ent.grid(row=0, column=1, sticky=W, padx=XPAD_VALUE)
        categorical_lbl = Label(frame_for_toleramce, text='Categorical:')
        categorical_lbl.grid(row=1, column=0, padx=XPAD_VALUE,
                             pady=YPAD_VALUE, sticky=W)
        self.categorical_box = categorical_box = Combobox(
            frame_for_toleramce, textvariable=self.combobox_text_var,
            exportselection=0, state="readonly",
            width=20, values=(''),
            postcommand=self.change_categorical_box)
        categorical_box.grid(row=1, column=1, padx=XPAD_VALUE,
                             pady=YPAD_VALUE, sticky=W)
        # the wheel steps through the list without opening it, so the list
        # must be updated then too; this runs before the Combobox acts
        wheel_events = ['<MouseWheel>', '<Button-4>', '<Button-5>']
        if TkVersion >= 9:
            wheel_events.append('<TouchpadScroll>')
        for event in wheel_events:
            categorical_box.bind(
                event, lambda event: self.change_categorical_box())
        frame_for_toleramce.grid(row=5, column=0, sticky=W, padx=XPAD_VALUE,
                                 pady=YPAD_VALUE, columnspan=6)

    def _create_rts_check_btns(self, row_index, column_index):
        ''' Creates a frame with one Checkbutton for each returns to scale.
            One model is solved for each chosen returns to scale.

            Args:
                row_index (int): index of the row where the frame should
                    be placed using grid method.
                column_index (int): index of the column where the frame
                    should be placed using grid method.
        '''
        frame_with_check_btns = Frame(self)
        for count, rts in enumerate(RETURNS_TO_SCALE):
            var = IntVar()
            self.rts_vars[rts] = var
            check_btn = Checkbutton(
                frame_with_check_btns, text=rts, variable=var,
                command=(lambda rts=rts: self.on_rts_check_box_click(rts)))
            check_btn.grid(row=count, column=0, sticky=W+N, padx=2)
        frame_with_check_btns.grid(row=row_index, column=column_index,
                                   padx=1, pady=5, sticky=W+N)
        self.set_returns_to_scale([DEFAULT_RTS])

    def get_returns_to_scale(self):
        ''' Returns the chosen returns to scale.

            Returns:
                list of str: chosen returns to scale, in the order of
                    RETURNS_TO_SCALE.
        '''
        return [rts for rts in RETURNS_TO_SCALE
                if self.rts_vars[rts].get() == 1]

    def set_returns_to_scale(self, rts_values):
        ''' Checks the Checkbuttons of the given returns to scale, unchecks
            the others and updates parameter RETURN_TO_SCALE.

            Args:
                rts_values (list of str): returns to scale to choose.
        '''
        for rts, var in self.rts_vars.items():
            var.set(1 if rts in rts_values else 0)
        self._update_rts_param()

    def _update_rts_param(self):
        ''' Writes the chosen returns to scale to parameter
            RETURN_TO_SCALE, separated by semicolons.
        '''
        self.params.update_parameter('RETURN_TO_SCALE',
                                     ';'.join(self.get_returns_to_scale()))

    def on_rts_check_box_click(self, rts):
        ''' Updates parameter RETURN_TO_SCALE when the user clicks on a
            returns to scale Checkbutton. The last chosen returns to scale
            cannot be unchecked, since every run needs at least one.

            Args:
                rts (str): returns to scale of the Checkbutton.
        '''
        if not self.get_returns_to_scale():
            self.rts_vars[rts].set(1)
        self._update_rts_param()

    def _create_frame_with_radio_btns(self, parent, name, text, row_index,
                                      column_index, add_both=True):
        ''' Creates frame with one set of Radiobuttons.

            Args:
                parent (Tk object): parent of the frame.
                name (str): name of the parameter that will a key in options
                    dictionary.
                text (list of str): list with two parameter values that should
                    be displayed next to the first two Radiobuttons.
                row_index (int): index of the row where the frame should
                    be placed using grid method.
                column_index (int): index of the column where the frame
                    should be placed using grid method.
                add_both (bool, optional): True if the third Radiobutton
                    with text "both" must be displayed, False otherwise,
                    defaults to True.

            Returns:
                tuple of (Frame, list of Radiobutton): the frame and its
                    Radiobuttons.
        '''
        assert len(text) == 2
        v = IntVar()
        self.options[name] = v
        self.options[name].trace_add(
            'write', (lambda *args: self.radio_btn_change(name)))
        frame_with_radio_btns = Frame(parent)
        first_option = Radiobutton(frame_with_radio_btns,
                                   text=text[0], variable=v, value=1)
        first_option.grid(row=0, column=0, sticky=W+N, padx=2)
        v.set(1)
        second_option = Radiobutton(frame_with_radio_btns,
                                    text=text[1], variable=v, value=2)
        second_option.grid(row=1, column=0, sticky=W+N, padx=2)
        buttons = [first_option, second_option]
        if add_both:
            both = Radiobutton(frame_with_radio_btns, text='Both',
                               variable=v, value=3)
            both.grid(row=3, column=0, sticky=W+N, padx=2)
            buttons.append(both)
        frame_with_radio_btns.grid(row=row_index, column=column_index,
                                   padx=1, pady=5, sticky=W+N)
        return frame_with_radio_btns, buttons

    def radio_btn_change(self, name, *args):
        ''' Actions that happen when user clicks on a Radiobutton.
            Changes the corresponding parameter values and options.

            Args:
                name (str): name of the parameter that is a key in
                    options dictionary.
                *args: are provided by IntVar trace method and are
                    ignored in this method.
        '''
        count = self.options[name].get()
        self.params.update_parameter(name, COUNT_TO_NAME_RADIO_BTN[name, count])
        if name == 'MODEL_TYPE':
            self.on_model_type_change(COUNT_TO_NAME_RADIO_BTN[name, count])
            return
        if name != 'DEA_FORM':
            # only the DEA form decides whether two phase is available
            return
        dea_form = COUNT_TO_NAME_RADIO_BTN[name, count]
        if self.max_slack_box and not self._is_sbm():  # None on creation
            if dea_form == 'multi':
                # disable max slacks
                self.max_slack_box.config(state=DISABLED)
                self.params.update_parameter('MAXIMIZE_SLACKS', '')
            elif dea_form == 'env':
                self.max_slack_box.config(state=NORMAL)
                if self.options['MAXIMIZE_SLACKS'].get() == 1:
                    self.params.update_parameter('MAXIMIZE_SLACKS', 'yes')

    def _is_sbm(self):
        ''' Returns True if SBM is chosen as the efficiency measure.
        '''
        return self.params.get_parameter_value('MODEL_TYPE') == 'SBM'

    def on_model_type_change(self, model_type):
        ''' Enables and disables options that depend on the efficiency
            measure. SBM cannot be combined with two phase, super
            efficiency or the multiplier form, so these are cleared and
            disabled; the non-oriented model exists only for SBM.

            Args:
                model_type (str): radial or SBM.
        '''
        if self.multiplier_btn is None:  # on creation
            return
        if model_type == 'SBM':
            if self.options['DEA_FORM'].get() == 2:
                self.options['DEA_FORM'].set(1)
            for name in ('MAXIMIZE_SLACKS', 'USE_SUPER_EFFICIENCY'):
                self.options[name].set(0)
                self.params.update_parameter(name, '')
            self.max_slack_box.config(state=DISABLED)
            self.super_efficiency_box.config(state=DISABLED)
            self.multiplier_btn.config(state=DISABLED)
            self.non_oriented_btn.config(state=NORMAL)
        else:
            if self.options['ORIENTATION'].get() == 4:
                self.options['ORIENTATION'].set(1)
            if self.options['DEA_FORM'].get() == 1:
                self.max_slack_box.config(state=NORMAL)
            self.super_efficiency_box.config(state=NORMAL)
            self.multiplier_btn.config(state=NORMAL)
            self.non_oriented_btn.config(state=DISABLED)

    def change_categorical_box(self):
        ''' Updates categories that can be chosen as categorical category
            when the user opens the Combobox or turns the wheel over it.
        '''
        values = [category for category in self.current_categories if
                  category and category not in
                  self.input_categories_frame.category_objects.keys() and
                  category not in
                  self.output_categories_frame.category_objects.keys()]
        values.append('')
        self.categorical_box.config(values=values)

    def on_categorical_box_change(self, *args):
        ''' Updates value of the CATEGORICAL_CATEGORY in parameters.
            This method is called when the user clicks on the Combobox and
            chooses one item from the drop-down list. An input or output is
            refused, with a warning, and nothing is chosen.

            Args:
                *args: are provided by the StringVar trace method and are
                    ignored in this method.
        '''
        categorical_var = self.combobox_text_var.get()
        if (categorical_var in self.input_categories_frame.category_objects or
                categorical_var in
                self.output_categories_frame.category_objects):
            # this does not call this method again
            self.combobox_text_var.set('')
            self.params.update_parameter('CATEGORICAL_CATEGORY', '')
            self._show_warning_combobox(categorical_var)
            return
        self.params.update_parameter('CATEGORICAL_CATEGORY', categorical_var)

    def set_params_values(self):
        ''' Reads all parameter values from the parameter object (params)
            and sets all widgets
            and options to these read values. Might display warnings if
            invalid values are stored in parameter object.
        '''
        self.set_radio_btns()
        self.set_check_btns()
        self.change_categorical_box()
        self.set_categorical_box(self.params.get_parameter_value(
            'CATEGORICAL_CATEGORY'))
        self.set_multi_tol()

    def set_radio_btns(self):
        ''' Goes through all Radiobuttons and changes their values
            according to the values stored in parameter object.
            Might display warnings.
        '''
        self.set_rts_check_btns()
        self.set_one_radio_btn('ORIENTATION',
                               ['input', 'output', 'both', 'non'])
        self.set_one_radio_btn('DEA_FORM', ['env', 'multi'])
        # set last: choosing radial resets a non-oriented orientation, and
        # parameter files written before MODEL_TYPE existed leave it empty
        if not self.params.get_parameter_value('MODEL_TYPE'):
            self.options['MODEL_TYPE'].set(1)
        else:
            self.set_one_radio_btn('MODEL_TYPE', ['radial', 'SBM'])
        # parameter files written before MISSING_VALUES existed leave it
        # empty, which means leave out
        try:
            missing_values = parse_missing_values(
                self.params.get_parameter_value('MISSING_VALUES'))
        except ValueError:
            self._show_warning('MISSING_VALUES')
            missing_values = MISSING_LEAVE_OUT
        self.options['MISSING_VALUES'].set(
            MISSING_VALUES_OPTIONS.index(missing_values) + 1)

    def set_rts_check_btns(self):
        ''' Checks the returns to scale Checkbuttons according to the
            value of RETURN_TO_SCALE stored in parameter object (both, from
            older parameter files, checks CRS and VRS). Displays a warning
            and chooses the default if the value is not valid.
        '''
        try:
            rts_values = parse_returns_to_scale(
                self.params.get_parameter_value('RETURN_TO_SCALE'))
        except ValueError:
            self._show_warning('RETURN_TO_SCALE')
            rts_values = [DEFAULT_RTS]
        self.set_returns_to_scale(rts_values)

    def set_one_radio_btn(self, param_name, valid_values):
        ''' Sets value of a given set of Radiobuttons according to its value
            stored in parameter object if this value is valid.
            Might display warnings.

            Args:
                param_name (str): name of parameter whose value must be changed.
                valid_values (list of str): list of valid values that this
                    parameter might take.
        '''
        param_value = self.params.get_parameter_value(param_name)
        for count, value in enumerate(valid_values):
            if param_value == value:
                self.options[param_name].set(count + 1)
                return
        self._show_warning(param_name)
        self.options[param_name].set(1)

    def _show_warning(self, param_name):
        ''' Displays a warning saying that a value of a given parameter
            is not valid.

            Args:
                param_name (str): name of the parameter.
        '''
        showwarning('Warning', 'Parameter <{0}> does not have valid values.'
                    ' It will be set to default'.
                    format(param_name))

    def set_check_btns(self):
        ''' Goes through all Checkbuttons and changes their values
            according to the values
            stored in parameter object. Might display warnings.
        '''
        self.set_one_check_btn('MAXIMIZE_SLACKS')
        self.set_one_check_btn('PEEL_THE_ONION')
        self.set_one_check_btn('USE_SUPER_EFFICIENCY')

    def set_one_check_btn(self, param_name):
        ''' Sets value of a given set of Checkbutton according to its value
            stored in parameter object if this value is valid. Might
            display warnings.

            Args:
                param_name (str): name of parameter whose value must be changed.
        '''
        param_value = self.params.get_parameter_value(param_name)
        if param_value:
            self.options[param_name].set(1)

    def set_categorical_box(self, categorical_param):
        ''' Sets the value of Combobox with categorical category according
            to a given value
            if this value is in the list of values of this Combobox.
            If the given value
            is not in the list of values, a warning is displayed.

            Args:
                categorical_param (str): value of the categorical category.
        '''
        if categorical_param in self.categorical_box.cget('values'):
            self.combobox_text_var.set(categorical_param)
        else:
            self._show_warning_combobox(categorical_param)

    def _show_warning_combobox(self, categorical_param):
        ''' Displays a warning saying that a value of a given parameter is
            not a valid categorical category.

            Args:
                categorical_param (str): name of the categorical category.
        '''
        showwarning('Warning',
                    refused_categorical_message(categorical_param))

    def set_multi_tol(self):
        ''' Sets the value of Entry with multiplier model tolerance
            according to a given value
            if this value is valid (non-negative float). If the given value
            is invalid, a warning is displayed.
        '''
        tol_str = self.params.get_parameter_value('MULTIPLIER_MODEL_TOLERANCE')
        try:
            tol = float(tol_str)
            if (tol < 0):
                self._show_multi_tol_warning(tol_str)
                self.multi_tol_strvar.set('0')
            else:
                self.multi_tol_strvar.set(tol_str)
        except ValueError:
            self._show_multi_tol_warning(tol_str)
            self.multi_tol_strvar.set('0')

    def _show_multi_tol_warning(self, tol_str):
        ''' Displays a warning saying that a value of a multiplier model
            tolerance is invalid.

            Args:
                tol_str (str): value of the multiplier model tolerance.
        '''
        showwarning('Warning', 'Value: <{0}> is not valid as a multiplier'
                    ' model tolerance'.
                    format(tol_str))

    def on_multi_tol_change(self, *args):
        ''' Updates parameter MULTIPLIER_MODEL_TOLERANCE in the parameter
            object when the user
            modifies the content of the Entry widget that stores
            multiplier model tolerance.

            Args:
                *args: are provided by the StringVar trace method and are
                    ignored in this method.
        '''
        # this parameter will be validated before run
        tol_str = self.multi_tol_strvar.get()
        self.params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', tol_str)

    def on_check_box_click(self, var, name):
        ''' Updates parameter specified by the Checkbutton in the parameter
            object when the user clicks on the Checkbutton.

            Args:
                var (IntVar): IntVar of the Checkbutton.
                name (str): name of the parameter that is the key in options
                    dictionary.
        '''
        if var.get() == 1:
            self.params.update_parameter(name, 'yes')
        else:
            self.params.update_parameter(name, '')
