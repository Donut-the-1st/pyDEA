''' Regression tests for data and solution files without an extension
    (issue #1): the format is found from the file content when reading, and
    from the content or a default when saving.
'''
import os
import shutil
import zipfile

import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.file_format import (
    detect_file_format, load_xlsx_workbook, XLSX, CSV)
from pyDEA.core.data_processing.read_data import read_data
from pyDEA.core.data_processing.save_data_to_file import (
    save_data_to_xlsx, create_workbook)
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
from pyDEA.core.data_processing.solution_text_writer import OneCsvWriter
from pyDEA.main import main

XLSX_DATA = 'tests/DEA_example2_data.xlsx'
CSV_DATA = 'tests/DEA_example2_data.csv'


def copy_without_extension(source, tmp_path, name='data'):
    target = tmp_path / name
    shutil.copy(source, target)
    return str(target)


@pytest.mark.parametrize('file_name, expected', [
    ('data.xlsx', XLSX), ('data.XLSX', XLSX), ('data.csv', CSV),
    ('dir.v2/data.Csv', CSV)])
def test_detect_by_extension(file_name, expected):
    # the extension wins and the file does not need to exist
    assert detect_file_format(file_name) == expected


def test_detect_extensionless_xlsx(tmp_path):
    assert detect_file_format(copy_without_extension(XLSX_DATA,
                                                     tmp_path)) == XLSX


def test_detect_extensionless_csv(tmp_path):
    assert detect_file_format(copy_without_extension(CSV_DATA,
                                                     tmp_path)) == CSV


def test_detect_extension_beats_content(tmp_path):
    # an xlsx workbook named .csv is still treated as csv, as before
    file_name = tmp_path / 'data.csv'
    shutil.copy(XLSX_DATA, file_name)
    assert detect_file_format(str(file_name)) == CSV


def test_detect_hidden_file_without_extension(tmp_path):
    assert detect_file_format(copy_without_extension(
        XLSX_DATA, tmp_path, '.data')) == XLSX


def test_detect_new_file_uses_default(tmp_path):
    file_name = str(tmp_path / 'new_file')
    assert detect_file_format(file_name, XLSX) == XLSX
    assert detect_file_format(file_name, CSV) == CSV


def test_detect_new_file_without_default_raises(tmp_path):
    with pytest.raises(ValueError):
        detect_file_format(str(tmp_path / 'new_file'))


def test_detect_bad_default_raises(tmp_path):
    with pytest.raises(ValueError):
        detect_file_format(str(tmp_path / 'new_file'), 'xls')


def test_detect_unsupported_extension_raises(tmp_path):
    file_name = tmp_path / 'data.txt'
    shutil.copy(CSV_DATA, file_name)
    with pytest.raises(ValueError) as excinfo:
        detect_file_format(str(file_name))
    assert str(excinfo.value) == '.txt format is not supported'


def test_detect_zip_that_is_not_xlsx_raises(tmp_path):
    file_name = tmp_path / 'archive'
    with zipfile.ZipFile(file_name, 'w') as archive:
        archive.writestr('readme.txt', 'not a workbook')
    with pytest.raises(ValueError):
        detect_file_format(str(file_name))


def test_load_xlsx_workbook_without_extension(tmp_path):
    workbook = load_xlsx_workbook(copy_without_extension(XLSX_DATA,
                                                         tmp_path))
    assert workbook.sheetnames == load_workbook(XLSX_DATA).sheetnames


@pytest.mark.parametrize('source', [XLSX_DATA, CSV_DATA])
def test_read_data_without_extension(source, tmp_path):
    assert (read_data(copy_without_extension(source, tmp_path)) ==
            read_data(source))


def test_read_data_unsupported_extension_raises(tmp_path):
    file_name = tmp_path / 'data.txt'
    shutil.copy(CSV_DATA, file_name)
    with pytest.raises(ValueError):
        read_data(str(file_name))


def test_create_workbook_without_extension(tmp_path):
    assert isinstance(create_workbook(str(tmp_path / 'new')), XlsxWorkbook)
    assert isinstance(create_workbook(copy_without_extension(
        CSV_DATA, tmp_path)), OneCsvWriter)
    with pytest.raises(ValueError):
        create_workbook(str(tmp_path / 'new.txt'))


def get_categories(raw_data):
    return [raw_data[2]] + raw_data[0]


def test_save_new_file_without_extension_is_xlsx(tmp_path):
    raw_data = read_data(XLSX_DATA)
    data_file = str(tmp_path / 'saved')
    save_data_to_xlsx(data_file, get_categories(raw_data), raw_data[1])
    assert detect_file_format(data_file) == XLSX
    categories, data, dmu_name, sheet_name = read_data(data_file)
    assert (categories, data, dmu_name) == raw_data[:3]
    assert sheet_name == 'Data'


def test_save_new_file_without_extension_needs_sheet_name(tmp_path):
    with pytest.raises(ValueError) as excinfo:
        save_data_to_xlsx(str(tmp_path / 'saved'), [], [], '')
    assert str(excinfo.value) == 'Sheet name is not specified'


def test_save_existing_csv_without_extension_stays_csv(tmp_path):
    raw_data = read_data(CSV_DATA)
    data_file = copy_without_extension(CSV_DATA, tmp_path)
    data = [row[:1] + [2 * float(value) for value in row[1:]]
            for row in raw_data[1]]
    # csv has no sheets, so an empty sheet name is fine
    save_data_to_xlsx(data_file, get_categories(raw_data), data, '')
    assert detect_file_format(data_file) == CSV
    assert read_data(data_file)[1] == data


def test_save_existing_xlsx_without_extension_keeps_other_sheets(tmp_path):
    raw_data = read_data(XLSX_DATA)
    data_file = copy_without_extension('tests/test_file_for_data_save.xlsx',
                                       tmp_path)
    before = load_xlsx_workbook(data_file).sheetnames
    save_data_to_xlsx(data_file, get_categories(raw_data), raw_data[1],
                      'NewSheetFromTest')
    assert detect_file_format(data_file) == XLSX
    after = load_xlsx_workbook(data_file).sheetnames
    assert after == before + ['NewSheetFromTest']
    assert read_data(data_file, 'NewSheetFromTest')[:3] == raw_data[:3]


def write_params(tmp_path, data_file, output_file=''):
    with open('tests/params_to_test_main_csv.txt') as stream:
        text = stream.read()
    text = text.replace('<DATA_FILE> {tests/DEA_example2_data.csv}',
                        '<DATA_FILE> {' + data_file + '}')
    text = text.replace('<OUTPUT_FILE> {}', '<OUTPUT_FILE> {' + output_file
                        + '}')
    params_file = tmp_path / 'params.txt'
    params_file.write_text(text)
    return str(params_file)


@pytest.mark.parametrize('source', [XLSX_DATA, CSV_DATA])
def test_main_reads_data_without_extension(source, tmp_path):
    data_file = copy_without_extension(source, tmp_path)
    main(write_params(tmp_path, data_file), output_dir=str(tmp_path))
    output_file = tmp_path / 'data_result.xlsx'
    assert output_file.is_file()
    assert 'EfficiencyScores' in load_workbook(output_file).sheetnames


def test_main_writes_xlsx_solution_without_extension(tmp_path):
    output_file = str(tmp_path / 'solution')
    main(write_params(tmp_path, CSV_DATA, output_file), output_format='xlsx')
    assert detect_file_format(output_file) == XLSX
    assert 'EfficiencyScores' in load_xlsx_workbook(output_file).sheetnames


def test_main_writes_csv_solution_without_extension(tmp_path):
    output_file = str(tmp_path / 'solution')
    main(write_params(tmp_path, CSV_DATA, output_file), output_format='csv')
    # csv solutions are a folder of csv files named after the output file
    assert os.path.isfile(os.path.join(output_file, 'EfficiencyScores.csv'))
