import csv
import datetime
from itertools import permutations
from random import Random
from tkinter import StringVar, Tk, TkVersion
from tkinter.ttk import Frame, Style
import os
import shutil
from types import SimpleNamespace
import openpyxl
import pytest

from pyDEA.core.gui_modules.data_tab_frame_gui import DataTabFrame
from pyDEA.core.gui_modules.table_gui import (
    MARKED_CELL_COLOUR, MARKED_CELL_STYLE)
from pyDEA.core.utils.dea_utils import TEXT_FOR_PANEL
from pyDEA.core.data_processing.parameters import (
    Parameters, write_parameters_to_file)
from pyDEA.core.utils import run_routine
from pyDEA.core.utils.run_routine import RunMethodGUI
from pyDEA.core.gui_modules import (
    data_tab_frame_gui, options_frame_gui, params_frame_gui, table_gui)
from pyDEA.main import main
from pyDEA.main_gui import MainFrame


class CategoryFrameMock(object):

    def __init__(self):
        self.add_category_called = False
        self.remove_category_called = False
        self.category_objects = dict()

    def reset(self):
        self.add_category_called = False
        self.remove_category_called = False

    def add_category(self, category_name):
        self.add_category_called = True

    def remove_category(self, category_name):
        self.remove_category_called = True


class OptionsFrameMock(Frame):

    def __init__(self, parent):
        super().__init__(parent)
        self.combobox_text_var = StringVar(master=parent)


class ParamsFrameMock(Frame):

    def __init__(self, parent):
        super().__init__(parent)
        self.options_frame = OptionsFrameMock(parent)
        self.input_categories_frame = CategoryFrameMock()
        self.output_categories_frame = CategoryFrameMock()
        self.clear_all_called = False
        self.weight_frame_name = ''
        self.params = Parameters()

    def clear_all(self):
        self.clear_all_called = True

    def change_category_name(self, old_name, new_name):
        pass

    def change_categorical_box(self):
        pass

    def set_categorical_box(self, categorical_param):
        pass

    def change_weight_tab_name(self, new_name):
        self.weight_frame_name = new_name


class DataTabFrameParentMock(Frame):

    def __init__(self, parent):
        super().__init__(parent)
        self.reset_called = False

    def reset_progress_bar(self):
        self.reset_called = True


class DataTabFrameMock(DataTabFrame):

    def __init__(self, parent, sheet_name='Sheet1'):
        super().__init__(DataTabFrameParentMock(parent),
                         ParamsFrameMock(parent),
                         ['', '', ''], StringVar(master=parent),
                         StringVar(master=parent))
        self.file_to_save = 'tests/test_file_save_data_frame_tab.xlsx'
        self.file_to_load = ''
        self.my_sheet_name = sheet_name
        self.warnings = []
        self.title_answer = None
        self.title_questions = []
        self.errors = []

    def show_error(self, message):
        self.errors.append(message)

    def show_warning(self, message):
        self.warnings.append(message)

    def ask_about_title(self, question):
        self.title_questions.append(question)
        return self.title_answer

    def call_dialog(self, names):
        return self.my_sheet_name

    def _call_file_save_as_dialog(self):
        return self.file_to_save

    def _call_open_file_dialogue(self):
        return self.file_to_load


@pytest.fixture
def data_tab(request):
    parent = Tk()
    data_tab = DataTabFrameMock(parent)
    request.addfinalizer(parent.destroy)
    return data_tab


def test_get_data_file_name(data_tab):
    new_name = 'new super file name.txt'
    data_tab.panel.config(text=TEXT_FOR_PANEL + new_name)
    assert data_tab.get_data_file_name() == new_name


def test_remove_star_from_panel(data_tab):
    data_tab.panel.config(text=TEXT_FOR_PANEL + 'file name.txt*')
    data_tab.remove_star_from_panel()
    assert data_tab.panel.cget('text') == TEXT_FOR_PANEL + 'file name.txt'
    data_tab.panel.config(text=TEXT_FOR_PANEL + 'file name without star.txt')
    data_tab.remove_star_from_panel()
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + 'file name without star.txt'


def test_on_data_modify(data_tab):
    new_text = TEXT_FOR_PANEL + 'new file name.txt'
    data_tab.panel.config(text=new_text)
    data_tab.if_text_modified_str.set('notify')
    assert data_tab.panel.cget('text') == new_text + '*'
    data_tab.if_text_modified_str.set('notify')
    data_tab.if_text_modified_str.set('notify')
    data_tab.if_text_modified_str.set('notify')
    # make sure only one star is added even after multiple modifications of
    # data
    assert data_tab.panel.cget('text') == new_text + '*'


def _check_clear_all(data_tab):
    assert not data_tab.data
    assert data_tab.panel.cget('text') == TEXT_FOR_PANEL
    assert data_tab.sheet_name == ''
    assert data_tab.parent.reset_called is True
    assert data_tab.navigation_frame.text_var_nb_pages.get() == '1 pages'
    assert data_tab.navigation_frame.current_page_str.get() == '1'
    assert data_tab.navigation_frame.goto_spin.cget('to') == 1
    assert data_tab.params_frame.clear_all_called is True


def test_clear_all(data_tab):
    data_tab.show_loaded_data('tests/categorical_test.xlsx')
    data_tab.clear_all()
    _check_clear_all(data_tab)


def test_save_data_as(data_tab):
    new_text = TEXT_FOR_PANEL + 'new file name.txt'
    data_tab.panel.config(text=new_text)
    data_tab.save_data_as()
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + data_tab.file_to_save
    assert os.path.isfile(data_tab.file_to_save)
    os.remove(data_tab.file_to_save)


def test_save_data(data_tab):
    data_tab.save_data_as()  # now file exists
    data_tab.sheet_name = 'Data'
    new_text = TEXT_FOR_PANEL + data_tab.file_to_save + '*'
    data_tab.panel.config(text=new_text)
    data_tab.save_data()
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + data_tab.file_to_save
    assert os.path.isfile(data_tab.file_to_save)
    # save already saved file again
    data_tab.save_data()
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + data_tab.file_to_save
    assert os.path.isfile(data_tab.file_to_save)
    # removed file and update panel text to '*'
    os.remove(data_tab.file_to_save)
    new_text = TEXT_FOR_PANEL + '*'
    data_tab.panel.config(text=new_text)
    data_tab.save_data()
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + data_tab.file_to_save
    assert os.path.isfile(data_tab.file_to_save)
    os.remove(data_tab.file_to_save)


def test_on_params_file_change(data_tab):
    data_tab.show_loaded_data('tests/categorical_test.xlsx')
    data_tab.data_from_params_file.set('')
    assert data_tab.panel.cget(
        'text') == TEXT_FOR_PANEL + 'tests/categorical_test.xlsx'
    data_tab.data_from_params_file.set('tests/DEA_example2_data.csv')
    assert data_tab.panel.cget('text') == TEXT_FOR_PANEL + \
        'tests/DEA_example2_data.csv'


def test_show_data(data_tab):
    categories = ['category 1', 'category2', 'cat3;']
    coefficients = [['DMU1', 0, 0.4, -10]]
    coefficients.append(['DMU2', 'a', '4', '10'])
    coefficients.append(['DMU3', 0.0, 5.98, '2'])
    dmu_name = 'some dmus'
    data_tab.show_data(categories, coefficients, dmu_name)
    assert data_tab.table.cells[0][0].get() == dmu_name
    print('data', data_tab.data)
    # print('data', data_tab.data)
    for count, category in enumerate(categories):
        assert data_tab.table.cells[0][count + 1].text_value.get() == category
    for row in range(len(coefficients)):
        for count, val in enumerate(coefficients[row]):
            assert data_tab.table.cells[
                row + 1][count].text_value.get() == str(val)
    assert data_tab.navigation_frame.text_var_nb_pages.get() == '1 pages'
    assert data_tab.navigation_frame.current_page_str.get() == '1'
    assert data_tab.navigation_frame.goto_spin.cget('to') == 1


def test_show_data_multiple_pages(data_tab):
    data_tab.show_loaded_data('tests/Book1.xlsx')
    categories = ['I1', 'I2', 'I3', 'Out']
    assert len(data_tab.table.current_categories) == 4
    for category in categories:
        assert category in data_tab.table.current_categories
    assert data_tab.table.nb_cols < len(data_tab.data)
    for row in range(data_tab.table.nb_rows - 1):
        for col in range(len(categories) + 1):
            assert data_tab.table.cells[
                row + 1][col].text_value.get() == str(data_tab.data[row][col])


def _check_data_and_table(tab, categories, coefficients):
    assert len(tab.table.current_categories) == len(categories)
    for count, category in enumerate(categories):
        assert category in tab.table.current_categories
        assert tab.table.cells[0][count + 1].text_value.get() == category

    for row in range(len(coefficients)):
        for count, val in enumerate(coefficients[row]):
            assert (tab.table.cells[row + 1][count].text_value.get() ==
                    str(tab.data[row][count]))
            assert tab.data[row][count] == val


def test_show_loaded_data(data_tab):
    file_name = 'tests/dataToTestDataLoad.xlsx'
    data_tab.file_to_load = file_name
    data_tab.load_file()
    categories = ['i1', 'i2', 'o1', 'o2']
    coefficients = [[1.0,   1.0,   2.0,   3.0,   4.0],
                    [2.0,   5.0,   6.0,   7.0,   8.0],
                    [3.0,   9.0,   10.0,  11.0,  12.0],
                    [4.0,   13.0,  14.0,  15.0,  16.0],
                    [5.0,   17.0,  18.0,  19.0,  20.0]]
    assert data_tab.params_frame.params.get_parameter_value(
        'DATA_FILE') == file_name
    _check_data_and_table(data_tab, categories, coefficients)


def test_show_loaded_data_second_sheet():
    parent = Tk()
    tab = DataTabFrameMock(parent, 'Sheet2')
    tab.show_loaded_data('tests/dataToTestDataLoad.xlsx')
    categories = ['inp1',  'inp2',  'out']
    coefficients = [['a',   10.0,  10.0,  10.0],
                    ['b',   20.0,  20.0,  20.0],
                    ['c',   30.0,  30.0,  30.0],
                    ['d',   40.0,  40.0,  40.0],
                    ['e',   50.0,  50.0,  50.0]
                    ]
    _check_data_and_table(tab, categories, coefficients)
    parent.destroy()


def test_show_loaded_data_one_page(data_tab):
    data_tab.show_loaded_data('tests/dataToTestDataLoadOneSheet.xlsx')
    categories = ['i1', 'i2', 'o1', 'o2']
    coefficients = [[1.0,   1.0,   2.0,   3.0,   4.0],
                    [2.0,   5.0,   6.0,   7.0,   8.0],
                    [3.0,   9.0,   10.0,  11.0,  12.0],
                    [4.0,   13.0,  14.0,  15.0,  16.0],
                    [5.0,   17.0,  18.0,  19.0,  20.0]]

    _check_data_and_table(data_tab, categories, coefficients)


def test_show_loaded_data_without_extension(data_tab, tmp_path):
    # issue #1: an xlsx file without an extension is found from its content
    data_file = tmp_path / 'categorical_test'
    shutil.copy('tests/categorical_test.xlsx', data_file)
    data_tab.show_loaded_data(str(data_file))
    assert data_tab.sheet_name == 'Sheet1'
    assert (data_tab.params_frame.params.get_parameter_value('DATA_FILE') ==
            str(data_file))
    assert len(data_tab.data) > 0


def test_row_without_a_name_is_loaded_with_an_empty_name(data_tab, tmp_path):
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I,O\nA,2,1\n,4,3\nC,5,5\n')
    data_tab.show_loaded_data(str(data_file))
    # no automatic name is made up for it
    assert data_tab.data[1] == ['', 4, 3]
    assert data_tab.table.cells[2][0].text_value.get() == ''
    assert data_tab.table.cells[2][1].text_value.get() == '4.0'


class RunMethodGUIMock(RunMethodGUI):

    def __init__(self, data_tab):
        super().__init__(SimpleNamespace(
            data_frame=SimpleNamespace(data_tab=data_tab),
            construct_categories=lambda: ['I', 'O']))
        self.errors = []

    def show_error(self, message):
        self.errors.append(message)


def test_run_names_the_table_row_without_a_name(data_tab, tmp_path):
    data_file = tmp_path / 'data.csv'
    # table rows are numbered without the blank line of the file
    data_file.write_text('DMU,I,O\nA,2,1\n\n,4,3\nC,5,5\n')
    data_tab.show_loaded_data(str(data_file))
    run = RunMethodGUIMock(data_tab)
    run.run(Parameters())
    assert run.errors == ['Row 3 has no DMU name.']


def test_empty_rows_of_the_table_are_not_dmus(data_tab):
    data_tab.table.current_categories[:] = ['I', 'O']
    data_tab.data.extend([['A', '2', '1'], ['', '', ''], [], ['B', '4', '3']])
    coefficients, has_same_dmus = data_tab.read_coefficients()
    assert list(coefficients) == ['A', 'B']
    assert has_same_dmus is False
    data_tab.data.extend([['', '', ''], ['A', '5', '5']])
    run = RunMethodGUIMock(data_tab)
    run.run(Parameters())
    # the empty rows keep their place in the numbering
    assert run.errors == [
        'DMU <A> appears more than once, in rows 2 and 7.']


def _marked_rows(data_tab):
    ''' Table rows (the headings are row 0) with a marked name cell.
    '''
    marked = []
    for row, cells in enumerate(data_tab.table.cells):
        for col, cell in enumerate(cells):
            if str(cell.cget('style')) == MARKED_CELL_STYLE:
                assert col == 0
                marked.append(row)
    return marked


def _load(data_tab, tmp_path, text, name='data.csv'):
    data_file = tmp_path / name
    data_file.write_text(text)
    data_tab.show_loaded_data(str(data_file))
    return data_tab.table.cells


UNNAMED_SECOND_ROW = 'DMU,I,O\nA,2,1\n,4,3\nC,5,5\n'


def test_empty_name_of_a_row_with_values_is_marked(data_tab, tmp_path):
    _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    # not the empty rows below the data
    assert _marked_rows(data_tab) == [2]
    # a red background: red text shows nothing in an empty cell
    assert str(Style(data_tab).lookup(
        MARKED_CELL_STYLE, 'fieldbackground')) == MARKED_CELL_COLOUR


def test_mark_goes_with_a_name_and_comes_back_without(data_tab, tmp_path):
    cells = _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    cells[2][0].text_value.set('B')
    assert _marked_rows(data_tab) == []
    cells[2][0].text_value.set('')
    assert _marked_rows(data_tab) == [2]
    cells[1][0].text_value.set('  ')
    assert _marked_rows(data_tab) == [1, 2]


def test_mark_goes_with_an_automatic_name(data_tab, tmp_path):
    cells = _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    cells[2][1].text_value.set('6')
    assert cells[2][0].text_value.get() != ''
    assert _marked_rows(data_tab) == []


def test_mark_goes_when_the_values_are_cleared(data_tab, tmp_path):
    cells = _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    cells[2][1].delete(0, 'end')
    assert _marked_rows(data_tab) == [2]
    cells[2][2].delete(0, 'end')
    assert _marked_rows(data_tab) == []


def test_mark_goes_when_the_data_is_cleared(data_tab, tmp_path):
    _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    data_tab.clear_all()
    assert _marked_rows(data_tab) == []


def test_mark_goes_when_another_file_is_loaded(data_tab, tmp_path):
    _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    _load(data_tab, tmp_path, 'DMU,I,O\nA,2,1\nB,4,3\n', 'named.csv')
    assert _marked_rows(data_tab) == []


def test_mark_follows_its_row_between_pages(data_tab, tmp_path):
    text = 'DMU,I,O\nA,2,1\n,4,3\n' + ''.join(
        'D{0},1,1\n'.format(i) for i in range(100))
    _load(data_tab, tmp_path, text)
    rows_per_page = data_tab.table.nb_rows - 1
    assert rows_per_page < len(data_tab.data)
    assert _marked_rows(data_tab) == [2]
    data_tab.table.display_data(rows_per_page)
    assert _marked_rows(data_tab) == []
    data_tab.table.display_data(0)
    assert _marked_rows(data_tab) == [2]


def test_mark_goes_when_the_only_columns_with_values_are_removed(data_tab,
                                                                tmp_path):
    _load(data_tab, tmp_path, 'DMU,I,O\nA,2,1\n,4,\n')
    assert _marked_rows(data_tab) == [2]
    data_tab.table.remove_column(1)
    assert _marked_rows(data_tab) == []


def test_name_deleted_from_a_typed_row_is_marked(data_tab):
    cells = data_tab.table.cells
    cells[1][1].text_value.set('5')
    assert _marked_rows(data_tab) == []
    cells[1][0].delete(0, 'end')
    assert _marked_rows(data_tab) == [1]


@pytest.mark.parametrize('value', ['abc', '"8,5"'])
@pytest.mark.parametrize('index', [1, 60])  # on page 1 and on a later page
def test_unnamed_row_with_a_text_value_is_not_named_on_load(
        data_tab, tmp_path, value, index):
    rows = ['D{0},1,1'.format(i) for i in range(100)]
    rows[index] = ',{0},1'.format(value)
    cells = _load(data_tab, tmp_path, 'DMU,I,O\n' + '\n'.join(rows) + '\n')
    per_page = data_tab.table.nb_rows - 1
    start = index // per_page * per_page
    assert (start > 0) == (index == 60)
    data_tab.table.display_data(start)
    table_row = index - start + 1
    assert cells[table_row][1].text_value.get() == value.strip('"')
    assert cells[table_row][0].text_value.get() == ''
    assert data_tab.data[index][0] == ''
    assert _marked_rows(data_tab) == [table_row]
    assert '*' not in data_tab.panel.cget('text')
    run = RunMethodGUIMock(data_tab)
    run.run(Parameters())
    assert run.errors == ['Row {0} has no DMU name.'.format(index + 2)]


@pytest.mark.parametrize('value', ['abc', '8,5'])
def test_typing_a_text_value_names_an_unnamed_row(data_tab, tmp_path, value):
    cells = _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    cells[2][1].text_value.set(value)
    name = cells[2][0].text_value.get()
    assert name.startswith('DMU')
    assert data_tab.data[1][:2] == [name, value]
    assert data_tab.panel.cget('text').endswith('*')


class SolvingRunMethodGUIMock(RunMethodGUIMock):
    ''' Solves the models, keeping the warnings and solutions.
    '''
    def __init__(self, data_tab):
        super().__init__(data_tab)
        self.warnings = []
        self.solutions = []

    def show_warning(self, message):
        self.warnings.append(message)

    def validate_weights_if_needed(self):
        pass

    def init_before_run(self, nb_models, coefficients):
        pass

    def decorate_model(self, model_obj):
        return model_obj

    def post_process_solutions(self, solutions, *args):
        self.solutions = solutions


@pytest.mark.parametrize('extension', ['csv', 'xlsx'])
def test_note_left_of_the_table_in_the_window(data_tab, tmp_path, extension):
    rows = [[None, 'DMU', 'I', 'O'], [None, 'A', 2, 3], [None, 'B', 1, 4],
            [None, 'C', 3, 5], ['Source: Stats NZ']]
    data_file = tmp_path / ('data.' + extension)
    if extension == 'csv':
        data_file.write_text(''.join(
            ','.join('' if value is None else str(value) for value in row) +
            '\n' for row in rows))
    else:
        workbook = openpyxl.Workbook()
        for row in rows:
            workbook.active.append(row)
        workbook.save(data_file)
    data_tab.show_loaded_data(str(data_file))
    assert data_tab.table.cells[0][0].get() == 'DMU'
    assert data_tab.table.cells[4][0].get() == 'Source: Stats NZ'
    assert _marked_rows(data_tab) == []

    params = Parameters()
    for name, value in (('INPUT_CATEGORIES', 'I'), ('OUTPUT_CATEGORIES', 'O'),
                        ('DEA_FORM', 'env'), ('RETURN_TO_SCALE', 'CRS'),
                        ('ORIENTATION', 'input')):
        params.update_parameter(name, value)
    run = SolvingRunMethodGUIMock(data_tab)
    run.run(params)
    assert run.errors == []
    assert run.warnings == [
        '1 DMU(s) left out because of missing values: '
        'Source: Stats NZ (no value for I, O)']
    assert len(run.solutions[0].efficiency_scores) == 3


BLANK_HEADING = 'DMU,I,,O\nA,2,5,1\nB,4,1,3\n'
BLANK_C = 'Column C has values but no heading. Type a heading to use it.'


def _box_states(data_tab, column):
    """ States of the input and output boxes of a table column, from 1.
    """
    return [str(box.cget('state'))
            for box in data_tab.table.get_check_boxes(column - 1)]


def test_column_without_heading_is_shown_and_cannot_be_chosen(data_tab,
                                                              tmp_path):
    cells = _load(data_tab, tmp_path, BLANK_HEADING)
    assert data_tab.warnings == [BLANK_C]
    assert [cells[0][col].text_value.get() for col in range(4)] == [
        'DMU', 'I', '', 'O']
    assert [cells[1][col].text_value.get() for col in range(4)] == [
        'A', '2.0', '5.0', '1.0']
    assert data_tab.table.current_categories == ['I', '', 'O']
    assert data_tab.data == [['A', 2, 5, 1], ['B', 4, 1, 3]]
    assert _box_states(data_tab, 2) == ['disabled', 'disabled']
    assert _box_states(data_tab, 1) == ['normal', 'normal']
    assert _box_states(data_tab, 3) == ['normal', 'normal']
    assert '*' not in data_tab.panel.cget('text')


def test_typed_heading_is_used_and_deleted_heading_is_not(data_tab, tmp_path):
    cells = _load(data_tab, tmp_path, BLANK_HEADING)
    cells[0][2].text_value.set('New')
    assert _box_states(data_tab, 2) == ['normal', 'normal']
    assert data_tab.table.current_categories == ['I', 'New', 'O']
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients['A'] == [2, 5, 1]
    cells[0][2].text_value.set('')
    assert _box_states(data_tab, 2) == ['disabled', 'disabled']
    assert data_tab.table.current_categories == ['I', '', 'O']
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients['A'] == [2, 1]


def test_last_column_without_heading(data_tab, tmp_path):
    _load(data_tab, tmp_path, 'DMU,I,O,\nA,2,1,x\nB,4,3,7\n')
    assert data_tab.table.current_categories == ['I', 'O', '']
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients['B'] == [4, 3]
    data_tab.table.remove_column(3)
    assert data_tab.data == [['A', 2, 1], ['B', 4, 3]]


def test_column_without_heading_keeps_it_empty_between_pages(data_tab,
                                                            tmp_path):
    cells = _load(data_tab, tmp_path, 'DMU,I,,O\n' + ''.join(
        'D{0},1,{0},1\n'.format(i) for i in range(100)))
    per_page = data_tab.table.nb_rows - 1
    for start in [per_page, 0]:
        data_tab.table.display_data(start)
        assert cells[0][2].text_value.get() == ''
        assert cells[1][2].text_value.get() == '{0}.0'.format(start)
        assert _box_states(data_tab, 2) == ['disabled', 'disabled']
    # a heading deleted by the user stays deleted too
    cells[0][1].text_value.set('')
    data_tab.table.display_data(per_page)
    assert cells[0][1].text_value.get() == ''


def test_column_without_heading_is_saved(data_tab, tmp_path):
    _load(data_tab, tmp_path, BLANK_HEADING)
    data_tab.file_to_save = str(tmp_path / 'saved.xlsx')
    data_tab.save_data_as()
    data_tab.show_loaded_data(data_tab.file_to_save)
    assert data_tab.table.current_categories == ['I', '', 'O']
    assert data_tab.data == [['A', 2, 5, 1], ['B', 4, 1, 3]]
    assert data_tab.warnings == [BLANK_C, BLANK_C]


def test_one_warning_names_every_column_without_a_heading(data_tab, tmp_path):
    _load(data_tab, tmp_path, 'DMU,I,,O,\nA,2,5,1,6\n')
    assert data_tab.warnings == [
        BLANK_C + '\n' + BLANK_C.replace('Column C', 'Column E')]


def test_no_warning_when_every_column_has_a_heading(data_tab, tmp_path):
    _load(data_tab, tmp_path, UNNAMED_SECOND_ROW)
    assert data_tab.warnings == []


NOTES = ('DMU,I,O\nA,2,1\nB,4,3\n\n,,,,Source:,Stats NZ\n'
         ',,,,Checked:,2025\n')


def test_notes_under_no_heading_are_not_marked_and_do_not_stop(data_tab,
                                                              tmp_path):
    cells = _load(data_tab, tmp_path, NOTES)
    assert cells[3][3].text_value.get() == 'Source:'
    assert _marked_rows(data_tab) == []
    assert RunMethodGUIMock(data_tab)._find_name_problems() is None
    coefficients, has_same_dmus = data_tab.read_coefficients()
    assert list(coefficients) == ['A', 'B']
    assert has_same_dmus is False


def test_typing_and_deleting_a_heading_over_a_nameless_row(data_tab,
                                                           tmp_path):
    cells = _load(data_tab, tmp_path, NOTES)
    cells[0][3].text_value.set('Note')
    assert _marked_rows(data_tab) == [3, 4]
    run = RunMethodGUIMock(data_tab)
    run.run(Parameters())
    assert run.errors == ['Rows 4 and 5 have no DMU name.']
    cells[0][3].text_value.set('')
    assert _marked_rows(data_tab) == []
    assert RunMethodGUIMock(data_tab)._find_name_problems() is None


def test_heading_change_marks_the_nameless_rows_of_every_page(data_tab,
                                                              tmp_path):
    rows = ''.join('D{0},1,1\n'.format(i) for i in range(100))
    cells = _load(data_tab, tmp_path,
                  'DMU,I,O\n' + rows + ',,,,Source:,Stats NZ\n')
    per_page = data_tab.table.nb_rows - 1
    start = 100 // per_page * per_page
    table_row = 100 - start + 1
    data_tab.table.display_data(start)
    assert _marked_rows(data_tab) == []
    cells[0][3].text_value.set('Note')
    assert _marked_rows(data_tab) == [table_row]
    data_tab.table.display_data(0)
    assert _marked_rows(data_tab) == []
    data_tab.table.display_data(start)
    assert _marked_rows(data_tab) == [table_row]
    cells[0][3].text_value.set('')
    assert _marked_rows(data_tab) == []


def test_nameless_row_without_a_heading_is_saved(data_tab, tmp_path):
    _load(data_tab, tmp_path, NOTES)
    data_tab.file_to_save = str(tmp_path / 'saved.csv')
    data_tab.save_data_as()
    data_tab.show_loaded_data(data_tab.file_to_save)
    assert data_tab.data[2][3:] == ['Source:', 'Stats NZ']
    assert data_tab.data[3][3:] == ['Checked:', 2025]
    assert _marked_rows(data_tab) == []


def test_nameless_row_with_a_value_under_a_heading_is_marked(data_tab,
                                                            tmp_path):
    _load(data_tab, tmp_path, 'DMU,I,O\nA,2,1\n,,4,,Source:,Stats NZ\n')
    assert _marked_rows(data_tab) == [2]
    run = RunMethodGUIMock(data_tab)
    run.run(Parameters())
    assert run.errors == ['Row 3 has no DMU name.']


DATE = datetime.datetime(2025, 3, 4)
TIME = datetime.time(13, 30)
DURATION = datetime.timedelta(hours=30)

# columns C to F hold a date, a time, a duration and a boolean
HEADED_DATES = [['DMU', 'I', 'When', 'At', 'Took', 'Flag', 'O'],
                ['A', 2, DATE, TIME, DURATION, True, 1],
                ['B', 4, DATE, TIME, DURATION, False, 3]]
UNHEADED_DATES = [['DMU', 'I', None, None, None, None, 'O'],
                  ['A', 2, DATE, TIME, DURATION, True, 1],
                  ['B', 4, DATE, TIME, DURATION, False, 3],
                  [],
                  [None, None, None, None, 'Updated:', DATE]]


def _callback_errors(data_tab):
    """ Returns a list that collects the errors Tk callbacks raise, which
        would otherwise only be printed.
    """
    errors = []
    data_tab._root().report_callback_exception = (
        lambda kind, value, traceback: errors.append(value))
    return errors


def _load_xlsx(data_tab, tmp_path, rows):
    data_file = tmp_path / 'data.xlsx'
    workbook = openpyxl.Workbook()
    for row in rows:
        workbook.active.append(row)
    workbook.save(data_file)
    data_tab.show_loaded_data(str(data_file))


def _typed(rows):
    return [[(value, type(value)) for value in row] for row in rows]


@pytest.mark.parametrize('rows, states', [
    (HEADED_DATES, ['normal', 'disabled', 'disabled', 'disabled', 'normal',
                    'normal']),
    (UNHEADED_DATES, ['normal', 'disabled', 'disabled', 'disabled',
                      'disabled', 'normal']),
])
def test_dates_load_and_keep_their_type_when_saved(data_tab, tmp_path, rows,
                                                   states):
    errors = _callback_errors(data_tab)
    _load_xlsx(data_tab, tmp_path, rows)
    assert errors == []
    cells = data_tab.table.cells
    assert [cells[1][col].text_value.get() for col in [2, 3, 4]] == [
        '2025-03-04 00:00:00', '13:30:00', '1 day, 6:00:00']
    assert [_box_states(data_tab, col)[0] for col in range(1, 7)] == states
    loaded = _typed(data_tab.data)
    # Save as, then Save over the same file
    data_tab.file_to_save = str(tmp_path / 'saved.xlsx')
    data_tab.save_data_as()
    data_tab.sheet_name = 'Data'
    data_tab.save_data()
    data_tab.show_loaded_data(data_tab.file_to_save)
    assert errors == []
    # numbers are saved as floats, the other values keep their type
    assert [[pair for pair in row if pair[1] not in (int, float)]
            for row in _typed(data_tab.data)] == [
        [pair for pair in row if pair[1] not in (int, float)]
        for row in loaded]


def test_dates_are_saved_to_csv_as_text(data_tab, tmp_path):
    errors = _callback_errors(data_tab)
    _load_xlsx(data_tab, tmp_path, HEADED_DATES)
    data_tab.file_to_save = str(tmp_path / 'saved.csv')
    data_tab.save_data_as()
    assert (tmp_path / 'saved.csv').read_text('utf-8-sig').splitlines()[1] == (
        'A,2,2025-03-04 00:00:00,13:30:00,"1 day, 6:00:00",True,1')
    data_tab.show_loaded_data(data_tab.file_to_save)
    assert errors == []


def _shown_rows(data_tab):
    """ Per table row below the headings, the text of each cell and the row
        of the data it writes to.
    """
    return [([cell.text_value.get() for cell in cells], cells[0].data_row)
            for cells in data_tab.table.cells[1:]]


def test_going_to_the_last_page_and_back_leaves_no_cells_behind(data_tab,
                                                              tmp_path):
    rows = ''.join('D{0},1,1\n'.format(i) for i in range(100))
    cells = _load(data_tab, tmp_path,
                  'DMU,I,O\n' + rows + ',,,,Source:,Stats NZ\n')
    per_page = data_tab.table.nb_rows - 1
    first_page = _shown_rows(data_tab)
    data_tab.table.display_data(100 // per_page * per_page)
    data_tab.table.display_data(0)
    assert _shown_rows(data_tab) == first_page
    assert not any('Source:' in texts for texts, _ in first_page)


def test_lone_value_without_a_heading_is_shown_and_saved(data_tab, tmp_path):
    cells = _load(data_tab, tmp_path, 'DMU,I,,O\nA,2,5,1\n,,7\n')
    assert cells[2][2].text_value.get() == '7.0'
    assert _marked_rows(data_tab) == []
    assert RunMethodGUIMock(data_tab)._find_name_problems() is None
    assert list(data_tab.read_coefficients()[0]) == ['A']
    data_tab.file_to_save = str(tmp_path / 'saved.csv')
    data_tab.save_data_as()
    assert (tmp_path / 'saved.csv').read_text('utf-8-sig').splitlines()[2] == (
        ',,7.0,')


def test_title_left_of_the_names_is_not_a_category(data_tab, tmp_path):
    data_tab.title_answer = False  # the first row has the headings
    cells = _load(data_tab, tmp_path,
                  'Bank data,,,\n,DMU,I,O\n,A,2,1\n,B,4,3\n')
    assert [[cells[row][col].text_value.get() for col in range(3)]
            for row in range(3)] == [
        ['', '', ''], ['DMU', 'I', 'O'], ['A', '2.0', '1.0']]
    assert data_tab.table.current_categories == ['', '']
    assert [_box_states(data_tab, col) for col in [1, 2]] == [
        ['disabled', 'disabled']] * 2
    assert data_tab.warnings == [
        BLANK_C + '\n' + BLANK_C.replace('Column C', 'Column D')]


TITLE_FILE = 'Bank branches 2025,,\n\nDMU,I,O\nA,2,1\nB,4,3\n'
TITLE_QUESTION = ('Row 1 looks like a title: Bank branches 2025. Use row 3 '
                  'as the headings? Row 3 has: DMU, I, O.')
TITLE_LEFT_OUT = ('Rows 1 to 2, above the headings, were left out. Saved data '
                  'will not include them.')


def _cell_texts(data_tab, row, nb_cols=3):
    return [data_tab.table.cells[row][col].text_value.get()
            for col in range(nb_cols)]


def test_yes_loads_the_offered_headings(data_tab, tmp_path):
    data_tab.title_answer = True
    _load(data_tab, tmp_path, TITLE_FILE)
    assert data_tab.title_questions == [TITLE_QUESTION]
    assert _cell_texts(data_tab, 0) == ['DMU', 'I', 'O']
    assert data_tab.data == [['A', 2, 1], ['B', 4, 3]]
    assert data_tab.warnings == [TITLE_LEFT_OUT]
    assert '*' not in data_tab.panel.cget('text')
    run = SolvingRunMethodGUIMock(data_tab)
    params = Parameters()
    for name, value in [('INPUT_CATEGORIES', 'I'),
                        ('OUTPUT_CATEGORIES', 'O'), ('DEA_FORM', 'env'),
                        ('RETURN_TO_SCALE', 'CRS'), ('ORIENTATION', 'input')]:
        params.update_parameter(name, value)
    run.run(params)
    # the table is run as shown, without asking again
    assert run.errors == []
    assert len(run.solutions) == 1
    assert len(data_tab.title_questions) == 1


def test_yes_also_names_the_columns_without_a_heading(data_tab, tmp_path):
    data_tab.title_answer = True
    _load(data_tab, tmp_path, 'Title\nDMU,I,,O\nA,2,5,1\n')
    assert data_tab.warnings == [
        'Row 1, above the headings, was left out. Saved data will not '
        'include it.\nColumn C has values but no heading. Type a heading to '
        'use it.']


def test_no_loads_the_first_row_as_the_headings(data_tab, tmp_path):
    data_tab.title_answer = False
    cells = _load(data_tab, tmp_path, TITLE_FILE)
    assert data_tab.title_questions == [TITLE_QUESTION]
    assert _cell_texts(data_tab, 0) == ['Bank branches 2025', '', '']
    assert data_tab.data == [['DMU', 'I', 'O'], ['A', 2, 1], ['B', 4, 3]]
    assert data_tab.warnings == [
        'Column B has values but no heading. Type a heading to use it.\n'
        'Column C has values but no heading. Type a heading to use it.']
    # the old row of headings is emptied and headings are typed instead
    for col in range(3):
        cells[1][col].delete(0, 'end')
    cells[0][1].text_value.set('I')
    cells[0][2].text_value.set('O')
    assert data_tab.table.current_categories == ['I', 'O']
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients == {'A': [2, 1], 'B': [4, 3]}


def test_cancel_keeps_the_loaded_data(data_tab, tmp_path):
    data_tab.show_loaded_data('tests/categorical_test.xlsx')
    params = data_tab.params_frame.params
    params.update_parameter('INPUT_CATEGORIES', 'I1')
    data_tab.params_frame.clear_all_called = False
    shown = data_tab.panel.cget('text')
    headings = _cell_texts(data_tab, 0)
    data = [list(row) for row in data_tab.data]
    saved_params = dict(params.params)
    assert data_tab.sheet_name == 'Sheet1'
    data_tab.title_answer = None
    _load(data_tab, tmp_path, TITLE_FILE)
    assert data_tab.title_questions == [TITLE_QUESTION]
    assert data_tab.panel.cget('text') == shown
    assert _cell_texts(data_tab, 0) == headings
    assert data_tab.data == data
    assert params.params == saved_params
    assert data_tab.sheet_name == 'Sheet1'
    assert data_tab.params_frame.clear_all_called is False
    assert data_tab.warnings == []


def test_title_is_asked_about_after_the_sheet_is_chosen(data_tab, tmp_path):
    workbook = openpyxl.Workbook()
    workbook.active.title = 'Notes'
    sheet = workbook.create_sheet('Sheet1')
    for row in [['Bank data'], ['DMU', 'I', 'O'], ['A', 2, 1]]:
        sheet.append(row)
    data_file = tmp_path / 'data.xlsx'
    workbook.save(data_file)
    data_tab.title_answer = True
    data_tab.show_loaded_data(str(data_file))
    assert data_tab.title_questions == [
        'Row 1 looks like a title: Bank data. Use row 2 as the headings? '
        'Row 2 has: DMU, I, O.']
    assert data_tab.sheet_name == 'Sheet1'
    assert data_tab.data == [['A', 2, 1]]


def test_title_question_has_yes_no_and_cancel(data_tab, monkeypatch):
    asked = []
    monkeypatch.setattr(data_tab_frame_gui, 'askyesnocancel',
                        lambda title, message: asked.append(message))
    assert DataTabFrame.ask_about_title(data_tab, 'Use row 2?') is None
    assert asked == ['Use row 2?']


@pytest.fixture
def app(request, monkeypatch):
    ''' The whole window, with the dialogues replaced.
    '''
    root = Tk()
    request.addfinalizer(root.destroy)
    main_frame = MainFrame(root)
    data_tab = main_frame.data_frame.data_tab
    data_tab.title_answer = None
    data_tab.ask_about_title = lambda question: data_tab.title_answer
    data_tab.show_warning = lambda message: None
    data_tab.errors = []
    data_tab.show_error = data_tab.errors.append
    # a warning that no test expects must fail, not block the tests
    for module in (params_frame_gui, options_frame_gui, table_gui):
        monkeypatch.setattr(module, 'showwarning',
                            lambda title, message: pytest.fail(message))
    return main_frame


def _load_params(app, tmp_path, name, data_text, inputs, outputs):
    data_file = tmp_path / (name + '.csv')
    data_file.write_text(data_text)
    _load_params_naming(app, tmp_path, str(data_file), inputs, outputs)
    return str(data_file)


def _load_params_naming(app, tmp_path, data_file, inputs, outputs):
    params_file = tmp_path / 'params.txt'
    params_file.write_text(
        '<DATA_FILE> {{{0}}}\n<INPUT_CATEGORIES> {{{1}}}\n'
        '<OUTPUT_CATEGORIES> {{{2}}}\n<DEA_FORM> {{env}}\n'
        '<ORIENTATION> {{input}}\n<RETURN_TO_SCALE> {{CRS}}\n'
        '<MULTIPLIER_MODEL_TOLERANCE> {{0}}\n'.format(
            data_file, inputs, outputs))
    app.params_frame._get_filename_for_load = lambda: str(params_file)
    app.params_frame.load_file()


def _window_state(app):
    params_frame = app.params_frame
    boxes = params_frame.str_var_for_input_output_boxes
    return (app.data_frame.data_tab.panel.cget('text'),
            list(app.data_frame.data_tab.data),
            dict(params_frame.params.params),
            params_frame.params_from_file_lbl.cget('text'),
            list(boxes.input_categories), list(boxes.output_categories),
            list(app.current_categories),
            sorted(params_frame.input_categories_frame.category_objects),
            sorted(params_frame.output_categories_frame.category_objects))


def test_cancel_after_loading_parameters_keeps_everything(app, tmp_path):
    _load_params(app, tmp_path, 'first', 'DMU,I,O\nA,2,1\n', 'I', 'O')
    before = _window_state(app)
    assert before[-2:] == (['I'], ['O'])
    _load_params(app, tmp_path, 'second', 'Title\nDMU,J,P\nA,2,1\n', 'J',
                 'P')
    assert _window_state(app) == before


def test_yes_after_loading_parameters_chooses_the_columns(app, tmp_path):
    app.data_frame.data_tab.title_answer = True
    data_file = _load_params(app, tmp_path, 'titled',
                             'Title\nDMU,J,P\nA,2,1\n', 'J', 'P')
    state = _window_state(app)
    assert state[0] == TEXT_FOR_PANEL + data_file
    assert state[1] == [['A', 2, 1]]
    assert state[-2:] == (['J'], ['P'])


def _sheet_values(data_file, sheet_name):
    ''' The cells of a sheet, without the empty columns of the table that
        are saved right of the data.
    '''
    sheet = openpyxl.load_workbook(data_file)[sheet_name]
    rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
    width = max(col + 1 for row in rows for col, value in enumerate(row)
                if value is not None)
    return [row[:width] for row in rows]


def _merged_workbook(tmp_path, rows, merged):
    ''' A workbook with a data sheet that has merged cells, and another
        sheet with merged cells of its own.
    '''
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Banks'
    for row in rows:
        sheet.append(row)
    for cells in merged:
        sheet.merge_cells(cells)
    other = workbook.create_sheet('Notes')
    other.append(['A note over two columns'])
    other.merge_cells('A1:B1')
    data_file = tmp_path / 'data.xlsx'
    workbook.save(data_file)
    return str(data_file)


def _check_other_sheet_is_left_alone(data_file):
    other = openpyxl.load_workbook(data_file)['Notes']
    assert [str(cells) for cells in other.merged_cells.ranges] == ['A1:B1']
    assert other['A1'].value == 'A note over two columns'


def test_saving_after_a_merged_title_keeps_the_headings(data_tab, tmp_path):
    data_file = _merged_workbook(
        tmp_path, [['Bank data'], ['DMU', 'I', 'O'], ['A', 2, 1]], ['A1:C1'])
    data_tab.my_sheet_name = 'Banks'
    data_tab.title_answer = True
    data_tab.show_loaded_data(data_file)
    data_tab.save_data()
    assert _sheet_values(data_file, 'Banks') == [['DMU', 'I', 'O'],
                                                 ['A', 2, 1]]
    _check_other_sheet_is_left_alone(data_file)
    data_tab.title_questions = []
    data_tab.show_loaded_data(data_file)
    assert data_tab.title_questions == []
    assert _cell_texts(data_tab, 0) == ['DMU', 'I', 'O']
    assert data_tab.data == [['A', 2, 1]]


def test_saving_keeps_what_is_typed_where_cells_were_merged(data_tab,
                                                             tmp_path):
    data_file = _merged_workbook(
        tmp_path, [['DMU', 'I', None], ['A', 2, 1], ['B', None, 3]],
        ['B1:C1', 'B2:B3'])
    data_tab.my_sheet_name = 'Banks'
    data_tab.show_loaded_data(data_file)
    data_tab.table.cells[0][2].text_value.set('O')
    data_tab.table.cells[2][1].text_value.set('4')
    data_tab.save_data()
    assert _sheet_values(data_file, 'Banks') == [
        ['DMU', 'I', 'O'], ['A', 2, 1], ['B', 4, 3]]
    _check_other_sheet_is_left_alone(data_file)


# a field longer than Python's csv module takes
LONG_FIELD = 'DMU,I,O\nA,' + '1' * 200000 + ',1\n'


def _unreadable_file(tmp_path, kind):
    if kind == 'csv that fails to parse':
        data_file = tmp_path / 'bad.csv'
        data_file.write_text(LONG_FIELD)
    elif kind == 'not an xlsx':
        data_file = tmp_path / 'bad.xlsx'
        data_file.write_text('DMU,I,O\n')
    elif kind == 'no permission':
        data_file = tmp_path / 'locked.csv'
        data_file.write_text('DMU,I,O\n')
    else:
        data_file = tmp_path / 'missing.csv'
    return str(data_file)


def _deny(monkeypatch, kind):
    if kind == 'no permission':
        def read(file_name, *args, **kwargs):
            raise PermissionError(13, 'Permission denied', file_name)
        monkeypatch.setattr(data_tab_frame_gui, 'read_data_table', read)


UNREADABLE = ['csv that fails to parse', 'not an xlsx', 'no permission',
              'missing']


@pytest.mark.parametrize('kind', UNREADABLE)
def test_failed_load_keeps_the_loaded_data(data_tab, tmp_path, monkeypatch,
                                           kind):
    _load(data_tab, tmp_path, 'DMU,I,O\nA,2,1\n', 'good.csv')
    data_tab.table.cells[1][1].text_value.set('3')
    shown = data_tab.panel.cget('text')
    assert shown.endswith('*')
    data_tab.params_frame.clear_all_called = False
    saved_params = dict(data_tab.params_frame.params.params)
    data_file = _unreadable_file(tmp_path, kind)
    _deny(monkeypatch, kind)
    data_tab.file_to_load = data_file
    data_tab.load_file()
    assert len(data_tab.errors) == 1
    assert data_tab.errors[0].startswith(
        'Cannot load data file: ' + data_file + '. Nothing was changed. (')
    assert data_tab.panel.cget('text') == shown
    assert data_tab.data == [['A', '3', 1]]
    assert data_tab.params_frame.params.params == saved_params
    assert data_tab.params_frame.clear_all_called is False
    assert data_tab.data_from_params_file.get() == ''


@pytest.mark.parametrize('kind', UNREADABLE[:-1])
def test_parameters_naming_a_bad_data_file_change_nothing(app, tmp_path,
                                                          monkeypatch, kind):
    _load_params(app, tmp_path, 'first', 'DMU,I,O\nA,2,1\n', 'I', 'O')
    before = _window_state(app)
    data_tab = app.data_frame.data_tab
    data_file = _unreadable_file(tmp_path, kind)
    _deny(monkeypatch, kind)
    _load_params_naming(app, tmp_path, data_file, 'O', 'I')
    assert _window_state(app) == before
    assert len(data_tab.errors) == 1
    assert data_tab.data_from_params_file.get() == ''


def test_parameters_naming_a_missing_data_file_leave_the_data(app, tmp_path):
    _load_params(app, tmp_path, 'first', 'DMU,I,O\nA,2,1\n', 'I', 'O')
    before = _window_state(app)
    warned = []
    app.params_frame._show_warning = warned.append
    data_file = str(tmp_path / 'missing.csv')
    _load_params_naming(app, tmp_path, data_file, 'O', 'I')
    state = _window_state(app)
    # the data, and the columns chosen for it, are not the new file's
    assert state[:2] == before[:2]
    assert state[-3:] == before[-3:]
    for name in ['DATA_FILE', 'INPUT_CATEGORIES', 'OUTPUT_CATEGORIES']:
        assert state[2][name] == before[2][name]
    assert warned == [data_file]


def test_cancel_in_the_sheet_dialogue_after_loading_parameters(app, tmp_path):
    _load_params(app, tmp_path, 'first', 'DMU,I,O\nA,2,1\n', 'I', 'O')
    before = _window_state(app)
    workbook = openpyxl.Workbook()
    workbook.create_sheet('Second')
    data_file = tmp_path / 'two.xlsx'
    workbook.save(data_file)
    data_tab = app.data_frame.data_tab
    data_tab.call_dialog = lambda names: ''
    _load_params_naming(app, tmp_path, str(data_file), 'O', 'I')
    assert _window_state(app) == before
    assert data_tab.errors == []
    assert data_tab.data_from_params_file.get() == ''


FOUR_COLUMNS = 'DMU,I,J,K,O\nA,2,10,100,7\nB,4,20,200,3\nC,5,30,300,5\n'


def _solve(app, inputs, outputs):
    """ Ticks the boxes of the named columns, solves VRS input oriented and
        returns the score of each DMU.
    """
    table = app.data_frame.data_tab.table
    for col in range(1, table.nb_cols):
        for box, names in zip(table.get_check_boxes(col - 1),
                              (inputs, outputs)):
            if box.get_category() in names and box.var.get() == 0:
                box.invoke()
    return _scores(app)


def _scores(app):
    params = app.params_frame.params
    for name, value in (('DEA_FORM', 'env'), ('RETURN_TO_SCALE', 'VRS'),
                        ('ORIENTATION', 'input')):
        params.update_parameter(name, value)
    run = SolvingRunMethodGUIMock(app.data_frame.data_tab)
    run.frame.construct_categories = app.construct_categories
    run.run(params)
    assert run.errors == []
    solution = run.solutions[0]
    return {solution._input_data.get_dmu_user_name(dmu): round(score, 6)
            for dmu, score in solution.efficiency_scores.items()}


def test_removing_an_unused_column_changes_no_score(app, tmp_path):
    _load(app.data_frame.data_tab, tmp_path, FOUR_COLUMNS)
    scores = {'A': 1, 'B': 0.875, 'C': 1}
    assert _solve(app, ['I'], ['K']) == scores
    app.data_frame.data_tab.table.remove_column(2)
    assert _scores(app) == scores
    assert app.current_categories == ['I', 'K', 'O']


@pytest.mark.parametrize('columns', [
    [1], [2], [4], [2, 2], [1, 3], [4, 3], [1, 1, 1]])
def test_remove_columns_then_edit_and_save(data_tab, tmp_path, columns):
    cells = _load(data_tab, tmp_path, FOUR_COLUMNS)
    expected = [line.split(',') for line in FOUR_COLUMNS.split()]
    for column in columns:
        assert data_tab.table.remove_column(column)
        for row in expected:
            del row[column]
    _check_table(data_tab, expected)
    last = len(expected[0]) - 1
    cells[2][last].text_value.set('8')
    expected[2][last] = '8'
    cells[0][last].text_value.set('New')
    expected[0][last] = 'New'
    _check_table(data_tab, expected)
    data_tab.file_to_save = str(tmp_path / 'saved.xlsx')
    data_tab.save_data_as()
    data_tab.show_loaded_data(data_tab.file_to_save)
    _check_table(data_tab, expected)


def _number(value):
    return value if value == '' else float(value)


def _check_table(data_tab, expected, start=0, kept=None):
    """ Compares the table with rows of text, the headings first: what is
        shown from data row start on, and the data a run and a save use.
        kept is the name that each chosen column keeps, '' for the others.
    """
    table = data_tab.table
    headings, rows = expected[0], expected[1:]
    nb_cols = len(headings)
    assert table.nb_cols == nb_cols
    assert len(table.frames) == len(table.col_checkboxes) == nb_cols - 1
    for col, frame in enumerate(table.frames):
        assert int(frame.grid_info()['column']) == col + 2
    for row_index, row_cells in enumerate(table.cells):
        assert len(row_cells) == nb_cols
        for col, cell in enumerate(row_cells):
            assert int(cell.grid_info()['column']) == col + 1
    assert [cell.get() for cell in table.cells[0]] == headings
    for row_index, row_cells in enumerate(table.cells[1:]):
        data_row = start + row_index
        shown = [cell.get() for cell in row_cells]
        if data_row < len(rows):
            assert shown[0] == rows[data_row][0]
            assert ([_number(value) for value in shown[1:]] ==
                    [_number(value) for value in rows[data_row][1:]])
            assert [(cell.data_row, cell.data_column)
                    for cell in row_cells] == [
                        (data_row, col) for col in range(nb_cols)]
        else:
            assert shown == [''] * nb_cols
            assert [cell.data_row for cell in row_cells] == [-1] * nb_cols
    assert [[str(row[0])] + [_number(value) for value in row[1:]]
            for row in data_tab.data] == [
                [row[0]] + [_number(value) for value in row[1:]]
                for row in rows]
    # a chosen column whose heading is emptied keeps its name
    names = [heading or (kept[col] if kept else '')
             for col, heading in enumerate(headings)]
    # a column is used if it has a name and a value
    used = [col for col in range(1, nb_cols) if names[col] and
            any(row[col] for row in rows)]
    categories = table.current_categories
    assert len(categories) <= nb_cols - 1
    categories = categories + [''] * (nb_cols - 1 - len(categories))
    assert categories == [names[col] if col in used else ''
                          for col in range(1, nb_cols)]
    for col in range(1, nb_cols):
        assert _box_states(data_tab, col) == (
            ['normal'] * 2 if col in used else ['disabled'] * 2)
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients == {
        row[0]: [None if row[col] == '' else float(row[col]) for col in used]
        for row in rows if row[0] or any(row[col] for col in used)}


def test_remove_column_on_page_two_then_edit_and_save(data_tab, tmp_path):
    expected = [['DMU', 'I', 'J', 'K', 'O']] + [
        ['D{0}'.format(i), str(i + 1), str(i + 2), str(i + 3), str(i + 4)]
        for i in range(100)]
    cells = _load(data_tab, tmp_path,
                  ''.join(','.join(row) + '\n' for row in expected))
    per_page = data_tab.table.nb_rows - 1
    data_tab.navigation_frame.show_next_page()
    data_tab.table.remove_column(2)
    for row in expected:
        del row[2]
    _check_table(data_tab, expected, per_page)
    cells[1][2].text_value.set('8')
    expected[per_page + 1][2] = '8'
    _check_table(data_tab, expected, per_page)
    data_tab.navigation_frame.show_prev_page()
    _check_table(data_tab, expected)
    data_tab.file_to_save = str(tmp_path / 'saved.xlsx')
    data_tab.save_data_as()
    data_tab.show_loaded_data(data_tab.file_to_save)
    _check_table(data_tab, expected)


def test_remove_column_among_columns_without_headings(data_tab, tmp_path):
    _load(data_tab, tmp_path, 'DMU,I,,O,\nA,2,5,1,9\nB,4,1,3,8\n')
    data_tab.table.remove_column(1)
    assert data_tab.table.current_categories == ['', 'O', '']
    assert data_tab.data == [['A', 5, 1, 9], ['B', 1, 3, 8]]
    coefficients, _ = data_tab.read_coefficients()
    assert coefficients == {'A': [1], 'B': [3]}


def test_remove_column_that_is_not_in_the_categories(data_tab, tmp_path):
    # a number is not allowed as a heading, so a column added with one is
    # not in the list of categories, but its values are in the data
    cells = _load(data_tab, tmp_path, 'DMU,I,O\nA,2,1\nB,4,3\n')
    data_tab.table.add_column()
    cells[0][3].text_value.set('5')
    cells[1][3].text_value.set('9')
    assert data_tab.table.current_categories == ['I', 'O']
    data_tab.table.remove_column(3)
    assert data_tab.data == [['A', 2, 1], ['B', 4, 3]]
    assert data_tab.table.current_categories == ['I', 'O']


def test_removing_a_repeated_heading_keeps_the_first_chosen(app, tmp_path):
    cells = _load(app.data_frame.data_tab, tmp_path, FOUR_COLUMNS)
    _solve(app, ['I'], ['K'])
    cells[0][2].text_value.set('I')  # not allowed: shown in red
    app.data_frame.data_tab.table.remove_column(2)
    frame = app.params_frame.input_categories_frame
    assert list(frame.category_objects) == ['I']
    assert _scores(app) == {'A': 1, 'B': 0.875, 'C': 1}


@pytest.mark.parametrize('nb_dmus, seed', [(6, 2), (90, 4)])
def test_random_edits_removals_and_page_turns(app, tmp_path, nb_dmus, seed):
    random = Random(seed)
    data_tab = app.data_frame.data_tab
    table = data_tab.table
    navigation = data_tab.navigation_frame
    model = [['DMU', 'H1', 'H2', '', 'H4', 'H5', 'H6', 'H7']]
    model += [['D{0}'.format(i)] + [str(random.randint(1, 999))
                                    for _ in model[0][1:]]
              for i in range(nb_dmus)]
    _load(data_tab, tmp_path, ''.join(','.join(row) + '\n' for row in model))
    per_page = table.nb_rows - 1
    one_page = nb_dmus < per_page
    assert one_page == (nb_dmus == 6)
    ticked = [None] * len(model[0])  # 0 input, 1 output, per column
    kept = [''] * len(model[0])  # names of the ticked columns
    start = 0
    new_heading = 0
    for _ in range(60):
        nb_cols = len(model[0])
        action = random.choice(
            ['value', 'value', 'heading', 'tick', 'tick', 'remove', 'page'] +
            (['add'] if one_page else []))
        col = random.randrange(1, nb_cols)
        if action == 'add':
            table.add_column()
            new_heading += 1
            table.cells[0][nb_cols].text_value.set(
                'N{0}'.format(new_heading))
            model[0].append('N{0}'.format(new_heading))
            for row_index, row in enumerate(model[1:]):
                value = str(random.randint(1, 999))
                table.cells[row_index + 1][nb_cols].text_value.set(value)
                row.append(value)
            ticked.append(None)
            kept.append('')
        elif action == 'value':
            shown = min(per_page, len(model) - 1 - start)
            row = random.randrange(shown)
            value = str(random.randint(1, 999))
            name = 'Category{0}'.format(col - 1)
            if not model[0][col]:
                if name in model[0] or name in kept[:col] + kept[col + 1:]:
                    continue  # the made-up heading would be repeated
                model[0][col] = name
            table.cells[row + 1][col].text_value.set(value)
            model[start + row + 1][col] = value
        elif action == 'heading':
            new_heading += 1
            heading = random.choice(['', 'N{0}'.format(new_heading)])
            table.cells[0][col].text_value.set(heading)
            model[0][col] = heading
        elif action == 'tick' and str(
                table.get_check_boxes(col - 1)[0].cget('state')) == 'normal':
            kind = random.randrange(2)
            table.get_check_boxes(col - 1)[kind].invoke()
            ticked[col] = None if ticked[col] == kind else kind
        elif action == 'remove' and nb_cols > 2:
            assert table.remove_column(col)
            for row in model:
                del row[col]
            del ticked[col]
            del kept[col]
        elif action == 'page':
            page = random.randrange((len(model) - 2) // per_page + 1)
            navigation.current_page_str.set(page + 1)
            navigation.on_page_change()
            start = page * per_page
        kept = [(heading or name) if box is not None else ''
                for heading, name, box in zip(model[0], kept, ticked)]
        _check_table(data_tab, model, start, kept)
        chosen = [sorted(kept[col] for col in range(1, len(model[0]))
                         if ticked[col] == kind)
                  for kind in (0, 1)]
        assert [[box.var.get() for box in table.get_check_boxes(col - 1)]
                for col in range(1, len(model[0]))] == [
                    [int(ticked[col] == 0), int(ticked[col] == 1)]
                    for col in range(1, len(model[0]))]
        for kind, frame in enumerate((app.params_frame.input_categories_frame,
                                      app.params_frame.output_categories_frame
                                      )):
            assert sorted(frame.category_objects) == chosen[kind]


def _run_window(app, monkeypatch):
    ''' Presses Run and returns the errors shown.
    '''
    errors = []
    monkeypatch.setattr(run_routine, 'showerror',
                        lambda title, message: errors.append(message))
    monkeypatch.setattr(run_routine, 'showwarning',
                        lambda title, message: pytest.fail(message))
    app.run()
    return errors


def _open(app, tmp_path, text, name='data.csv'):
    data_file = tmp_path / name
    data_file.write_text(text)
    app.data_frame.data_tab.show_loaded_data(str(data_file))
    return app.data_frame.data_tab.table


def _tick(table, column, output=False):
    table.get_check_boxes(column - 1)[int(output)].invoke()


def _ticked(table, column):
    return [box.var.get() for box in table.get_check_boxes(column - 1)]


def _states(table, column):
    return [str(box.cget('state'))
            for box in table.get_check_boxes(column - 1)]


def _is_marked(table, column):
    return str(table.cells[0][column].cget('style')) == MARKED_CELL_STYLE


def _solved(app):
    return '*' in app.data_frame.tab(1, option='text')


def _choices(app):
    ''' Everything that a run is told about the columns.
    '''
    params = app.params_frame.params
    frames = (app.params_frame.input_categories_frame,
              app.params_frame.output_categories_frame)
    names = ['INPUT_CATEGORIES', 'OUTPUT_CATEGORIES',
             'NON_DISCRETIONARY_CATEGORIES', 'WEAKLY_DISPOSAL_CATEGORIES',
             'CATEGORICAL_CATEGORY', 'ABS_WEIGHT_RESTRICTIONS']
    return ({name: params.get_set_of_parameters(name) for name in names},
            [{category: [var.get() for var in options[:2]]
              for category, options in frame.options.items()}
             for frame in frames],
            app.params_frame.weight_tab.abs_weights.text.get('1.0', 'end')
            .split())


GOOD = 'DMU,I1,I2,O1\nA,2,5,1\nB,4,2,1\nC,3,3,1\n'


def _choose_all(app, table):
    _tick(table, 1)
    _tick(table, 2)
    _tick(table, 3, output=True)
    frame = app.params_frame.input_categories_frame
    frame.category_objects['I1'][1].invoke()  # non-discretionary
    frame.category_objects['I2'][2].invoke()  # weakly disposable
    weights = app.params_frame.weight_tab
    weights.abs_weights.text.insert('1.0', 'I2 <= 5')
    weights.on_validate_weights()


def _remove_rows(app, *rows):
    """Ticks rows and clicks Remove row(s)."""
    modifier = app.data_frame.data_tab.table_modifier_frame
    for row in rows:
        modifier.table.row_checkboxes[row][1].set(1)
    modifier.remove_rows()


@pytest.mark.parametrize('bad, message', [
    ('8,5', 'DMU <B> has <8,5> for category <I2>, which is not a number. '
            'Correct it, or stop using I2.'),
    ('-5', 'DMU <B> has the value -5 for category <I2>. Values must not be '
           'negative. Correct it, or stop using I2.'),
])
def test_chosen_column_with_a_bad_cell_stays_chosen(app, tmp_path,
                                                    monkeypatch, bad,
                                                    message):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    before = _choices(app)
    table.cells[2][2].text_value.set(bad)
    assert _ticked(table, 2) == [1, 0]
    assert _states(table, 2) == ['normal', 'normal']
    assert _is_marked(table, 2)
    assert not _is_marked(table, 1)
    assert _choices(app) == before
    assert _run_window(app, monkeypatch) == [message]
    assert not _solved(app)
    table.cells[2][2].text_value.set('2')
    assert not _is_marked(table, 2)
    assert _choices(app) == before
    assert _run_window(app, monkeypatch) == []
    assert _solved(app)


def test_bad_column_can_be_unticked(app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    # I1 will be the only input: it must be discretionary
    app.params_frame.input_categories_frame.category_objects['I1'][1].invoke()
    table.cells[2][2].text_value.set('x')
    _tick(table, 2)
    assert _ticked(table, 2) == [0, 0]
    assert _states(table, 2) == ['disabled', 'disabled']
    assert not _is_marked(table, 2)
    assert app.params_frame.params.get_set_of_parameters(
        'INPUT_CATEGORIES') == {'I1'}
    app.params_frame.weight_tab.abs_weights.delete_weights()
    assert _run_window(app, monkeypatch) == []


@pytest.mark.parametrize('heading, message', [
    ('', 'Column C is chosen, but it has no heading.'),
    ('I1', 'Column C is chosen, but its heading <I1> can\'t be used.'),
    ('1.5', 'Column C is chosen, but its heading <1.5> can\'t be used.'),
    ('a;b', 'Column C is chosen, but its heading <a;b> can\'t be used.'),
])
def test_chosen_column_keeps_its_choice_under_a_bad_heading(
        app, tmp_path, monkeypatch, heading, message):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    before = _choices(app)
    table.cells[0][2].text_value.set(heading)
    assert _ticked(table, 2) == [1, 0]
    assert _states(table, 2) == ['normal', 'normal']
    assert _is_marked(table, 2)
    assert _choices(app) == before
    assert _run_window(app, monkeypatch) == [message]
    table.cells[0][2].text_value.set('I2')
    assert not _is_marked(table, 2)
    assert _choices(app) == before
    assert _run_window(app, monkeypatch) == []


def test_parameters_follow_a_heading_typed_again(app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    # one key at a time, as a user would
    for heading in ['I', '', 'N', 'Ne', 'New']:
        table.cells[0][2].text_value.set(heading)
    params, frames, weights = _choices(app)
    assert params['INPUT_CATEGORIES'] == {'I1', 'New'}
    assert params['WEAKLY_DISPOSAL_CATEGORIES'] == {'New'}
    assert params['NON_DISCRETIONARY_CATEGORIES'] == {'I1'}
    assert params['ABS_WEIGHT_RESTRICTIONS'] == {'New <= 5'}
    assert frames[0] == {'I1': [1, 0], 'New': [0, 1]}
    assert weights == ['New', '<=', '5']
    assert _run_window(app, monkeypatch) == []


def test_categorical_column_stays_chosen(app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, 'DMU,I1,O1,G\nA,2,1,1\nB,4,1,2\n')
    _tick(table, 1)
    _tick(table, 2, output=True)
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('G')
    table.cells[1][3].text_value.set('x')
    assert choice.get() == 'G'
    assert _is_marked(table, 3)
    assert _run_window(app, monkeypatch) == [
        'DMU <A> has <x> for category <G>, which is not a number. Correct it, '
        'or stop using G.']
    table.cells[0][3].text_value.set('')
    assert choice.get() == 'G'
    assert _run_window(app, monkeypatch) == [
        'Column D is chosen, but it has no heading.']
    table.cells[0][3].text_value.set('Group')
    assert choice.get() == 'Group'
    choice.set('')
    assert not _is_marked(table, 3)
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _run_window(app, monkeypatch) == []


def test_second_of_two_same_headings_can_be_chosen_after_removing_the_first(
        app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, 'DMU,A,H,H\nx,1,2,3\ny,2,2,4\n')
    assert _states(table, 2) == ['normal', 'normal']
    assert _states(table, 3) == ['disabled', 'disabled']
    table.remove_column(2)
    assert _states(table, 2) == ['normal', 'normal']
    _tick(table, 1)
    _tick(table, 2, output=True)
    assert _run_window(app, monkeypatch) == []


def test_removing_the_categorical_column_unchooses_it(app, tmp_path):
    table = _open(app, tmp_path, 'DMU,I1,G\nA,2,1\nB,4,2\n')
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('G')
    table.remove_column(2)
    assert choice.get() == ''


def test_clear_all_unchooses_everything(app, tmp_path):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    app.data_frame.data_tab.clear_all()
    for column in (1, 2, 3):
        assert _ticked(table, column) == [0, 0]
        assert _states(table, column) == ['disabled', 'disabled']
        assert not _is_marked(table, column)
    assert app.current_categories == []


def test_parameters_naming_a_bad_column_keep_it_chosen(app, tmp_path,
                                                       monkeypatch):
    warnings = []
    app.params_frame.show_load_warning = warnings.append
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,I2,O1\nA,2,x,1\nB,4,2,1\n')
    _load_params_naming(app, tmp_path, str(data_file), 'I1;I2', 'O1')
    table = app.data_frame.data_tab.table
    assert warnings == [
        'DMU <A> has <x> for category <I2>, which is not a number. Correct '
        'it, or stop using I2.']
    assert _ticked(table, 2) == [1, 0]
    assert _states(table, 2) == ['normal', 'normal']
    assert _is_marked(table, 2)
    assert app.params_frame.params.get_set_of_parameters(
        'INPUT_CATEGORIES') == {'I1', 'I2'}
    assert _run_window(app, monkeypatch) == warnings


def test_parameters_naming_a_column_that_is_not_there(app, tmp_path):
    warnings = []
    app.params_frame.show_load_warning = warnings.append
    _load_params(app, tmp_path, 'data', GOOD, 'I1;I9', 'O1')
    assert warnings == [
        'The parameters name <I9>, which is not in the data.']
    assert app.params_frame.params.get_set_of_parameters(
        'INPUT_CATEGORIES') == {'I1'}


def test_unticking_frees_its_name_for_an_earlier_column(app, tmp_path):
    table = _open(app, tmp_path, GOOD)
    _tick(table, 2)
    table.cells[0][2].text_value.set('')
    table.cells[0][1].text_value.set('I2')  # still the name of column C
    assert _states(table, 1) == ['disabled', 'disabled']
    _tick(table, 2)
    assert _states(table, 1) == ['normal', 'normal']
    assert app.current_categories == ['I2', '', 'O1']


def test_parameters_naming_a_bad_categorical_column(app, tmp_path,
                                                    monkeypatch):
    warnings = []
    app.params_frame.show_load_warning = warnings.append
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,O1,G\nA,2,1,x\nB,4,1,2\n')
    params_file = tmp_path / 'params.txt'
    params_file.write_text(
        '<DATA_FILE> {{{0}}}\n<INPUT_CATEGORIES> {{I1}}\n'
        '<OUTPUT_CATEGORIES> {{O1}}\n<CATEGORICAL_CATEGORY> {{G}}\n'
        '<DEA_FORM> {{env}}\n<ORIENTATION> {{input}}\n'
        '<RETURN_TO_SCALE> {{CRS}}\n'
        '<MULTIPLIER_MODEL_TOLERANCE> {{0}}\n'.format(data_file))
    app.params_frame._get_filename_for_load = lambda: str(params_file)
    app.params_frame.load_file()
    table = app.data_frame.data_tab.table
    assert app.params_frame.options_frame.combobox_text_var.get() == 'G'
    assert _is_marked(table, 3)
    assert warnings == [
        'DMU <A> has <x> for category <G>, which is not a number. Correct '
        'it, or stop using G.']
    assert _run_window(app, monkeypatch) == warnings


REFUSED_CATEGORICAL = ('Category: <{0}> cannot be chosen as a categorical '
                       'variable')


@pytest.mark.parametrize('inputs, outputs', [
    ('I1;I2', 'O1'), ('I1', 'I2;O1')], ids=['input', 'output'])
def test_parameters_naming_a_categorical_column_in_use(app, tmp_path,
                                                       monkeypatch, inputs,
                                                       outputs):
    warnings = []
    app.params_frame.show_load_warning = warnings.append
    data_file = tmp_path / 'data.csv'
    data_file.write_text(GOOD)
    params_file = tmp_path / 'params.txt'
    params_file.write_text(
        '<DATA_FILE> {{{0}}}\n<INPUT_CATEGORIES> {{{1};I9}}\n'
        '<OUTPUT_CATEGORIES> {{{2}}}\n<CATEGORICAL_CATEGORY> {{I2}}\n'
        '<DEA_FORM> {{env}}\n<ORIENTATION> {{input}}\n'
        '<RETURN_TO_SCALE> {{CRS}}\n'
        '<MULTIPLIER_MODEL_TOLERANCE> {{0}}\n'.format(data_file, inputs,
                                                     outputs))
    app.params_frame._get_filename_for_load = lambda: str(params_file)
    app.params_frame.load_file()
    # one dialog for everything about the file
    assert warnings == [
        'The parameters name <I9>, which is not in the data.\n' +
        REFUSED_CATEGORICAL.format('I2')]
    assert app.params_frame.options_frame.combobox_text_var.get() == ''
    assert app.params_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''
    assert _run_window(app, monkeypatch) == []
    assert _solved(app)


def _record_option_warnings(monkeypatch):
    warnings = []
    monkeypatch.setattr(options_frame_gui, 'showwarning',
                        lambda title, message: warnings.append(message))
    return warnings


@pytest.mark.parametrize('output', [False, True], ids=['input', 'output'])
def test_ticking_the_categorical_column_unchooses_it(app, tmp_path,
                                                     monkeypatch, output):
    warnings = _record_option_warnings(monkeypatch)
    table = _open(app, tmp_path, GOOD)
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('I2')
    _tick(table, 2, output=output)
    assert warnings == [REFUSED_CATEGORICAL.format('I2')]
    assert choice.get() == ''
    assert app.params_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''
    assert _ticked(table, 2) == [int(not output), int(output)]


def test_ticking_a_column_that_only_the_parameters_have_as_categorical(
        app, tmp_path, monkeypatch):
    # a file named a categorical column that the data did not have yet
    warnings = _record_option_warnings(monkeypatch)
    table = _open(app, tmp_path, GOOD)
    app.params_frame.params.update_parameter('CATEGORICAL_CATEGORY', 'New')
    table.cells[0][2].text_value.set('New')
    _tick(table, 2)
    assert warnings == [REFUSED_CATEGORICAL.format('New')]
    assert app.params_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''


def test_categorical_column_cannot_take_the_name_of_an_input(app, tmp_path,
                                                             monkeypatch):
    table = _open(app, tmp_path, GOOD)
    _tick(table, 1)
    _tick(table, 3, output=True)
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('I2')
    table.cells[0][2].text_value.set('I1')
    assert choice.get() == 'I2'
    assert _is_marked(table, 2)
    assert _run_window(app, monkeypatch) == [
        'Column C is chosen, but its heading <I1> can\'t be used.']


def _categorical_box(app):
    ''' Returns the Categorical box, on screen so that it takes events.
    '''
    app.master.deiconify()
    app.update()
    return app.params_frame.options_frame.categorical_box


WHEEL_EVENTS = [('<MouseWheel>', {'delta': 120}),
                ('<Alt-MouseWheel>', {'delta': 120})]
if TkVersion >= 9:
    # acts on every 15th event only
    WHEEL_EVENTS.append(('<TouchpadScroll>', {'delta': 1, 'serial': 15}))


def _list_filled_by_opening(app, tmp_path):
    table = _open(app, tmp_path, GOOD)
    app.params_frame.options_frame.change_categorical_box()
    _tick(table, 1)
    _tick(table, 3, output=True)


def _list_filled_by_loading(app, tmp_path):
    _load_params(app, tmp_path, 'data', GOOD, 'I1', 'O1')
    table = app.data_frame.data_tab.table
    _tick(table, 1)  # unticked
    _tick(table, 1, output=True)
    _tick(table, 2)


@pytest.mark.parametrize('event, details', WHEEL_EVENTS,
                         ids=[event for event, _ in WHEEL_EVENTS])
@pytest.mark.parametrize('fill, free', [
    (_list_filled_by_opening, 'I2'), (_list_filled_by_loading, 'I1')],
    ids=['opened', 'loaded'])
def test_wheel_over_categorical_offers_no_ticked_column(
        app, tmp_path, monkeypatch, fill, free, event, details):
    warnings = _record_option_warnings(monkeypatch)
    fill(app, tmp_path)
    if fill is _list_filled_by_loading:
        _tick(app.data_frame.data_tab.table, 1, output=True)  # I1 free
    box = _categorical_box(app)
    box.event_generate(event, **details)
    app.update()
    assert box.get() == free
    assert app.params_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == free
    assert warnings == []


def test_arrow_keys_offer_no_ticked_column(app, tmp_path):
    _list_filled_by_opening(app, tmp_path)
    box = _categorical_box(app)
    box.focus_force()
    app.update()
    box.event_generate('<Up>')
    app.update()
    assert box.get() == ''
    box.event_generate('<Down>')  # opens the list
    app.update()
    assert box.tk.splitlist(box.cget('values')) == ('I2', '')
    box.tk.call('ttk::combobox::Unpost', box)


def test_categorical_refuses_a_ticked_column(app, tmp_path, monkeypatch):
    warnings = _record_option_warnings(monkeypatch)
    table = _open(app, tmp_path, GOOD)
    _tick(table, 1)
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('I1')
    assert warnings == [REFUSED_CATEGORICAL.format('I1')]
    assert choice.get() == ''
    assert app.params_frame.params.get_parameter_value(
        'CATEGORICAL_CATEGORY') == ''
    assert _ticked(table, 1) == [1, 0]


def _marks_to_load(app, tmp_path, monkeypatch, nb_columns):
    ''' Loads data with the given number of columns and returns how often a
        column was marked or unmarked.
    '''
    table = app.data_frame.data_tab.table
    calls = []
    mark = type(table)._mark_column

    def counted(table, col):
        calls.append(col)
        mark(table, col)

    monkeypatch.setattr(type(table), '_mark_column', counted)
    headings = ['H{0}'.format(col) for col in range(nb_columns)]
    _open(app, tmp_path, 'DMU,{0}\nA,{1}\n'.format(
        ','.join(headings), ','.join(['1'] * nb_columns)),
        'wide{0}.csv'.format(nb_columns))
    assert app.current_categories == headings
    return len(calls)


def test_marking_does_not_grow_with_the_square_of_the_columns(app, tmp_path,
                                                             monkeypatch):
    narrow = _marks_to_load(app, tmp_path, monkeypatch, 20)
    wide = _marks_to_load(app, tmp_path, monkeypatch, 40)
    # twice the columns, so about twice the marks, not four times
    assert wide < 2.5 * narrow


@pytest.mark.parametrize('first, second, last', [(1, 2, 3), (3, 2, 1)])
def test_a_chain_of_waiting_headings_is_all_taken(app, tmp_path, monkeypatch,
                                                  first, second, last):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    names = {column: table.cells[0][column].get() for column in (1, 2, 3)}
    # second waits for the name of last, and first for that of second
    table.cells[0][second].text_value.set(names[last])
    table.cells[0][first].text_value.set(names[second])
    table.cells[0][last].text_value.set('Z')
    headings = [table.cells[0][column].get() for column in (1, 2, 3)]
    assert app.current_categories == headings
    assert not any(_is_marked(table, column) for column in (1, 2, 3))
    assert _run_window(app, monkeypatch) == []


def _type_headings(table, headings, order):
    ''' Types the headings, given by column, in the given order of columns.
    '''
    for column in order:
        table.cells[0][column].text_value.set(headings[column])


@pytest.mark.parametrize('first, second', [(1, 2), (2, 1)])
def test_swapped_headings_rename_both_columns(app, tmp_path, monkeypatch,
                                              first, second):
    table = _open(app, tmp_path, 'DMU,I1,O1\nA,2,1\nB,4,3\n')
    _tick(table, 1)
    _tick(table, 2, output=True)
    before = _choices(app)
    headings = {1: 'O1', 2: 'I1'}
    _type_headings(table, headings, [first])
    # repeated: nothing changes yet
    assert app.current_categories == ['I1', 'O1']
    assert _is_marked(table, first)
    assert _choices(app) == before
    _type_headings(table, headings, [second])
    assert app.current_categories == ['O1', 'I1']
    assert _ticked(table, 1) == [1, 0]
    assert _ticked(table, 2) == [0, 1]
    params, frames, _ = _choices(app)
    assert params['INPUT_CATEGORIES'] == {'O1'}
    assert params['OUTPUT_CATEGORIES'] == {'I1'}
    assert frames == [{'O1': [0, 0]}, {'I1': [0, 0]}]
    for column in (1, 2):
        assert not _is_marked(table, column)
        assert _states(table, column) == ['normal', 'normal']
        assert str(table.cells[0][column].cget('foreground')) == 'black'
    assert _run_window(app, monkeypatch) == []
    assert _solved(app)


@pytest.mark.parametrize('order', list(permutations((1, 2, 3))))
@pytest.mark.parametrize('names', [('I2', 'O1', 'I1'), ('O1', 'I1', 'I2')])
def test_a_circle_of_three_headings_is_all_taken(app, tmp_path, monkeypatch,
                                                 names, order):
    table = _open(app, tmp_path, GOOD)
    _choose_all(app, table)
    _type_headings(table, dict(enumerate(names, 1)), order)
    assert app.current_categories == list(names)
    params, frames, weights = _choices(app)
    assert params['INPUT_CATEGORIES'] == set(names[:2])
    assert params['OUTPUT_CATEGORIES'] == {names[2]}
    assert params['NON_DISCRETIONARY_CATEGORIES'] == {names[0]}
    assert params['WEAKLY_DISPOSAL_CATEGORIES'] == {names[1]}
    assert frames == [{names[0]: [1, 0], names[1]: [0, 1]},
                      {names[2]: [0, 0]}]
    assert weights == [names[1], '<=', '5']
    assert not any(_is_marked(table, column) for column in (1, 2, 3))
    assert _run_window(app, monkeypatch) == []


@pytest.mark.parametrize('order', [(1, 2), (2, 1)])
def test_swap_with_a_column_that_is_not_chosen(app, tmp_path, monkeypatch,
                                               order):
    table = _open(app, tmp_path, GOOD)
    _tick(table, 1)
    _tick(table, 3, output=True)
    _type_headings(table, {1: 'I2', 2: 'I1'}, order)
    assert app.current_categories == ['I2', 'I1', 'O1']
    assert _ticked(table, 1) == [1, 0]
    assert _ticked(table, 2) == [0, 0]
    assert _states(table, 2) == ['normal', 'normal']
    assert _choices(app)[0]['INPUT_CATEGORIES'] == {'I2'}
    assert not _is_marked(table, 1)
    assert _run_window(app, monkeypatch) == []


def test_a_swap_beside_another_repeated_heading(app, tmp_path):
    table = _open(app, tmp_path, 'DMU,I1,O1,H,H\nA,2,1,1,1\nB,4,3,2,2\n')
    _tick(table, 1)
    _tick(table, 2, output=True)
    _type_headings(table, {1: 'O1', 2: 'I1'}, (1, 2))
    assert app.current_categories == ['O1', 'I1', 'H', '']


def test_a_repeated_heading_in_an_empty_column_is_no_error(app, tmp_path):
    table = _open(app, tmp_path, 'DMU,I1,O1\nA,2,1\n')
    errors = _callback_errors(app.data_frame.data_tab)
    table.cells[0][3].text_value.set('I1')
    assert errors == []
    assert app.current_categories == ['I1', 'O1']


def test_marks_and_restrictions_follow_swapped_headings(app, tmp_path):
    table = _open(app, tmp_path, 'DMU,I1,I2,O1,G\nA,2,5,1,1\nB,4,2,1,2\n')
    _tick(table, 1)
    _tick(table, 2)
    _tick(table, 3, output=True)
    choice = app.params_frame.options_frame.combobox_text_var
    choice.set('G')
    frame = app.params_frame.input_categories_frame
    frame.category_objects['I1'][1].invoke()  # non-discretionary
    frame.category_objects['I2'][2].invoke()  # weakly disposable
    weights = app.params_frame.weight_tab
    texts = {'ABS_WEIGHT_RESTRICTIONS':
                 (weights.abs_weights, 'I1 <= 5\n0.1 <= O1\n'),
             'VIRTUAL_WEIGHT_RESTRICTIONS':
                 (weights.virtual_weights, 'I2 >= 0.1\nI1 >= 0.2\n'),
             'PRICE_RATIO_RESTRICTIONS':
                 (weights.price_ratio_weights, 'I1/I2 >= 2\n')}
    for widget, text in texts.values():
        widget.text.insert('1.0', text)
    weights.on_validate_weights()
    # I1 and I2 are swapped, and O1 and the categorical G
    _type_headings(table, {1: 'I2', 2: 'I1', 3: 'G', 4: 'O1'}, (1, 3, 2, 4))
    assert app.current_categories == ['I2', 'I1', 'G', 'O1']
    assert choice.get() == 'O1'
    params, frames, _ = _choices(app)
    assert params['INPUT_CATEGORIES'] == {'I2', 'I1'}
    assert params['OUTPUT_CATEGORIES'] == {'G'}
    assert params['CATEGORICAL_CATEGORY'] == {'O1'}
    assert params['NON_DISCRETIONARY_CATEGORIES'] == {'I2'}
    assert params['WEAKLY_DISPOSAL_CATEGORIES'] == {'I1'}
    assert frames == [{'I2': [1, 0], 'I1': [0, 1]}, {'G': [0, 0]}]
    expected = {'ABS_WEIGHT_RESTRICTIONS': {'I2 <= 5', '0.1 <= G'},
                'VIRTUAL_WEIGHT_RESTRICTIONS': {'I1 >= 0.1', 'I2 >= 0.2'},
                'PRICE_RATIO_RESTRICTIONS': {'I2/I1 >= 2'}}
    for name, (widget, _) in texts.items():
        assert app.params_frame.params.get_set_of_parameters(
            name) == expected[name]
        assert set(widget.text.get('1.0', 'end').split('\n')) - {
            ''} == expected[name]
    # the labels too, which the marks are read from when clicked
    frame.category_objects['I2'][1].invoke()
    assert _choices(app)[0]['NON_DISCRETIONARY_CATEGORIES'] == set()
    assert not any(_is_marked(table, column) for column in (1, 2, 3, 4))


def test_scores_after_a_swap_are_those_of_a_file_with_the_headings(
        app, tmp_path):
    rows = 'A,2,5,1\nB,4,2,3\nC,3,3,2\nD,5,6,2\n'
    table = _open(app, tmp_path, 'DMU,I1,I2,O1\n' + rows)
    before = _solve(app, ['I1', 'I2'], ['O1'])
    _type_headings(table, {1: 'O1', 3: 'I1'}, (1, 3))
    swapped = _scores(app)
    app.data_frame.data_tab.clear_all()
    _open(app, tmp_path, 'DMU,O1,I2,I1\n' + rows, 'swapped.csv')
    assert swapped == _solve(app, ['O1', 'I2'], ['I1'])
    assert swapped == before
    assert len(set(swapped.values())) > 1


@pytest.mark.parametrize('swaps', [False, True])
@pytest.mark.parametrize('seed', range(10))
def test_a_fresh_recheck_changes_nothing(app, tmp_path, seed, swaps):
    random = Random(seed)
    table = _open(app, tmp_path, 'DMU,H1,H2,H3,H4\nA,1,2,3,4\nB,4,3,2,1\n'
                  'C,,2,,4\nD,1,,3,\n')

    def state():
        columns = range(1, table.nb_cols)
        return (list(app.current_categories), _choices(app)[:2],
                [_ticked(table, column) for column in columns],
                [_states(table, column) for column in columns])

    def check_names():
        ''' If no heading is repeated or empty, compares the names with
            those that the table alone gives, and returns the ticks and marks
            of each column, in the boxes and in the parameters, None
            otherwise.
        '''
        headings = [cell.get() for cell in table.cells[0][1:]]
        if '' in headings or len(set(headings)) < len(headings):
            return None
        ticks = [_ticked(table, column) for column in range(1, table.nb_cols)]
        names = []
        for column, heading in enumerate(headings, 1):
            values = [row[column] for row in table.data if row[column] != '']
            usable = values and 'x' not in values
            names.append(heading if usable or any(ticks[column - 1]) else '')
        assert app.current_categories == names
        params, frames, _ = _choices(app)
        for kind, name in enumerate(('INPUT_CATEGORIES',
                                     'OUTPUT_CATEGORIES')):
            chosen = {heading for heading, tick in zip(headings, ticks)
                      if tick[kind]}
            assert params[name] == set(frames[kind]) == chosen
        marks = {**frames[0], **frames[1]}
        return [(tick, marks.get(heading),
                 heading in params['NON_DISCRETIONARY_CATEGORIES'],
                 heading in params['WEAKLY_DISPOSAL_CATEGORIES'])
                for heading, tick in zip(headings, ticks)]

    nb_swaps = 0
    for column in range(1, table.nb_cols):
        if random.random() < 0.5:
            _tick(table, column)
    for _ in range(60):
        if swaps and random.random() < 0.5:
            marked = [objects for frame in (
                app.params_frame.input_categories_frame,
                app.params_frame.output_categories_frame)
                      for _, objects in sorted(frame.category_objects.items())]
            if marked:
                random.choice(marked)[random.randrange(1, 3)].invoke()
            kept = check_names()
            columns = random.sample(range(1, table.nb_cols),
                                    random.randrange(2, table.nb_cols))
            headings = [table.cells[0][column].get() for column in columns]
            _type_headings(table, dict(zip(columns, headings[1:] +
                                           headings[:1])), columns)
            assert check_names() == kept
            nb_swaps += kept is not None
        column = random.randrange(1, table.nb_cols)
        action = random.random()
        if action > 0.97:
            _remove_rows(app, random.randrange(1, 3))
        elif action < 0.1:
            _tick(table, column, output=random.random() < 0.5)
        elif action < 0.5:
            table.cells[random.randrange(1, 5)][column].text_value.set(
                random.choice(['1', 'x', '']))
        else:
            table.cells[0][column].text_value.set(
                random.choice(['', 'H1', 'H2', 'H3', 'H4', 'N'] +
                              ['J', 'K', 'L', 'M', 'P'] * swaps))
        check_names()
        before = state()
        table.on_choice_change()
        assert state() == before
    assert nb_swaps > 0 or not swaps


def test_heading_of_an_empty_table_is_not_left_red(app, tmp_path):
    table = _open(app, tmp_path, 'DMU,I1,O1\nA,2,1\n')
    _tick(table, 1)
    table.remove_row(1)
    table.cells[0][2].text_value.set('I1')
    assert str(table.cells[0][2].cget('foreground')) == 'red'
    table.cells[0][1].text_value.set('Z')
    assert str(table.cells[0][2].cget('foreground')) == 'black'


@pytest.mark.parametrize('values', [['x'], ['', '']])
def test_a_value_that_frees_a_name_passes_it_on(app, tmp_path, monkeypatch,
                                                values):
    table = _open(app, tmp_path, 'DMU,H1,H2,O1\nA,2,5,1\nB,4,2,1\n')
    _tick(table, 2)
    _tick(table, 3, output=True)
    table.cells[0][2].text_value.set('H1')
    assert _is_marked(table, 2)
    for row, value in enumerate(values, 1):
        table.cells[row][1].text_value.set(value)
    assert app.current_categories == ['', 'H1', 'O1']
    assert not _is_marked(table, 2)
    assert _run_window(app, monkeypatch) == []
    # the name stays with the ticked column when the values are good again
    for row, value in enumerate(['2', '4'], 1):
        table.cells[row][1].text_value.set(value)
    assert app.current_categories == ['', 'H1', 'O1']
    assert not _is_marked(table, 2)
    assert _run_window(app, monkeypatch) == []


def test_removed_rows_that_free_a_name_pass_it_on(app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, 'DMU,H1,H2\nA,2,5\nB,3,4\nC,,2\n')
    _tick(table, 2)
    table.cells[0][2].text_value.set('H1')
    assert _is_marked(table, 2)
    calls = []
    recheck = table.on_choice_change
    monkeypatch.setattr(table, 'on_choice_change',
                        lambda *args: calls.append(args) or recheck())
    _remove_rows(app, 1, 2)
    assert len(calls) == 1  # once for the click, not for each row
    assert app.current_categories == ['', 'H1']
    assert not _is_marked(table, 2)


SWAP_DATA = [[2, 5, 1, 9], [4, 2, 3, 4], [3, 3, 2, 7], [6, 1, 4, 2]]
WEIGHT_PARAMS = ('ABS_WEIGHT_RESTRICTIONS', 'VIRTUAL_WEIGHT_RESTRICTIONS',
                 'PRICE_RATIO_RESTRICTIONS')


def _open_swap_data(app, tmp_path, headings):
    app.data_frame.data_tab.clear_all()
    return _open(app, tmp_path, 'DMU,' + ','.join(headings) + '\n' + ''.join(
        'D{0},{1}\n'.format(i, ','.join(map(str, row)))
        for i, row in enumerate(SWAP_DATA)))


def _chosen(app, tmp_path, headings, absolute=(), ratios=()):
    """Three inputs and an output, with restrictions typed and validated."""
    table = _open_swap_data(app, tmp_path, headings)
    for column in (1, 2, 3):
        _tick(table, column)
    _tick(table, 4, output=True)
    weights = app.params_frame.weight_tab
    for text, lines in ((weights.abs_weights, absolute),
                        (weights.price_ratio_weights, ratios)):
        for line in lines:
            text.text.insert('end', line + '\n')
    weights.on_validate_weights()
    assert not weights.weights_status_str.get()
    return table


def _renamed_window(app):
    """Validates the weights, as Run does, and returns everything that
        follows the names of the columns, and the scores.
    """
    frame = app.params_frame
    weights = frame.weight_tab
    weights.on_validate_weights()
    table = app.data_frame.data_tab.table
    params = frame.params
    for name, value in (('DEA_FORM', 'multi'), ('RETURN_TO_SCALE', 'CRS'),
                        ('ORIENTATION', 'input'),
                        ('MULTIPLIER_MODEL_TOLERANCE', '0')):
        params.update_parameter(name, value)
    run = SolvingRunMethodGUIMock(app.data_frame.data_tab)
    run.frame.construct_categories = app.construct_categories
    run.run(params)
    assert run.errors == []
    solution = run.solutions[0]
    scores = {solution._input_data.get_dmu_user_name(dmu): round(score, 6)
              for dmu, score in solution.efficiency_scores.items()}
    columns = range(1, table.nb_cols)
    return (
        [sorted(params.get_set_of_parameters(name)) for name in (
            'INPUT_CATEGORIES', 'OUTPUT_CATEGORIES',
            'NON_DISCRETIONARY_CATEGORIES', 'CATEGORICAL_CATEGORY')
         + WEIGHT_PARAMS],
        [sorted(text.text.get('1.0', 'end').split('\n')) for text in (
            weights.abs_weights, weights.price_ratio_weights)],
        list(app.current_categories),
        [sorted((name, objects[0].cget('text'))
                for name, objects in categories.category_objects.items())
         for categories in (frame.input_categories_frame,
                            frame.output_categories_frame)],
        [_ticked(table, column) for column in columns],
        [_is_marked(table, column) for column in columns],
        scores)


def _retype(table, headings):
    for column, heading in headings:
        table.cells[0][column].text_value.set(heading)


def _delete_unusable_line(app, line, box='price_ratio_weights'):
    """Checks that a line that cannot be used is shown, marked and kept by
        Validate, then deletes it.
    """
    weights = app.params_frame.weight_tab
    weights.on_validate_weights()
    assert _marked_lines(app, box) == [line]
    assert line in _stored(app, getattr(weights, box).param_name)
    text = getattr(weights, box).text
    start = text.tag_ranges('error')[0]
    text.delete(start, '{0} lineend +1c'.format(start))


@pytest.mark.parametrize('retyped', [
    [(2, 'I3'), (3, 'I2')],  # a swap
    [(2, 'X'), (3, 'I2'), (2, 'I3')],  # one name after the other
])
def test_an_unreadable_ratio_does_not_stop_a_rename(app, tmp_path, retyped):
    _chosen(app, tmp_path, ['Cost/unit', 'I3', 'I2', 'O1'], ['I3 <= 0.01'])
    expected = _renamed_window(app)
    table = _chosen(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], ['I2 <= 0.01'],
                    ['I1/I3 >= 2'])
    _retype(table, [(1, 'Cost/unit')] + retyped)
    assert app.params_frame.params.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS') == {'Cost/unit/I3 >= 2'}
    _delete_unusable_line(app, 'Cost/unit/I3 >= 2')
    assert _renamed_window(app) == expected


def test_an_unreadable_restriction_from_a_file_does_not_stop_a_swap(
        app, tmp_path):
    _chosen(app, tmp_path, ['I2', 'I1', 'I3', 'O1'], ['I1 <= 0.01'])
    expected = _renamed_window(app)
    table = _open_swap_data(app, tmp_path, ['I1', 'I2', 'I3', 'O1'])
    data_file = str(tmp_path / 'data.csv')
    params_file = tmp_path / 'params.txt'
    params_file.write_text(
        '<DATA_FILE> {%s}\n<INPUT_CATEGORIES> {I1;I2;I3}\n'
        '<OUTPUT_CATEGORIES> {O1}\n<DEA_FORM> {multi}\n'
        '<ORIENTATION> {input}\n<RETURN_TO_SCALE> {CRS}\n'
        '<MULTIPLIER_MODEL_TOLERANCE> {0}\n'
        '<ABS_WEIGHT_RESTRICTIONS> {0.1 <= I3 <= 5; I2 <= 0.01}\n'
        % data_file)
    assert _load_restrictions(app, params_file) == [CANNOT_BE_USED.format(
        '0.1 <= I3 <= 5', 'Cannot parse constraint: 0.1 <= I3 <= 5.')]
    _retype(table, [(1, 'I2'), (2, 'I1')])
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'0.1 <= I3 <= 5', 'I1 <= 0.01'}
    _delete_unusable_line(app, '0.1 <= I3 <= 5', 'abs_weights')
    assert _renamed_window(app) == expected


def test_a_swap_that_makes_a_ratio_unreadable_can_be_undone(app, tmp_path):
    def choose(*ratios):
        table = _chosen(app, tmp_path, ['I1', 'Cost/unit', 'I3', 'O1'],
                        ['I3 <= 0.01'], ratios)
        frame = app.params_frame.input_categories_frame
        frame.category_objects['I1'][1].invoke()  # non-discretionary
        return table

    choose()
    expected = _renamed_window(app)
    table = choose('I1/I3 >= 2')
    params = app.params_frame.params
    _retype(table, [(1, 'Cost/unit'), (2, 'I1')])
    assert app.current_categories == ['Cost/unit', 'I1', 'I3', 'O1']
    assert params.get_set_of_parameters(
        'NON_DISCRETIONARY_CATEGORIES') == {'Cost/unit'}
    _retype(table, [(1, 'I1'), (2, 'Cost/unit')])
    assert params.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS') == {'Cost/unit/I3 >= 2'}
    _delete_unusable_line(app, 'Cost/unit/I3 >= 2')
    assert _renamed_window(app) == expected


@pytest.mark.parametrize('seed', range(10))
def test_random_renames_with_restrictions_that_can_and_cannot_be_read(
        app, tmp_path, seed):
    random = Random(seed)
    headings = ['I1', 'I2', 'I3']
    table = _chosen(app, tmp_path, headings + ['O1'])
    # by parameter: restrictions on columns, and those no rename can read
    on_columns = {'ABS_WEIGHT_RESTRICTIONS': ['{0} <= 9', '0.5 <= {1}'],
                  'VIRTUAL_WEIGHT_RESTRICTIONS': ['{2} >= 0.1'],
                  'PRICE_RATIO_RESTRICTIONS': ['{0}/{1} >= 2',
                                               '{2}/{0} <= 7']}
    unreadable = {'ABS_WEIGHT_RESTRICTIONS': {'0.1 <= I3 <= 5', 'I1 = 3'},
                  'VIRTUAL_WEIGHT_RESTRICTIONS': {'I2'},
                  'PRICE_RATIO_RESTRICTIONS': {'a/b/I1 >= 2', 'I2 >= 3'}}
    restrictions = {
        name: [(template, template.format(*headings))
               for template in templates]
        for name, templates in on_columns.items()}
    params = app.params_frame.params
    for name in WEIGHT_PARAMS:
        params.update_parameter(name, '; '.join(
            [value for _, value in restrictions[name]]
            + sorted(unreadable[name])))

    for _ in range(12):
        columns = random.sample([0, 1, 2], random.choice([1, 2, 3]))
        if len(columns) == 1:
            new = [random.choice(
                [name for name in ['I1', 'I2', 'I3', 'N', 'a/b']
                 if name not in headings])]
        else:
            new = [headings[column] for column in columns[1:] + columns[:1]]
        for column, name in zip(columns, new):
            headings[column] = name
        _retype(table, [(column + 1, headings[column]) for column in columns])
        assert app.current_categories == headings + ['O1']
        assert params.get_set_of_parameters('INPUT_CATEGORIES') == set(
            headings)
        for name, values in restrictions.items():
            for i, (template, value) in enumerate(values):
                # a ratio with a / too many is left as it is from then on
                if template is None:
                    continue
                value = template.format(*headings)
                if name == 'PRICE_RATIO_RESTRICTIONS' and value.count('/') != 1:
                    template = None
                values[i] = (template, value)
            assert params.get_set_of_parameters(name) == unreadable[name] | {
                value for _, value in values}


def test_a_column_named_like_a_ratio_leaves_the_ratio_alone(app, tmp_path):
    _chosen(app, tmp_path, ['I1', 'I2', 'O1/I2', 'O1'], (), ['I1/I2 >= 3'])
    expected = _renamed_window(app)
    table = _chosen(app, tmp_path, ['I1', 'I2', 'I1/I2', 'O1'], (),
                    ['I1/I2 >= 3'])
    _retype(table, [(3, 'O1/I2')])
    assert _renamed_window(app) == expected


LEFT_OUT = ('The weight restriction <{0}> was left out, because column {1} is '
            'now called {2}. Write it again if it is meant for this column.')
LEFT_OUT_SEVERAL = (
    'The weight restrictions {0} were left out, because column {1} is now '
    'called {2}. Write them again if they are meant for this column.')


def _rename_warnings(app, monkeypatch):
    """Returns the list that gets each warning, with the window as it was
        when the warning was shown.
    """
    shown = []

    def show(title, message):
        params = app.params_frame.params
        shown.append((message, list(app.current_categories),
                      params.get_set_of_parameters('INPUT_CATEGORIES'),
                      sorted(app.params_frame.input_categories_frame
                             .category_objects),
                      params.get_set_of_parameters('ABS_WEIGHT_RESTRICTIONS'),
                      app.params_frame.weight_tab.abs_weights.text.get(
                          '1.0', 'end').split('\n')))
    monkeypatch.setattr(params_frame_gui, 'showwarning', show)
    return shown


def _messages(app, shown):
    app.update_idletasks()
    return [warning[0] for warning in shown]


def _choose(app, tmp_path, headings, inputs, absolute=(), ratios=()):
    """Ticks the given columns as inputs and the last column as output, and
        types and validates restrictions.
    """
    table = _open_swap_data(app, tmp_path, headings)
    for column in inputs:
        _tick(table, column)
    _tick(table, len(headings), output=True)
    weights = app.params_frame.weight_tab
    for text, lines in ((weights.abs_weights, absolute),
                        (weights.price_ratio_weights, ratios)):
        for line in lines:
            text.text.insert('end', line + '\n')
    weights.on_validate_weights()
    # only the lines that name a column that is not chosen fail
    chosen = [headings[column - 1] for column in inputs] + [headings[-1]]
    any_error = False
    for text, lines in ((weights.abs_weights, absolute),
                        (weights.price_ratio_weights, ratios)):
        errors = [' '.join(name + ' is not chosen as an input or output.'
                           for name in line.split()[0].split('/')
                           if name not in chosen) for line in lines]
        assert text.errors_strvar.get() == (''.join(
            '* ' + error + '\n' if error else '\n' for error in errors)
            if any(errors) else '')
        any_error = any_error or any(errors)
    assert bool(weights.weights_status_str.get()) == any_error
    return table


@pytest.mark.parametrize('retyped', [
    [(2, 'I3'), (3, 'I2')],
    [(2, 'I3'), (3, ''), (3, 'I2')],
    [(3, ''), (2, 'I3'), (3, 'I2')],
])
def test_a_restriction_of_another_column_is_left_out(app, tmp_path,
                                                     monkeypatch, retyped):
    _choose(app, tmp_path, ['I1', 'I3', 'I2', 'O1'], (1, 2))
    expected = _renamed_window(app)
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I3 <= 0.01'])
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, retyped)
    assert _messages(app, shown) == [
        LEFT_OUT.format('I3 <= 0.01', 'C', 'I3')]
    # shown once everything had its new name
    assert shown[0][1:] == (['I1', 'I3', 'I2', 'O1'], {'I1', 'I3'},
                            ['I1', 'I3'], set(), [''] * len(shown[0][5]))
    assert _renamed_window(app) == expected


def test_a_restriction_of_an_unticked_column_is_left_out(app, tmp_path,
                                                         monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I1 <= 5', 'I2 <= 0.01'])
    _tick(table, 2)  # untick
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(1, 'I2'), (2, 'I1')])
    assert _messages(app, shown) == [
        LEFT_OUT.format('I2 <= 0.01', 'B', 'I2')]
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'I2 <= 5'}


def test_a_plain_rename_leaves_out_a_restriction_of_another_column(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 3),
                    ['I2 <= 0.01'])
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(2, 'X'), (1, 'I2')])
    assert _messages(app, shown) == [
        LEFT_OUT.format('I2 <= 0.01', 'B', 'I2')]
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == set()


def test_restrictions_left_out_together_are_listed_in_one_warning(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I3 <= 0.01', 'I3 >= 0.001', 'I1 <= 5'],
                    ['I3/I1 >= 2', 'I1/I2 >= 3'])
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(3, 'X'), (2, 'I3')])
    assert _messages(app, shown) == [LEFT_OUT_SEVERAL.format(
        '<I3 <= 0.01>, <I3 >= 0.001>, <I3/I1 >= 2>', 'C', 'I3')]
    params = app.params_frame.params
    assert params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'I1 <= 5'}
    assert params.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS') == {'I1/I3 >= 3'}


def test_each_column_has_its_own_sentence_in_one_warning(app, tmp_path,
                                                        monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I3 <= 0.01'], ['O1/I3 >= 2', 'I3/I2 >= 3'])
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(3, 'X'), (2, 'I3')])
    params = app.params_frame.params
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'N <= 5')
    _retype(table, [(1, 'N')])
    assert _messages(app, shown) == [
        LEFT_OUT_SEVERAL.format(
            '<I3 <= 0.01>, <I3/I2 >= 3>, <O1/I3 >= 2>', 'C', 'I3')
        + '\n' + LEFT_OUT.format('N <= 5', 'B', 'N')]


def test_correcting_a_typo_says_which_restriction_to_write_again(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['Stafff', 'I2', 'I3', 'O1'], (1, 2))
    # written for the column with the typo, for example in a parameters file
    params = app.params_frame.params
    params.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'Staff <= 0.01')
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(1, 'Staff')])
    assert _messages(app, shown) == [
        LEFT_OUT.format('Staff <= 0.01', 'B', 'Staff')]
    assert params.get_set_of_parameters('ABS_WEIGHT_RESTRICTIONS') == set()


def test_a_heading_that_only_passes_another_name_leaves_nothing_out(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I1 <= 5', 'I2 <= 0.01'])
    shown = _rename_warnings(app, monkeypatch)
    # I1 is held by the first column on the way to I10
    _retype(table, [(2, 'I'), (2, 'I1'), (2, 'I10')])
    assert _messages(app, shown) == []
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'I1 <= 5', 'I10 <= 0.01'}


def test_ticking_a_column_keeps_the_restrictions_under_its_name(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2),
                    ['I3 <= 0.01'])
    shown = _rename_warnings(app, monkeypatch)
    _tick(table, 3)
    assert _messages(app, shown) == []
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'I3 <= 0.01'}


def test_the_categorical_column_keeps_its_own_and_no_other_restrictions(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1,),
                    ['I2 <= 5', 'I3 <= 0.01'])
    options = app.params_frame.options_frame
    options.change_categorical_box()
    options.combobox_text_var.set('I2')
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(2, 'C')])
    assert _messages(app, shown) == []
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'C <= 5', 'I3 <= 0.01'}
    _retype(table, [(3, 'X'), (2, 'I3')])
    assert _messages(app, shown) == [
        LEFT_OUT.format('I3 <= 0.01', 'C', 'I3')]
    assert app.params_frame.params.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS') == {'I3 <= 5'}
    assert options.combobox_text_var.get() == 'I3'


def test_messages_name_the_column_by_its_letter_in_the_file(app, tmp_path,
                                                           monkeypatch):
    table = _open(app, tmp_path, ',DMU,I,,O\n,A,2,5,1\n,B,4,1,3\n')
    table.cells[0][2].text_value.set('J')
    _tick(table, 2)
    table.cells[0][2].text_value.set('')
    assert _run_window(app, monkeypatch) == [
        'Column D is chosen, but it has no heading.']


def test_letters_stay_with_their_columns(app, tmp_path, monkeypatch):
    # enough rows for a second page, the DMU names in column B
    text = ''.join(',D{0},2,5,1,4\n'.format(i) for i in range(30))
    table = _open(app, tmp_path, ',DMU,I,,J,O\n' + text)
    app.data_frame.data_tab.navigation_frame.show_next_page()
    app.data_frame.data_tab.navigation_frame.show_prev_page()
    table.remove_column(1)  # C: the others keep D, E and F
    table.cells[0][1].text_value.set('K')
    _tick(table, 1)
    _tick(table, 2)
    table.cells[0][1].text_value.set('')
    table.cells[0][2].text_value.set('a;b')
    assert _run_window(app, monkeypatch) == [
        'Column D is chosen, but it has no heading. '
        'Column E is chosen, but its heading <a;b> can\'t be used.']


def test_a_column_added_by_the_user_gets_the_next_letter(app, tmp_path,
                                                         monkeypatch):
    table = _open(app, tmp_path, ',DMU,I,J,K,L\n,A,2,5,1,4\n')
    table.add_column()  # G, after L in column F
    column = table.nb_cols - 1
    table.cells[0][column].text_value.set('M')
    table.cells[1][column].text_value.set('1')
    _tick(table, column)
    table.cells[0][column].text_value.set('')
    table.remove_column(1)
    table.add_column()
    assert _run_window(app, monkeypatch) == [
        'Column G is chosen, but it has no heading.']
    table.cells[0][table.nb_cols - 1].text_value.set('N')
    table.cells[1][table.nb_cols - 1].text_value.set('1')
    _tick(table, table.nb_cols - 1)
    table.cells[0][table.nb_cols - 1].text_value.set('')
    assert _run_window(app, monkeypatch) == [
        'Column G is chosen, but it has no heading. '
        'Column H is chosen, but it has no heading.']


def test_a_left_out_restriction_names_the_letter_in_the_file(app, tmp_path,
                                                             monkeypatch):
    table = _open(app, tmp_path,
                  ',DMU,I1,,I2,O1\n,A,2,,5,1\n,B,4,,1,3\n')
    _tick(table, 1)
    _tick(table, 3, output=True)
    app.params_frame.params.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                                             'X <= 1')
    shown = _rename_warnings(app, monkeypatch)
    table.cells[0][1].text_value.set('X')
    assert _messages(app, shown) == [LEFT_OUT.format('X <= 1', 'C', 'X')]
    _tick(table, 2)  # the empty column of the file is not in the table
    app.params_frame.params.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                                             'Y <= 1')
    table.cells[0][2].text_value.set('Y')
    assert _messages(app, shown)[1] == LEFT_OUT.format('Y <= 1', 'E', 'Y')


def _load_warnings(app, tmp_path, monkeypatch, data_text, inputs,
                   outputs='O1'):
    shown = []
    monkeypatch.setattr(app.params_frame, 'show_load_warning', shown.append)
    _load_params(app, tmp_path, 'data', data_text, inputs, outputs)
    return shown


@pytest.mark.parametrize('data_text, message', [
    ('DMU,I1,O1,I1\nA,2,1,3\nB,4,3,1\n',
     'Columns B and D are both called I1. Column B is used.'),
    ('DMU,I1,O1,I1,I1\nA,2,1,3,1\nB,4,3,1,1\n',
     'Columns B, D and E are all called I1. Column B is used.'),
    (',DMU,I1,,O1,I1\n,A,2,,1,3\n,B,4,,3,1\n',
     'Columns C and F are both called I1. Column C is used.'),
])
def test_parameters_naming_a_repeated_heading_say_which_column(
        app, tmp_path, monkeypatch, data_text, message):
    assert _load_warnings(app, tmp_path, monkeypatch, data_text,
                          'I1') == [message]
    table = app.data_frame.data_tab.table
    assert _ticked(table, 1) == [1, 0]


def test_a_repeated_heading_that_cannot_be_used_names_no_used_column(
        app, tmp_path, monkeypatch):
    shown = _load_warnings(app, tmp_path, monkeypatch,
                           'DMU,I1,O1,I1\nA,x,1,-1\nB,4,3,y\n', 'I1')
    assert len(shown) == 1
    lines = shown[0].split('\n')
    assert lines[0] == 'Columns B and D are both called I1.'
    assert lines[1:] == [
        'DMU <A> has <x> for category <I1>, which is not a number. Correct it, '
        'or stop using I1.']


def test_a_repeated_heading_that_no_parameter_names_is_not_mentioned(
        app, tmp_path, monkeypatch):
    assert _load_warnings(app, tmp_path, monkeypatch,
                          'DMU,I1,O1,I2,I2\nA,2,1,3,1\nB,4,3,1,1\n',
                          'I1') == []


HUNDRED = 'DMU,I,O\n' + ''.join(
    'D{0},{1},{2}\n'.format(i, 10 + i % 7, 5 + i % 3) for i in range(100))


def _go_to_page(app, page):
    navigation = app.data_frame.data_tab.navigation_frame
    navigation.current_page_str.set(page)
    navigation.on_page_change()


def _shown_values(table):
    """The value shown in the third column beside each DMU on the page."""
    return {table.cells[row][0].get(): table.cells[row][3].get()
            for row in range(1, table.nb_rows) if table.cells[row][0].get()}


@pytest.mark.parametrize('page_when_added, page_typed', [
    (1, 1), (2, 2), (99, 99), (1, 3), (3, 1)])
def test_a_value_typed_in_a_new_column_is_stored_for_its_dmu(
        app, tmp_path, page_when_added, page_typed):
    table = _open(app, tmp_path, HUNDRED)
    data = app.data_frame.data_tab.data
    _go_to_page(app, page_when_added)
    table.add_column()
    table.cells[0][3].text_value.set('P')
    _go_to_page(app, page_typed)
    name = table.cells[2][0].get()
    table.cells[2][3].text_value.set('777')
    assert [row[0] for row in data if len(row) > 3 and row[3] != ''] == [name]
    assert len(data) == 100
    assert _shown_values(table)[name] == '777'
    _go_to_page(app, page_typed + 1 if page_typed == 1 else 1)
    assert set(_shown_values(table).values()) == {''}


def test_a_new_column_filled_page_by_page_keeps_every_value(app, tmp_path,
                                                          monkeypatch):
    table = _open(app, tmp_path, HUNDRED)
    data_tab = app.data_frame.data_tab
    table.add_column()
    table.cells[0][3].text_value.set('O2')
    want = {'D{0}'.format(i): str(10 + i) for i in range(100)}
    # page by page, then each shown again
    pages = range(1, 100 // (table.nb_rows - 1) + 2)
    for page in pages:
        _go_to_page(app, page)
        for row in range(1, table.nb_rows):
            name = table.cells[row][0].get()
            if name:
                table.cells[row][3].text_value.set(want[name])
    assert {row[0]: row[3] for row in data_tab.data} == want
    for page in pages:
        _go_to_page(app, page)
        shown = _shown_values(table)
        assert shown == {name: want[name] for name in shown}
    saved = tmp_path / 'saved.csv'
    data_tab.save_data_to_given_file(str(saved))
    lines = saved.read_text().splitlines()[1:]
    assert {line.split(',')[0]: line.split(',')[3] for line in lines} == want
    _tick(table, 1)
    _tick(table, 2, output=True)
    _tick(table, 3, output=True)
    typed = _scores(app)
    _open(app, tmp_path, saved.read_text(), 'again.csv')
    for column, output in ((1, False), (2, True), (3, True)):
        _tick(table, column, output)
    assert _scores(app) == typed
    assert len(typed) == 100


@pytest.mark.parametrize('page', [1, 2, 99])
def test_a_value_typed_in_a_new_column_of_an_added_row(app, tmp_path, page):
    table = _open(app, tmp_path, HUNDRED)
    data = app.data_frame.data_tab.data
    _go_to_page(app, page)
    table.add_column()
    table.cells[0][3].text_value.set('P')
    app.data_frame.data_tab.table_modifier_frame.add_rows()
    last = table.nb_rows - 1
    name = table.cells[last][0].get()
    table.cells[last][3].text_value.set('777')
    stored = [row[0] for row in data if len(row) > 3 and row[3] == '777']
    # a row below the data gets a name made up for it
    assert stored == [name or table.cells[last][0].get()]
    assert table.cells[last][3].get() == '777'
    assert [row[:3] for row in data[:100]] == [
        ['D{0}'.format(i), 10 + i % 7, 5 + i % 3] for i in range(100)]


def _missing_data_file_messages(app, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(params_frame_gui, 'showwarning',
                        lambda title, message: shown.append(message))
    data_file = str(tmp_path / 'missing.csv')
    params_file = tmp_path / 'other.txt'
    params_file.write_text(
        '<DATA_FILE> {%s}\n<INPUT_CATEGORIES> {O}\n'
        '<OUTPUT_CATEGORIES> {I}\n<DEA_FORM> {multi}\n'
        '<RETURN_TO_SCALE> {CRS}\n<ORIENTATION> {output}\n'
        '<PEEL_THE_ONION> {yes}\n<MULTIPLIER_MODEL_TOLERANCE> {0}\n'
        '<ABS_WEIGHT_RESTRICTIONS> {I <= 0.5}\n' % data_file)
    app.params_frame._get_filename_for_load = lambda: str(params_file)
    app.params_frame.load_file()
    return data_file, shown


@pytest.mark.parametrize('typed', [False, True])
def test_parameters_naming_a_missing_data_file_change_nothing(
        app, tmp_path, monkeypatch, typed):
    if typed:
        data_tab = app.data_frame.data_tab
        data_tab.table_modifier_frame.add_rows()
        table = data_tab.table
        for row, values in enumerate([['DMU', 'I', 'O'], ['A', '2', '1']]):
            for col, value in enumerate(values):
                table.cells[row if row == 0 else 2][col].text_value.set(value)
        _tick(table, 1)
        _tick(table, 2, output=True)
    else:
        _load_params(app, tmp_path, 'first', 'DMU,I,O\nA,2,1\n', 'I', 'O')
    table = app.data_frame.data_tab.table
    scores = _scores(app)
    before = _window_state(app)
    ticks = [_ticked(table, column) for column in (1, 2)]
    data_file, shown = _missing_data_file_messages(app, tmp_path, monkeypatch)
    assert shown == [
        'Cannot load data file: ' + data_file + '. Nothing was changed. To '
        'use the options in this file with the data that is loaded, tick '
        'Load without data. The chosen columns and weight restrictions stay '
        'as they are.']
    assert _window_state(app) == before
    assert [_ticked(table, column) for column in (1, 2)] == ticks
    assert _scores(app) == scores


def test_parameters_naming_a_missing_data_file_with_no_data_loaded(
        app, tmp_path, monkeypatch):
    data_file, shown = _missing_data_file_messages(app, tmp_path, monkeypatch)
    assert shown == ['Cannot load data file: ' + data_file +
                     '. Parameters will be loaded without data.']
    params = app.params_frame.params
    assert params.get_parameter_value('DEA_FORM') == 'multi'
    assert params.get_parameter_value('PEEL_THE_ONION') == 'yes'


THREE = [['DMU', 'I', 'O'], ['A', 2, 1], ['B', 4, 3], ['C', 5, 5]]


def _command_line_scores(tmp_path, data_file):
    params_file = tmp_path / 'command_line.txt'
    params_file.write_text(
        '<DATA_FILE> {%s}\n<INPUT_CATEGORIES> {I}\n'
        '<OUTPUT_CATEGORIES> {O}\n<DEA_FORM> {env}\n'
        '<ORIENTATION> {input}\n<RETURN_TO_SCALE> {VRS}\n'
        '<MULTIPLIER_MODEL_TOLERANCE> {0}\n' % data_file)
    assert main(str(params_file), output_dir=str(tmp_path)) == 0
    name = os.path.splitext(os.path.basename(str(data_file)))[0]
    book = openpyxl.load_workbook(str(tmp_path / (name + '_result.xlsx')))
    return {row[0]: round(row[1], 6)
            for row in book['EfficiencyScores'].iter_rows(values_only=True)
            if row[0] in ('A', 'B', 'C')}


def _sheets(path):
    """The cells of each sheet, without the empty columns of the table."""
    book = openpyxl.load_workbook(str(path))
    sheets = {}
    for sheet in book.worksheets:
        rows = [list(row) for row in sheet.iter_rows(values_only=True)]
        while rows and all(row and row[-1] is None for row in rows):
            for row in rows:
                row.pop()
        sheets[sheet.title] = rows
    return sheets


def _start_with(app, tmp_path, source):
    if source == 'xlsx':
        data_file = tmp_path / 'loaded.xlsx'
        book = openpyxl.Workbook()
        for row in THREE:
            book.active.append(row)
        book.save(str(data_file))
    elif source == 'csv':
        data_file = tmp_path / 'loaded.csv'
        data_file.write_text(''.join(
            ','.join(str(value) for value in row) + '\n' for row in THREE))
    data_tab = app.data_frame.data_tab
    if source == 'typed':
        data_tab.table_modifier_frame.add_rows()
        for row, values in enumerate(THREE):
            for col, value in enumerate(values):
                data_tab.table.cells[row][col].text_value.set(str(value))
    else:
        data_tab.show_loaded_data(str(data_file))
    _tick(data_tab.table, 1)
    _tick(data_tab.table, 2, output=True)
    return data_tab


@pytest.mark.parametrize('source', ['xlsx', 'typed', 'csv'])
def test_save_after_save_as_writes_the_same_sheet(app, tmp_path, monkeypatch,
                                                  source):
    monkeypatch.chdir(tmp_path)
    data_tab = _start_with(app, tmp_path, source)
    saved = tmp_path / 'saved.xlsx'
    data_tab._call_file_save_as_dialog = lambda: str(saved)
    data_tab.save_data_as()
    data_tab.table.cells[2][1].text_value.set('9')
    data_tab.save_data()
    assert _sheets(saved) == {'Data': [
        ['DMU', 'I', 'O'], ['A', 2, 1], ['B', 9, 3], ['C', 5, 5]]}
    assert '*' not in data_tab.panel.cget('text')
    assert _command_line_scores(tmp_path, saved) == _scores(app)


@pytest.mark.parametrize('outcome', ['cancelled', 'failed'])
def test_save_as_that_saves_nothing_keeps_the_sheet(app, tmp_path, outcome):
    data_tab = _start_with(app, tmp_path, 'xlsx')
    target = ('' if outcome == 'cancelled'
              else str(tmp_path / 'no such folder' / 'saved.xlsx'))
    data_tab._call_file_save_as_dialog = lambda: target
    if outcome == 'cancelled':
        data_tab.save_data_as()
    else:
        with pytest.raises(OSError):
            data_tab.save_data_as()
    assert data_tab.sheet_name == 'Sheet'
    data_tab.table.cells[2][1].text_value.set('9')
    data_tab.save_data()
    assert _sheets(tmp_path / 'loaded.xlsx') == {'Sheet': [
        ['DMU', 'I', 'O'], ['A', 2, 1], ['B', 9, 3], ['C', 5, 5]]}


def _book(path, **sheets):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    book.save(str(path))


@pytest.mark.parametrize('spelling', ['same', 'differently'])
def test_save_as_onto_the_loaded_file_keeps_its_sheet(app, tmp_path,
                                                      monkeypatch, spelling):
    monkeypatch.chdir(tmp_path)
    loaded = tmp_path / 'o.xlsx'
    _book(loaded, Sheet1=THREE, Notes=[['kept', 3]])
    data_tab = app.data_frame.data_tab
    data_tab.call_dialog = lambda names: 'Sheet1'
    data_tab.show_loaded_data(str(loaded))
    _tick(data_tab.table, 1)
    _tick(data_tab.table, 2, output=True)
    (tmp_path / 'sub').mkdir()
    chosen = str(loaded if spelling == 'same'
                 else tmp_path / 'sub' / '..' / 'o.xlsx')
    data_tab._call_file_save_as_dialog = lambda: chosen
    data_tab.table.cells[1][1].text_value.set('9')
    data_tab.save_data_as()
    data_tab.table.cells[2][1].text_value.set('7')
    data_tab.save_data()
    assert _sheets(loaded) == {
        'Sheet1': [['DMU', 'I', 'O'], ['A', 9, 1], ['B', 7, 3], ['C', 5, 5]],
        'Notes': [['kept', 3]]}
    assert data_tab.sheet_name == 'Sheet1'
    assert _command_line_scores(tmp_path, loaded) == _scores(app)


def test_save_as_onto_the_loaded_csv_file(app, tmp_path):
    data_tab = _start_with(app, tmp_path, 'csv')
    loaded = tmp_path / 'loaded.csv'
    data_tab._call_file_save_as_dialog = lambda: str(loaded)
    data_tab.table.cells[1][1].text_value.set('9')
    data_tab.save_data_as()
    data_tab.table.cells[2][1].text_value.set('7')
    data_tab.save_data()
    assert [line.split(',')[:3] for line in loaded.read_text('utf-8-sig').split()] == [
        ['DMU', 'I', 'O'], ['A', '9', '1.0'], ['B', '7', '3.0'],
        ['C', '5.0', '5.0']]


@pytest.mark.parametrize('title', ['data', 'DATA'])
def test_save_after_save_as_over_a_sheet_of_nearly_the_same_name(
        app, tmp_path, title):
    other = tmp_path / 'other.xlsx'
    _book(other, **{title: [['old', 1]]})
    data_tab = _start_with(app, tmp_path, 'xlsx')
    data_tab._call_file_save_as_dialog = lambda: str(other)
    data_tab.save_data_as()
    data_tab.table.cells[2][1].text_value.set('9')
    data_tab.save_data()
    assert _sheets(other) == {
        title: [['old', 1]],
        'Data1': [['DMU', 'I', 'O'], ['A', 2, 1], ['B', 9, 3], ['C', 5, 5]]}


def test_run_stops_on_restrictions_that_cannot_be_used(app, tmp_path,
                                                       monkeypatch):
    # I3 has a value that cannot be used, and I2 a missing one, about which
    # nothing is said
    table = _open(app, tmp_path,
                  'DMU,I1,I2,I3,O1\nA,2,,5,1\nB,4,2,x,1\nC,3,3,1,1\n')
    _tick(table, 1)
    _tick(table, 2)
    _tick(table, 4, output=True)
    weights = app.params_frame.weight_tab
    text = 'Staf <= 0.05\nI1 <= 5\nI3 <= 1'
    weights.abs_weights.text.insert('1.0', text)
    assert _run_window(app, monkeypatch) == [
        "2 weight restrictions can't be used. Correct or delete them, then "
        'run again.\n'
        'Absolute <Staf <= 0.05>: There is no column called Staf.\n'
        'Absolute <I3 <= 1>: I3 is not chosen as an input or output.']
    assert app.data_frame.solution_tab.model_solutions is None

    def check_lines():
        assert weights.abs_weights.text.get('1.0', 'end-1c') == text
        assert [str(index) for index in
                weights.abs_weights.text.tag_ranges('error')] == [
                    '1.0', '1.12', '3.0', '3.7']
        assert weights.abs_weights.errors_strvar.get() == (
            '* There is no column called Staf.\n\n'
            '* I3 is not chosen as an input or output.\n')
        assert app.params_frame.params.get_list_of_parameters(
            'ABS_WEIGHT_RESTRICTIONS') == ['Staf <= 0.05', 'I1 <= 5',
                                           'I3 <= 1']
    check_lines()
    weights.on_validate_weights()
    check_lines()


def test_run_asks_for_inputs_and_outputs_before_restrictions(app, tmp_path,
                                                             monkeypatch):
    _open(app, tmp_path, GOOD)
    weights = app.params_frame.weight_tab
    weights.abs_weights.text.insert('1.0', 'I1 <= 5')
    assert _run_window(app, monkeypatch) == [
        'Both input and output categories must be specified']
    assert weights.abs_weights.text.tag_ranges('error') == ()
    assert weights.weights_status_str.get() == ''
    assert app.params_frame.params.get_parameter_value(
        'ABS_WEIGHT_RESTRICTIONS') == 'I1 <= 5'


ISSUE_DATA = 'DMU,I1,I2,O1\nA,2,5,1\nB,4,2,3\nC,3,3,2\nD,6,1,4\n'
ABS, VIRTUAL, RATIO = WEIGHT_PARAMS


def _open_issue_data(app, tmp_path):
    ''' Loads three columns and chooses all of them.
    '''
    table = _open(app, tmp_path, ISSUE_DATA)
    _tick(table, 1)
    _tick(table, 2)
    _tick(table, 3, output=True)
    _set_multiplier_options(app)
    return table


def _set_multiplier_options(app):
    for name, value in (('DEA_FORM', 'multi'), ('RETURN_TO_SCALE', 'CRS'),
                        ('ORIENTATION', 'input'),
                        ('MULTIPLIER_MODEL_TOLERANCE', '0')):
        app.params_frame.params.update_parameter(name, value)


def _run_scores(app, monkeypatch):
    ''' Presses Run, which must succeed, and returns the scores.
    '''
    assert _run_window(app, monkeypatch) == []
    solution = app.data_frame.solution_tab.model_solutions[0]
    return {solution._input_data.get_dmu_user_name(dmu): round(score, 6)
            for dmu, score in solution.efficiency_scores.items()}


def _type_lines(app, text, box='abs_weights'):
    widget = getattr(app.params_frame.weight_tab, box).text
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)


def _lines(app, box='abs_weights'):
    ''' Returns the text of a box without the line break at its end.
    '''
    text = getattr(app.params_frame.weight_tab, box).text
    return text.get('1.0', 'end-1c').removesuffix('\n')


def _marked_lines(app, box='abs_weights'):
    ''' Returns the text that is marked, one item for each line.
    '''
    text = getattr(app.params_frame.weight_tab, box).text
    ranges = text.tag_ranges('error')
    return [text.get(start, end)
            for start, end in zip(ranges[::2], ranges[1::2])]


def _stored(app, name=ABS):
    return app.params_frame.params.get_list_of_parameters(name)


def _write_params(tmp_path, data_file, inputs='I1;I2', outputs='O1',
                  name='restrictions.txt', **restrictions):
    ''' Writes a parameters file for the multiplier form and returns its path.
    '''
    values = {'DATA_FILE': data_file, 'INPUT_CATEGORIES': inputs,
              'OUTPUT_CATEGORIES': outputs, 'DEA_FORM': 'multi',
              'ORIENTATION': 'input', 'RETURN_TO_SCALE': 'CRS',
              'MULTIPLIER_MODEL_TOLERANCE': '0', **restrictions}
    path = tmp_path / name
    path.write_text(''.join('<{0}> {{{1}}}\n'.format(*item)
                            for item in values.items()))
    return path


def _load_restrictions(app, path):
    ''' Loads a parameters file and returns the warnings shown.
    '''
    warnings = []
    app.params_frame.show_load_warning = warnings.append
    app.params_frame._get_filename_for_load = lambda: str(path)
    app.params_frame.load_file()
    return warnings


def _issue_file(tmp_path):
    data_file = tmp_path / 'issue.csv'
    data_file.write_text(ISSUE_DATA)
    return data_file


@pytest.mark.parametrize('validate', [False, True])
def test_a_typed_restriction_stays_when_another_heading_changes(
        app, tmp_path, monkeypatch, validate):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'I2 <= 0.01')
    if validate:
        app.params_frame.weight_tab.on_validate_weights()
    _retype(table, [(1, 'Staff')])
    assert _lines(app) == 'I2 <= 0.01'
    assert _run_scores(app, monkeypatch) == {
        'A': 0.666667, 'B': 1, 'C': 0.888889, 'D': 0.906667}
    assert _lines(app) == 'I2 <= 0.01'


def test_run_stops_on_a_restriction_of_a_column_renamed_while_unticked(
        app, tmp_path, monkeypatch):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'I2 <= 0.01')
    assert _run_scores(app, monkeypatch)['D'] == 0.906667
    _tick(table, 2)  # untick
    _retype(table, [(2, 'X')])
    _tick(table, 2)
    for _ in range(2):
        assert _run_window(app, monkeypatch) == [
            "1 weight restriction can't be used. Correct or delete it, then "
            'run again.\n'
            'Absolute <I2 <= 0.01>: There is no column called I2.']
        assert _lines(app) == 'I2 <= 0.01'
        assert _marked_lines(app) == ['I2 <= 0.01']
        assert _stored(app) == ['I2 <= 0.01']


def test_a_restriction_follows_a_column_called_by_a_number(app, tmp_path,
                                                          monkeypatch):
    _load_xlsx(app.data_frame.data_tab, tmp_path,
               [['DMU', 1, 2, 'O'], ['A', 5, 10, 1], ['B', 8, 5, 1],
                ['C', 6, 9, 1]])
    table = app.data_frame.data_tab.table
    _tick(table, 1)
    _tick(table, 2)
    _tick(table, 3, output=True)
    _set_multiplier_options(app)
    _type_lines(app, '0.05 >= 1')
    scores = {'A': 0.775, 'B': 1, 'C': 0.788889}
    assert _run_scores(app, monkeypatch) == scores
    _retype(table, [(1, 'Staff')])
    assert _lines(app) == '0.05 >= Staff'
    assert _run_scores(app, monkeypatch) == scores
    assert _stored(app) == ['0.05 >= Staff']


@pytest.mark.parametrize('validate', [False, True])
def test_a_line_with_a_column_called_like_its_bound(app, tmp_path,
                                                    monkeypatch, validate):
    _load_xlsx(app.data_frame.data_tab, tmp_path,
               [['DMU', 'I1', 'I2', 2020, 'O1'], ['A', 2, 5, 1, 1],
                ['B', 4, 2, 1, 3], ['C', 3, 3, 1, 2], ['D', 6, 1, 1, 4]])
    table = app.data_frame.data_tab.table
    for column in (1, 2, 3):
        _tick(table, column)
    _tick(table, 4, output=True)
    _set_multiplier_options(app)
    _type_lines(app, 'I1 >= 2020')
    if validate:
        app.params_frame.weight_tab.on_validate_weights()
        assert _marked_lines(app) == []
    _retype(table, [(2, 'X')])
    assert _lines(app) == 'I1 >= 2020'
    _retype(table, [(1, 'Staff')])
    assert _lines(app) == 'Staff >= 2020'
    _retype(table, [(3, 'Year')])  # the bound isn't this column
    assert _lines(app) == 'Staff >= 2020'
    assert _run_window(app, monkeypatch) == []
    assert _stored(app) == ['Staff >= 2020']
    # no DMU can have such a weight, so the restriction was used
    solution = app.data_frame.solution_tab.model_solutions[0]
    assert not solution.efficiency_scores


def test_validated_lines_that_cannot_be_used_stay_after_a_rename(
        app, tmp_path, monkeypatch):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'Staf <= 0.05\nI1 <= 5')
    app.params_frame.weight_tab.on_validate_weights()
    _retype(table, [(2, 'X')])
    for _ in range(2):
        assert _lines(app) == 'Staf <= 0.05\nI1 <= 5'
        assert _marked_lines(app) == ['Staf <= 0.05']
        assert _stored(app) == ['Staf <= 0.05', 'I1 <= 5']
        assert _run_window(app, monkeypatch) == [
            "1 weight restriction can't be used. Correct or delete it, then "
            'run again.\n'
            'Absolute <Staf <= 0.05>: There is no column called Staf.']


def test_a_rename_changes_only_the_name_in_typed_lines(app, tmp_path):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, '  I2<=5\n\n0.1  >=  I1 ;I1 <= many;; I2 >= 0.1\n'
                     'not a I1 restriction\n\nI1 <= 9.50')
    _type_lines(app, '\n I1/I2 >= 2\n5 >= I2/I1', 'price_ratio_weights')
    _retype(table, [(1, 'S'), (1, 'Staff')])
    assert _lines(app) == (
        '  I2<=5\n\n0.1  >=  Staff ;Staff <= many;; I2 >= 0.1\n'
        'not a I1 restriction\n\nStaff <= 9.50')
    assert _lines(app, 'price_ratio_weights') == (
        '\n Staff/I2 >= 2\n5 >= I2/Staff')
    assert _stored(app) == ['I2<=5', '0.1  >=  Staff', 'Staff <= many',
                            'I2 >= 0.1', 'not a I1 restriction',
                            'Staff <= 9.50']
    # the whole line is marked, and only the lines that cannot be used
    assert _marked_lines(app) == [
        '0.1  >=  Staff ;Staff <= many;; I2 >= 0.1', 'not a I1 restriction']


def test_typed_lines_follow_swapped_headings(app, tmp_path):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'I1 <= 5\n\nI2 >= 0.1\nI1 >= many\nI1 >= 0.2')
    _type_lines(app, 'I1/I2 >= 2', 'price_ratio_weights')
    _type_headings(table, {1: 'I2', 2: 'I1'}, (1, 2))
    assert _lines(app) == 'I2 <= 5\n\nI1 >= 0.1\nI2 >= many\nI2 >= 0.2'
    assert _lines(app, 'price_ratio_weights') == 'I2/I1 >= 2'


def test_a_typed_restriction_of_another_column_is_left_out_of_its_line(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2))
    _type_lines(app, 'I1 <= 5; I3 <= 1\n\nI3 >= 0.1\nI2 <= 7')
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(3, 'X'), (2, 'I3')])
    assert _messages(app, shown) == [LEFT_OUT_SEVERAL.format(
        '<I3 <= 1>, <I3 >= 0.1>', 'C', 'I3')]
    assert _lines(app) == 'I1 <= 5;\n\nI3 <= 7'
    assert _stored(app) == ['I1 <= 5', 'I3 <= 7']


def test_a_line_deleted_in_the_editor_is_gone(app, tmp_path):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'I1 <= 5\nI2 <= 7')
    app.params_frame.weight_tab.on_validate_weights()
    _type_lines(app, 'I2 <= 7')
    _retype(table, [(1, 'Staff')])
    assert _lines(app) == 'I2 <= 7'
    assert _stored(app) == ['I2 <= 7']
    _type_lines(app, '')
    _retype(table, [(1, 'I1')])
    assert _lines(app) == ''
    assert _stored(app) == []


def test_marks_go_with_their_line(app, tmp_path):
    table = _open_issue_data(app, tmp_path)
    weights = app.params_frame.weight_tab
    _type_lines(app, 'Staf <= 1\nI1 <= 5')
    weights.on_validate_weights()
    weights.abs_weights.text.insert('1.0', 'I2 <= 5\n')
    assert _marked_lines(app) == ['Staf <= 1']
    _retype(table, [(1, 'A long name')])
    assert _lines(app) == 'I2 <= 5\nStaf <= 1\nA long name <= 5'
    assert _marked_lines(app) == ['Staf <= 1']
    assert weights.abs_weights.errors_strvar.get() == (
        '\n* There is no column called Staf.\n\n')
    assert weights.weights_status_str.get() != ''
    _type_lines(app, 'I2 <= 5')
    _retype(table, [(1, 'I1')])
    assert _marked_lines(app) == []
    assert weights.abs_weights.errors_strvar.get() == ''
    assert weights.weights_status_str.get() == ''


def test_new_data_empties_the_editor(app, tmp_path):
    _open_issue_data(app, tmp_path)
    _type_lines(app, 'I1 <= 5\nStaf <= 1')
    app.params_frame.weight_tab.on_validate_weights()
    _type_lines(app, 'I1/I2 >= 1', 'price_ratio_weights')
    _open(app, tmp_path, ISSUE_DATA, 'other.csv')
    weights = app.params_frame.weight_tab
    for box in ('abs_weights', 'virtual_weights', 'price_ratio_weights'):
        assert _lines(app, box) == ''
        assert getattr(weights, box).errors_strvar.get() == ''
    assert weights.weights_status_str.get() == ''
    weights.on_validate_weights()
    assert [_stored(app, name) for name in WEIGHT_PARAMS] == [[], [], []]


def _choose_with_a_number(app, tmp_path, headings, inputs, line):
    ''' Loads SWAP_DATA, where one heading can be a number, chooses the
        inputs and the last column as output, and validates a restriction.
    '''
    table = _open_swap_data(app, tmp_path, headings)
    for column in inputs:
        _tick(table, column)
    _tick(table, len(headings), output=True)
    _set_multiplier_options(app)
    _type_lines(app, line)
    app.params_frame.weight_tab.on_validate_weights()
    return table


@pytest.mark.parametrize('number', ['0.1', '0.2'])
def test_a_restriction_is_left_out_also_if_its_bound_is_a_column(
        app, tmp_path, monkeypatch, number):
    table = _choose_with_a_number(app, tmp_path, ['I1', 'I2', number, 'O1'],
                                  (1, 2), 'I1 <= 0.1')
    shown = _rename_warnings(app, monkeypatch)
    _tick(table, 1)  # untick
    _retype(table, [(1, 'Old'), (2, 'I1')])
    assert _messages(app, shown) == [
        LEFT_OUT.format('I1 <= 0.1', 'C', 'I1')]
    assert _lines(app) == ''
    scores = _run_scores(app, monkeypatch)
    assert _stored(app) == []
    app.data_frame.data_tab.clear_all()
    table = _choose_with_a_number(app, tmp_path, ['Old', 'I1', number, 'O1'],
                                  (2,), '')
    assert scores == _run_scores(app, monkeypatch)


@pytest.mark.parametrize('line', ['Staf >= 2', '2 <= Staf'])
def test_a_bound_does_not_follow_a_column_if_the_other_is_unknown(
        app, tmp_path, monkeypatch, line):
    table = _choose_with_a_number(app, tmp_path, ['I1', '2', 'I3', 'O1'],
                                  (1, 2), line)
    _retype(table, [(2, 'X')])
    assert _lines(app) == line
    assert _run_window(app, monkeypatch) == [
        "1 weight restriction can't be used. Correct or delete it, then run "
        'again.\nAbsolute <{0}>: There is no column called Staf.'.format(
            line)]


def test_a_bound_does_not_follow_a_column_after_its_own_was_renamed(
        app, tmp_path):
    table = _choose_with_a_number(app, tmp_path, ['I1', 'I2', '0.1', 'O1'],
                                  (1, 2), 'I1 <= 0.1')
    _tick(table, 1)  # untick
    _retype(table, [(1, 'Old')])
    _tick(table, 3)
    _retype(table, [(3, 'X')])
    assert _lines(app) == 'I1 <= 0.1'


def test_a_line_left_out_of_one_box_changes_nothing_in_another(
        app, tmp_path, monkeypatch):
    table = _choose(app, tmp_path, ['I1', 'I2', 'I3', 'O1'], (1, 2))
    _type_lines(app, 'I3 <= 1')
    _type_lines(app, 'I1/I2 >= 2\n\nI3 <= 1', 'price_ratio_weights')
    shown = _rename_warnings(app, monkeypatch)
    _retype(table, [(3, 'X'), (2, 'I3')])
    assert _messages(app, shown) == [LEFT_OUT.format('I3 <= 1', 'C', 'I3')]
    assert _lines(app) == ''
    assert _lines(app, 'price_ratio_weights') == 'I1/I3 >= 2\n\nI3 <= 1'


CANNOT_BE_USED = ("The weight restriction <{0}> can't be used: {1} Run stops "
                  'until it is corrected or deleted.')


def test_loaded_restrictions_are_all_shown_and_the_bad_ones_marked(
        app, tmp_path, monkeypatch):
    path = _write_params(tmp_path, _issue_file(tmp_path), **{
        ABS: 'Beds <= 1; I1 <= 5', VIRTUAL: 'I2 >= 0.1; nonsense; O1 <= 7',
        RATIO: 'I1/I2 >= 0.1; I1 <= 5'})
    assert _load_restrictions(app, path) == ['\n'.join([
        CANNOT_BE_USED.format('Beds <= 1', 'There is no column called Beds.'),
        CANNOT_BE_USED.format('nonsense', 'Unexpected constraint type, '
                              'supported types >= and <=.'),
        CANNOT_BE_USED.format('I1 <= 5', 'This is not a price ratio. Move it '
                              'to the absolute or virtual restrictions.')])]
    assert _lines(app) == 'Beds <= 1\nI1 <= 5'
    assert _lines(app, 'virtual_weights') == 'I2 >= 0.1\nnonsense\nO1 <= 7'
    assert _lines(app, 'price_ratio_weights') == 'I1/I2 >= 0.1\nI1 <= 5'
    assert _marked_lines(app) == ['Beds <= 1']
    assert _marked_lines(app, 'virtual_weights') == ['nonsense']
    assert _marked_lines(app, 'price_ratio_weights') == ['I1 <= 5']
    assert app.params_frame.weight_tab.weights_status_str.get().startswith(
        "Some of the weight restrictions can't be used.")


def test_run_stops_on_a_loaded_restriction_that_cannot_be_used(
        app, tmp_path, monkeypatch):
    path = _write_params(tmp_path, _issue_file(tmp_path),
                         **{ABS: 'Staf <= 0.05; I1 <= 5'})
    _load_restrictions(app, path)
    for _ in range(2):
        assert _run_window(app, monkeypatch) == [
            "1 weight restriction can't be used. Correct or delete it, then "
            'run again.\n'
            'Absolute <Staf <= 0.05>: There is no column called Staf.']
        assert _lines(app) == 'Staf <= 0.05\nI1 <= 5'
        assert _stored(app) == ['Staf <= 0.05', 'I1 <= 5']
    assert app.data_frame.solution_tab.model_solutions is None


def test_a_loaded_restriction_with_a_column_called_like_its_bound(
        app, tmp_path, monkeypatch):
    _load_xlsx(app.data_frame.data_tab, tmp_path,
               [['DMU', 'I1', 'I2', 2020, 'O1'], ['A', 2, 5, 1, 1],
                ['B', 4, 2, 1, 3]])
    path = _write_params(tmp_path, tmp_path / 'data.xlsx',
                         inputs='I1;I2;2020', **{ABS: 'I1 >= 2020'})
    assert _load_restrictions(app, path) == []
    assert _lines(app) == 'I1 >= 2020'
    assert _marked_lines(app) == []
    assert _run_window(app, monkeypatch) == []
    assert _stored(app) == ['I1 >= 2020']
    solution = app.data_frame.solution_tab.model_solutions[0]
    assert not solution.efficiency_scores


def _save_params(app, path):
    ''' Saves the parameters as the given file, and returns the warnings.
    '''
    warnings = []
    app.params_frame.show_save_warning = warnings.append
    app.params_frame._get_file_name_to_save = lambda: str(path)
    app.params_frame.on_save_params_as()
    return warnings


def _file_value(path, name=ABS):
    ''' Returns the value of a parameter as it is written in a file.
    '''
    start = '<{0}> {{'.format(name)
    [line] = [line for line in path.read_text().split('\n')
              if line.startswith(start)]
    return line[len(start):-1]


def test_typed_lines_are_renamed_and_saved_in_order(app, tmp_path):
    table = _open_issue_data(app, tmp_path)
    _type_lines(app, 'I2 <= 5\nnot a restriction\nI1 >= 0.1')
    _retype(table, [(1, 'Staff')])
    path = tmp_path / 'saved.txt'
    assert _save_params(app, path) == [CANNOT_BE_USED.format(
        'not a restriction',
        'Unexpected constraint type, supported types >= and <=.')]
    assert _file_value(path) == 'I2 <= 5; not a restriction; Staff >= 0.1'
    assert _lines(app) == 'I2 <= 5\nnot a restriction\nStaff >= 0.1'


@pytest.mark.parametrize('button', ['on_save_params', 'on_save_params_as'])
def test_saving_stores_the_typed_lines_and_marks_them(app, tmp_path, button):
    _open_issue_data(app, tmp_path)
    path = tmp_path / 'saved.txt'
    frame = app.params_frame
    frame._get_file_name_to_save = lambda: str(path)
    warnings = []
    frame.show_save_warning = warnings.append
    _type_lines(app, 'I1 <= 5')
    getattr(frame, button)()
    assert _file_value(path) == 'I1 <= 5'
    assert warnings == []
    _type_lines(app, 'I1 <= 5\nStaf <= 1')
    getattr(frame, button)()
    assert _file_value(path) == 'I1 <= 5; Staf <= 1'
    assert warnings == [CANNOT_BE_USED.format(
        'Staf <= 1', 'There is no column called Staf.')]
    assert _marked_lines(app) == ['Staf <= 1']


@pytest.mark.parametrize('value', [
    'Beds <= 1; I1 <= 5', ' nonsense;;I1<=5 ;I1<=5;  Beds  >= 1; '.strip(),
    'a{b}; <x> {y}; I1 <= 5}', 'I1 <= 5\x0cI2 <= 5; bad',
    'I1/I2 >= 1; 0.1 <= I1 <= 5; >= ; 5 >='])
def test_saving_a_loaded_file_keeps_its_restrictions(app, tmp_path, value):
    data_file = _issue_file(tmp_path)
    path = _write_params(tmp_path, data_file,
                         **{name: value for name in WEIGHT_PARAMS})
    values = [_file_value(path, name) for name in WEIGHT_PARAMS]
    for i in range(2):
        _load_restrictions(app, path)
        path = tmp_path / 'saved{0}.txt'.format(i)
        _save_params(app, path)
        assert [_file_value(path, name) for name in WEIGHT_PARAMS] == values


def test_loading_without_data_keeps_the_typed_lines(app, tmp_path):
    _open_issue_data(app, tmp_path)
    _type_lines(app, 'Staf <= 1\n\nI1 <= 5')
    app.params_frame.load_without_data.set(1)
    path = _write_params(tmp_path, _issue_file(tmp_path),
                         **{ABS: 'Beds <= 1'})
    assert _load_restrictions(app, path) == []
    assert _lines(app) == 'Staf <= 1\n\nI1 <= 5'
    _save_params(app, tmp_path / 'saved.txt')
    assert _file_value(tmp_path / 'saved.txt') == 'Staf <= 1; I1 <= 5'


SEMICOLON = 'DMU,I1,O1,a;b,a,b\nA,2,1,1,5,9\nB,4,3,2,4,8\nC,3,1,1,3,1\nD,6,3,2,2,2\n'


def _categorical(app):
    return app.params_frame.params.get_parameter_value('CATEGORICAL_CATEGORY')


def test_parameters_name_a_categorical_column_with_a_semicolon(app, tmp_path,
                                                               monkeypatch):
    # with a value that cannot be used, the column gets its name only from
    # the parameters
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,O1,a;b\nA,2,1,x\nB,4,3,2\n')
    warnings = _load_restrictions(app, _write_params(
        tmp_path, data_file, 'I1', 'O1', CATEGORICAL_CATEGORY='a;b'))
    assert warnings == [
        'DMU <A> has <x> for category <a;b>, which is not a number. Correct '
        'it, or stop using a;b.']
    assert app.current_categories[:3] == ['I1', 'O1', 'a;b']
    assert app.params_frame.options_frame.combobox_text_var.get() == 'a;b'
    assert _categorical(app) == 'a;b'


def test_a_categorical_name_with_a_semicolon_stays_whole(app, tmp_path,
                                                         monkeypatch):
    table = _open(app, tmp_path, SEMICOLON)
    _tick(table, 1)
    _tick(table, 2, output=True)
    app.params_frame.options_frame.combobox_text_var.set('a;b')
    table.cells[0][1].text_value.set('Staff')
    assert _categorical(app) == 'a;b'
    assert _run_window(app, monkeypatch) == []


SEMICOLON_WARNING = ("Column {0} can't be an input or output, because its "
                     'heading contains a semicolon.')


def _click(app, monkeypatch, table, column, output=False):
    ''' Clicks a Checkbutton with the mouse, also a disabled one, and returns
        the warnings shown.
    '''
    warnings = []
    monkeypatch.setattr(table_gui, 'showwarning',
                        lambda title, message: warnings.append(message))
    app.master.deiconify()
    app.update()
    box = table.get_check_boxes(column - 1)[int(output)]
    box.event_generate('<Button-1>')
    box.event_generate('<ButtonRelease-1>')
    app.update()
    return warnings


def _categorical_values(app):
    options = app.params_frame.options_frame
    options.change_categorical_box()
    return list(options.categorical_box.tk.splitlist(
        options.categorical_box.cget('values')))


@pytest.mark.parametrize('output', [False, True], ids=['input', 'output'])
def test_a_heading_with_a_semicolon_cannot_be_ticked(
        app, tmp_path, monkeypatch, output):
    table = _open(app, tmp_path, SEMICOLON)
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _states(table, 4) == ['normal', 'normal']
    assert app.current_categories == ['I1', 'O1', 'a;b', 'a', 'b']
    assert _click(app, monkeypatch, table, 3, output) == [
        SEMICOLON_WARNING.format('D')]
    assert _ticked(table, 3) == [0, 0]
    assert _choices(app)[0]['INPUT_CATEGORIES'] == set()
    assert _click(app, monkeypatch, table, 4, output) == []


def test_the_semicolon_warning_gives_the_letter_in_the_file(
        app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, ',DMU,I1,,c;d\n,A,2,,1\n,B,4,,3\n')
    assert _click(app, monkeypatch, table, 2) == [
        SEMICOLON_WARNING.format('E')]


@pytest.mark.parametrize('data', [
    'DMU,a;b,I2\nA,x,y\nB,4,3\n', 'DMU,a;b,I2\nA,,\nB,,\n'],
    ids=['bad value', 'no values'])
def test_a_box_disabled_for_another_reason_stays_silent(
        app, tmp_path, monkeypatch, data):
    table = _open(app, tmp_path, data)
    assert _states(table, 1) == ['disabled', 'disabled']
    assert _click(app, monkeypatch, table, 1) == []
    assert _click(app, monkeypatch, table, 2) == []


def test_a_column_with_a_semicolon_is_the_categorical_one(app, tmp_path,
                                                          monkeypatch):
    scores = []
    for heading in ('a;b', 'ab'):
        table = _open(app, tmp_path,
                      'DMU,I1,O1,{0}\nA,2,1,1\nB,4,3,2\nC,3,1,1\nD,6,3,2\n'
                      .format(heading))
        _tick(table, 1)
        _tick(table, 2, output=True)
        assert heading in _categorical_values(app)
        app.params_frame.options_frame.combobox_text_var.set(heading)
        assert not _is_marked(table, 3)
        scores.append(_run_scores(app, monkeypatch))
        assert app.data_frame.solution_tab.model_solutions[0] is not None
    assert scores[0] == scores[1]
    assert scores[0]['C'] != 0.444444  # its score without categories


def test_removing_and_typing_the_semicolon(app, tmp_path):
    table = _open(app, tmp_path, SEMICOLON)
    cell = table.cells[0][3]
    cell.delete(1)  # ab
    assert app.current_categories[2] == 'ab'
    assert _states(table, 3) == ['normal', 'normal']
    _tick(table, 3)
    assert _choices(app)[0]['INPUT_CATEGORIES'] == {'ab'}
    _tick(table, 3)
    cell.insert(1, ';')
    assert app.current_categories[2] == 'a;b'
    assert _states(table, 3) == ['disabled', 'disabled']
    assert 'a;b' in _categorical_values(app)
    for end in range(3, -1, -1):
        cell.delete(end, 'end')
    for position, letter in enumerate('a;b'):
        cell.insert(position, letter)
    assert app.current_categories == ['I1', 'O1', 'a;b', 'a', 'b']
    assert _states(table, 3) == ['disabled', 'disabled']


@pytest.mark.parametrize('output', [False, True], ids=['input', 'output'])
def test_a_ticked_column_renamed_to_a_semicolon_stays_chosen(
        app, tmp_path, monkeypatch, output):
    table = _open(app, tmp_path, SEMICOLON.replace('a;b', 'ab'))
    _tick(table, 1, output=not output)
    _tick(table, 3, output=output)
    table.cells[0][3].insert(1, ';')
    assert app.current_categories[2] == 'ab'
    assert _states(table, 3) == ['normal', 'normal']
    assert _is_marked(table, 3)
    assert _run_window(app, monkeypatch) == [
        "Column D is chosen, but its heading <a;b> can't be used."]
    _tick(table, 3, output=output)  # unticked
    assert app.current_categories[2] == 'a;b'
    assert _states(table, 3) == ['disabled', 'disabled']
    assert not _is_marked(table, 3)


def _type_over(cell, heading):
    ''' Changes a heading with one key at a time: deletes what differs from
        the end, then types the rest.
    '''
    while not heading.startswith(cell.get()):
        cell.delete(len(cell.get()) - 1)
    for letter in heading[len(cell.get()):]:
        cell.insert('end', letter)


def _clear_and_type(cell, heading):
    while cell.get():
        cell.delete(len(cell.get()) - 1)
    _type_over(cell, heading)


def _paste(cell, heading):
    cell.text_value.set(heading)


CATEGORIES = 'DMU,I1,O1,{0}\nA,2,1,1\nB,4,3,2\nC,3,1,1\nD,6,3,2\n'
CATEGORY_SCORES = {'A': 1, 'B': 1, 'C': 0.666667, 'D': 0.666667}


def _open_categorical(app, tmp_path, data):
    ''' Loads data, ticks the first column as input and the second as
        output, and chooses the third as categorical.
    '''
    table = _open(app, tmp_path, data)
    _tick(table, 1)
    _tick(table, 2, output=True)
    app.params_frame.options_frame.combobox_text_var.set(
        table.cells[0][3].get())
    return table


def _check_categorical(app, table, column, heading):
    assert app.current_categories[column - 1] == heading
    choice = app.params_frame.options_frame.combobox_text_var.get()
    assert choice == _categorical(app) == heading
    assert not _is_marked(table, column)


@pytest.mark.parametrize('edit', [_paste, _type_over, _clear_and_type])
@pytest.mark.parametrize('headings', [
    ('ab', 'a;b'), ('a;b', 'a;c'), ('a;b', 'ab', 'a;b')],
    ids=['to a semicolon', 'between semicolons', 'and back'])
def test_the_categorical_column_follows_its_heading(app, tmp_path,
                                                    monkeypatch, headings,
                                                    edit):
    table = _open_categorical(app, tmp_path, CATEGORIES.format(headings[0]))
    assert _run_scores(app, monkeypatch) == CATEGORY_SCORES
    for heading in headings[1:]:
        edit(table.cells[0][3], heading)
        _check_categorical(app, table, 3, heading)
        assert _run_scores(app, monkeypatch) == CATEGORY_SCORES
    ticked = ['disabled'] * 2 if ';' in headings[-1] else ['normal'] * 2
    assert _states(table, 3) == ticked


@pytest.mark.parametrize('order', [(3, 4), (4, 3)])
@pytest.mark.parametrize('first, second', [
    ('a;b', 'c'), ('ab', 'c;d'), ('a;b', 'c;d'), ('ab', 'c')])
def test_the_categorical_column_swaps_headings(app, tmp_path, monkeypatch,
                                               first, second, order):
    table = _open_categorical(
        app, tmp_path,
        'DMU,I1,O1,{0},{1}\nA,2,1,1,7\nB,4,3,2,7\nC,3,1,1,7\nD,6,3,2,7\n'
        .format(first, second))
    _type_headings(table, {3: second, 4: first}, order)
    assert app.current_categories == ['I1', 'O1', second, first]
    _check_categorical(app, table, 3, second)
    assert not _is_marked(table, 4)
    for column, heading in ((3, second), (4, first)):
        assert _states(table, column) == (
            ['disabled'] * 2 if ';' in heading else ['normal'] * 2)
    assert _run_scores(app, monkeypatch) == CATEGORY_SCORES


@pytest.mark.parametrize('order', [(1, 3), (3, 1)])
def test_a_ticked_and_the_categorical_column_with_a_semicolon_swap(
        app, tmp_path, monkeypatch, order):
    table = _open_categorical(app, tmp_path, CATEGORIES.format('a;b'))
    _type_headings(table, {1: 'a;b', 3: 'I1'}, order)
    # the input cannot take the name, so neither column changes
    assert app.current_categories == ['I1', 'O1', 'a;b']
    assert _categorical(app) == 'a;b'
    assert _is_marked(table, 1) and _is_marked(table, 3)
    _type_headings(table, {1: 'I1', 3: 'a;b'}, order)
    _check_categorical(app, table, 3, 'a;b')
    assert not _is_marked(table, 1)
    assert _run_scores(app, monkeypatch) == CATEGORY_SCORES


@pytest.mark.parametrize('heading, new', [('ab', 'a;b'), ('a;b', 'c;d')])
def test_another_column_takes_the_name_the_categorical_one_gives_up(
        app, tmp_path, heading, new):
    table = _open_categorical(
        app, tmp_path, 'DMU,I1,O1,{0},{0}\nA,2,1,1,7\nB,4,3,2,7\n'.format(
            heading))
    assert app.current_categories == ['I1', 'O1', heading, '']
    table.cells[0][3].text_value.set(new)
    assert app.current_categories == ['I1', 'O1', new, heading]
    _check_categorical(app, table, 3, new)
    assert _states(table, 4) == (
        ['disabled'] * 2 if ';' in heading else ['normal'] * 2)


def test_a_categorical_column_with_a_bad_value_follows_its_heading(
        app, tmp_path, monkeypatch):
    table = _open_categorical(app, tmp_path, CATEGORIES.format('ab'))
    table.cells[1][3].text_value.set('x')
    table.cells[0][3].text_value.set('a;b')
    assert _categorical(app) == 'a;b'
    assert _run_window(app, monkeypatch) == [
        'DMU <A> has <x> for category <a;b>, which is not a number. Correct '
        'it, or stop using a;b.']


@pytest.mark.parametrize('chosen', [True, False],
                         ids=['categorical', 'unchosen'])
def test_no_restriction_follows_a_name_with_a_semicolon(app, tmp_path,
                                                        chosen):
    table = _open_categorical(app, tmp_path, CATEGORIES.format('ab'))
    if not chosen:
        app.params_frame.options_frame.combobox_text_var.set('')
    _type_lines(app, 'ab <= 1')
    app.params_frame.weight_tab.on_validate_weights()
    table.cells[0][3].text_value.set('a;b')
    app.update()
    assert app.current_categories[2] == 'a;b'
    assert _lines(app) == 'ab <= 1'
    assert _stored(app) == ['ab <= 1']


def test_editing_values_of_a_column_with_a_semicolon(
        app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, SEMICOLON)
    table.cells[1][3].text_value.set('x')
    assert app.current_categories[2] == ''
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _click(app, monkeypatch, table, 3) == []
    table.cells[1][3].text_value.set('1')
    assert app.current_categories[2] == 'a;b'
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _click(app, monkeypatch, table, 3) == [
        SEMICOLON_WARNING.format('D')]
    table.cells[1][3].text_value.set('')  # a missing value
    assert app.current_categories[2] == 'a;b'
    assert _states(table, 3) == ['disabled', 'disabled']


def test_parameters_do_not_tick_a_heading_with_a_semicolon(app, tmp_path,
                                                           monkeypatch):
    # INPUT_CATEGORIES separates names by semicolons: a;b names a and b
    warnings = _load_warnings(app, tmp_path, monkeypatch, SEMICOLON,
                              'I1;a;b')
    assert warnings == []
    table = app.data_frame.data_tab.table
    assert _ticked(table, 3) == [0, 0]
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _ticked(table, 4) == _ticked(table, 5) == [1, 0]


def test_a_categorical_name_with_a_semicolon_is_saved_and_loaded(app,
                                                                 tmp_path):
    table = _open(app, tmp_path, SEMICOLON)
    _tick(table, 1)
    _tick(table, 2, output=True)
    app.params_frame.options_frame.combobox_text_var.set('a;b')
    path = tmp_path / 'saved.txt'
    assert _save_params(app, path) == []
    assert _file_value(path, 'CATEGORICAL_CATEGORY') == 'a;b'
    app.data_frame.data_tab.clear_all()
    assert _load_restrictions(app, path) == []
    assert app.params_frame.options_frame.combobox_text_var.get() == 'a;b'
    assert _categorical(app) == 'a;b'


def test_swapped_headings_with_a_semicolon(app, tmp_path):
    table = _open(app, tmp_path, SEMICOLON)
    _tick(table, 1)
    table.cells[0][1].text_value.set('a;b')
    table.cells[0][3].text_value.set('I1')
    # the ticked column cannot take the name, so neither changes
    assert app.current_categories[0] == 'I1'
    assert _is_marked(table, 1)
    assert _states(table, 3) == ['disabled', 'disabled']
    _tick(table, 1)
    assert app.current_categories[0] == 'a;b'
    assert app.current_categories[2] == 'I1'
    assert _states(table, 1) == ['disabled', 'disabled']
    assert _states(table, 3) == ['normal', 'normal']


def test_adding_and_removing_around_a_semicolon_heading(
        app, tmp_path, monkeypatch):
    table = _open(app, tmp_path, 'DMU,a;b,a;b,I2\nA,2,3,1\nB,4,3,1\n')
    assert app.current_categories == ['a;b', '', 'I2']
    table.remove_column(1)
    assert app.current_categories == ['a;b', 'I2']
    assert _states(table, 1) == ['disabled', 'disabled']
    table.add_row()
    table.add_column()
    table.cells[0][3].text_value.set('c;d')
    table.cells[1][3].text_value.set('5')
    assert app.current_categories == ['a;b', 'I2', 'c;d']
    assert _states(table, 3) == ['disabled', 'disabled']
    assert _click(app, monkeypatch, table, 3) == [
        SEMICOLON_WARNING.format('E')]
    _remove_rows(app, 1)
    assert _states(table, 1) == ['disabled', 'disabled']
    assert app.current_categories[0] == 'a;b'


def test_a_restriction_with_the_comment_sign_is_saved_and_loaded(
        app, tmp_path, monkeypatch):
    _open_issue_data(app, tmp_path)
    _type_lines(app, 'I1 <= 5\nI2 <= 7 # note')
    path = _write_params(tmp_path, _issue_file(tmp_path))
    app.params_frame.params.update_parameter('DATA_FILE',
                                             str(tmp_path / 'issue.csv'))
    saved = tmp_path / 'saved.txt'
    warnings = _save_params(app, saved)
    assert len(warnings) == 1 and '<I2 <= 7 # note>' in warnings[0]
    assert _file_value(saved) == 'I1 <= 5; I2 <= 7 # note'

    app.data_frame.data_tab.clear_all()
    [loaded] = _load_restrictions(app, saved)
    assert '<I2 <= 7 # note>' in loaded
    assert _lines(app) == 'I1 <= 5\nI2 <= 7 # note'
    assert _marked_lines(app) == ['I2 <= 7 # note']
    [error] = _run_window(app, monkeypatch)
    assert error.startswith("1 weight restriction can't be used.")
    assert '\nAbsolute <I2 <= 7 # note>: ' in error
    assert _stored(app) == ['I1 <= 5', 'I2 <= 7 # note']


def test_names_with_the_comment_sign_run_from_the_command_line_and_window(
        app, tmp_path, monkeypatch):
    folder = tmp_path / 'runs #2'
    folder.mkdir()
    data_file = folder / 'data #1.csv'
    data_file.write_text('DMU,# Doctors,Nurses #,O#1,a#b\n'
                         'A,2,5,1,1\nB,4,2,3,1\nC,3,3,2,2\nD,6,1,4,2\n')
    params = Parameters()
    for name, value in (
            ('DATA_FILE', str(data_file)),
            ('OUTPUT_FILE', str(folder / '#result.csv')),
            ('INPUT_CATEGORIES', '# Doctors; Nurses #'),
            ('OUTPUT_CATEGORIES', 'O#1'), ('CATEGORICAL_CATEGORY', 'a#b'),
            ('DEA_FORM', 'multi'), ('RETURN_TO_SCALE', 'CRS'),
            ('ORIENTATION', 'input'), ('MULTIPLIER_MODEL_TOLERANCE', '0'),
            ('ABS_WEIGHT_RESTRICTIONS', '# Doctors <= 0.1')):
        params.update_parameter(name, value)
    params_file = folder / 'params #3.txt'
    write_parameters_to_file(params, str(params_file))

    assert main(str(params_file), 'csv') == 0
    with open(folder / '#result' / 'EfficiencyScores.csv',
              encoding='utf-8-sig', newline='') as stream:
        rows = [row for row in csv.reader(stream) if row]
    from_command_line = {row[0]: float(row[1]) for row in rows[2:6]}

    assert _load_restrictions(app, params_file) == []
    assert _lines(app) == '# Doctors <= 0.1'
    from_window = _run_scores(app, monkeypatch)
    assert set(from_command_line) == set('ABCD')
    assert from_window == pytest.approx(from_command_line, abs=1e-6)


def _notice(app):
    return app.params_frame.weight_tab.weights_status_str.get()


def _reasons(app, box='abs_weights'):
    widget = getattr(app.params_frame.weight_tab, box)
    return widget.errors_strvar.get().split()


def _mark_with_column_unticked(app, tmp_path, column, lines):
    ''' Opens the issue data, chooses all columns but one, and validates.
    '''
    table = _open_issue_data(app, tmp_path)
    _tick(table, column)  # untick
    _type_lines(app, lines)
    app.params_frame.weight_tab.on_validate_weights()
    return table


@pytest.mark.parametrize('output', [False, True], ids=['input', 'output'])
def test_a_mark_goes_when_its_column_is_ticked(app, tmp_path, output):
    table = _mark_with_column_unticked(app, tmp_path, 2, 'I2 <= 5')
    assert _marked_lines(app) == ['I2 <= 5']
    assert _notice(app) != ''
    _tick(table, 2, output)
    assert _marked_lines(app) == []
    assert _reasons(app) == []
    assert _notice(app) == ''
    assert _lines(app) == 'I2 <= 5'
    assert _stored(app) == ['I2 <= 5']


def test_a_mark_goes_when_the_last_input_is_unticked(app, tmp_path):
    # without an input no line is marked because its column is not chosen
    table = _mark_with_column_unticked(app, tmp_path, 1, 'I1 <= 5')
    assert _marked_lines(app) == ['I1 <= 5']
    _tick(table, 2)  # untick
    assert _marked_lines(app) == []
    assert _notice(app) == ''


def test_a_mark_follows_the_categorical_column(app, tmp_path, monkeypatch):
    table = _mark_with_column_unticked(app, tmp_path, 2, 'I2 <= 5')
    app.params_frame.options_frame.combobox_text_var.set('I2')
    # still not an input or output
    assert _marked_lines(app) == ['I2 <= 5']
    assert _notice(app) != ''
    shown = []
    monkeypatch.setattr(options_frame_gui, 'showwarning',
                        lambda title, message: shown.append(message))
    _tick(table, 2)
    assert len(shown) == 1
    assert _marked_lines(app) == []
    assert _notice(app) == ''


def test_only_marked_lines_are_checked_after_a_tick(app, tmp_path):
    table = _mark_with_column_unticked(app, tmp_path, 2,
                                       'Staf <= 1\nI2 <= 5\nI1 <= 5')
    widget = app.params_frame.weight_tab.abs_weights.text
    widget.insert('end', '\nnonsense')  # typed, not validated
    lines = _lines(app)
    stored = _stored(app)
    assert _marked_lines(app) == ['Staf <= 1', 'I2 <= 5']
    _tick(table, 2)
    assert _marked_lines(app) == ['Staf <= 1']
    assert _reasons(app) == '* There is no column called Staf.'.split()
    assert _notice(app) != ''
    _tick(table, 1)  # untick: I1 <= 5 can no longer be used, but is unmarked
    assert _marked_lines(app) == ['Staf <= 1']
    assert _lines(app) == lines
    assert _stored(app) == stored


def test_the_reason_of_a_mark_follows_a_removed_column(app, tmp_path):
    table = _mark_with_column_unticked(app, tmp_path, 2, 'I2 <= 5')
    table.remove_column(2)
    assert _marked_lines(app) == ['I2 <= 5']
    assert _reasons(app) == '* There is no column called I2.'.split()
