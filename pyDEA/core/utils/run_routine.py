''' This module contains classes responsible for solving a given
    data instance either through terminal or GUI.
'''
import datetime
import os

from tkinter.messagebox import showerror, showwarning
from tkinter import StringVar

from pyDEA.core.data_processing.read_data import (
    category_text, code_missing_values, has_gap_and_only_zeros,
    describe_bad_cells,
    describe_blank_headings, describe_left_out_dmus, describe_missing_values,
    describe_name_problems, describe_title, find_data_error, is_bad_value,
    is_blank_row, leave_out_missing_values, without_blank_headings)
from pyDEA.core.utils.dea_utils import (MISSING_DUMMY_VALUES,
                                       parse_missing_values)
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, read_data_table)
from pyDEA.core.data_processing.read_data import convert_to_dictionary
from pyDEA.core.utils.dea_utils import create_params_str, auto_name_if_needed
from pyDEA.core.utils.dea_utils import get_logger, ZERO_TOLERANCE
from pyDEA.core.utils.dea_utils import describe_run_error
from pyDEA.core.utils.dea_utils import (RTS_CRS, RTS_VRS,
                                       parse_returns_to_scale)
from pyDEA.core.utils.weight_restrictions import (
    describe_restriction_problems)
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
from pyDEA.core.data_processing.file_format import detect_file_format, XLSX
import pyDEA.core.utils.model_builder as model_builder
import pyDEA.core.utils.model_factory as model_factory
from pyDEA.core.models.model_progress_bar_decorator import ProgressBarDecorator
from pyDEA.core.models.peel_the_onion import peel_the_onion_method
from pyDEA.core.data_processing.solution_text_writer import TxtWriter


class RunMethodBase(object):
    ''' This class is an abstract base class for other classes used
        for executing solution routine - create data instance,
        solve LPs, post-process solutions.
    '''
    def run(self, params):
        ''' Executes solution routine - create data instance,
            solve LPs, post-process solutions.

            Args:
                params (Parameters): parameters of a given problem instance
        '''
        logger = get_logger()
        logger.info('Started solving given DEA model(s).')
        logger.info('Parameters: %s', params.get_all_params_as_string())
        try:
            # parameters name categories by their text, also a number in
            # the header of an xlsx file
            categories = [category_text(category)
                          for category in self.get_categories()]
            # before the values: a dictionary by name would merge the DMUs,
            # and a value that is not a number cannot be read. Before the
            # weight restrictions too, which name the columns.
            problem = (self._find_name_problems() or
                       self.find_chosen_column_problem() or
                       self._find_categorical_problem(params) or
                       self._find_bad_cells(params))
            if problem is None:
                coefficients, has_same_dmus = self.get_coefficients()
                # MUST be called before the parameters are used, because it
                # might update them
                self.validate_weights_if_needed()
                problem = self._find_restriction_problems(params,
                                                          categories)
        except Exception as excinfo:
            # for example a text cell in the data file
            logger.exception('Cannot read the data')
            self.show_error(describe_run_error(excinfo))
            return
        if problem is not None:
            self.show_error(problem)
            return
        result = self._handle_missing_values(params, categories,
                                             coefficients)
        if result is None:
            return
        categories, coefficients, left_out_dmus, missing_values = result
        data_error = find_data_error(categories, coefficients)

        if has_same_dmus:
            self.show_error('Some DMUs have the same name')
        else:
            if data_error is None:
                try:
                    model_input = construct_input_data_instance(categories,
                                                                coefficients)
                    model_input.left_out_dmus = left_out_dmus
                    for dmu, category in missing_values:
                        model_input.mark_missing(dmu, category)

                    models, all_params = model_builder.build_models(params,
                                                                    model_input)
                    rts_models = []
                    rts_param_strs = []
                    if needs_standard_models_for_rts(params):
                        rts_models, rts_param_strs = (
                            build_standard_models_for_rts(params, model_input))

                    self.init_before_run(len(models) + len(rts_models),
                                         coefficients)

                    solutions = []

                    failed_peel_runs = []
                    # peels that stopped only because DMUs have no valid
                    # score: every LP of these runs has an optimal solution
                    invalid_score_peel_runs = []
                    param_strs = []
                    # one entry per entry of solutions: the peel the onion
                    # ranks for a first phase solution, None for a second
                    # phase solution
                    all_ranks = []
                    call_peel_the_onion = params.get_parameter_value(
                        'PEEL_THE_ONION')
                    run_date = datetime.datetime.today()
                    start_time = datetime.datetime.now()
                    for count, model_obj in enumerate(models):
                        model = self.decorate_model(model_obj)
                        str_to_write = create_params_str(all_params[count])

                        if call_peel_the_onion:
                            # the tier and within-tier models are not
                            # decorated: init_before_run sizes the progress
                            # bar for one solve of each model, and how many
                            # times these are solved depends on the number
                            # of tiers. Without super efficiency and two
                            # phase an undecorated copy of the model peels
                            # the tiers after the first.
                            tier_model = build_tier_model(all_params[count],
                                                          model_input)
                            copies_model = tier_model is None
                            if copies_model:
                                tier_model = model_factory.create_model(
                                    all_params[count], model_input)
                            within_tier_model = (
                                build_within_tier_super_efficiency_model(
                                    all_params[count], model_input))
                            model_solution, ranks, peel_state = (
                                peel_the_onion_method(
                                    model, tier_model, within_tier_model,
                                    tier_model_copies_model=copies_model))
                            all_ranks.append(ranks)
                            if getattr(ranks, 'stopped_on_invalid_scores_only',
                                       False):
                                invalid_score_peel_runs.append(str_to_write)
                            elif not peel_state:
                                failed_peel_runs.append(str_to_write)
                        else:
                            model_solution = model.run()

                        param_strs.append(str_to_write)
                        solutions.append(model_solution)
                        try:
                            solutions.append(model.second_solution)
                            param_strs.append(str_to_write + ' second phase')
                            if call_peel_the_onion:
                                all_ranks.append(None)
                        except AttributeError:
                            pass

                    if rts_models:
                        # standard models, solved only for returns-to-scale
                        # classification; their solutions are not written
                        rts_solutions = [self.decorate_model(rts_model).run()
                                         for rts_model in rts_models]
                        assign_returns_to_scale(
                            classify_returns_to_scale(rts_param_strs,
                                                      rts_solutions),
                            param_strs, solutions)
                    elif (has_crs_and_vrs(params) and
                            model_factory.get_model_type(params)
                            != model_factory.MODEL_TYPE_SBM):
                        # SBM runs get no returns-to-scale labels: the
                        # lambda-sum test belongs to radial projections;
                        # radial CRS and VRS runs give the labels
                        derive_returns_to_scale_classification(param_strs,
                                                               solutions)

                    end_time = datetime.datetime.now()
                    diff = end_time - start_time
                    total_seconds = diff.total_seconds()
                    self.post_process_solutions(solutions, params, param_strs,
                                                all_ranks, run_date,
                                                total_seconds)

                    peel_errors = []
                    if failed_peel_runs:
                        peel_errors.append(
                            'Peel the onion stopped early because an LP has '
                            'no optimal solution in: ' +
                            '; '.join(failed_peel_runs))
                    if invalid_score_peel_runs:
                        peel_errors.append(
                            'Peel the onion stopped early because the weight '
                            'restrictions are inconsistent with the data '
                            '(a DMU has no valid score) in: ' +
                            '; '.join(invalid_score_peel_runs))
                    if peel_errors:
                        self.show_error('\n'.join(peel_errors))
                    else:
                        self.show_success()
                except Exception as excinfo:
                    self.show_error(describe_run_error(excinfo))
                else:
                    logger.info('Given DEA model(s) successfully solved.')
            else:
                self.show_error('Some of the input data is not correct: '
                                '{0}'.format(data_error))

    def _find_name_problems(self):
        ''' Describes the DMUs without a name and the repeated names (see
            describe_name_problems), None if there are none.
        '''
        rows = self.get_data_rows()
        # without row numbers the DMUs are numbered in the order of the data
        row_numbers = self.get_row_numbers() or range(1, len(rows) + 1)
        dmus = [(row[0], number) for row, number in zip(rows, row_numbers)
                if not is_blank_row(row)]
        return describe_name_problems([name for name, _ in dmus],
                                      [number for _, number in dmus])

    def _find_categorical_problem(self, params):
        ''' Describes a categorical variable that is also an input or output,
            None if there is none.
        '''
        categorical = params.get_parameter_value('CATEGORICAL_CATEGORY').strip()
        if categorical not in (
                params.get_set_of_parameters('INPUT_CATEGORIES') |
                params.get_set_of_parameters('OUTPUT_CATEGORIES')):
            return None
        return ("Category <{0}> can't be the categorical variable, because it "
                'is also an input or output.'.format(categorical))

    def _find_bad_cells(self, params):
        ''' Describes the values that cannot be used in the categories the
            model uses (see describe_bad_cells), None if there are none.
        '''
        return describe_bad_cells(self.get_headings(), self.get_data_rows(),
                                  _used_categories(params))

    def _find_restriction_problems(self, params, categories):
        ''' Describes the weight restrictions that cannot be used (see
            describe_restriction_problems), None if there are none, or if no
            input or no output is chosen: that must be said first, and
            building the models does it.

            Args:
                params (Parameters): parameters.
                categories (list of str): the categories, used if a child
                    class doesn't define the headings.
        '''
        if not (params.get_set_of_parameters('INPUT_CATEGORIES') and
                params.get_set_of_parameters('OUTPUT_CATEGORIES')):
            return None
        return describe_restriction_problems(
            params, self.get_all_headings() or categories)

    def _handle_missing_values(self, params, categories, coefficients):
        ''' Applies parameter MISSING_VALUES to the data: DMUs with a
            missing value in a used category are left out (see
            leave_out_missing_values), or the missing values are coded by
            dummy values (see code_missing_values). Shows a warning that
            names them, or an error.

            Args:
                params (Parameters): parameters.
                categories (list of str): list of categories.
                coefficients (dict of str to list of double or None):
                    dictionary that maps DMU name to a list with
                    coefficients, None for a missing value.

            Returns:
                tuple of list of str, dict of str to list of double, list
                of tuple of str, list of str, list of tuple of str, str:
                    categories, coefficients, DMUs left out with their
                    missing categories, and (DMU, category) pairs coded by
                    dummy values; None if an error was shown.
        '''
        logger = get_logger()
        inputs = params.get_set_of_parameters('INPUT_CATEGORIES')
        outputs = params.get_set_of_parameters('OUTPUT_CATEGORIES')
        categorical = params.get_categorical_set()
        used_categories = _used_categories(params)
        non_discretionary = params.get_set_of_parameters(
            'NON_DISCRETIONARY_CATEGORIES')
        # DMUs with a gap and only zeros, by the side these are on
        only_zeros = {'input': [], 'output': []}
        try:
            mode = parse_missing_values(
                params.get_parameter_value('MISSING_VALUES'))
            if mode == MISSING_DUMMY_VALUES:
                for dmu, values in coefficients.items():
                    for name, side in (('input', inputs),
                                       ('output', outputs)):
                        if has_gap_and_only_zeros(categories, values, side,
                                                  non_discretionary):
                            only_zeros[name].append(dmu)
                            break
                categories, coefficients, missing_values, left_out_dmus = (
                    code_missing_values(
                        categories, coefficients, inputs, outputs,
                        categorical | params.get_set_of_parameters(
                            'WEAKLY_DISPOSAL_CATEGORIES'),
                        non_discretionary))
            else:
                categories, coefficients, left_out_dmus = (
                    leave_out_missing_values(categories, coefficients,
                                             used_categories))
                missing_values = []
        except ValueError as excinfo:
            logger.error(str(excinfo))
            self.show_error(str(excinfo))
            return None
        if left_out_dmus:
            if not coefficients:
                self.show_error('Every DMU has a missing value for a '
                                'category the model uses: {0}'.format(
                                    describe_left_out_dmus(left_out_dmus)))
                return None
            if mode == MISSING_DUMMY_VALUES:
                kind = 'discretionary ' if non_discretionary else ''
                reason = ('no value for any {0}input or for any {0}'
                          'output'.format(kind))
            else:
                reason = 'missing values'
            groups = [('of ' + reason,
                       [item for item in left_out_dmus
                        if not any(item[0] in dmus
                                   for dmus in only_zeros.values())])]
            for name, dmus in only_zeros.items():
                groups.append((
                    'an {0} has no value and every other {1}{0} is 0'.format(
                        name, 'discretionary ' if non_discretionary else ''),
                    [item for item in left_out_dmus if item[0] in dmus]))
            for because, dmus in groups:
                if dmus:
                    message = '{0} DMU(s) left out because {1}: {2}'.format(
                        len(dmus), because, describe_left_out_dmus(dmus))
                    logger.warning(message)
                    self.show_warning(message)
        if missing_values:
            message = ('{0} missing value(s) replaced by dummy values, '
                       'which the models leave out (Kuosmanen 2009): '
                       '{1}'.format(
                           len(missing_values), describe_missing_values(
                               missing_values)))
            logger.warning(message)
            self.show_warning(message)
        return categories, coefficients, left_out_dmus, missing_values

    def get_categories(self):
        ''' Returns current categories.

            Returns:
                (list of str): list of current categories
        '''
        raise NotImplementedError()

    def get_coefficients(self):
        ''' Returns problem data coefficients.

            Returns:
                (dict of str to list of double): dictionary that maps
                    DMU code to the list of coefficients. Coefficients
                    must appear in the same order as categories.
        '''
        raise NotImplementedError()

    def get_data_rows(self):
        ''' Returns the data as rows, to check the DMU names. Can be
            redefined by child classes; by default there are no rows and
            only get_coefficients reports repeated names.

            Returns:
                list of list: one list per row: the DMU name, then the values
                    of the columns that have a heading.
        '''
        return []

    def get_headings(self):
        ''' Returns the category of each column of values of get_data_rows,
            to check the values. Can be redefined by child classes; by
            default there are none, and get_coefficients reports the values
            that are not numbers.

            Returns:
                list of str: the categories, '' for a column that cannot be
                    used.
        '''
        return []

    def get_all_headings(self):
        ''' Returns the headings of all columns of values, also of those that
            cannot be used, to check the weight restrictions. Can be
            redefined by child classes if get_headings leaves some out.

            Returns:
                list of str: the headings.
        '''
        return self.get_headings()

    def find_chosen_column_problem(self):
        ''' Describes the chosen columns that cannot be used because of
            their headings. Can be redefined by child classes; only a window
            has chosen columns apart from their names.

            Returns:
                str: description of the problems, or None.
        '''
        return None

    def get_row_numbers(self):
        ''' Returns the row number of each row of get_data_rows, as the user
            sees it. Can be redefined by child classes.

            Returns:
                list of int: row numbers, or None if the data has none.
        '''
        return None

    def show_error(self, message):
        ''' Displays error message.

            Args:
                message (str): error message
        '''
        raise NotImplementedError()

    def show_warning(self, message):
        ''' Displays a warning; the run goes on.

            Args:
                message (str): warning message
        '''
        raise NotImplementedError()

    def validate_weights_if_needed(self):
        ''' Validates weight restrictions if they are present.
            This method might update parameters, hence,
            it MUST be called before they are used.
        '''
        raise NotImplementedError()

    def init_before_run(self, nb_models, coefficients):
        ''' Initialises appropriate data structures before solving LPs,
            implementation depends on a concrete class.

            Args:
                nb_models (int): number of models, can take values 1, 2 or 4.
                coefficients (dict of str to list of float): dictionary
                    that maps DMU code to the list of coefficients
        '''
        raise NotImplementedError()

    def decorate_model(self, model_obj):
        ''' This method is called after a model has been created,
            implementation depends on a concrete class.

            Args:
                model_obj (ModelBase or any of its derivatives):
                    model

            Returns:
                (ModelBase or any of its derivatives): decorated model
        '''
        raise NotImplementedError()

    def post_process_solutions(self, solutions, params, param_strs, all_ranks,
                               run_date, total_seconds):
        ''' Post-processes solutions,
            implementation depends on a concrete class.

            Args:
                solutions (list of Solution): list of obtained solutions.
                params (Parameter): parameters.
                param_strs (list of str): list of strings that describe
                    each model.
                all_ranks (list of dict of str to double):
                    list that contains dictionaries that map DMU code
                    to peel the onion rank.
                run_date (datetime): date and time when the problem was solved.
                total_seconds (float): time (in seconds) needed to solve
                    the problem.
        '''
        raise NotImplementedError()

    def show_success(self):
        ''' By default does not do anything, but can be redefined
            by child classes to show a message that the execution was successful.
        '''
        pass


class RunMethodTerminal(RunMethodBase):
    ''' This class implements running routing from terminal.

        Attributes:
            params (Parameters): parameters.
            sheet_name_usr (str): sheet name from which input data must be read.
            output_dir (str): path to directory where solution must be stored.
            output_format (str): file extension for solution files.
            data (list of str): list where the first element is DMU name, all
                other elements are coefficients.
            row_numbers (list of int): row of the file of each DMU, None
                before the data is read.
            has_errors (bool): True once an error has been shown.

        Args:
            params (Parameters): parameters.
            sheet_name_usr (str): sheet name from which input data must be read.
            output_format (str): file extension for solution files.
            output_dir (str, optional): path to directory where solution must
                be stored. If not given, solution will be stored to current
                directory.
    '''
    def __init__(self, params, sheet_name_usr, output_format, output_dir=''):
        self.params = params
        self.sheet_name_usr = sheet_name_usr
        self.output_dir = output_dir
        self.output_format = output_format
        self.data = []
        self.row_numbers = None
        self.has_errors = False
        self._unused_bad_categories = set()

    def get_categories(self):
        ''' See base class.
        '''
        table = read_data_table(
            self.params.get_parameter_value('DATA_FILE'),
            self.sheet_name_usr)
        if table.title_guess is not None:
            # stops the run before anything is said about the table below
            raise ValueError(describe_title(table.title_guess,
                                            in_window=False))
        self.data = table.rows
        self.row_numbers = table.row_numbers
        self._categories = table.categories
        for message in describe_blank_headings(table, in_window=False):
            get_logger().warning(message)
            self.show_warning(message)
        # a column the model does not use must not stop the run: it is left
        # out if it has a value that cannot be used
        used_categories = _used_categories(self.params)
        rows = self.get_data_rows()
        self._unused_bad_categories = {
            heading for column, heading in enumerate(self.get_headings(),
                                                     start=1)
            if heading not in used_categories and any(
                column < len(row) and is_bad_value(row[column])
                for row in rows)}
        # a column without a heading is not used
        return [category for category in table.categories if category != ''
                and category_text(category) not in self._unused_bad_categories]

    def get_coefficients(self):
        ''' See base class.
        '''
        headings = self.get_headings()
        return convert_to_dictionary(
            [row for row in self.get_data_rows() if not is_blank_row(row)],
            lambda count: headings[count] not in self._unused_bad_categories,
            categories=headings, allow_missing=True)

    def get_data_rows(self):
        ''' See base class.
        '''
        return without_blank_headings(self.data, self._categories)

    def get_headings(self):
        ''' See base class.
        '''
        return [category_text(category) for category in self._categories
                if category != '']

    def get_row_numbers(self):
        ''' See base class. These are the rows of the file.
        '''
        return self.row_numbers

    def show_error(self, message):
        ''' See base class.
        '''
        self.has_errors = True
        logger = get_logger()
        logger.error(message)
        print(message)

    def show_warning(self, message):
        ''' See base class.
        '''
        print('Warning: ' + message)

    def validate_weights_if_needed(self):
        ''' See base class.
        '''
        pass

    def init_before_run(self, nb_models, coefficients):
        ''' See base class.
        '''
        pass

    def decorate_model(self, model_obj):
        ''' See base class.
        '''
        return model_obj

    def show_success(self):
        ''' Displays success message on screen.
        '''
        print('*************************************')
        print('Successfully solved given DEA models.')

    def post_process_solutions(self, solutions, params, param_strs, all_ranks,
                               run_date, total_seconds):
        ''' See base class.
        '''
        output_file = auto_name_if_needed(self.params, self.output_format,
                                          self.output_dir, claim=True)
        if output_file:
            categorical = self.params.get_parameter_value(
                'CATEGORICAL_CATEGORY')
            if not categorical.strip():
                categorical = None
            # a name with no extension is written in the requested format
            try:
                file_format = detect_file_format(output_file,
                                                 self.output_format)
            except ValueError:
                raise ValueError('File {0} has unsupported output format'.format
                                 (output_file))
            if file_format == XLSX:
                work_book = XlsxWorkbook()
            else:
                work_book = TxtWriter(os.path.splitext(output_file)[0])
            writer = FileWriter(self.params, work_book, run_date, total_seconds,
                               ranks=all_ranks, categorical=categorical)
            try:
                for count, sol in enumerate(solutions):
                    writer.write_data(sol, param_strs[count])
                work_book.save(output_file)
            except ValueError:
                # the solution is written to csv files instead: remove the
                # empty file that claimed an automatic xlsx name
                _remove_if_empty(output_file)
                work_book = TxtWriter(os.path.splitext(output_file)[0])
                writer = FileWriter(self.params, work_book, run_date,
                                   total_seconds, ranks=all_ranks,
                                   categorical=categorical)
                for count, sol in enumerate(solutions):
                    writer.write_data(sol, param_strs[count])
                work_book.save(output_file)


def _remove_if_empty(file_name):
    ''' Removes a given file if it exists and is empty.
    '''
    if os.path.isfile(file_name) and os.path.getsize(file_name) == 0:
        os.remove(file_name)


class RunMethodGUI(RunMethodBase):
    ''' This class implements running routing from GUI.

        Attributes:
            frame (Tk Frame): main GUI frame.
            current_dmu (StringVar): StringVar object that tracks when
                when DMU changes during solution process.
            increment (double): progress bar increment.

        Args:
            frame (Tk Frame): main GUI frame.
    '''
    def __init__(self, frame):
        self.frame = frame
        self.current_dmu = None
        self.increment = 0

    def get_categories(self):
        ''' See base class.
        '''
        return self.frame.construct_categories()

    def get_coefficients(self):
        ''' See base class.
        '''
        return self.frame.data_frame.data_tab.read_coefficients()

    def get_data_rows(self):
        ''' See base class.
        '''
        return self.frame.data_frame.data_tab.table.headed_rows()

    def get_headings(self):
        ''' See base class.
        '''
        return self.frame.data_frame.data_tab.table.named_headings()

    def get_all_headings(self):
        ''' See base class.
        '''
        return self.frame.data_frame.data_tab.table.all_headings()

    def find_chosen_column_problem(self):
        ''' See base class.
        '''
        return self.frame.data_frame.data_tab.table.find_heading_problem()

    def get_row_numbers(self):
        ''' See base class. These are the rows of the table, the headings
            being row 1: rows can have been added or removed since the data
            was loaded.
        '''
        return list(range(2, len(self.get_data_rows()) + 2))

    def show_error(self, message):
        ''' See base class.
        '''
        logger = get_logger()
        logger.error(message)
        showerror('Error', message)

    def show_warning(self, message):
        ''' See base class.
        '''
        showwarning('Warning', message)

    def validate_weights_if_needed(self):
        ''' See base class.
        '''
        self.frame.params_frame.weight_tab.on_validate_weights()

    def init_before_run(self, nb_models, coefficients):
        ''' See base class.
        '''
        current_dmu = StringVar()
        current_dmu.trace_add('write', self.frame.on_dmu_change)
        self.current_dmu = current_dmu
        self.increment = 100 / (len(coefficients) * nb_models)
        self.frame.progress_bar['value'] = 0

    def decorate_model(self, model_obj):
        ''' See base class.
        '''
        model = ProgressBarDecorator(model_obj, self.current_dmu)
        self.frame.increment = self.increment
        return model

    def post_process_solutions(self, solutions, params, param_strs, all_ranks,
                               run_date, total_seconds):
        ''' See base class.
        '''
        categorical = params.get_parameter_value('CATEGORICAL_CATEGORY')
        if not categorical.strip():
            categorical = None

        data_file = self.frame.data_frame.data_tab.get_data_file_name()
        self.frame.data_frame.solution_tab.update_data_file_name(data_file)
        if '*' not in data_file:
            params.update_parameter('DATA_FILE', data_file)

        self.frame.progress_bar['value'] = 100
        self.frame.data_frame.select(1)

        self.frame.data_frame.solution_tab.show_solution(solutions, params,
                                                         param_strs,
                                                         run_date,
                                                         total_seconds,
                                                         ranks=all_ranks,
                                                         categorical=
                                                         categorical)
                                                         

RTS_ORIENTATIONS = ('input orientation', 'output orientation')


def _used_categories(params):
    ''' Returns the categories the model uses: the inputs, the outputs and
        the categorical category.
    '''
    return (params.get_set_of_parameters('INPUT_CATEGORIES') |
            params.get_set_of_parameters('OUTPUT_CATEGORIES') |
            params.get_categorical_set())


def has_crs_and_vrs(params):
    ''' Returns True if both CRS and VRS models are solved, which is
        needed for returns-to-scale classification.

        Args:
            params (Parameters): parameters.

        Returns:
            bool: True if RETURN_TO_SCALE includes CRS and VRS.
    '''
    rts_values = parse_returns_to_scale(
        params.get_parameter_value('RETURN_TO_SCALE'))
    return RTS_CRS in rts_values and RTS_VRS in rts_values


def needs_standard_models_for_rts(params):
    ''' Returns True if returns-to-scale classification must be computed
        from separately solved standard models. This is the case when
        RETURN_TO_SCALE includes CRS and VRS and super efficiency is used:
        in a super
        efficiency LP the evaluated DMU is removed from its own reference
        set, so its scores and lambda variables describe a different
        frontier and must not be used for classification.

        Args:
            params (Parameters): parameters.

        Returns:
            bool: True if standard models must be solved for
                classification.
    '''
    return (has_crs_and_vrs(params) and
            bool(params.get_parameter_value('USE_SUPER_EFFICIENCY')))


def build_tier_model(params, model_input):
    ''' Creates the standard model that decides peel the onion tiers.
        Tier membership is radial efficiency in the standard model, so
        super efficiency and two phase do not change it: super efficiency
        removes a DMU from its own reference set (under VRS its LP can be
        infeasible for efficient DMUs), and the second phase does not
        change the efficiency score. All other parameters are kept.

        Args:
            params (Parameters): parameters of one model (one returns to
                scale and one orientation).
            model_input (InputData): data instance, shared with the model
                that is peeled.

        Returns:
            ModelBase or None: the standard model, or None if neither
                super efficiency nor two phase is used, in which case the
                peeled model decides tiers itself.
    '''
    if not (params.get_parameter_value('USE_SUPER_EFFICIENCY') or
            params.get_parameter_value('MAXIMIZE_SLACKS')):
        return None
    tier_params = Parameters()
    tier_params.copy_all_params(params)
    tier_params.update_parameter('USE_SUPER_EFFICIENCY', '')
    tier_params.update_parameter('MAXIMIZE_SLACKS', '')
    return model_factory.create_model(tier_params, model_input)


def build_within_tier_super_efficiency_model(params, model_input):
    ''' Creates the super efficiency model used to compute the super
        efficiency of each peel the onion tier against the DMUs still in
        play when that tier is peeled. Two phase is switched off, because
        only efficiency scores are needed. All other parameters are kept.

        Args:
            params (Parameters): parameters of one model (one returns to
                scale and one orientation).
            model_input (InputData): data instance, shared with the model
                that is peeled.

        Returns:
            ModelBase or None: the super efficiency model, or None if
                super efficiency is not used.
    '''
    if not params.get_parameter_value('USE_SUPER_EFFICIENCY'):
        return None
    super_efficiency_params = Parameters()
    super_efficiency_params.copy_all_params(params)
    super_efficiency_params.update_parameter('MAXIMIZE_SLACKS', '')
    return model_factory.create_model(super_efficiency_params, model_input)


def build_standard_models_for_rts(params, model_input):
    ''' Creates the standard (not super efficiency) CRS and VRS models
        that are used only for returns-to-scale classification. All other
        parameters, such as orientation, weight restrictions and
        categorical category, are kept. Maximisation of slacks is switched
        off, because classification uses the first phase solution only.

        Args:
            params (Parameters): parameters.
            model_input (InputData): data instance.

        Returns:
            tuple of list of ModelBase, list of str: models and strings
                that describe each model.
    '''
    rts_params = Parameters()
    rts_params.copy_all_params(params)
    rts_params.update_parameter('USE_SUPER_EFFICIENCY', '')
    rts_params.update_parameter('MAXIMIZE_SLACKS', '')
    # NIRS and NDRS models are not used for classification
    rts_params.update_parameter('RETURN_TO_SCALE',
                                '{0};{1}'.format(RTS_CRS, RTS_VRS))
    models, all_params = model_builder.build_models(rts_params, model_input)
    return models, [create_params_str(model_params)
                    for model_params in all_params]


def derive_returns_to_scale_classification(param_strs, solutions):
    ''' Classifies returns to scale of the DMUs from the given CRS and
        VRS solutions and stores the classification in these solutions
        (see classify_returns_to_scale and assign_returns_to_scale).

        Args:
            param_strs (list of str): list of strings that describe
                    each model.
            solutions (list of Solution): list of obtained solutions.
    '''
    assign_returns_to_scale(classify_returns_to_scale(param_strs, solutions),
                            param_strs, solutions)


def assign_returns_to_scale(classification, param_strs, solutions):
    ''' Stores returns-to-scale classification in the CRS and VRS
        solutions of the corresponding orientation. Solutions of the
        second phase of maximisation of slacks get no classification.

        Args:
            classification (dict of str to dict of str to str): dictionary
                that maps orientation ("input orientation" or "output
                orientation") to a dictionary that maps DMU code to its
                classification, as returned by classify_returns_to_scale.
            param_strs (list of str): list of strings that describe
                    each model.
            solutions (list of Solution): list of solutions.
    '''
    for orientation, rts_classification in classification.items():
        for count, param_str in enumerate(param_strs):
            if param_str in (orientation + ', CRS', orientation + ', VRS'):
                solutions[count].return_to_scale = rts_classification


def classify_returns_to_scale(param_strs, solutions):
    ''' Returns the DMUs' returns-to-scale classification. Note that for
        a given orientation (input or output), the returns-to-scale of a
        DMU is the same for both the CRS and the VRS models. The given
        solutions must come from standard models: the classification
        refers to the frontier formed by all DMUs, so solutions of super
        efficiency models must not be used. See the following algorithm
        for more detail::

            For a DMUo
                If CRSeff of DMUo  = VRSeff of DMUo (within numerical tolerance),
                classify DMUo as CRS
                Else
                    If sum of DMUo’s CRS lambdas < 1 then classify DMUo as IRS
                    Else classify DMUo as DRS

        DMUs without an efficiency score in the CRS or the VRS solution
        (e.g. LP not solved because of zero data) get no classification.

        Args:
            param_strs (list of str): list of strings that describe
                    each model.
            solutions (list of Solution): list of obtained solutions.

        Returns:
            dict of str to dict of str to str: dictionary that maps
                orientation to a dictionary that maps DMU code to its
                classification. Orientations without both a CRS and a VRS
                solution are left out.
    '''
    classification = dict()
    for orientation in RTS_ORIENTATIONS:
        solution_crs = None
        solution_vrs = None
        RTS_classification = dict()

        for count, param_str in enumerate(param_strs):
            if param_str == orientation + ", CRS":
                solution_crs = solutions[count]
            elif param_str == orientation + ", VRS":
                solution_vrs = solutions[count]
        if solution_crs is None or solution_vrs is None:
            # if we cannot find both the crs and vrs model, then continue to
            # the next iteration
            continue

        ordered_dmu_codes = solution_crs._input_data.DMU_codes_in_added_order
        for dmu_code in ordered_dmu_codes:
            # check dmu_code exist in both solutions        
            if solution_crs._input_data.DMU_code_to_user_name[dmu_code] != solution_vrs._input_data.DMU_code_to_user_name[dmu_code]:
                raise Exception("Cannot find DMU" + solution_vrs._input_data.DMU_code_to_user_name[dmu_code] + "in the VRS model")
        
            # A DMU whose LP was not solved (e.g. zero data) has no
            # efficiency score, so it gets no classification.
            if (dmu_code not in solution_crs.efficiency_scores or
                    dmu_code not in solution_vrs.efficiency_scores):
                continue

            if abs(solution_crs.efficiency_scores[dmu_code] -
                   solution_vrs.efficiency_scores[dmu_code]) <= ZERO_TOLERANCE:
                RTS_classification[dmu_code] = 'CRS'
            else: 
                all_lambda_vars = solution_crs.get_lambda_variables(dmu_code)
                sum_of_lambda = 0
                for dmu_key in all_lambda_vars:
                    sum_of_lambda += all_lambda_vars[dmu_key]
                if sum_of_lambda < 1:
                    RTS_classification[dmu_code] = 'IRS'
                else:
                    RTS_classification[dmu_code] = 'DRS'

        classification[orientation] = RTS_classification

    return classification