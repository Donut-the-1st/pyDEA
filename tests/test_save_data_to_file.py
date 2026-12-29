import csv
import datetime
import os
import shutil
import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.save_data_to_file import save_data_to_xlsx
from pyDEA.core.data_processing.read_data import read_data


@pytest.fixture
def raw_data(request):
    return read_data('tests/DEA_example2_data.xlsx')


def compare_files(raw_data, data_file, sheet_name, categories):
    categories_file, xls_data, dmu_name_file, sheet_name_file = read_data(
        data_file, sheet_name)
    assert dmu_name_file == raw_data[2]
    assert sheet_name_file == sheet_name
    assert categories_file == raw_data[0]
    assert xls_data == raw_data[1]


def sheet_values(filename):
    workbook = load_workbook(filename)
    try:
        return {sheet.title: list(sheet.values) for sheet in workbook}
    finally:
        workbook.close()


def get_categories(raw_data):
    categories = [raw_data[2]]
    categories.extend(raw_data[0])
    return categories


def test_save_data_to_new_file(raw_data):
    categories = get_categories(raw_data)
    data_file = 'tests/test_data_save.xlsx'
    save_data_to_xlsx(data_file, categories, raw_data[1])
    assert os.path.isfile(data_file)
    compare_files(raw_data, data_file, 'Data', categories)
    os.remove(data_file)


def test_save_data_to_existing_file(raw_data, tmp_path):
    categories = get_categories(raw_data)
    data_file = tmp_path / 'test_file_for_data_save.xlsx'
    shutil.copy('tests/test_file_for_data_save.xlsx', data_file)
    before = sheet_values(data_file)
    sheet_name = 'SheetWithData'
    save_data_to_xlsx(str(data_file), categories, raw_data[1], sheet_name)
    assert os.path.isfile(data_file)
    compare_files(raw_data, str(data_file), sheet_name, categories)
    after = sheet_values(data_file)
    assert set(after) == set(before)
    for name in before:
        if name != sheet_name:
            assert after[name] == before[name]


def test_save_data_to_file_wrong_sheet_name():
    with pytest.raises(ValueError) as excinfo:
        save_data_to_xlsx('test.xlsx', [], [], '')
    assert str(excinfo.value) == 'Sheet name is not specified'


def test_save_data_to_existing_file_new_sheet_name(raw_data, tmp_path):
    categories = get_categories(raw_data)
    data_file = tmp_path / 'test_file_for_data_save.xlsx'
    shutil.copy('tests/test_file_for_data_save.xlsx', data_file)
    before = sheet_values(data_file)
    sheet_name = 'NewSheetName'
    # Force the branch that adds a genuinely new sheet, independently of
    # whether an earlier legacy run already put this sheet in the fixture.
    workbook = load_workbook(data_file)
    if sheet_name in workbook.sheetnames:
        del workbook[sheet_name]
    workbook.save(data_file)
    workbook.close()
    before.pop(sheet_name, None)
    save_data_to_xlsx(str(data_file), categories, raw_data[1], sheet_name)
    assert os.path.isfile(data_file)
    compare_files(raw_data, str(data_file), sheet_name, categories)
    after = sheet_values(data_file)
    assert set(after) == set(before) | {sheet_name}
    for name in before:
        assert after[name] == before[name]


def test_save_preserves_numeric_categories(tmp_path):
    data_file = str(tmp_path / 'numeric_categories.xlsx')
    save_data_to_xlsx(data_file, ['DMUs', 5, ' x2 '], [['A', 1, 2]])
    categories, values, dmu_name, sheet_name = read_data(data_file)
    assert categories == [5, 'x2']
    assert values == [['A', 1, 2]]
    assert dmu_name == 'DMUs'
    assert sheet_name == 'Data'


def test_csv_preserves_input_precision_and_quoted_names(tmp_path):
    path = tmp_path / 'table.csv'
    categories = ['DMU', 'Cost, net', 'Units "sold"']
    data = [['B, Ltd', 0.1234567, 3], ['A "North"\nOffice', 4, 1.0000000000000002]]
    save_data_to_xlsx(str(path), categories, data)

    with path.open(encoding='utf-8-sig', newline='') as stream:
        assert list(csv.reader(stream)) == [
            categories, *[[str(value) for value in row] for row in data]]
    assert read_data(str(path)) == (categories[1:], data, 'DMU', '')


def test_xlsx_save_keeps_dmu_names(tmp_path):
    path = str(tmp_path / 'n.xlsx')
    save_data_to_xlsx(path, ['DMU', 'I1'], [['001', '2'], ['1', '4']])
    assert [row[0] for row in read_data(path)[1]] == ['001', '1']


def test_values_that_are_not_numbers_keep_their_type(tmp_path):
    values = [datetime.datetime(2025, 3, 4), datetime.time(13, 30),
              datetime.timedelta(hours=30), True, False]
    data_file = str(tmp_path / 'data.xlsx')
    save_data_to_xlsx(data_file, ['DMU', 'a', 'b', 'c', 'd', 'e', 'f'],
                      [['A'] + values + ['5']])
    saved = [cell.value for cell in
             load_workbook(data_file)['Data'][2]]
    assert saved == ['A'] + values + [5.0]
    assert [type(value) for value in saved[1:6]] == [
        type(value) for value in values]
