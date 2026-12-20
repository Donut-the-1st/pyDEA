''' Tests of the messages for data files that cannot be used (issues 9
    and 10): the command line must name the problem instead of stopping
    with a traceback or a message that does not say what is wrong.
'''
import openpyxl
import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (convert_to_dictionary,
                                                  find_data_error)
from pyDEA.core.utils.run_routine import RunMethodTerminal


def _params(data_file, inputs='I1', outputs='O1'):
    params = Parameters()
    params.update_parameter('DATA_FILE', str(data_file))
    params.update_parameter('INPUT_CATEGORIES', inputs)
    params.update_parameter('OUTPUT_CATEGORIES', outputs)
    params.update_parameter('DEA_FORM', 'env')
    params.update_parameter('RETURN_TO_SCALE', 'CRS')
    params.update_parameter('ORIENTATION', 'input')
    return params


def _run(tmp_path, capsys, data_file, **categories):
    params = _params(data_file, **categories)
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    return output, list(out_dir.iterdir())


def _csv(tmp_path, text):
    data_file = tmp_path / 'data.csv'
    data_file.write_text(text)
    return data_file


@pytest.mark.parametrize('text, message', [
    ('DMU,I1,O1\nA,2,3\nB,,4\nC,3,5\n',
     'DMU <B> has no value for category <I1>. Every value must be a number'),
    ('DMU,I1,O1,X\nA,2,3,1\nB,1,4,\nC,3,5,2\n',
     'DMU <B> has no value for category <X>. Every value must be a number'),
    ('DMU,I1,O1\nA,2,3\nB,abc,4\nC,3,5\n',
     'DMU <B> has <abc> for category <I1>, which is not a number'),
    ('DMU,I1,O1\nA,2,3\nB,nan,4\nC,3,5\n',
     'DMU <B> has the value nan for category <I1>. Values must be finite '
     'numbers'),
    ('DMU,I1,O1\nA,2,3\nB,1,inf\nC,3,5\n',
     'DMU <B> has the value inf for category <O1>. Values must be finite '
     'numbers'),
    ('DMU,I1,O1\nA,2,3\nB,-1,4\nC,3,5\n',
     'DMU <B> has the value -1.0 for category <I1>. Values must not be '
     'negative'),
    ('DMU,I1,O1\n', 'The data has no DMUs'),
])
def test_csv_data_errors_are_named(tmp_path, capsys, text, message):
    output, written = _run(tmp_path, capsys, _csv(tmp_path, text))
    assert message in output
    assert 'Traceback' not in output
    assert written == []


def test_xlsx_with_only_a_header(tmp_path, capsys):
    data_file = tmp_path / 'data.xlsx'
    workbook = openpyxl.Workbook()
    workbook.active.append(['DMU', 'I1', 'O1'])
    workbook.save(data_file)
    output, written = _run(tmp_path, capsys, data_file)
    assert 'The data has no DMUs' in output
    assert written == []


def test_valid_csv_still_runs(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,2,3\nB,1,4\nC,3,5\n'))
    assert 'Successfully solved given DEA models.' in output
    assert written


def test_convert_to_dictionary_names_column_without_categories():
    with pytest.raises(ValueError) as excinfo:
        convert_to_dictionary([['A', 1, 'x']])
    assert str(excinfo.value) == ('DMU <A> has <x> for category <in column '
                                  '3>, which is not a number')


def test_convert_to_dictionary_skips_unchecked_values():
    coefficients, _ = convert_to_dictionary(
        [['A', 1, '', 2]], lambda count: count != 1, ['I1', 'X', 'O1'])
    assert coefficients['A'] == [1.0, 2.0]


def test_find_data_error_valid_data():
    assert find_data_error(['I1', 'O1'], {'A': [1, 0], 'B': [2, 3]}) is None


@pytest.mark.parametrize('header', ['DMU,I1,O1,I1', 'DMU,I1,O1,X,X'])
def test_category_named_twice(tmp_path, capsys, header):
    extra = ',1' * (header.count(',') - 2)
    text = header + '\n' + ''.join(
        '{0},{1},{2}{3}\n'.format(name, i + 1, i + 2, extra)
        for i, name in enumerate('ABC'))
    output, written = _run(tmp_path, capsys, _csv(tmp_path, text))
    duplicate = header.split(',')[-1]
    assert ('Category <{0}> appears more than once in the data'.format(
        duplicate) in output)
    assert written == []


def test_number_in_xlsx_header_is_a_category_name(tmp_path, capsys):
    data_file = tmp_path / 'data.xlsx'
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(['DMU', 5, 7.0])
    for row in (['A', 2, 3], ['B', 1, 4], ['C', 3, 5]):
        sheet.append(row)
    workbook.save(data_file)
    output, written = _run(tmp_path, capsys, data_file, inputs='5',
                           outputs='7')
    assert 'Successfully solved given DEA models.' in output
    assert written
