''' This module contains functions and classes responsible for
    writing solutions into different outputs (files, screen, GUI, etc).

    Warning:
        if new methods for writing output are added, they MUST
        follow the rule: data must be added
        sequentially, row after row, column after column.
'''

from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL, lp_status_text
from itertools import chain
from collections import Counter

from pyDEA.core.utils.dea_utils import ZERO_TOLERANCE
from pyDEA.core.data_processing.read_data import category_text
from pyDEA.core.data_processing.targets_and_slacks import calculate_target
from pyDEA.core.data_processing.targets_and_slacks import calculate_radial_reduction
from pyDEA.core.data_processing.targets_and_slacks import calculate_non_radial_reduction
from pyDEA.core.models.maximize_slacks import UNBOUNDED_SECOND_PHASE_NOTE
from pyDEA.core.utils.progress_recorders import NullProgress

# written in the Classification column of the peers sheet for DMUs that
# have no returns-to-scale classification
RTS_NOT_AVAILABLE = 'n/a'


def _write_dmu_name(work_sheet, row_index, column_index, name):
    ''' Writes a DMU name with the sheet's write_name, which keeps a name
        that is a number free of decimals.

        A sheet need only have a write method (and a name), so a sheet
        without write_name gets the name through write.
    '''
    write_name = getattr(work_sheet, 'write_name', work_sheet.write)
    write_name(row_index, column_index, name)


def _missing_categories_by_dmu(input_data):
    ''' Returns {DMU code: the categories it has no value for, sorted and
        separated by commas} for the DMUs with dummy values (see
        InputData.missing_values).
    '''
    by_dmu = {}
    for dmu_code, category in getattr(input_data, 'missing_values', ()):
        by_dmu.setdefault(dmu_code, []).append(category)
    return {dmu_code: ', '.join(sorted(categories))
            for dmu_code, categories in by_dmu.items()}


class SheetWithParameters(object):
    ''' Writes parameters to a given output.

        Attributes:
            params (Parameters): parameters.
            run_date (datetime): date and time when the problem was solved.
            total_seconds (float): time (in seconds) needed to solve
                the problem.

        Args:
            params (Parameters): parameters.
            run_date (datetime): date and time when the problem was solved.
            total_seconds (float): time (in seconds) needed to solve
                the problem.
    '''
    def __init__(self, params, run_date, total_seconds):
        self.params = params
        self.run_date = run_date
        self.total_seconds = total_seconds

    def create_sheet_parameters(self, work_sheet, solution, start_row_index,
                                params_str):
        ''' Writes parameters to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        work_sheet.name = 'Parameters'

        work_sheet.write(start_row_index, 0, 'Run date and time:')
        work_sheet.write(start_row_index, 1, self.run_date.strftime('%c'))
        work_sheet.write(start_row_index + 1, 0, 'Calculation time:')
        work_sheet.write(start_row_index + 1, 1, '{0} seconds'.format(
            self.total_seconds))
        work_sheet.write(start_row_index + 2, 0, 'Parameter name')
        work_sheet.write(start_row_index + 2, 1, 'Value')
        row_index = start_row_index + 3
        for param_name, param_value in self.params.params.items():
            work_sheet.write(row_index, 0, param_name)
            work_sheet.write(row_index, 1, param_value)
            row_index += 1
        input_data = getattr(solution, '_input_data', None)
        missing_by_dmu = _missing_categories_by_dmu(input_data)
        if missing_by_dmu:
            row_index += 1
            work_sheet.write(row_index, 0, 'Missing values replaced by '
                             'dummy values')
            work_sheet.write(row_index, 1, 'No value for')
            row_index += 1
            for dmu_code in input_data.DMU_codes_in_added_order:
                if dmu_code in missing_by_dmu:
                    _write_dmu_name(
                        work_sheet, row_index, 0,
                        input_data.get_dmu_user_name(dmu_code))
                    work_sheet.write(row_index, 1, missing_by_dmu[dmu_code])
                    row_index += 1
        left_out_dmus = getattr(input_data, 'left_out_dmus', None)
        if left_out_dmus:
            row_index += 1
            work_sheet.write(row_index, 0, 'DMUs left out because of '
                             'missing values')
            work_sheet.write(row_index, 1, 'No value for')
            row_index += 1
            for dmu, missing in left_out_dmus:
                _write_dmu_name(work_sheet, row_index, 0, dmu)
                work_sheet.write(row_index, 1, ', '.join(missing))
                row_index += 1
        return row_index


SUPER_EFFICIENCY_TARGETS_NOTE = (
    'Super efficiency: for a DMU with efficiency above 1, targets and '
    'slacks refer to the frontier of the other DMUs. Non-zero slacks of '
    'such a DMU do not mean that it is weakly efficient.')


class SheetOnionRank(object):
    ''' Writes information about peel the onion solution to a given output.

        Attributes:
            ranks (list of dict of str to double):
                list that contains dictionaries that map DMU code
                to peel the onion rank.

        Args:
            ranks (list of dict of str to double):
                list that contains dictionaries that map DMU code
                to peel the onion rank.
    '''
    def __init__(self, ranks):
        self.ranks = ranks
        self.count = 0

    def create_sheet_onion_rank(self, work_sheet, solution, start_row_index,
                                params_str):
        ''' Writes information about peel the onion solution to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        work_sheet.name = 'OnionRank'
        # ranks has one entry per written solution; it is None for a
        # second phase solution, whose ranks are those of its first phase
        ranks = None
        if self.count < len(self.ranks):
            ranks = self.ranks[self.count]
        self.count += 1
        if ranks is not None:
            work_sheet.write(start_row_index, 0, params_str)
            work_sheet.write(
                start_row_index + 1, 0,
                'Tier / Rank is the run in which DMU became efficient')
            work_sheet.write(start_row_index + 2, 0, 'DMU')
            work_sheet.write(start_row_index + 2, 1, 'Efficiency')
            work_sheet.write(start_row_index + 2, 2, 'Tier / Rank')
            within_tier = getattr(ranks, 'super_efficiency', None)
            if within_tier is not None:
                work_sheet.write(start_row_index + 2, 3,
                                 'Super efficiency within tier')
            ordered_dmu_codes = solution._input_data.DMU_codes_in_added_order
            row_index = start_row_index + 3
            for dmu_code in ordered_dmu_codes:
                _write_dmu_name(
                    work_sheet, row_index, 0,
                    solution._input_data.get_dmu_user_name(dmu_code))
                if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:
                    work_sheet.write(row_index, 1,
                                     solution.get_efficiency_score(dmu_code))
                else:
                    work_sheet.write(
                        row_index, 1,
                        lp_status_text(solution.lp_status[dmu_code]))
                # tiers come from the standard model, so a DMU has a tier
                # even if its LP in this model (e.g. super efficiency under
                # VRS) is infeasible
                work_sheet.write(row_index, 2, ranks[dmu_code])
                if within_tier is not None and dmu_code in within_tier:
                    work_sheet.write(row_index, 3, within_tier[dmu_code])
                row_index += 1
            return row_index
        # nothing written: the next solution starts at the same row
        return start_row_index - 1


class SheetWithCategoricalVar(object):
    ''' Writes various solution information to a given output, and
        adds categorical information if necessary.

        Attributes:
            categorical (str): name of categorical category.
            super_efficiency (bool): True if solutions come from a super
                efficiency model.
            non_discretionary_categories (set of str): non-discretionary
                categories; they get no radial part on the Targets sheet.

        Args:
            categorical (str): name of categorical category.
            super_efficiency (bool, optional): True if solutions come from
                a super efficiency model. Defaults to False.
            non_discretionary_categories (set of str, optional):
                non-discretionary categories. Defaults to None.
    '''
    def __init__(self, categorical=None, super_efficiency=False,
                 non_discretionary_categories=None):
        self.categorical = categorical
        self.super_efficiency = super_efficiency
        self.non_discretionary_categories = set(
            non_discretionary_categories or ())

    def create_sheet_efficiency_scores(self, work_sheet, solution,
                                       start_row_index, params_str):
        ''' Writes efficiency scores to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        work_sheet.name = 'EfficiencyScores'

        work_sheet.write(start_row_index, 0, params_str)
        work_sheet.write(start_row_index + 1, 0, 'DMU')
        work_sheet.write(start_row_index + 1, 1, 'Efficiency')
        missing_column = 2
        if self.categorical is not None:
            work_sheet.write(start_row_index + 1, 2,
                             'Categorical: {0}'.format(self.categorical))
            missing_column = 3
        # a last column only if the run has dummy values
        missing_by_dmu = _missing_categories_by_dmu(solution._input_data)
        if missing_by_dmu:
            work_sheet.write(start_row_index + 1, missing_column,
                             'Missing values')

        ordered_dmu_codes = solution._input_data.DMU_codes_in_added_order
        row_index = 0
        for count, dmu_code in enumerate(ordered_dmu_codes):
            row_index = start_row_index + count + 2
            _write_dmu_name(
                work_sheet, row_index, 0,
                solution._input_data.get_dmu_user_name(dmu_code))
            if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:
                work_sheet.write(
                    row_index, 1, solution.get_efficiency_score(dmu_code))
            else:
                work_sheet.write(
                    row_index, 1, lp_status_text(solution.lp_status[dmu_code]))
            if self.categorical is not None:
                work_sheet.write(
                    row_index, 2,
                    int(solution._input_data.coefficients[
                        dmu_code, self.categorical]))
            if dmu_code in missing_by_dmu:
                work_sheet.write(row_index, missing_column,
                                 'No value for ' + missing_by_dmu[dmu_code])
        return row_index

    def create_sheet_input_output_data_base(self, work_sheet, solution,
                                            get_multiplier,
                                            sheet_name, start_row_index,
                                            params_str):
        ''' Writes input and output weights or weighted data to a given output
            depending on input parameters.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                get_multiplier (func): function that scales weights.
                sheet_name (str): name that will be written into the name
                    attribute of work_sheet.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        work_sheet.name = sheet_name

        work_sheet.write(start_row_index, 0, params_str)
        work_sheet.write(start_row_index + 1, 0, 'DMU')
        work_sheet.write(start_row_index + 1, 1, 'Efficiency')

        init_column_index = 2
        if self.categorical is not None:
            work_sheet.write(start_row_index + 1, 2,
                             'Categorical: {0}'.format(self.categorical))
            init_column_index = 3

        categories = []
        categories.extend(solution._input_data.input_categories)
        categories.extend(solution._input_data.output_categories)

        column_index = init_column_index
        for category in categories:
            work_sheet.write(start_row_index + 1, column_index, category)
            column_index += 1

        try:
            solution.vrs_duals
        except AttributeError:
            pass
        else:
            # VRS, NIRS or NDRS: the dual of the constraint on the sum of
            # lambda variables
            work_sheet.write(start_row_index + 1,
                             init_column_index + len(categories),
                             solution.rts_label)

        row_index = start_row_index + 2
        ordered_dmu_codes = solution._input_data.DMU_codes_in_added_order
        for dmu_code in ordered_dmu_codes:
            dmu_name = solution._input_data.get_dmu_user_name(dmu_code)
            _write_dmu_name(work_sheet, row_index, 0, dmu_name)

            if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:
                work_sheet.write(
                    row_index, 1, solution.get_efficiency_score(dmu_code))

            if self.categorical is not None:
                work_sheet.write(
                    row_index, 2,
                    int(solution._input_data.coefficients[
                        dmu_code, self.categorical]))

            if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:

                column_index = init_column_index
                for input_category in solution._input_data.input_categories:
                    if solution._input_data.is_missing(dmu_code,
                                                       input_category):
                        # the weight of a dummy value has no meaning (see
                        # models.missing_inputs)
                        value = MISSING_VALUE_TEXT
                    else:
                        value = (get_multiplier(solution, dmu_code,
                                                input_category) *
                                 solution.get_input_dual(dmu_code,
                                                         input_category))
                    work_sheet.write(row_index, column_index, value)
                    column_index += 1

                for output_category in solution._input_data.output_categories:
                    if solution._input_data.is_missing(dmu_code,
                                                       output_category):
                        value = MISSING_VALUE_TEXT
                    else:
                        value = (get_multiplier(solution, dmu_code,
                                                output_category) *
                                 solution.get_output_dual(dmu_code,
                                                          output_category))
                    work_sheet.write(row_index, column_index, value)
                    column_index += 1

                try:
                    vrs_dual = solution.get_VRS_dual(dmu_code)
                    work_sheet.write(row_index, column_index, vrs_dual)
                except AttributeError:
                    pass
            else:
                work_sheet.write(
                    row_index, 1, lp_status_text(solution.lp_status[dmu_code]))

            row_index += 1
        return row_index

    @staticmethod
    def _get_const_multiplier(solution, dmu_code, category):
        ''' Helper method that is used for writing input and output data
            to a given output.

            Args:
                solution (Solution): solution.
                dmu_code (str): DMU code.
                category (str): category name.

            Returns:
                int: always returns 1 since we don't need to scale weights.
        '''
        return 1

    def create_sheet_input_output_data(self, work_sheet, solution,
                                       start_row_index, params_str):
        ''' Writes input and output weights to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        return self.create_sheet_input_output_data_base(
            work_sheet, solution,
            self._get_const_multiplier, 'InputOutputWeights',
            start_row_index, params_str)

    @staticmethod
    def _get_data_multiplier(solution, dmu_code, category):
        ''' Helper method that is used for writing weighted data
            to a given output.

            Args:
                solution (Solution): solution.
                dmu_code (str): DMU code.
                category (str): category name.

            Returns:
                int: a scale value to scale weights.
        '''
        return solution._input_data.coefficients[dmu_code, category]

    def create_sheet_weighted_data(self, work_sheet, solution,
                                   start_row_index, params_str):
        ''' Writes weighted data to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        return self.create_sheet_input_output_data_base(
            work_sheet, solution,
            self._get_data_multiplier, 'WeightedData',
            start_row_index, params_str)

    def create_sheet_targets(self, work_sheet, solution, start_row_index,
                             params_str):
        ''' Writes targets to a given output.

            Args:
                work_sheet: object that has name attribute and implements
                    write method, it actually writes data to some output
                    (like file, screen, etc.).
                solution (Solution): solution.
                start_row_index (int): initial row index (usually used to append
                    data to existing output).
                params_str (str): string that is usually written in the first
                    row.

            Returns:
                int: index of the last row where data were written plus 1.
        '''
        work_sheet.name = 'Targets'

        work_sheet.write(start_row_index, 0, params_str)
        if self.super_efficiency:
            start_row_index += 1
            work_sheet.write(start_row_index, 0, SUPER_EFFICIENCY_TARGETS_NOTE)
        is_sbm = solution.model_type == 'SBM'
        # zero values left out of the averages of SBM (Tone's rule), and a
        # second phase without a solution; other warnings are only logged
        for dmu_code in solution._input_data.DMU_codes_in_added_order:
            for warning in solution.get_numerical_warnings(dmu_code):
                if is_sbm or warning == UNBOUNDED_SECOND_PHASE_NOTE:
                    start_row_index += 1
                    work_sheet.write(start_row_index, 0, '{0}: {1}'.format(
                        category_text(solution._input_data.get_dmu_user_name(
                            dmu_code)),
                        warning))
        work_sheet.write(start_row_index + 1, 0, 'DMU')
        work_sheet.write(start_row_index + 1, 1, 'Category')
        work_sheet.write(start_row_index + 1, 2, 'Original')
        work_sheet.write(start_row_index + 1, 3, 'Target')
        work_sheet.write(start_row_index + 1, 4, 'Radial')
        work_sheet.write(start_row_index + 1, 5, 'Non-radial')
        if self.categorical is not None:
            work_sheet.write(
                start_row_index + 1, 6,
                'Categorical: {0}'.format(self.categorical))

        ordered_dmu_codes = solution._input_data.DMU_codes_in_added_order
        row_index = start_row_index + 2
        for dmu_code in ordered_dmu_codes:
            _write_dmu_name(
                work_sheet, row_index, 0,
                solution._input_data.get_dmu_user_name(dmu_code))

            if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:

                once = True
                all_lambda_vars = solution.get_lambda_variables(dmu_code)
                for category in chain(solution._input_data.input_categories,
                                      solution._input_data.output_categories):
                    work_sheet.write(row_index, 1, category)
                    if _has_missing_value(solution._input_data, category,
                                          [dmu_code] + list(all_lambda_vars)):
                        # a dummy value stands for the value of this DMU or
                        # of a peer: the target is not known
                        work_sheet.write(row_index, 2, MISSING_VALUE_TEXT if
                                         solution._input_data.is_missing(
                                             dmu_code, category) else
                                         solution._input_data.coefficients[
                                             dmu_code, category])
                        for column in (3, 4, 5):
                            work_sheet.write(row_index, column,
                                             MISSING_VALUE_TEXT)
                        once = self._write_categorical_and_score(
                            work_sheet, solution, dmu_code, row_index, once)
                        row_index += 1
                        continue
                    original = solution._input_data.coefficients[
                        dmu_code, category]
                    work_sheet.write(row_index, 2, original)

                    target = calculate_target(category, all_lambda_vars,
                                              solution._input_data.coefficients)
                    if is_sbm:
                        # SBM has no radial part: the whole gap is slack
                        radial_reduction = 0
                    else:
                        radial_reduction = calculate_radial_reduction(
                            dmu_code, category, solution._input_data,
                            solution.get_efficiency_score(dmu_code),
                            solution.orientation,
                            self.non_discretionary_categories)
                    non_radial_reduction = calculate_non_radial_reduction(
                        target, radial_reduction, original)
                    if abs(non_radial_reduction) < ZERO_TOLERANCE:
                            non_radial_reduction = 0

                    work_sheet.write(row_index, 3, target)
                    work_sheet.write(row_index, 4, radial_reduction)
                    work_sheet.write(row_index, 5, non_radial_reduction)

                    once = self._write_categorical_and_score(
                        work_sheet, solution, dmu_code, row_index, once)
                    row_index += 1
            else:
                work_sheet.write(
                    row_index, 1, lp_status_text(solution.lp_status[dmu_code]))

            row_index += 2
        return row_index

    def _write_categorical_and_score(self, work_sheet, solution, dmu_code,
                                     row_index, once):
        ''' Writes the categorical value and the efficiency score of a DMU
            next to its first target row (see create_sheet_targets).

            Returns:
                bool: False, the new value of once, if they were written
                    now; once otherwise.
        '''
        if not once:
            return once
        if self.categorical is not None:
            work_sheet.write(
                row_index, 6,
                int(solution._input_data.coefficients[
                    dmu_code, self.categorical]))
        work_sheet.write(row_index + 1, 0,
                         solution.get_efficiency_score(dmu_code))
        return False


# written in the Targets sheet in place of a value that is missing, and of
# a target that depends on a missing value (see code_missing_values)
MISSING_VALUE_TEXT = 'missing'


def _has_missing_value(input_data, category, dmu_codes):
    ''' Returns True if one of the given DMUs has no value for a given
        category (a dummy value stands for it, see InputData.is_missing).
    '''
    return any(input_data.is_missing(dmu_code, category)
               for dmu_code in dmu_codes)


class FileWriter(object):
    ''' This class is responsible for writing solution information
        into a given output.

        Attributes:
            params (Parameters): parameters.
            writer: object that contains several objects that
                have name attribute and implement
                write method, it actually writes data to some output
                (like file, screen, etc.).
            ranks (list of dict of str to double):
                list that contains dictionaries that map DMU code
                to peel the onion rank.
            categorical (str): name of categorical category.
            run_date (datetime): date and time when the problem was solved.
            total_seconds (float): time (in seconds) needed to solve
                the problem.
            params_sheet (SheetWithParameters): object that writes
                parameters to a given output.
            worksheets (list of func): list of functions that will be called
                to write solution information to a given output.
            start_rows (list of int): list of start row indexes for each
                element in worksheets.
            existing_sheets (list of func): contains None references in the
                beginning, but after at least one call to write_data method
                contains a copy of worksheets. It is necessary for appending
                data to the same output.
            print_params (bool): if set to true parameters are written to
                a given output. It ensures that we don't write parameters more
                than once if we should append information to the same output.

        Args:
            params (Parameters): parameters.
            writer: object that contains several objects that
                have name attribute and implement
                write method, it actually writes data to some output
                (like file, screen, etc.).
            run_date (datetime): date and time when the problem was solved.
            total_seconds (float): time (in seconds) needed to solve
                the problem.
            worksheets (list of func, optional): list of functions that will
                be called to write solution information to a given output.
                Defaults to None.
            ranks (list of dict of str to double, optional):
                list that contains dictionaries that map DMU code
                to peel the onion rank. Defaults to None.
            categorical (str, optional): name of categorical category.
                Defaults to None.
    '''
    def __init__(self, params, writer, run_date, total_seconds,
                 worksheets=None, ranks=None, categorical=None):
        self.params = params
        self.writer = writer
        self.ranks = ranks
        self.categorical = categorical
        self.run_date = run_date
        self.total_seconds = total_seconds
        self.params_sheet = None
        if worksheets is not None:
            self.worksheets = worksheets
        else:
            self.worksheets = self.get_default_worksheets()
        self.start_rows = [0]*len(self.worksheets)
        self.existing_sheets = [None]*len(self.worksheets)
        self.print_params = True

    def get_default_worksheets(self):
        ''' Returns a default list of functions that will
            be called to write solution information to a given output.

            Returns:
                list of func: list of functions.
        '''
        sheet_with_categorical_var = SheetWithCategoricalVar(
            self.categorical,
            bool(self.params.get_parameter_value('USE_SUPER_EFFICIENCY')),
            self.params.get_set_of_parameters(
                'NON_DISCRETIONARY_CATEGORIES'))
        worksheets = [
            sheet_with_categorical_var.create_sheet_efficiency_scores,
            create_sheet_peers, create_sheet_peer_count,
            sheet_with_categorical_var.create_sheet_input_output_data,
            sheet_with_categorical_var.create_sheet_weighted_data,
            sheet_with_categorical_var.create_sheet_targets]
        if self.params.get_parameter_value('MODEL_TYPE').strip() == 'SBM':
            # the SBM score is 1 - sum(v * x) + sum(u * y), not weighted
            # outputs over weighted inputs, so weighted data would mislead;
            # the weights are still written on InputOutputWeights
            worksheets.remove(
                sheet_with_categorical_var.create_sheet_weighted_data)
        if self.ranks:
            onion_rank_sheet = SheetOnionRank(self.ranks)
            worksheets.append(onion_rank_sheet.create_sheet_onion_rank)

        self.params_sheet = SheetWithParameters(
            self.params, self.run_date,
            self.total_seconds).create_sheet_parameters
        return worksheets

    def write_data(self, solution, params_str='',
                   progress_recorder=NullProgress()):
        ''' Writes given solution to a given output.

            Args:
                solution (Solution): solution.
                params_str (str, optional): string that is usually written in
                    the first row. Defaults to empty string.
                progress_recorder (NullProgress, optional): object that
                    shows progress with writing solution to a given output.
                    Defaults to NullProgress.
        '''
        for count, worksheet in enumerate(self.worksheets):
            if self.existing_sheets[count] is None:
                work_sheet = self.writer.add_sheet(
                    'Sheet_{count}'.format(count=count))
                self.existing_sheets[count] = work_sheet
            else:
                work_sheet = self.existing_sheets[count]
            self.start_rows[count] = (worksheet(work_sheet, solution,
                                      self.start_rows[count],
                                      params_str) + 1)
            progress_recorder.increment_step()

        # parameters are printed only once to file
        if self.print_params:
            work_sheet = self.writer.add_sheet(
                'Sheet_{count}'.format(count=count + 1))
            self.params_sheet(work_sheet, solution, 0, '')
            progress_recorder.increment_step()
        self.print_params = False


def _calculate_frontier_classification(sum_of_lambda_values):
    ''' Returns string that describes frontier classification. If
        sum_of_lambda_values is > 1, then classification is DRS.
        If sum_of_lambda_values is < 1, then
        classification is IRS. If sum_of_lambda_values == 1,
        then classification is CRS.

        Args:
            sum_of_lambda_values (double): sum of lambda variables
                values.

        Returns:
            str: frontier classification.
    '''
    if sum_of_lambda_values > 1:
        return 'DRS'
    elif sum_of_lambda_values < 1:
        return 'IRS'
    else:
        return 'CRS'


def create_sheet_peers(work_sheet, solution, start_row_index, params_str):
    ''' Writes peers to a given output.

        Args:
            work_sheet: object that has name attribute and implements
                write method, it actually writes data to some output
                (like file, screen, etc.).
            solution (Solution): solution.
            start_row_index (int): initial row index (usually used to append
                data to existing output).
            params_str (str): string that is usually written in the first
                row.

        Returns:
            int: index of the last row where data were written plus 1.
    '''
    work_sheet.name = 'Peers'

    work_sheet.write(start_row_index, 0, params_str)
    work_sheet.write(start_row_index + 1, 0, 'DMU')
    work_sheet.write(start_row_index + 1, 2, 'Peer')
    work_sheet.write(start_row_index + 1, 3, 'Lambda')
    write_classification = False
    if bool(solution.return_to_scale):
        work_sheet.write(start_row_index + 1, 4, 'Classification')
        write_classification = True
        
    ordered_dmu_codes = solution._input_data.DMU_codes_in_added_order
    row_index = start_row_index + 2
    for dmu_code in ordered_dmu_codes:
        _write_dmu_name(
            work_sheet, row_index, 0,
            solution._input_data.get_dmu_user_name(dmu_code))
        if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL:
            lambda_vars = solution.get_lambda_variables(dmu_code)
#            sum_of_lambda_values = 0
            once = True
#            for dmu, lambda_value in lambda_vars.items():
#                if lambda_value:
#                    sum_of_lambda_values += lambda_value
            
            for dmu, lambda_value in lambda_vars.items():
                if lambda_value:
                    dmu_name = solution._input_data.get_dmu_user_name(dmu)
                    _write_dmu_name(work_sheet, row_index, 2, dmu_name)
                    work_sheet.write(row_index, 3, lambda_value)
                    if write_classification and once:
                        # a DMU can be optimal here but have no
                        # classification, e.g. if its LP in the other
                        # (CRS or VRS) model was not solved
                        work_sheet.write(
                            row_index, 4, solution.return_to_scale.get(
                                dmu_code, RTS_NOT_AVAILABLE)
                            #_calculate_frontier_classification(sum_of_lambda_values)
                                )

                        once = False
                    row_index += 1

        else:
            work_sheet.write(
                row_index, 2, lp_status_text(solution.lp_status[dmu_code]))
        row_index += 1
    return row_index


# written on the PeerCount sheet, followed by the names of the peers
INEFFICIENT_PEERS_NOTE = (
    'These peers score below 1, so they are not examples of best practice: ')
# with super efficiency such a peer can be the best there is: no other DMU
# can take its place
PEERS_WITHOUT_SCORE_NOTE = 'These peers have no score: '


def create_sheet_peer_count(work_sheet, solution, start_row_index, params_str):
    ''' Writes peer counts to a given output.

        Args:
            work_sheet: object that has name attribute and implements
                write method, it actually writes data to some output
                (like file, screen, etc.).
            solution (Solution): solution.
            start_row_index (int): initial row index (usually used to append
                data to existing output).
            params_str (str): string that is usually written in the first
                row.

        Returns:
            int: index of the last row where data were written plus 1.
    '''
    work_sheet.name = 'PeerCount'

    input_data = solution._input_data
    ordered_dmu_codes = input_data.DMU_codes_in_added_order
    # the peers of each DMU that has a solution, and their lambdas
    lambdas = {
        dmu_code: {peer: value for peer, value
                   in solution.get_lambda_variables(dmu_code).items() if value}
        for dmu_code in ordered_dmu_codes
        if solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL}
    nb_peers = Counter(chain.from_iterable(lambdas.values()))
    # an efficient DMU has a column even if it is nobody's peer, and a peer
    # has one even if it is not efficient
    efficient = {dmu_code for dmu_code in lambdas
                 if solution.is_efficient(dmu_code)}
    columns = [dmu_code for dmu_code in ordered_dmu_codes
               if dmu_code in efficient or dmu_code in nb_peers]

    work_sheet.write(start_row_index, 0, params_str)
    inefficient = [dmu_code for dmu_code in columns
                   if dmu_code not in efficient]
    for note, dmu_codes in (
            (INEFFICIENT_PEERS_NOTE,
             [dmu_code for dmu_code in inefficient if dmu_code in lambdas]),
            (PEERS_WITHOUT_SCORE_NOTE,
             [dmu_code for dmu_code in inefficient
              if dmu_code not in lambdas])):
        if dmu_codes:
            start_row_index += 1
            work_sheet.write(start_row_index, 0, note + ', '.join(
                category_text(input_data.get_dmu_user_name(dmu_code))
                for dmu_code in dmu_codes))

    work_sheet.write(start_row_index + 1, 0, 'Peers')
    for column_index, dmu_code in enumerate(columns, 1):
        _write_dmu_name(work_sheet, start_row_index + 1, column_index,
                        input_data.get_dmu_user_name(dmu_code))

    work_sheet.write(start_row_index + 2, 0, 'DMU')
    # continue line by line
    row_index = start_row_index + 3
    for dmu_code in ordered_dmu_codes:
        _write_dmu_name(work_sheet, row_index, 0,
                        input_data.get_dmu_user_name(dmu_code))
        if dmu_code in lambdas:
            for column_index, peer in enumerate(columns, 1):
                work_sheet.write(row_index, column_index,
                                 lambdas[dmu_code].get(peer, '-'))
        else:
            work_sheet.write(
                row_index, 1, lp_status_text(solution.lp_status[dmu_code]))
        row_index += 1
    work_sheet.write(row_index, 0, 'Peer count')
    for column_index, dmu_code in enumerate(columns, 1):
        work_sheet.write(row_index, column_index, nb_peers[dmu_code])
    return row_index

