import datetime
import random

import openpyxl
import pytest
from openpyxl.cell import Cell

from pyDEA.core.data_processing.read_data import read_data, XLSXReader
from pyDEA.core.data_processing.read_data import read_data_table
from pyDEA.core.data_processing.read_data import (
    column_letter, describe_blank_headings, describe_left_out_rows,
    describe_title)
from pyDEA.core.data_processing.read_data import has_non_empty_cells
from pyDEA.core.data_processing.read_data import extract_categories
from pyDEA.core.data_processing.read_data import extract_coefficients
from pyDEA.core.data_processing.read_data import validate_data, convert_to_dictionary
from pyDEA.core.data_processing.read_data import construct_input_data_instance


def test_has_non_empty_cells():
    row = []
    reader = XLSXReader()
    assert has_non_empty_cells(reader, []) is False
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=''))
    assert has_non_empty_cells(reader, row) is False
    row.append(Cell(None, value='x1'))
    row.append(Cell(None, value='input with space'))
    assert has_non_empty_cells(reader, row) is True
    row.append(Cell(None, value=10))
    assert has_non_empty_cells(reader, row) is True
    row = []
    row.append(Cell(None, value=10))
    assert has_non_empty_cells(reader, row) is True


def test_extract_categories():
    row = []
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value='x1'))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value='x2'))
    row.append(Cell(None, value='input with space'))
    row.append(Cell(None, value='output starts with space'))
    reader = XLSXReader()
    categories, indexes = extract_categories(reader, row)
    assert categories == ['x1', 'x2',
                          'input with space', 'output starts with space']


def test_extract_numeric_categories():
    row = []
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=5))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=15))
    row.append(Cell(None, value=-100))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value='x1'))
    row.append(Cell(None, value=None))
    reader = XLSXReader()
    categories, indexes = extract_categories(reader, row)
    assert categories == [5, 15, -100, 'x1']


def test_extract_coefficients():
    row = []
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value='dmu1'))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=10))
    row.append(Cell(None, value=25))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=45))
    row.append(Cell(None, value=0))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=7.9))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=None))
    reader = XLSXReader()
    (dmu, coefficients, dmu_name) = extract_coefficients(
        reader, row, [4, 5, 7, 8, 10])
    assert dmu == 'dmu1'
    assert coefficients == [10, 25, 45, 0, 7.9]


def test_extract_coefficients_with_numeric_dmu():
    row = []
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=0))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=10))
    row.append(Cell(None, value=25))
    row.append(Cell(None, value=45))
    row.append(Cell(None, value=0))
    row.append(Cell(None, value=7.9))
    row.append(Cell(None, value=None))
    row.append(Cell(None, value=' aha '))
    row.append(Cell(None, value=None))
    reader = XLSXReader()
    (dmu, coefficients, dmu_name) = extract_coefficients(
        reader, row, [3, 4, 5, 6, 7, 8, 9])
    assert dmu == 0
    assert coefficients == [10, 25, 45, 0, 7.9, '', 'aha']


def check_coefficients(input_data, dmu, categories, coefficients):
    dmu_code = input_data._DMU_user_name_to_code[dmu]
    for (count, category) in enumerate(categories):
        assert input_data.coefficients[
            dmu_code, category] == coefficients[count]


def test_validate_data():
    categories = ['x1', 'x2', 'q']
    coefficients = {'dmu1': [1, 3, 10], 'dmu2': [1.2, 5.5, 14]}
    assert validate_data(categories, coefficients) is True
    coefficients = {'dmu1': [1, 3, 10], 'dmu2': [1.2, 5.5]}
    assert validate_data(categories, coefficients) is False
    coefficients = {'dmu1': [1, 3, 0], 'dmu2': [1.2, 5.5, 14]}
    # we allow zeros, but give a warning to a user
    assert validate_data(categories, coefficients) is True
    coefficients = {'dmu1': [1, 3, 10], 'dmu2': [1.2, 'a', 14]}
    assert validate_data(categories, coefficients) is False
    assert validate_data([], dict()) is False


def helper_func(filename):
    categories, data, dmu_name, sheet_name = read_data(filename)
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    input_data = construct_input_data_instance(categories, coefficients)
    assert len(input_data.DMU_codes) == 4
    assert len(input_data.categories) == 4
    categories = ['x1', 'x2', 'input with space', 'output starts with space']
    for category in categories:
        assert category in input_data.categories
    assert len(input_data.input_categories) == 0
    assert len(input_data.output_categories) == 0
    dmus = ['dmu1', 'dmu2', 'dmu with space', 'space in the beginning']
    for dmu in dmus:
        assert dmu in input_data._DMU_user_name_to_code

    check_coefficients(input_data, 'dmu1', categories, [1, 4, 7, 1])
    check_coefficients(input_data, 'dmu2', categories, [9, 5, 7, 7])
    check_coefficients(input_data, 'dmu with space',
                       categories, [5.5, 1, 8, 8])
    check_coefficients(input_data, 'space in the beginning',
                       categories, [45, 9, 10, 7.55])


def test_read_data_from_xlsx():
    helper_func('tests/dataForTestingReadXLSX.xlsx')
    helper_func('tests/dataForTestingReadXLStheSame.xlsx')


def test_read_data_from_xlsx_larger_example():

    categories, data, dmu_name, sheet_name = read_data(
        'tests/DEA_example2_data.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    input_data = construct_input_data_instance(categories, coefficients)
    assert len(input_data.DMU_codes) == 11
    assert len(input_data.categories) == 5
    categories = ['I1', 'I2', 'I3', 'O1', 'O2']
    for category in categories:
        assert category in input_data.categories
    assert len(input_data.input_categories) == 0
    assert len(input_data.output_categories) == 0
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    for dmu in dmus:
        assert dmu in input_data._DMU_user_name_to_code

    check_coefficients(input_data, 'A', categories, [5, 13, 1, 12, 34])
    check_coefficients(input_data, 'B', categories, [16, 12, 2, 14, 13])
    check_coefficients(input_data, 'C', categories, [16, 26,  2,  25,  56])
    check_coefficients(input_data, 'D', categories, [17, 15,  3,   26,  23])
    check_coefficients(input_data, 'E', categories, [18, 14, 1,   8,   18])
    check_coefficients(input_data, 'F', categories, [23, 6,   2,   9,   39])
    check_coefficients(input_data, 'G', categories, [25, 10,  2,   27,  21])
    check_coefficients(input_data, 'H', categories, [27, 22,  3,   30,  10])
    check_coefficients(input_data, 'I', categories, [37, 14,  1,   31,  25])
    check_coefficients(input_data, 'J', categories,
                       [42, 25,  2,   26.5,    17])
    check_coefficients(input_data, 'K', categories, [5,  17,  3,   12,  37])


def test_read_data_from_xlsx_numeric_dmus():
    categories, xlsx_data, dmu_name, sheet_name = read_data(
        'tests/dataForTestingReadXLSX_withNumericDMU.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xlsx_data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    input_data = construct_input_data_instance(categories, coefficients)
    assert len(input_data.DMU_codes) == 3
    assert len(input_data.categories) == 3
    categories = [0, 5, 2]
    for category in categories:
        assert category in input_data.categories
    assert len(input_data.input_categories) == 0
    assert len(input_data.output_categories) == 0
    dmus = [0, 1, 2]
    for dmu in dmus:
        assert dmu in input_data._DMU_user_name_to_code

    check_coefficients(input_data, 0, categories, [10, 1, 2])
    check_coefficients(input_data, 1, categories, [4, 5, 20])
    check_coefficients(input_data, 2, categories, [1, 1, 1])


def test_order_of_dmus():
    categories, xlsx_data, dmu_name, sheet_name = read_data(
        'tests/categorical_test_from_book.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xlsx_data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    coefficients, has_same_dmus = convert_to_dictionary(xlsx_data)
    assert has_same_dmus is False
    data = construct_input_data_instance(categories, coefficients)
    dmus = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'L7', 'L8', 'L9',
            'L10', 'L11', 'L12',
            'L13', 'L14', 'L15', 'L16', 'L17', 'L18', 'L19', 'L20',
            'L21', 'L22', 'L23']
    for count, dmu in enumerate(dmus):
        assert data.DMU_codes_in_added_order[
            count] == data._DMU_user_name_to_code[dmu]


def _validate_csv(categories, coefficients):
    input_data = construct_input_data_instance(categories, coefficients)
    assert len(input_data.DMU_codes) == 11
    assert len(input_data.categories) == 5
    categories = ['I1', 'I2', 'I3', 'O1', 'O2']
    for category in categories:
        assert category in input_data.categories
    assert len(input_data.input_categories) == 0
    assert len(input_data.output_categories) == 0
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    for dmu in dmus:
        assert dmu in input_data._DMU_user_name_to_code

    check_coefficients(input_data, 'A', categories, [5, 13, 1, 12, 34])
    check_coefficients(input_data, 'B', categories, [16, 12, 2, 14, 13])
    check_coefficients(input_data, 'C', categories, [16, 26,  2,  25,  56])
    check_coefficients(input_data, 'D', categories, [17, 15,  3,   26,  23])
    check_coefficients(input_data, 'E', categories, [18, 14, 1,   8,   18])
    check_coefficients(input_data, 'F', categories, [23, 6,   2,   9,   39])
    check_coefficients(input_data, 'G', categories, [25, 10,  2,   27,  21])
    check_coefficients(input_data, 'H', categories, [27, 22,  3,   30,  10])
    check_coefficients(input_data, 'I', categories, [37, 14,  1,   31,  25])
    check_coefficients(input_data, 'J', categories,
                       [42, 25,  2,   26.5,    17])
    check_coefficients(input_data, 'K', categories, [5,  17,  3,   12,  37])


def test_csv_reader():
    categories, data, dmu_name, sheet_name = read_data(
        'tests/DEA_example2_data.csv')
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    _validate_csv(categories, coefficients)


def test_csv_reader_with_header():
    categories, data, dmu_name, sheet_name = read_data(
        'tests/DEA_example2_data_with_header.csv')
    coefficients, has_same_dmus = convert_to_dictionary(data)
    assert dmu_name == 'TestName'
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    _validate_csv(categories, coefficients)


def _csv(tmp_path, text):
    data_file = tmp_path / 'data.csv'
    data_file.write_text(text)
    return str(data_file)


def _xlsx(tmp_path, rows):
    data_file = tmp_path / 'data.xlsx'
    workbook = openpyxl.Workbook()
    for row in rows:
        workbook.active.append(row)
    workbook.save(data_file)
    return str(data_file)


def test_values_stay_in_their_columns_without_a_name(tmp_path):
    table = read_data_table(_csv(tmp_path, 'DMU,I,O\nA,2,1\n,4,3\nC,5,5\n'))
    assert table.rows == [['A', 2, 1], ['', 4, 3], ['C', 5, 5]]
    assert table.row_numbers == [2, 3, 4]


def test_first_row_without_a_name(tmp_path):
    table = read_data_table(_csv(tmp_path, 'DMU,I,O\n,4,3\nC,5,5\n'))
    assert table.dmu_name == 'DMU'
    assert table.categories == ['I', 'O']
    assert table.rows == [['', 4, 3], ['C', 5, 5]]


@pytest.mark.parametrize('write', [
    lambda tmp_path: _csv(tmp_path, 'DMU,I,O\nA,  ,1\n  ,4,3\n'),
    lambda tmp_path: _xlsx(tmp_path, [['DMU', 'I', 'O'], ['A', '  ', 1],
                                      ['  ', 4, 3]]),
])
def test_cell_of_only_spaces_is_empty_and_keeps_its_place(tmp_path, write):
    table = read_data_table(write(tmp_path))
    assert table.rows == [['A', '', 1], ['', 4, 3]]


def test_rows_without_a_name_and_values_are_ignored(tmp_path):
    table = read_data_table(_csv(
        tmp_path, '\nDMU,I,O\nA,2,1\n,,\n , ,\n,,,note\nC,5,5\n'))
    assert table.rows == [['A', 2, 1], ['C', 5, 5]]
    # numbered as a spreadsheet shows them, blank lines included
    assert table.row_numbers == [3, 7]


def test_column_numbers_and_the_dmu_column(tmp_path):
    table = read_data_table(_xlsx(tmp_path, [
        [None, None, 'I', None, 'O'], [None, 'A', 1, None, 2]]))
    assert table.dmu_name == ''
    assert table.categories == ['I', 'O']
    assert table.column_numbers == [3, 5]
    assert table.rows == [['A', 1, 2]]
    assert table.sheet_name == 'Sheet'


def _file(tmp_path, kind, rows):
    ''' Writes rows of text and numbers, '' for an empty cell, to a csv or
        xlsx file.
    '''
    if kind == 'csv':
        return _csv(tmp_path, ''.join(
            ','.join(str(value) for value in row) + '\n' for row in rows))
    return _xlsx(tmp_path, [[None if value == '' else value for value in row]
                            for row in rows])


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_note_left_of_the_table_is_not_in_the_names_column(tmp_path, kind):
    table = read_data_table(_file(tmp_path, kind, [
        ['', 'DMU', 'I', 'O'], ['', 'A', 2, 1], ['', 'B', 4, 3], [],
        ['Source: Stats NZ', '  ', '  ']]))
    assert table.dmu_name == 'DMU'
    assert table.categories == ['I', 'O']
    assert table.column_numbers == [3, 4]
    assert table.rows[:2] == [['A', 2, 1], ['B', 4, 3]]
    # the note is kept, as a DMU with no values
    note = table.rows[2]
    assert note[0] == 'Source: Stats NZ'
    assert all(value == '' for value in note[1:])
    assert table.row_numbers == [2, 3, 5]


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_value_without_a_name_beside_a_note_is_kept(tmp_path, kind):
    table = read_data_table(_file(tmp_path, kind, [
        ['', 'DMU', 'I', 'O'], ['', 'A', 2, 1], ['', '', 4, ''],
        ['Source: Stats NZ']]))
    assert table.rows[1][:2] == ['', 4]
    assert table.row_numbers == [2, 3, 4]


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
@pytest.mark.parametrize('rows, expected', [
    # no heading over the names
    ([['', 'I', 'O'], ['A', 2, 1]], [['A', 2, 1]]),
    # no row has more than one cell: the leftmost column has the names
    ([['', 'DMU'], ['A'], ['B']], [['A'], ['B']]),
])
def test_names_column_without_a_heading_or_without_values(tmp_path, kind,
                                                          rows, expected):
    table = read_data_table(_file(tmp_path, kind, rows))
    assert [row[:len(expected[0])] for row in table.rows] == expected


def test_column_without_heading_is_kept(tmp_path):
    table = read_data_table(_csv(tmp_path, '\nDMU,I,,O\nA,2,5,1\nB,4,1,3\n'))
    assert table.categories == ['I', '', 'O']
    assert table.column_numbers == [2, 3, 4]
    assert table.rows[0] == ['A', 2, 5, 1]
    assert table.row_numbers == [3, 4]  # the blank line is counted
    assert describe_blank_headings(table, in_window=True) == [
        'Column C has values but no heading. Type a heading to use it.']
    assert describe_blank_headings(table, in_window=False) == [
        'Column C has values but no heading, so it was not used.']


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_heading_of_only_spaces_and_columns_after_the_headings(tmp_path,
                                                             kind):
    table = read_data_table(_file(tmp_path, kind, [
        ['DMU', 'I', '  ', 'O'], ['A', 2, 'note', 1], ['B', 4, '', 3, '', 7]]))
    assert table.categories == ['I', '', 'O', '']
    assert table.column_numbers == [2, 3, 4, 6]
    assert table.rows == [['A', 2, 'note', 1, ''], ['B', 4, '', 3, 7]]
    assert [message.split(' has ')[0] for message in
            describe_blank_headings(table, in_window=True)] == [
        'Column C', 'Column F']


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_column_without_heading_or_values_is_not_reported(tmp_path, kind):
    table = read_data_table(_file(tmp_path, kind, [
        ['DMU', 'I', '', 'O'], ['A', 2, '  ', 1], ['B', 4, '', 3]]))
    assert table.categories == ['I', 'O']
    assert table.column_numbers == [2, 4]
    assert describe_blank_headings(table, in_window=True) == []
    # nor in a table that has such a column
    table.categories = ['I', '']
    table.rows = [['A', 2, ''], ['B', 4]]
    assert describe_blank_headings(table, in_window=True) == []


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_note_right_of_the_table_is_not_a_column(tmp_path, kind):
    rows = [['DMU', 'I', 'O'], ['A', 2, 1], ['', '', '', '', 'Checked'],
            ['B', 4, 3]]
    table = read_data_table(_file(tmp_path, kind, rows))
    assert table.categories == ['I', 'O']
    assert table.rows == [['A', 2, 1], ['B', 4, 3]]
    assert table.row_numbers == [2, 4]
    # when another row gives that column a value beside other cells, the
    # cell belongs to the column, also above that row
    rows[3] = ['B', 4, 3, '', 9]
    table = read_data_table(_file(tmp_path, kind, rows))
    assert table.categories == ['I', 'O', '']
    assert table.rows == [['A', 2, 1, ''], ['', '', '', 'Checked'],
                          ['B', 4, 3, 9]]
    assert table.row_numbers == [2, 3, 4]


def test_read_data_leaves_out_columns_without_a_heading(tmp_path):
    categories, rows, dmu_name, _ = read_data(
        _csv(tmp_path, 'DMU,I,,O\nA,2,5,1\nB,4\n'))
    assert categories == ['I', 'O']
    assert rows == [['A', 2, 1], ['B', 4, '']]
    assert dmu_name == 'DMU'


def test_column_letter():
    assert [column_letter(number) for number in [1, 26, 27]] == ['A', 'Z', 'AA']


def test_read_data_has_no_row_that_is_empty_without_its_columns(tmp_path):
    categories, rows, _, _ = read_data(
        _csv(tmp_path, 'DMU,I,O\nA,2,1\n,,,,Source:,Stats NZ\n'))
    assert categories == ['I', 'O']
    assert rows == [['A', 2, 1]]


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_lone_value_in_a_column_without_a_heading_is_kept(tmp_path, kind):
    table = read_data_table(_file(tmp_path, kind, [
        ['DMU', 'I', '', 'O'], ['A', 2, 5, 1], ['', '', 7],
        # a column that only ever has a lone cell is still a note
        ['', '', '', '', 'Note'], ['', '', '', '', 'Another note']]))
    assert table.categories == ['I', '', 'O']
    assert table.rows == [['A', 2, 5, 1], ['', '', 7, '']]
    assert table.row_numbers == [2, 3]


def test_every_row_has_a_value_for_every_column(tmp_path):
    table = read_data_table(_csv(
        tmp_path, 'DMU,I,O\nA\nB,4\nC,1,2\n,,,,Source:,Stats NZ\n'))
    assert table.rows == [['A', '', '', '', ''], ['B', 4, '', '', ''],
                          ['C', 1, 2, '', ''],
                          ['', '', '', 'Source:', 'Stats NZ']]


TITLE_LEFT_OF_THE_NAMES = [['Bank data'], ['', 'DMU', 'I', 'O'],
                           ['', 'A', 2, 1], ['', 'B', 4, 3]]


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_heading_left_of_the_names_is_not_a_category(tmp_path, kind):
    data_file = _file(tmp_path, kind, TITLE_LEFT_OF_THE_NAMES)
    table = read_data_table(data_file)
    assert table.categories == ['', '']
    assert table.column_numbers == [3, 4]
    assert table.rows == [['DMU', 'I', 'O'], ['A', 2, 1], ['B', 4, 3]]
    assert table.dmu_name == ''
    assert read_data(data_file)[:2] == ([], [['DMU'], ['A'], ['B']])


def _random_grid(rng):
    ''' Rows of cells, each empty or with a value that says where it is, so
        that a value in the wrong column shows. The first rows are sparse
        sometimes, as a title is.
    '''
    nb_cols = rng.randint(1, 5)
    grid = []
    for row in range(rng.randint(1, 6)):
        filled = rng.choice([0.2, 0.6, 0.9])
        grid.append([str(100 * row + col + 1) if rng.random() < filled
                     else '' for col in range(nb_cols)])
    if rng.random() < 0.3:  # a title: one cell
        column = rng.randrange(nb_cols)
        if rng.random() < 0.5:  # left of the whole table
            column = 0
            for row in grid:
                row[0] = ''
        grid.insert(0, [str(column + 1) if col == column else ''
                        for col in range(nb_cols)])
    return grid


def _cell(grid, row_number, column_number):
    row = grid[row_number - 1]
    return row[column_number - 1] if column_number <= len(row) else ''


@pytest.mark.parametrize('kind, nb_tables', [('csv', 1500), ('xlsx', 150)])
def test_each_category_has_the_values_of_its_own_column(tmp_path, kind,
                                                        nb_tables):
    rng = random.Random(1)
    for _ in range(nb_tables):
        grid = _random_grid(rng)
        if not any(any(row) for row in grid):
            continue
        written = grid
        if kind == 'csv':  # rows that end early
            written = [row if rng.random() < 0.5 else
                       row[:max([i + 1 for i, cell in enumerate(row) if cell],
                                default=0)] for row in grid]
        table = read_data_table(_file(tmp_path, kind, written))
        header = next(number for number, row in enumerate(grid, start=1)
                      if any(row))
        columns = table.column_numbers
        assert columns == sorted(set(columns)), grid
        assert len(table.categories) == len(columns), grid
        for category, column in zip(table.categories, columns):
            assert str(category) == _cell(grid, header, column), grid
        for row, row_number in zip(table.rows, table.row_numbers):
            assert len(row) == 1 + len(columns), grid
            for value, column in zip(row[1:], columns):
                cell = _cell(grid, row_number, column)
                assert value == (float(cell) if cell else ''), grid
            # the name is left of every category
            if row[0] != '':
                name_column = int(row[0]) % 100
                assert all(name_column < column for column in columns), grid


TITLE = 'Bank branches 2025,,\n\nDMU,I,O\nA,2,1\nB,4,3\n'


def test_title_is_suspected_and_skipped(tmp_path):
    path = _csv(tmp_path, TITLE)
    guess = read_data_table(path).title_guess
    assert (guess.title, guess.title_row, guess.heading_row,
            guess.headings) == ('Bank branches 2025', 1, 3, ['DMU', 'I', 'O'])
    table = read_data_table(path, heading_row=3)
    assert table.title_guess is None
    assert table.dmu_name == 'DMU'
    assert table.categories == ['I', 'O']
    assert table.rows == [['A', 2, 1], ['B', 4, 3]]
    assert table.row_numbers == [4, 5]
    assert describe_title(guess, in_window=True) == (
        'Row 1 looks like a title: Bank branches 2025. Use row 3 as the '
        'headings? Row 3 has: DMU, I, O.')
    assert describe_title(guess, in_window=False) == (
        'Row 1 looks like a title, not headings. Delete it, so that the '
        'headings are in the first row.')


@pytest.mark.parametrize('text', [
    'DMU,I,O\nA,2,1\n', 'I\nA,2\n', 'Title,2025\nDMU,I,O\nA,2,1\n',
    # no later row has three cells
    'Title\nDMU,I\nA,2\n',
    # cells of only spaces are empty
    'Title\nDMU,I,  \nA,2,  \n', ''])
def test_no_title_is_suspected(tmp_path, text):
    assert read_data_table(_csv(tmp_path, text)).title_guess is None


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
def test_title_and_subtitle_offer_the_row_below_both(tmp_path, kind):
    path = _file(tmp_path, kind, [
        ['', 'Bank branches'], ['  ', 'Thousands'], [],
        ['DMU', 2025, 'O'], ['A', 2, 1]])
    guess = read_data_table(path).title_guess
    assert (guess.title, guess.title_row, guess.heading_row,
            guess.headings) == ('Bank branches', 1, 4, ['DMU', '2025', 'O'])


@pytest.mark.parametrize('kind', ['csv', 'xlsx'])
@pytest.mark.parametrize('title_column', [0, 1, 2, 6])
def test_title_may_be_in_any_column(tmp_path, kind, title_column):
    # the names are in column B: a title left of, over, or right of them
    title = [''] * title_column + ['Bank data']
    rows = [title, ['', 'DMU', 'I', 'O'], ['', 'A', 2, 1], ['', 'B', 4, 3]]
    path = _file(tmp_path, kind, rows)
    guess = read_data_table(path).title_guess
    assert (guess.title_row, guess.heading_row) == (1, 2)
    table = read_data_table(path, heading_row=2)
    assert table.dmu_name == 'DMU'
    assert table.categories == ['I', 'O']
    assert table.column_numbers == [3, 4]
    assert table.rows == [['A', 2, 1], ['B', 4, 3]]
    assert table.row_numbers == [3, 4]
    assert describe_blank_headings(table, in_window=True) == []


@pytest.mark.parametrize('title, shown', [
    ('"Bank\nbranches \t 2025"', 'Bank branches 2025'),
    ('x' * 80, 'x' * 80),
    ('x' * 81, 'x' * 79 + '\u2026'),
])
def test_title_is_shown_on_one_line_and_not_too_long(tmp_path, title, shown):
    table = read_data_table(_csv(tmp_path, title + '\nDMU,I,O\nA,2,1\n'))
    assert table.title_guess.title == shown


@pytest.mark.parametrize('title, shown', [
    (datetime.datetime(2025, 1, 31), '2025-01-31'),
    (datetime.datetime(2025, 1, 31, 9, 30), '2025-01-31 09:30:00'),
])
def test_date_as_a_title(tmp_path, title, shown):
    path = _xlsx(tmp_path, [[title], ['DMU', 'I', 'O'], ['A', 2, 1]])
    assert read_data_table(path).title_guess.title == shown


@pytest.mark.parametrize('text, message', [
    ('Title\nDMU,I,O\n', 'Row 1, above the headings, was left out. Saved data '
     'will not include it.'),
    ('\nTitle\nDMU,I,O\nA,2,1\n', 'Row 2, above the headings, was left out. '
     'Saved data will not include it.'),
    ('Title\nSubtitle\nDMU,I,O\nA,2,1\n', 'Rows 1 to 2, above the headings, '
     'were left out. Saved data will not include them.'),
])
def test_rows_left_out_above_the_headings(tmp_path, text, message):
    # a title above the headings needs a row of three cells below it
    text = text.replace('DMU,I,O\n', 'DMU,I,O\nB,1,1\n')
    guess = read_data_table(_csv(tmp_path, text)).title_guess
    assert describe_left_out_rows(guess) == message
