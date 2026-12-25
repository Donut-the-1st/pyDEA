''' This module contains class WeightFrame that is used as a tab in
    parameters frame to edit and display weights.
'''
from tkinter.ttk import Button, Frame, LabelFrame
from tkinter import N, W, S, E

from pyDEA.core.data_processing.parameters import renamed_value
from pyDEA.core.gui_modules.text_for_weights_gui import TextForWeights
from pyDEA.core.gui_modules.scrollable_frame_gui import VerticalScrolledFrame


class WeightFrame(Frame):
    ''' This class represents weights editor. It allows to display, modify
        and validate weights.

        Attributes:
            parent (Tk object): parent of this widget.
            current_categories (list of str): list of current categories,
                this list is not modified by this class.
            params (Parameters): Parameters object with all parameter values.

                Note:
                    This class changes values in Parameters object only if
                    the user changed the text, see store_typed_lines().

            weights_status_str (StringVar): StringVar object that is used
                to show an error if it occurred after validating weights.
            abs_weights (TextForWeights): text widget for displaying and editing
                absolute weight restrictions.
            virtual_weights (TextForWeights): text widget for displaying and
                editing virtual weight restrictions.
            price_ratio_weights (TextForWeights): text widget for displaying and
                editing price-ratio weight restrictions.

        Args:
            parent (Tk object): parent of this widget.
            current_categories (list of str): list of current categories,
                this list is not modified by this class.
            params (Parameters): Parameters object with all parameter values
            weights_status_str (StringVar): StringVar object that is used to
                show an error if it occurred after validating weights.
            get_headings (function, optional): returns the headings of all
                columns of the data, also of those that cannot be used and
                are not in current_categories.
    '''

    def __init__(self, parent, current_categories, params, weights_status_str,
                 *args, get_headings=None, **kw):
        super().__init__(parent, *args, **kw)
        self.parent = parent
        self.current_categories = current_categories
        self.params = params
        self.weights_status_str = weights_status_str
        self.abs_weights = None
        self.virtual_weights = None
        self.price_ratio_weights = None
        self.create_widgets()
        for text_widget in self._text_widgets():
            text_widget.get_headings = get_headings or list

    def _text_widgets(self):
        ''' Returns the text widgets of all types of weight restrictions.
        '''
        return (self.abs_weights, self.virtual_weights,
                self.price_ratio_weights)

    def create_widgets(self):
        ''' Creates all widgets.
        '''
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        validate_btn = Button(self, text='Validate weight restrictions',
                              command=self.on_validate_weights)
        validate_btn.grid(row=0, column=0, padx=10, pady=5, sticky=N+W)

        panel = LabelFrame(self, text='Weight restrictions')
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        panel.grid(row=1, column=0,
                   padx=5, pady=5, sticky=E+W+S+N)

        weight_tab_main = VerticalScrolledFrame(panel)
        weight_tab_main.grid(row=0, column=0, sticky=E+W+S+N)
        weights_tab = weight_tab_main.interior

        self.abs_weights = TextForWeights(weights_tab, 'absolute',
                                          'Input1 <= 0.02',
                                          self.current_categories, self.params,
                                          'ABS_WEIGHT_RESTRICTIONS')
        self.abs_weights.grid(row=0, column=0, padx=10, pady=5, sticky=N+W)
        self.virtual_weights = TextForWeights(weights_tab, 'virtual',
                                              'Input1 >= 0.34',
                                              self.current_categories,
                                              self.params,
                                              'VIRTUAL_WEIGHT_RESTRICTIONS')
        self.virtual_weights.grid(row=1, column=0, padx=10, pady=5, sticky=N+W)
        self.price_ratio_weights = TextForWeights(weights_tab, 'price ratio',
                                                  'Input1/Input2 <= 5',
                                                  self.current_categories,
                                                  self.params,
                                                  'PRICE_RATIO_RESTRICTIONS',
                                                  True)
        self.price_ratio_weights.grid(row=2, column=0, padx=10, pady=5,
                                      sticky=N+W)

    def add_weights(self):
        ''' Shows all weight restrictions stored in params in the
            appropriate text widgets, in the order written, and marks those
            that cannot be used.
        '''
        self.remove_all_weights()
        self._add_given_weights(self.abs_weights, 'ABS_WEIGHT_RESTRICTIONS')
        self._add_given_weights(self.virtual_weights,
                                'VIRTUAL_WEIGHT_RESTRICTIONS')
        self._add_given_weights(self.price_ratio_weights,
                                'PRICE_RATIO_RESTRICTIONS')
        self.check_lines()

    def describe_problems(self):
        ''' Returns a message for each weight restriction in the parameters
            that cannot be used.

            Returns:
                list of str: the messages.
        '''
        messages = []
        for text_widget in self._text_widgets():
            for text, problem in text_widget.find_problems():
                # not all reasons end with a full stop
                messages.append(
                    "The weight restriction <{0}> can't be used: {1}. Run "
                    'stops until it is corrected or deleted.'.format(
                        text, problem.removesuffix('.')))
        return messages

    def _add_given_weights(self, text_widget, weights_name):
        ''' Adds given weight restrictions to a given text widget.

            Args:
                text_widget (TextForWeights): text widget where weight
                    restrictions will be added.
                weights_name (str): name of the parameter that stores weight
                    restrictions in params.

            Example:
                If currently parameters contain absolute weight
                restrictions "I1 >= 0.1", then we can add this constraint to the
                text widget as follows:
                >>> self._add_given_weights(self.abs_weights,
                    'ABS_WEIGHT_RESTRICTIONS')
        '''
        weights = self.params.get_list_of_parameters(weights_name)
        text_widget.show_lines(weights)
        if weights:
            self.parent.change_weight_tab_name('Weights editor*')

    def remove_all_weights(self):
        ''' Removes all weight restrictions from all text widgets.

            Note:
                Parameters object is not affected by this. All weight
                restrictions will still be there. Parameters are updated
                by the next store_typed_lines().
        '''
        self.parent.change_weight_tab_name('Weights editor')
        self.weights_status_str.set('')
        for text_widget in self._text_widgets():
            text_widget.delete_weights()
            text_widget.written_text = None

    def store_typed_lines(self):
        ''' Copies the lines of each text widget that the user changed into
            the parameters, also lines that cannot be used.
        '''
        for text_widget in self._text_widgets():
            text_widget.store_lines()

    def follow_new_names(self, new_names, left_out, names):
        ''' Shows the weight restrictions in the parameters after categories
            were renamed there, and marks the lines that cannot be used.
            store_typed_lines() must be called before the renaming.

            Args:
                new_names (dict of str to str): new name of each category
                    that changes, by its previous name.
                left_out (dict of str to set of str): weight restrictions
                    that were removed from the parameters, by parameter.
                names (collection of str): names of all columns of the data
                    before the renaming.
        '''
        for text_widget in self._text_widgets():
            def change(text, param_name=text_widget.param_name):
                if text in left_out.get(param_name, ()):
                    return None
                return renamed_value(param_name, text, new_names, names)
            text_widget.follow_parameters(change)
        self.check_lines()

    def on_validate_weights(self):
        ''' Stores the weight restrictions of all text widgets in the
            parameters, and displays an error if some cannot be used.

            Note:
                Parameters object is modified by this method.
        '''
        self.store_typed_lines()
        self.check_lines()

    def check_lines(self, marked_only=False):
        ''' Marks the lines that cannot be used in all text widgets, and
            displays an error if there are any.

            Args:
                marked_only (bool, optional): True to check only the lines
                    that carry a mark. Defaults to False.
        '''
        weights_present = [text_widget.check_marked_lines() if marked_only
                           else text_widget.check_lines()
                           for text_widget in self._text_widgets()]
        if any(text_widget.error_tag_exists
               for text_widget in self._text_widgets()):
            self.weights_status_str.set(
                "Some of the weight restrictions can't be used. Run stops "
                'until they are corrected or deleted. For details, see the '
                'Weights editor tab.')
        else:
            self.weights_status_str.set('')
        if any(weights_present):
            self.parent.change_weight_tab_name('Weights editor*')
        else:
            self.parent.change_weight_tab_name('Weights editor')
