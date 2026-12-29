import datetime
from tkinter import StringVar, Tk
from tkinter.ttk import Frame, Style
import os
import shutil
from types import SimpleNamespace
import openpyxl
import pytest

from pyDEA.core.gui_modules.data_tab_frame_gui import DataTabFrame
from pyDEA.core.gui_modules.table_gui import (
    UNNAMED_CELL_COLOUR, UNNAMED_CELL_STYLE)
from pyDEA.core.utils.dea_utils import TEXT_FOR_PANEL
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.run_routine import RunMethodGUI
from pyDEA.core.gui_modules import (
    data_tab_frame_gui, options_frame_gui, params_frame_gui)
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
            if str(cell.cget('style')) == UNNAMED_CELL_STYLE:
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
        UNNAMED_CELL_STYLE, 'fieldbackground')) == UNNAMED_CELL_COLOUR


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
    for module in (params_frame_gui, options_frame_gui):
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
