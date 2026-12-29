''' This module contains TextForWeights class which is a text widget
    used for displaying and editing weight restrictions.

    Attributes:
        TEXT_WIDTH_VAL (int): width of Text widget.
        TEXT_HEIGHT_VAL (int): heigth of Text widget.
'''

import re

from tkinter import Text, NONE, N, W, E, S, HORIZONTAL, END
from tkinter import StringVar, LEFT
from tkinter.ttk import Frame, Label, Scrollbar

from pyDEA.core.utils.weight_restrictions import check_restriction

TEXT_WIDTH_VAL = 50
TEXT_HEIGHT_VAL = 10

# a line of the editor can have several restrictions, separated by semicolons
# as in the parameters. A parameters file cannot hold a \r, which pasted text
# can contain
_SEPARATORS = re.compile('([;\r])')


def _restrictions_in(text):
    ''' Returns the weight restrictions in a text, in the order written.
    '''
    return [part.strip() for line in text.split('\n')
            for part in _SEPARATORS.split(line)[::2] if part.strip()]


def _changed_line(line, change):
    ''' Changes the weight restrictions in a line, and nothing else in it.

        Args:
            line (str): the line.
            change (function): returns the new text of a restriction, None
                if it must be removed.

        Returns:
            str: the new line, None if all its restrictions were removed.
    '''
    parts = _SEPARATORS.split(line) + ['']
    changed = ''
    for part, separator in zip(parts[::2], parts[1::2]):
        text = part.strip()
        if text:
            new_text = change(text)
            if new_text is None:
                continue
            part = part.replace(text, new_text, 1)
        changed += part + separator
    if _restrictions_in(line) and not _restrictions_in(changed):
        return None
    return changed


class TextForWeights(Frame):
    ''' Implements text widget used for displaying and editing weight
        restrictions.

        Attributes:
            parent (Tk object): parent of this widget.
            weight_name (str): text describing type of weight restrictions,
                e.g. absolute, virtual, etc.
            examples (str): string with an example of usage of this
                type of weight restrictions, e.g. I1 <= 2.
            current_categories (list of str): list of current categories.
            params (Parameters): parameters.
            param_name (str): parameter name that corresponds to this type
                of weight restrictions, e.g. ABS_WEIGHT_RESTRICTIONS.
            text (Text): text widget used for displaying weight restrictions.
            error_tag_exists (bool): if set to True, means that there are
                invalid weight restrictions, False otherwise.
            errors_strvar (StringVar): is used for storing and displaying
                error messages for invalid weight restrictions.
            is_price_ratio (bool): if True price ratio constraints are 
                expected to be entered, if False other constraint types are 
                expected to be entered. Defaults to False.
            get_headings (function): returns the headings of all columns of
                the data. By default there are none apart from
                current_categories.
            written_text (str): the text when it was last the same as the
                parameters: what the program wrote in the text widget, or
                read from it. None if the text widget was emptied and the
                parameters must follow.

        Args:
            parent (Tk object): parent of this widget.
            weight_name (str): text describing type of weight restrictions,
                e.g. absolute, virtual, etc.
            examples (str): string with an example of usage of this
                type of weight restrictions, e.g. I1 <= 2.
            current_categories (list of str): list of current categories.
            params (Parameters): parameters.
            param_name (str): parameter name that corresponds to this type
                of weight restrictions, e.g. ABS_WEIGHT_RESTRICTIONS.
            is_price_ratio (bool): if True price ratio constraints are 
                expected to be entered, if False other constraint types are 
                expected to be entered. Defaults to False.
    '''
    def __init__(self, parent, weight_name, examples,
                 current_categories, params, param_name,
                 is_price_ratio_constraint = False, *args, **kw):
        Frame.__init__(self, parent, *args, **kw)
        self.parent = parent
        self.examples = examples
        self.current_categories = current_categories
        self.params = params
        self.param_name = param_name
        self.text = None
        self.error_tag_exists = False
        self.errors_strvar = StringVar()
        self.weight_name = weight_name
        self.is_price_ratio_constraint = is_price_ratio_constraint
        self.get_headings = list
        self.written_text = ''
        self.create_widgets(weight_name)

    def create_widgets(self, weight_name):
        ''' Creates all widgets.
        '''
        constraints_lbl = Label(
            self, text='Enter {0} weight restrictions:'.format(
                weight_name))
        constraints_lbl.grid(padx=10, pady=2, sticky=N+W)
        examples_lbl = Label(self, text='e.g. {0}'.format(self.examples))
        examples_lbl.grid(row=1, column=0, padx=10, pady=5, sticky=N+W)

        errors_lbl = Label(self, textvariable=self.errors_strvar, 
                           foreground='red', anchor=W, justify=LEFT, 
                           wraplength=80)
        errors_lbl.grid(row=2, column=2, sticky=N+W, padx=5, pady=5)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        xscrollbar = Scrollbar(self, orient=HORIZONTAL)
        xscrollbar.grid(row=3, column=0, sticky=E+W)

        yscrollbar = Scrollbar(self)
        yscrollbar.grid(row=2, column=1, sticky=N+S)

        self.text = Text(self, wrap=NONE, width=TEXT_WIDTH_VAL,
                         height=TEXT_HEIGHT_VAL,
                         xscrollcommand=xscrollbar.set,
                         yscrollcommand=yscrollbar.set)

        self.text.grid(row=2, column=0, sticky=N+S+E+W)

        xscrollbar.config(command=self.text.xview)
        yscrollbar.config(command=self.text.yview)

    def get_text(self):
        ''' Returns the text of the text widget.
        '''
        return self.text.get('1.0', 'end-1c')

    def delete_weights(self):
        ''' Removes all weight restrictions.
        '''
        self.text.delete(1.0, END)
        self.remove_marks()

    def remove_marks(self):
        ''' Removes the marks of the lines that cannot be used, and the
            reasons next to them.
        '''
        self.text.tag_remove('error', '1.0', END)
        self.error_tag_exists = False
        self.errors_strvar.set('')

    def show_lines(self, lines):
        ''' Replaces the text by lines that are already in the parameters.

            Args:
                lines (list of str): the lines.
        '''
        self.delete_weights()
        for line in lines:
            self.insert_weight(line)
        self.written_text = self.get_text()

    def store_lines(self):
        ''' Copies the lines into the parameters, in the order typed, if the
            user changed the text. Otherwise the parameters stay as they are,
            because they can have restrictions that are not shown.
        '''
        text = self.get_text()
        if text != self.written_text:
            self._store(_restrictions_in(text))
            self.written_text = text

    def _store(self, restrictions):
        ''' Writes weight restrictions into the parameters.
        '''
        self.params.update_parameter(self.param_name, '; '.join(restrictions))

    def follow_parameters(self, change):
        ''' Shows the weight restrictions in the parameters after some of
            them were changed there. Everything else in the text stays, such
            as empty lines. store_lines() must be called before the change.

            Args:
                change (function): returns the new text of a restriction,
                    None if it was removed.
        '''
        restrictions = self.params.get_list_of_parameters(self.param_name)
        self._store(restrictions)
        text = self.get_text()
        lines = [_changed_line(line, change) for line in text.split('\n')]
        new_text = '\n'.join(line for line in lines if line is not None)
        if _restrictions_in(new_text) != restrictions:
            # the text did not show all restrictions
            self.show_lines(restrictions)
        elif new_text != text:
            self.show_lines(new_text.removesuffix('\n').split('\n')
                            if new_text else [])

    def insert_weight(self, weight):
        ''' Add a given weight restriction in the end of the
            text widget.

            Args:
                weight (str): string that describes a given weight
                    restriction.
        '''
        self.text.insert(END, weight + '\n')

    def validate_weights(self):
        ''' Stores all lines in the parameters if the user changed them, and
            checks them, see store_lines() and check_lines().

            Returns:
                bool: True if there are weight restrictions, also if they
                    cannot be used, False otherwise.
        '''
        self.store_lines()
        return self.check_lines()

    def _names_and_chosen(self):
        ''' Returns the names of all columns of the data, and those that
            weight restrictions can use.
        '''
        names = self.current_categories + self.get_headings()
        inputs = self.params.get_set_of_parameters('INPUT_CATEGORIES')
        outputs = self.params.get_set_of_parameters('OUTPUT_CATEGORIES')
        # until there are both, a run asks for them first, so no line is
        # marked because its category is not chosen
        return names, inputs | outputs if inputs and outputs else names

    def find_problems(self):
        ''' Checks the weight restrictions in the parameters.

            Returns:
                list of tuple of str, str: each restriction that cannot be
                    used, with the reason.
        '''
        names, chosen = self._names_and_chosen()
        problems = [(text, check_restriction(text, self.param_name, names,
                                             chosen))
                    for text in self.params.get_list_of_parameters(
                        self.param_name)]
        return [(text, problem) for text, problem in problems if problem]

    def check_lines(self, numbers=None):
        ''' Checks all weight restrictions, marks the lines that cannot be
            used and says why. The parameters do not change.

            Args:
                numbers (set of int, optional): numbers of the only lines
                    that are checked. Defaults to all lines.

            Returns:
                bool: True if there are weight restrictions, also if they
                    cannot be used, False otherwise.
        '''
        self.text.config(foreground='black')
        self.remove_marks()
        errors = []
        names, chosen = self._names_and_chosen()
        for count, line in enumerate(self.get_text().split('\n'), 1):
            restrictions = _restrictions_in(line)
            if restrictions:
                checked = numbers is None or count in numbers
                problems = [check_restriction(text, self.param_name, names,
                                              chosen)
                            for text in restrictions if checked]
                problems = [problem for problem in problems if problem]
                if problems:
                    self.text.tag_add('error', '%d.0' % count,
                                      '%d.end' % count)
                    self.error_tag_exists = True
                    errors.append('* ' + ' '.join(problems) + '\n')
                else:
                    errors.append('\n')

        if self.error_tag_exists:
            self.text.tag_config('error', foreground='red')
            self.errors_strvar.set(self.get_all_errors(errors))
        return bool(errors)

    def check_marked_lines(self):
        ''' Checks again the lines that carry a mark, see check_lines().
            Other lines are not marked, as they can be half typed.

            Returns:
                bool: see check_lines().
        '''
        ranges = self.text.tag_ranges('error')
        numbers = set()
        for start, end in zip(ranges[::2], ranges[1::2]):
            last = self.text.index('{0} - 1c'.format(end))
            numbers.update(range(int(str(start).split('.')[0]),
                                 int(last.split('.')[0]) + 1))
        return self.check_lines(numbers)

    def get_all_errors(self, error_list):
        ''' Returns given list of errors as one string.

            Args:
                error_list (list of str): list of strings to concatenate.

            Returns:
                str: concatenated string.
        '''
        if len(error_list) == 0:
            return ''
        return ''.join(error_list)
