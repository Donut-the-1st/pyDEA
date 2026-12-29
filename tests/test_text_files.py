import codecs
import csv
import os
import subprocess
import sys

import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.parameters import (
    Parameters, parse_parameters_from_file, write_parameters_to_file)
from pyDEA.core.data_processing.read_data import read_data
from pyDEA.core.data_processing.save_data_to_file import save_data_to_xlsx
from pyDEA.core.data_processing.solution_text_writer import (
    OneCsvWriter, TxtWriter)
from pyDEA.core.data_processing.text_files import read_text
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
from pyDEA.core.utils.run_routine import RunMethodTerminal


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize('text', ['=1+1', '#N/A'])
@pytest.mark.parametrize('method', ['write', 'write_name'])
def test_text_is_stored_as_text(tmp_path, method, text):
    book = XlsxWorkbook()
    getattr(book.add_sheet('S'), method)(0, 0, text)
    book.save(str(tmp_path / 't.xlsx'))
    cell = load_workbook(tmp_path / 't.xlsx').active['A1']
    assert (cell.value, cell.data_type) == (text, 's')


@pytest.mark.parametrize('raw, text', [
    ('M\u0101ori'.encode('utf-8'), 'M\u0101ori'),
    ('M\u0101ori'.encode('utf-8-sig'), 'M\u0101ori'),
    ('Caf\u00e9'.encode('cp1252'), 'Caf\u00e9'),
    ('\u2013'.encode('cp1252'), '\u2013'),
    (b'\x81\x8d\x8f\x90\x9d', '\x81\x8d\x8f\x90\x9d'),
    (b'a\r\nb\rc\nd', 'a\nb\nc\nd')])
def test_read_text(tmp_path, raw, text):
    path = tmp_path / 't.csv'
    path.write_bytes(raw)
    assert read_text(str(path)) == text


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig', 'cp1252'])
def test_csv_data_is_read_in_any_of_the_encodings(tmp_path, encoding):
    path = tmp_path / 'd.csv'
    path.write_bytes('DMU,Co\u00fbt,O1\r\nCaf\u00e9,1,2\r\n'.encode(encoding))
    categories, data, dmu_name, _ = read_data(str(path))
    assert (dmu_name, categories) == ('DMU', ['Co\u00fbt', 'O1'])
    assert data == [['Caf\u00e9', 1, 2]]


def test_old_parameters_file_with_accent_still_loads(tmp_path):
    path = tmp_path / 'p.txt'
    path.write_bytes('<INPUT_CATEGORIES> {Caf\u00e9}\n'.encode('cp1252'))
    params = parse_parameters_from_file(str(path))
    assert params.get_parameter_value('INPUT_CATEGORIES') == 'Caf\u00e9'


def test_parameters_are_saved_as_utf_8_without_a_marker(tmp_path):
    path = str(tmp_path / 'p.txt')
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'M\u0101ori')
    write_parameters_to_file(params, path)
    with open(path, 'rb') as stream:
        raw = stream.read()
    assert raw.startswith(b'<')
    assert '{M\u0101ori}'.encode('utf-8') in raw
    loaded = parse_parameters_from_file(path)
    assert loaded.get_parameter_value('INPUT_CATEGORIES') == 'M\u0101ori'


def test_saved_csv_data_has_the_marker(tmp_path):
    path = tmp_path / 'd.csv'
    save_data_to_xlsx(str(path), ['DMU', 'I1'], [['M\u0101ori', 1]])
    assert path.read_bytes() == (
        codecs.BOM_UTF8 + 'DMU,I1\r\nM\u0101ori,1\r\n'.encode('utf-8'))
    assert read_data(str(path))[1:3] == ([['M\u0101ori', 1]], 'DMU')


@pytest.mark.parametrize('writer_class', [TxtWriter, OneCsvWriter])
def test_solution_csv_has_the_marker_once(tmp_path, writer_class):
    target = tmp_path / ('out' if writer_class is TxtWriter else 'out.csv')
    work_book = writer_class(str(target))
    sheet = work_book.add_sheet('sheet')
    sheet.name = 'sheet'
    sheet.write(0, 0, 'M\u0101ori')
    sheet.write(1, 0, 'Caf\u00e9')
    work_book.save(str(target))
    written = target / 'sheet.csv' if writer_class is TxtWriter else target
    raw = written.read_bytes()
    assert raw.startswith(codecs.BOM_UTF8)
    assert raw.count(codecs.BOM_UTF8) == 1
    assert raw.decode('utf-8-sig').split() == ['M\u0101ori', 'Caf\u00e9']


def test_run_writes_accented_names_in_csv_results(tmp_path):
    data_file = tmp_path / 'd.csv'
    data_file.write_text('DMU,I1,O1\nM\u0101ori,1,2\nB,2,3\n', encoding='utf-8')
    params = Parameters()
    for name, value in (
            ('DATA_FILE', str(data_file)), ('INPUT_CATEGORIES', 'I1'),
            ('OUTPUT_CATEGORIES', 'O1'), ('DEA_FORM', 'env'),
            ('RETURN_TO_SCALE', 'CRS'), ('ORIENTATION', 'input'),
            ('OUTPUT_FILE', str(tmp_path / 'out.csv'))):
        params.update_parameter(name, value)

    RunMethodTerminal(params, '', 'csv', '').run(params)

    scores = tmp_path / 'out' / 'EfficiencyScores.csv'
    assert scores.read_bytes().startswith(codecs.BOM_UTF8)
    with open(scores, encoding='utf-8-sig', newline='') as stream:
        assert 'M\u0101ori' in {row[0] for row in csv.reader(stream) if row}


def test_redirected_run_survives_names_the_output_cannot_show(tmp_path):
    # redirected output on Windows is Windows-1252, which has no e-macron
    data_file = tmp_path / 'd.csv'
    data_file.write_text('DMU,I1,O1\nA,1,2\nT\u0113 Aro,,3\n', encoding='utf-8')
    params_file = tmp_path / 'p.txt'
    params_file.write_text(
        '<DATA_FILE> {d.csv}\n<INPUT_CATEGORIES> {I1}\n'
        '<OUTPUT_CATEGORIES> {O1}\n<DEA_FORM> {env}\n'
        '<RETURN_TO_SCALE> {CRS}\n<ORIENTATION> {input}\n'
        '<OUTPUT_FILE> {out.csv}\n', encoding='utf-8')
    env = dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONPATH=REPO_ROOT)

    result = subprocess.run(
        [sys.executable, '-m', 'pyDEA.main', 'p.txt', 'csv'], cwd=tmp_path,
        env=env, capture_output=True, encoding='cp1252')

    assert result.returncode == 0, result.stderr
    assert 'T\\u0113 Aro (no value for I1)' in result.stdout
    assert 'Logging error' not in result.stderr
    log = (tmp_path / 'pyDEA.log').read_text(encoding='utf-8')
    assert 'T\u0113 Aro (no value for I1)' in log
