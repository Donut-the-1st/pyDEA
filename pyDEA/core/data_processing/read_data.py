''' This module contains functions and classes responsible for reading
    input data from xlsx and csv files.
'''

import csv
import datetime
import io
import math
from collections import OrderedDict
from dataclasses import dataclass

from openpyxl.utils import get_column_letter

from pyDEA.core.data_processing.file_format import (
    detect_file_format, load_xlsx_workbook, XLSX)

from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.data_processing.text_files import read_text
from pyDEA.core.utils.dea_utils import is_valid_coeff, NOT_VALID_COEFF

# a longer title or value of a cell is cut short where it is shown
MAX_SHOWN_LENGTH = 80
# more bad cells than this are only counted
MAX_BAD_CELLS_LISTED = 3


@dataclass
class TitleGuess(object):
    ''' A first row that looks like a title, not like headings, see
        find_title.

        Attributes:
            title (str): the title as it is shown, on one line and at most
                MAX_SHOWN_LENGTH characters.
            title_row (int): row of the file, from 1, of the title.
            heading_row (int): row of the file that would be the headings.
            headings (list of str): the cells of that row that have
                something in them.
    '''
    title: str
    title_row: int
    heading_row: int
    headings: list


@dataclass
class DataTable(object):
    ''' The data of a file as a table.

        Attributes:
            categories (list of str): names of the categories, from the
                first non-empty row, '' for a column that has values but no
                heading. Such a column is not used in a run.
            rows (list of list): one list per DMU: its name, then its value
                for each category, '' for an empty cell, also for the cells
                that a row of a csv file that ends early does not have.
            dmu_name (str): heading of the column of DMU names, '' if it has
                none.
            sheet_name (str): name of the sheet the data was read from.
            row_numbers (list of int): row of the file, from 1, of each
                entry of rows.
            column_numbers (list of int): column of the file, from 1, of
                each category.
            title_guess (TitleGuess): set if the first row looks like a
                title above the headings, else None.
    '''
    categories: list
    rows: list
    dmu_name: str
    sheet_name: str
    row_numbers: list
    column_numbers: list
    title_guess: TitleGuess = None


def read_data(file_name, sheet_name=''):
    ''' Reads data from a given file, see read_data_table. Columns without
        a heading are left out.

        Args:
            file_name (str): path to file with input data.
            sheet_name (str, optional): name of the excel sheet
                where data is stored. Defaults to empty string.
                If it is not given, data is read from the first sheet.

        Returns:
            tuple of list of str, list of str, str, str:
                tuple with the following components:

                * list of categories;
                * list where the first element is DMU name, all other
                  elements are coefficients;
                * name of all DMUs if specified;
                * name of sheet where data was read from.

        Raises:
            ValueError: see read_data_table.
    '''
    table = read_data_table(file_name, sheet_name)
    categories = [category for category in table.categories
                  if category != '']
    rows = [row for row in without_blank_headings(table.rows,
                                                  table.categories)
            if not is_blank_row(row)]
    return categories, rows, table.dmu_name, table.sheet_name


def without_blank_headings(rows, headings):
    ''' Returns rows of data with only the values of the columns that have a
        heading: the values a run can use. A row that is then blank (see
        is_blank_row) is not a DMU, so it needs no name.

        Args:
            rows (list of list): per row, the DMU name, then the values.
            headings (list): heading of each column of values, '' if it has
                none.

        Returns:
            list of list: one list per row of rows.
    '''
    return [row[:1] + [value for value, heading in zip(row[1:], headings)
                       if heading != '']
            for row in rows]


def read_data_table(file_name, sheet_name='', heading_row=None):
    ''' Reads a given file as a table of DMUs and categories.

        The first non-empty row has the categories. The DMU names are in the
        column found by find_dmu_col, and the categories are right of it. A
        cell with only spaces is empty. A later row is a DMU if it has a name
        or a value in some column.

        A column right of the names that has no heading, but has a value in a
        row with more than one filled cell, is kept, with '' as its category.
        A cell right of the names that is alone in its row, in a column that
        has no heading and no such value, is a note, and is ignored. Left of
        the names, a cell that is alone in its row, such as a note below the
        table, is taken as the name of a DMU without values, so that a run
        says it was left out.

        Args:
            file_name (str): path to file with input data.
            sheet_name (str, optional): name of the excel sheet
                where data is stored. Defaults to empty string.
                If it is not given, data is read from the first sheet.
            heading_row (int, optional): row of the file, from 1, that has
                the headings; the rows above it are ignored. Defaults to
                None: the first non-empty row has them, and title_guess
                says if it looks like a title.

        Returns:
            DataTable: the data, with its place in the file.

        Raises:
            ValueError: if the file format is not supported. Files with
                no extension are read as xlsx or csv depending on their
                content, see file_format.detect_file_format.

        Note:
            DMUs and categories can be strings or numbers, so returned types
            depend on these types (see category_text).
    '''
    if detect_file_format(file_name) == XLSX:
        reader = XLSXReader()
    else:
        reader = CSVReader()
    reader.open_file(file_name, sheet_name)
    all_rows = reader.get_rows()
    if heading_row is None:
        title_guess = find_title(reader, all_rows)
        first_row = 1
    else:
        title_guess = None
        first_row = heading_row
        all_rows = all_rows[first_row - 1:]
    dmu_col = find_dmu_col(reader, all_rows)
    headings = {}  # column index to category
    data_rows = []  # (row number, row, indexes of its filled cells)
    dmu_name = ''
    header_found = False
    for row_number, row in enumerate(all_rows, start=first_row):
        filled_cols = find_filled_cols(reader, row)
        if not filled_cols:
            continue
        if not header_found:
            header_found = True
            categories, col_indexes = extract_categories(reader, row)
            headings = dict(zip(col_indexes, categories))
            dmu_name = headings.get(dmu_col, '')
            # a heading left of the names, alone in its row as a title is,
            # is not a category: values are only read right of the names
            headings = {col: category for col, category in headings.items()
                        if col > dmu_col}
            continue
        data_rows.append((row_number, row, filled_cols))
    # columns right of the names without a heading that have a value beside
    # other cells
    headings.update({col: '' for _, _, filled_cols in data_rows
                     if len(filled_cols) > 1 for col in filled_cols
                     if col > dmu_col and col not in headings})
    col_indexes = sorted(headings)
    rows = []
    row_numbers = []
    for row_number, row, filled_cols in data_rows:
        first_col = filled_cols[0]
        if (len(filled_cols) == 1 and first_col > dmu_col
                and first_col not in headings):
            continue  # a note beside the table
        # left of the DMU column there can only be a cell that is alone
        # in its row (see find_dmu_col): it is taken as the name
        name_col = min(dmu_col, first_col)
        dmu, values, _ = extract_coefficients(reader, row, col_indexes,
                                              name_col)
        if not is_blank_row([dmu] + values):
            # a csv row can end early
            values += [''] * (len(col_indexes) - len(values))
            rows.append([dmu] + values)
            row_numbers.append(row_number)
    reader.close_file()
    return DataTable([headings[col] for col in col_indexes], rows, dmu_name,
                     reader.get_sheet_name(), row_numbers,
                     [col + 1 for col in col_indexes], title_guess)


def find_title(reader, rows):
    ''' Looks for a title above the headings: the first non-empty row has
        one filled cell, and a later row has at least three. The first row
        below it with at least two filled cells is taken as the headings.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            rows (list of list of values): all rows of the file.

        Returns:
            TitleGuess: the title and the headings below it, or None if the
                first row does not look like a title.
    '''
    filled_rows = [(row_number, row, len(find_filled_cols(reader, row)))
                   for row_number, row in enumerate(rows, start=1)]
    filled_rows = [entry for entry in filled_rows if entry[2]]
    if (not filled_rows or filled_rows[0][2] != 1 or
            all(nb_filled < 3 for _, _, nb_filled in filled_rows)):
        return None
    title_row, title_cells, _ = filled_rows[0]
    heading_row, heading_cells = next(
        (row_number, row) for row_number, row, nb_filled in filled_rows
        if nb_filled > 1)
    title = _shown_text(extract_categories(reader, title_cells)[0][0])
    headings = [category_text(heading) for heading in
                extract_categories(reader, heading_cells)[0]]
    return TitleGuess(title, title_row, heading_row, headings)


def _shown_text(value):
    ''' Returns the value of a cell as it is shown in a message: a date
        without a time of midnight, white space collapsed to single spaces,
        and a long text cut short.
    '''
    if (isinstance(value, datetime.datetime) and
            value.time() == datetime.time()):
        value = value.date()
    text = ' '.join(category_text(value).split())
    if len(text) > MAX_SHOWN_LENGTH:
        text = text[:MAX_SHOWN_LENGTH - 1].rstrip() + '\u2026'
    return text


def describe_title(guess, in_window):
    ''' Describes a first row that looks like a title.

        Args:
            guess (TitleGuess): the title and the headings below it.
            in_window (bool): True to ask if the row below should be used,
                False on the command line, where the file must be changed.

        Returns:
            str: the question or the message.
    '''
    if not in_window:
        return ('Row {0} looks like a title, not headings. Delete it, so that '
                'the headings are in the first row.'.format(guess.title_row))
    return ('Row {0} looks like a title: {1}. Use row {2} as the headings? '
            'Row {2} has: {3}.'.format(guess.title_row, guess.title,
                                       guess.heading_row,
                                       ', '.join(guess.headings)))


def describe_left_out_rows(guess):
    ''' Says which rows were left out when the headings below a title were
        used.

        Args:
            guess (TitleGuess): the title and the headings below it.

        Returns:
            str: the message.
    '''
    last_row = guess.heading_row - 1
    if last_row == guess.title_row:
        return ('Row {0}, above the headings, was left out. Saved data will '
                'not include it.'.format(last_row))
    return ('Rows {0} to {1}, above the headings, were left out. Saved data '
            'will not include them.'.format(guess.title_row, last_row))


def column_letter(number):
    ''' Returns the letter a spreadsheet gives a column: 'A' for 1, 'AA' for
        27.

        Args:
            number (int): column, from 1.
    '''
    return get_column_letter(number)


def describe_blank_headings(table, in_window):
    ''' Describes the columns that have values but no heading.

        Args:
            table (DataTable): the data.
            in_window (bool): True if a heading can be typed, False on the
                command line, where the column is not used.

        Returns:
            list of str: one message for each such column.
    '''
    template = ('Column {0} has values but no heading. Type a heading to '
                'use it.' if in_window else
                'Column {0} has values but no heading, so it was not used.')
    return [template.format(column_letter(number))
            for index, (category, number)
            in enumerate(zip(table.categories, table.column_numbers), start=1)
            if category == '' and any(
                index < len(row) and not is_missing_value(row[index])
                for row in table.rows)]


def fake_fnc(count):
    ''' Helper function that always returns True.
    '''
    return True


def convert_to_dictionary(data, check_value=fake_fnc, categories=None,
                          allow_missing=False):
    ''' Converts given list of data to a dictionary.

        Args:
            data (list of str or double): list where the first element
                is DMU name, all other elements are coefficients.
            check_value (func, optional): function that is called on each
                element of the data list (except the first one) before
                adding the coefficient to a dictionary. Defaults to
                fake_fnc.
            categories (list of str, optional): category of each element
                of the data list (except the first one), used in error
                messages. Defaults to None.
            allow_missing (bool, optional): True to return None for an
                empty value instead of raising ValueError (see
                leave_out_missing_values). Defaults to False.

        Returns:
            tuple of dict of str to list of double, bool:
                tuple with the following values:

                * dictionary that  maps DMU name to a list with coefficients.
                * true if there are the same DMU names, False otherwise.

        Raises:
            ValueError: if a value that is used is not a number, or is
                empty and allow_missing is False; the message names the DMU
                and the category.
    '''
    coefficients = OrderedDict()
    has_same_dmus = False
    for values in data:
        if values[0] in coefficients.keys():
            has_same_dmus = True
        coefficients[values[0]] = [
            None if allow_missing and is_missing_value(val) else
            _to_number(val, values[0], count, categories)
            for count, val in enumerate(values[1:]) if check_value(count)]

    return coefficients, has_same_dmus


def is_missing_value(value):
    ''' Returns True if a data value is missing: None or empty text.
    '''
    return value is None or (isinstance(value, str) and not value.strip())


def is_blank_row(row):
    ''' Returns True if a row of data has no DMU name and no values: it is
        not a DMU.

        Args:
            row (list): DMU name, then values.
    '''
    return all(is_missing_value(value) for value in row)


def describe_name_problems(names, row_numbers):
    ''' Describes the DMUs without a name and the names used more than once.
        Names are compared as text, see category_text.

        Args:
            names (list of str, int or double): name of each DMU.
            row_numbers (list of int): row of each DMU, as the user sees it.

        Returns:
            str: description of the problems, or None if every DMU has its
                own name.
    '''
    unnamed = []
    rows_by_name = OrderedDict()
    for name, row_number in zip(names, row_numbers):
        if is_missing_value(name):
            unnamed.append(row_number)
        else:
            rows_by_name.setdefault(category_text(name), []).append(row_number)
    problems = []
    if unnamed:
        template = ('Row {0} has no DMU name.' if len(unnamed) == 1 else
                    'Rows {0} have no DMU name.')
        problems.append(template.format(_list_row_numbers(unnamed)))
    repeated = ['DMU <{0}> appears more than once, in rows {1}'.format(
        name, _list_row_numbers(rows))
        for name, rows in rows_by_name.items() if len(rows) > 1]
    if repeated:
        if len(repeated) > 3:
            repeated[3:] = ['and {0} more'.format(len(repeated) - 3)]
        problems.append('; '.join(repeated) + '.')
    return ' '.join(problems) or None


def _list_row_numbers(numbers):
    ''' Lists row numbers in words, at most three of them: "5, 9 and 12",
        or "5, 9, 12 and 4 more".
    '''
    shown = [str(number) for number in numbers[:3]]
    if len(numbers) > 3:
        shown.append('{0} more'.format(len(numbers) - 3))
    if len(shown) == 1:
        return shown[0]
    return '{0} and {1}'.format(', '.join(shown[:-1]), shown[-1])


def is_bad_value(value):
    ''' Returns True if a data value cannot be used: it is not missing, and
        it is not a finite number that is zero or more (see is_valid_coeff).
    '''
    return (not is_missing_value(value) and
            is_valid_coeff(value) == NOT_VALID_COEFF)


def describe_bad_cells(categories, rows, used_categories):
    ''' Describes the values that cannot be used (see is_bad_value) in the
        categories the model uses.

        Args:
            categories (list of str): category of each column of values.
            rows (list of list): one list per DMU: its name, then its
                values. A row can end early.
            used_categories (collection of str): categories that the model
                uses (inputs, outputs and the categorical category).

        Returns:
            str: the first MAX_BAD_CELLS_LISTED bad cells, row by row, the
                number of others, and what to do, or None if there is no
                bad cell.
    '''
    cells = [(row[0], category, value) for row in rows
             for category, value in zip(categories, row[1:])
             if category in used_categories and is_bad_value(value)]
    if not cells:
        return None
    sentences = [_describe_bad_cell(*cell)
                 for cell in cells[:MAX_BAD_CELLS_LISTED]]
    others = len(cells) - len(sentences)
    if others:
        sentences.append('There {0} {1} more like this.'.format(
            'is' if others == 1 else 'are', others))
    bad_categories = {category for _, category, _ in cells}
    sentences.append('Correct {0}, or stop using {1}.'.format(
        'it' if len(cells) == 1 else 'them',
        ', '.join(dict.fromkeys(category for category in categories
                                if category in bad_categories))))
    return ' '.join(sentences)


def _describe_bad_cell(dmu, category, value):
    ''' Returns the sentence about one bad cell, see describe_bad_cells.
    '''
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ('DMU <{0}> has <{1}> for category <{2}>, which is not a '
                'number.'.format(category_text(dmu), _shown_text(value),
                                 category))
    # text is shown as it was typed
    shown = _shown_text(value) if isinstance(value, str) else number
    rule = ('Values must not be negative.' if math.isfinite(number)
            else 'Values must be finite numbers.')
    return 'DMU <{0}> has the value {1} for category <{2}>. {3}'.format(
        category_text(dmu), shown, category, rule)


def describe_repeated_heading(column_numbers, name, used_number):
    ''' Says which columns have the heading that parameters name.

        Args:
            column_numbers (list of int): at least two columns, from 1, that
                have the heading.
            name (str): the heading.
            used_number (int): the column that is taken for the name, None if
                none of them can be used.

        Returns:
            str: the message.
    '''
    letters = [column_letter(number) for number in column_numbers]
    message = 'Columns {0} and {1} are {2} called {3}.'.format(
        ', '.join(letters[:-1]), letters[-1],
        'both' if len(letters) == 2 else 'all', name)
    if used_number is not None:
        message += ' Column {0} is used.'.format(column_letter(used_number))
    return message


def describe_chosen_heading(column_number, heading):
    ''' Describes a chosen column that cannot be used because of its
        heading.

        Args:
            column_number (int): column of the data file, from 1 (A), or the
                number the table gave a column added by the user.
            heading (str): the heading, '' if the column has none.

        Returns:
            str: the message.
    '''
    letter = column_letter(column_number)
    if not heading:
        return 'Column {0} is chosen, but it has no heading.'.format(letter)
    return ('Column {0} is chosen, but its heading <{1}> can\'t be '
            'used.'.format(letter, _shown_text(heading)))


def describe_semicolon_heading(column_number):
    ''' Says why a column whose heading has a semicolon cannot be an input or
        output: in the parameters, semicolons separate the names.

        Args:
            column_number (int): see describe_chosen_heading.

        Returns:
            str: the message.
    '''
    return ('Column {0} can\'t be an input or output, because its heading '
            'contains a semicolon.'.format(column_letter(column_number)))


def leave_out_missing_values(categories, coefficients, used_categories):
    ''' Leaves out of the data the DMUs that have a missing value (None,
        see convert_to_dictionary, or no value at the end of a short row)
        for a category the model uses, and the categories it does not use
        that have a missing value.

        Args:
            categories (list of str): list of categories.
            coefficients (dict of str to list of double or None): dictionary
                that maps DMU name to a list with coefficients.
            used_categories (collection of str): categories that the model
                uses (inputs, outputs and the categorical category).

        Returns:
            tuple of list of str, dict of str to list of double, list of
            tuple of str, list of str: the categories and coefficients that
                are left, and the DMUs left out, each with the used
                categories it has no value for, in the order of the data.
    '''
    def is_missing(values, count):
        # a row of the GUI table can be shorter than the header
        return count >= len(values) or values[count] is None

    kept_columns = [
        count for count, category in enumerate(categories)
        if category in used_categories or not any(
            is_missing(values, count) for values in coefficients.values())]
    left_out = []
    kept_coefficients = OrderedDict()
    for dmu, values in coefficients.items():
        missing = [categories[count] for count in kept_columns
                   if is_missing(values, count)]
        if missing:
            left_out.append((dmu, missing))
        else:
            kept_coefficients[dmu] = [values[count] for count in kept_columns]
    return ([categories[count] for count in kept_columns], kept_coefficients,
            left_out)




def has_gap_and_only_zeros(categories, values, side_categories,
                           non_discretionary_categories=()):
    ''' Checks if a DMU has no value for an input, and 0 for every
        discretionary input that it has a value for, or the same for the
        outputs. Nothing is then left to scale, although the DMU may have
        more than 0 of what it lacks. A DMU without a value for any
        discretionary category of the side is not meant here (see
        code_missing_values).

        Args:
            categories (list of str): list of categories.
            values (list of double or None): the DMU's values, None for a
                missing one; the list can be shorter than categories.
            side_categories (collection of str): the input categories, or
                the output categories.
            non_discretionary_categories (collection of str, optional):
                non-discretionary categories.

        Returns:
            bool: True if the DMU has a gap and only zeros on this side.
    '''
    side = {category: values[count] if count < len(values) else None
            for count, category in enumerate(categories)
            if category in side_categories}
    known = [value for category, value in side.items()
             if category not in non_discretionary_categories and
             value is not None]
    return (None in side.values() and bool(known) and
            all(value == 0 for value in known))


def code_missing_values(categories, coefficients, input_categories,
                        output_categories, excluded_categories=(),
                        non_discretionary_categories=()):
    ''' Replaces missing values (None, see convert_to_dictionary) by dummy
        values that make the DEA model leave them out (Kuosmanen, "Data
        envelopment analysis with missing data", JORS 60, 2009): 0 for an
        output, and a "sufficiently large" number for an input. The DMU's
        score is then its score without that value. The models do not use
        the number for an input: they leave the input out for the DMU that
        lacks it (see models.missing_inputs), so it is only a placeholder of
        a sensible size, the largest value of the input. The DMUs with
        missing values must be marked in the InputData instance (see
        InputData.mark_missing).

        Categories the model does not use are left out if they have a
        missing value. A DMU with no value for any of the discretionary
        inputs, or for any of the discretionary outputs, cannot be
        evaluated and is left out: with nothing left to scale, its radial
        score would be 0, or its LP unbounded. (Where every input, or every
        output, is non-discretionary, any value of them is enough.) A DMU
        that lacks an input and has 0 for the other discretionary inputs, or
        the same for the outputs, is left out for the same reason (see
        has_gap_and_only_zeros).

        Args:
            categories (list of str): list of categories.
            coefficients (dict of str to list of double or None): dictionary
                that maps DMU name to a list with coefficients.
            input_categories (collection of str): input categories.
            output_categories (collection of str): output categories.
            excluded_categories (collection of str, optional): used
                categories that cannot have a missing value (the categorical
                category, weakly disposable categories); a missing value in
                one of them raises ValueError.
            non_discretionary_categories (collection of str, optional):
                non-discretionary categories.

        Returns:
            tuple of list of str, dict of str to list of double, list of
            tuple of str, str, list of tuple of str, list of str: the
                categories and coefficients with dummy values, the (DMU,
                category) pairs that were missing, in the order of the
                data, and the DMUs left out with their missing categories
                (see leave_out_missing_values).

        Raises:
            ValueError: if a missing value cannot be coded, or a used
                category has no value at all.
    '''
    def value(values, count):
        # a row of the GUI table can be shorter than the header
        return values[count] if count < len(values) else None

    used_categories = (set(input_categories) | set(output_categories) |
                       set(excluded_categories))
    left_out = []
    kept_dmus = OrderedDict()
    for dmu, values in coefficients.items():
        no_value = [category for count, category in enumerate(categories)
                    if category in used_categories and
                    value(values, count) is None]
        if any(has_gap_and_only_zeros(categories, values, side,
                                      non_discretionary_categories)
               for side in (input_categories, output_categories)):
            left_out.append((dmu, no_value))
            continue
        for side in (input_categories, output_categories):
            used_side = [category for category in categories
                         if category in side]
            discretionary = [category for category in used_side
                             if category not in non_discretionary_categories]
            if discretionary:
                used_side = discretionary
            if used_side and all(category in no_value
                                 for category in used_side):
                left_out.append((dmu, no_value))
                break
        else:
            kept_dmus[dmu] = values
    if left_out and not kept_dmus:
        return categories, kept_dmus, [], left_out
    coefficients = kept_dmus
    kept_columns = []
    for count, category in enumerate(categories):
        column = [value(values, count) for values in coefficients.values()]
        if category not in used_categories:
            if None not in column:
                kept_columns.append(count)
            continue
        if all(elem is None for elem in column):
            raise ValueError('Category <{0}> has no values{1}'.format(
                category, ' in the DMUs that can be evaluated' if left_out
                else ''))
        if None in column and category in excluded_categories:
            dmu = list(coefficients)[column.index(None)]
            raise ValueError(
                'DMU <{0}> has no value for category <{1}>. Dummy values '
                'for missing data cannot be used for this category'.format(
                    dmu, category))
        kept_columns.append(count)
    dummies = {}
    for count in kept_columns:
        category = categories[count]
        if category in input_categories:
            largest = max(abs(value(values, count))
                          for values in coefficients.values()
                          if value(values, count) is not None)
            # a placeholder only, see models.missing_inputs; every
            # observed value can be 0
            dummies[category] = largest or 1.0
        else:
            dummies[category] = 0.0
    missing = []
    coded = OrderedDict()
    for dmu, values in coefficients.items():
        coded[dmu] = []
        for count in kept_columns:
            elem = value(values, count)
            if elem is None:
                missing.append((dmu, categories[count]))
                elem = dummies[categories[count]]
            coded[dmu].append(elem)
    return ([categories[count] for count in kept_columns], coded, missing,
            left_out)


def describe_missing_values(missing):
    ''' Describes (DMU, category) pairs with missing values (see
        code_missing_values) in one line, by DMU.
    '''
    by_dmu = OrderedDict()
    for dmu, category in missing:
        by_dmu.setdefault(dmu, []).append(category)
    return '; '.join('{0} (no value for {1})'.format(category_text(dmu),
                                                    ', '.join(cats))
                     for dmu, cats in by_dmu.items())


def describe_left_out_dmus(left_out):
    ''' Describes DMUs left out because of missing values (see
        leave_out_missing_values) in one line.
    '''
    return '; '.join('{0} (no value for {1})'.format(category_text(dmu),
                                                    ', '.join(missing))
                     for dmu, missing in left_out)


def _to_number(value, dmu, count, categories):
    ''' Converts a data value to a number, with an error message that
        names the DMU and the category.
    '''
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    if categories is not None and count < len(categories):
        category = categories[count]
    else:
        category = 'in column {0}'.format(count + 2)
    text = '' if value is None else str(value).strip()
    if not text:
        raise ValueError('DMU <{0}> has no value for category <{1}>. Every '
                         'value must be a number'.format(dmu, category))
    raise ValueError('DMU <{0}> has <{1}> for category <{2}>, which is not '
                     'a number'.format(dmu, text, category))


def find_data_error(categories, coefficients):
    ''' Checks given data and describes the first problem found.

        Args:
            categories (list of str): list of categories.
            coefficients (dict of str to list of double): dictionary that
                maps DMU name to a list with coefficients.

        Returns:
            str: description of the problem, or None if the data is valid.
    '''
    nb_categories = len(categories)
    if nb_categories == 0:
        return 'The data has no categories'
    if len(coefficients) == 0:
        return 'The data has no DMUs'
    seen = set()
    for category in categories:
        if category in seen:
            return 'Category <{0}> appears more than once in the data'.format(
                category)
        seen.add(category)
    for dmu, dmu_coeffs in coefficients.items():
        if len(dmu_coeffs) != nb_categories:
            return ('DMU <{0}> has {1} values, but there are {2} '
                    'categories'.format(dmu, len(dmu_coeffs), nb_categories))
        for category, coeff in zip(categories, dmu_coeffs):
            if is_valid_coeff(coeff) == NOT_VALID_COEFF:
                try:
                    is_finite = math.isfinite(float(coeff))
                except (TypeError, ValueError):
                    is_finite = True
                if not is_finite:
                    return ('DMU <{0}> has the value {1} for category <{2}>. '
                            'Values must be finite numbers'.format(
                                dmu, coeff, category))
                return ('DMU <{0}> has the value {1} for category <{2}>. '
                        'Values must not be negative'.format(
                            dmu, coeff, category))
    return None


def validate_data(categories, coefficients):
    ''' Checks if given data is valid: there are categories and DMUs,
        no category is named twice, every DMU has a value for every
        category, and every value is a
        finite number that is not negative (see find_data_error).

        Args:
            categories (list of str): list of categories.
            coefficients (dict of str to list of double): dictionary that
                maps DMU name to a list with coefficients.

        Returns:
            bool: True if data in categories and coefficients is valid,
                False otherwise.
    '''
    return find_data_error(categories, coefficients) is None


def construct_input_data_instance(categories, coefficients):
    ''' Constructs proper instance of InputData from categories and
        coefficients.

        Args:
            categories (list of str): list of categories.
            coefficients (dict of str to list of double): dictionary that
                maps DMU name to a list with coefficients.

        Returns:
            InputData: constructed instance.
    '''
    input_data = InputData()
    for (dmu, list_of_coefficients) in coefficients.items():
        for count, coeff in enumerate(list_of_coefficients):
            input_data.add_coefficient(dmu, categories[count], coeff)

    return input_data


def has_non_empty_cells(reader, row):
    ''' Checks if at least one of the values in array contains
        non-empty data.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            row (list of values): list of values stored in a row.

        Returns:
            bool: true if at least one of the values in array contains
                non-empty data, false otherwise.
    '''
    return any(is_filled(reader, cell) for cell in row)


def is_filled(reader, cell):
    ''' Checks if a cell has something in it. A cell with only spaces, or
        with an xlsx error, is empty.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            cell: cell of a row of the reader.

        Returns:
            bool: True if the cell is not empty, False otherwise.
    '''
    if not (reader.cell_is_not_empty(cell) and
            reader.cell_is_not_blank(cell)):
        return False
    return (not reader.cell_is_text(cell) or
            bool(reader.get_cell_content(cell).strip()))


def extract_categories(reader, row):
    ''' Constructs list of categories out of data in row.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            row (list of values): list of values stored in a row.

        Returns:
            tuple of list of str, list of int: tuple with list of
                parsed categories and list fo column indexes where
                parsed categories were found.
    '''
    categories = []
    col_indexes = []
    for col, cell in enumerate(row):
        if is_filled(reader, cell):
            col_indexes.append(col)
            if reader.is_valid_text(cell):
                categories.append(reader.get_cell_content(cell).strip())
            else:
                categories.append(reader.get_cell_content(cell))

    return categories, col_indexes


def category_text(category):
    ''' Returns the name of a category as text. A number in the header of
        an xlsx file is read as a number (5 or 5.0); parameters name it by
        its text, '5'.

        Args:
            category (str, int or double): category as read from the data.

        Returns:
            str: name of the category.
    '''
    if isinstance(category, str):
        return category
    if isinstance(category, float) and category.is_integer():
        category = int(category)
    return str(category)


def extract_coefficients(reader, row, col_indexes, dmu_col=None):
    ''' Parses row with coefficients.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            row (list of values): list of values stored in a row.
            col_indexes (list of int): list of column indexes where
                categories were found.
            dmu_col (int, optional): index of the column of DMU names.
                Defaults to None, the first non-empty column of the row.

        Returns:
            tuple of str, list of double, int: a tuple with DMU name ('' if
                the row has none), list of corresponding coefficients ('' for
                an empty cell) and column index of the DMU name, -1 if the
                row has none.
    '''
    dmu = ''
    coefficients = []
    col_to_return = -1
    if dmu_col is None:
        dmu_col = find_first_non_empty_col(reader, row)

    for col_index, cell in enumerate(row):
        if col_index != dmu_col and col_index not in col_indexes:
            continue
        content = ''
        if is_filled(reader, cell):
            content = reader.get_cell_content(cell)
            if reader.cell_is_text(cell):
                content = content.strip()
        if col_index == dmu_col:
            dmu = content
            if content != '':
                col_to_return = col_index
        elif col_index > dmu_col:
            if content != '' and reader.cell_is_text(cell):
                # try to convert to number
                try:
                    content = float(content)
                except ValueError:
                    pass
            coefficients.append(content)

    return dmu, coefficients, col_to_return


def find_dmu_col(reader, rows):
    ''' Finds the column of DMU names: the leftmost column with anything in
        it, not counting a cell that is alone in its row, such as a note
        beside the table. If no row has more than one cell with something in
        it, every cell counts.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            rows (list of list of values): all rows, the headings included.

        Returns:
            int: index of the column, None if every row is empty.
    '''
    filled_cols = [find_filled_cols(reader, row) for row in rows]
    first_cols = ([cols[0] for cols in filled_cols if len(cols) > 1] or
                  [cols[0] for cols in filled_cols if cols])
    return min(first_cols, default=None)


def find_filled_cols(reader, row):
    ''' Returns the indexes of the cells of a row that have something in
        them, see is_filled.
    '''
    return [col for col, cell in enumerate(row) if is_filled(reader, cell)]


def find_first_non_empty_col(reader, row):
    ''' Finds index of the first non-empty column.

        Args:
            reader (CSVReader or XLSXReader): object that implements
                interface for reading input data.
            row (list of values): list of values stored in a row.

        Returns:
            int: index of the first non-empty column, None if the row is
                empty.
    '''
    for col_index, cell in enumerate(row):
        if is_filled(reader, cell):
            return col_index


class XLSXReader(object):
    ''' This class implements parsing of input data from xlsx files.

        Attributes:
            open_sheet (openpyxl.worksheet.worksheet.Worksheet): open sheet where data is stored.

    '''
    def __init__(self):
        self.open_sheet = None

    def open_file(self, file_name, sheet_name):
        ''' Opens a given file and prepares to read data from a given sheet.

            Args:
                file_name (str): path to file with input data.
                sheet_name (str): sheet name.
        '''
        book = load_xlsx_workbook(file_name, data_only=True)
        if sheet_name:
            sheet = book[sheet_name]
        else:
            sheet = book[book.sheetnames[0]] #first sheet
        self.open_sheet = sheet

    def get_sheet_name(self):
        ''' Returns opened sheet name.

            Returns:
                str: sheet name.
        '''
        return self.open_sheet.title

    def get_rows(self):
        ''' Returns a list of rows.

            Returns:
                list of list of openpyxl.cell.cell.Cell: list of rows.
        '''
        return [list(i) for i in self.open_sheet.rows]

    def cell_is_not_empty(self, cell):
        ''' Checks if a given cell has non-empty value.

            Args:
                cell (openpyxl.cell.cell.Cell): cell.

            Returns:
                bool: True if cell has non-empty value, False otherwise.
        '''
        return cell.value is not None and cell.value != ''

    def cell_is_not_blank(self, cell):
        ''' Checks if a given cell has blank value.

            Args:
                cell (openpyxl.cell.cell.Cell): cell.

            Returns:
                bool: True if cell is not error type.
        '''
        return cell.data_type != 'e'

    def is_valid_text(self, cell):
        ''' Checks if a given cell contain valid text.

            Args:
                cell (openpyxl.cell.cell.Cell): cell.

            Returns:
                bool: True if cell contain valid text, False otherwise.
        '''
        return cell.data_type == 's' and bool(cell.value.strip())

    def cell_is_text(self, cell):
        ''' Checks if a given cell contain text.

            Args:
                cell (openpyxl.cell.cell.Cell): cell.

            Returns:
                bool: True if cell contain text, False otherwise.
        '''
        return cell.data_type == 's'

    def get_cell_content(self, cell):
        ''' Returns cell content.

            Args:
                cell (openpyxl.cell.cell.Cell): cell.

            Returns:
                cell content (type depends on what is stored in the cell).
        '''
        return cell.value

    def close_file(self):
        ''' Closes file if necessary.
        '''
        pass


class CSVReader(object):
    ''' This class implements parsing of input data from csv files.

        Attributes:
            rows (list of list of str): list of rows with input data.
            file_ref (file): file reference.
    '''
    def __init__(self):
        self.rows = []
        self.file_ref = None

    def open_file(self, file_name, sheet_name):
        ''' Opens a given file and prepares to read data from a given sheet.

            Args:
                file_name (str): path to file with input data.
                sheet_name (str): sheet name.
        '''
        self.file_ref = io.StringIO(read_text(file_name))
        rows = csv.reader(self.file_ref)
        self.rows.clear()
        for row in rows:
            self.rows.append(row)

    def get_sheet_name(self):
        ''' Since csv files do not support sheets, always returns empty string.

            Returns:
                str: empty string.
        '''
        return ''

    def get_rows(self):
        ''' Returns a list of rows.

            Returns:
                list of list of str: list of rows.
        '''
        return self.rows

    def cell_is_not_empty(self, cell):
        ''' Checks if a given cell has non-empty value.

            Args:
                cell (str): cell.

            Returns:
                bool: True if cell has non-empty value, False otherwise.
        '''
        return cell != ''

    def cell_is_not_blank(self, cell):
        ''' Checks if a given cell has blank value.

            Args:
                cell (str): cell.

            Returns:
                bool: True if cell has blank value, False otherwise.
        '''
        return cell != ''

    def is_valid_text(self, cell):
        ''' Checks if a given cell contain valid text.

            Args:
                cell (str): cell.

            Returns:
                bool: True if cell contain valid text, False otherwise.
        '''
        return cell != ''

    def cell_is_text(self, cell):
        ''' All cells are stored as strings, always returns True.

            Returns:
                bool: always returns True.
        '''
        return True

    def get_cell_content(self, cell):
        ''' Returns cell content.

            Args:
                cell (str): cell.

            Returns:
                str: cell content.
        '''
        return cell

    def close_file(self):
        ''' Closes file if necessary.
        '''
        self.file_ref.close()
