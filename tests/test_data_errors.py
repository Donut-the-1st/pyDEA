''' Tests of the messages for data files that cannot be used (issues 9
    and 10): the command line must name the problem instead of stopping
    with a traceback or a message that does not say what is wrong. A
    missing value is not an error: the DMU is left out of the run, with a
    warning.
'''
import datetime

import openpyxl
import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    convert_to_dictionary, describe_bad_cells, describe_name_problems,
    find_data_error,
    leave_out_missing_values)
from pyDEA.core.utils.run_routine import RunMethodTerminal
from pyDEA.main import main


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


def test_dmu_with_missing_value_in_used_category_is_left_out(tmp_path,
                                                             capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,2,3\nB,,4\nC,3,5\nD,1,\n'))
    assert ('Warning: 2 DMU(s) left out because of missing values: '
            'B (no value for I1); D (no value for O1)' in output)
    assert 'Successfully solved given DEA models.' in output
    (result_dir,) = written
    with open(result_dir / 'EfficiencyScores.csv') as stream:
        scores = stream.read()
    assert '\nA,' in scores and '\nC,' in scores
    assert '\nB,' not in scores and '\nD,' not in scores
    with open(result_dir / 'Parameters.csv') as stream:
        parameters = stream.read()
    assert ('DMUs left out because of missing values,No value for\n'
            'B,I1\nD,O1' in parameters)


def test_missing_value_in_unused_category_is_ignored(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1,X\nA,2,3,1\nB,1,4,\nC,3,5,2\n'))
    assert 'Successfully solved given DEA models.' in output
    assert 'left out' not in output
    assert written


def test_missing_values_in_xlsx_are_left_out(tmp_path, capsys):
    data_file = tmp_path / 'data.xlsx'
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    for row in (['DMU', 'I1', 'O1', 'X'], ['A', 2, 3, None],
                ['B', None, 4, 1], ['C', 3, 5, 2]):
        sheet.append(row)
    workbook.save(data_file)
    output, written = _run(tmp_path, capsys, data_file)
    assert ('1 DMU(s) left out because of missing values: B (no value for '
            'I1)' in output)
    assert 'Successfully solved given DEA models.' in output


def test_every_dmu_with_a_missing_value_is_an_error(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,,3\nB,1,\n'))
    assert ('Every DMU has a missing value for a category the model uses: '
            'A (no value for I1); B (no value for O1)' in output)
    assert written == []


def test_leave_out_missing_values():
    categories, coefficients, left_out = leave_out_missing_values(
        ['I1', 'X', 'O1', 'Y'],
        {'A': [1.0, None, 2.0, 1.0], 'B': [None, 1.0, 3.0, 1.0],
         'C': [2.0, 2.0, 1.0]},
        {'I1', 'O1', 'Y'})
    # X is unused and has a gap; C's row is short: no value for Y
    assert categories == ['I1', 'O1', 'Y']
    assert dict(coefficients) == {'A': [1.0, 2.0, 1.0]}
    assert left_out == [('B', ['I1']), ('C', ['Y'])]


def test_convert_to_dictionary_allows_missing_values():
    coefficients, _ = convert_to_dictionary(
        [['A', 1, '', None, ' 2 ']], allow_missing=True)
    assert coefficients['A'] == [1.0, None, None, 2.0]
    with pytest.raises(ValueError):
        convert_to_dictionary([['A', 'x']], allow_missing=True)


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


def test_describe_name_problems():
    assert describe_name_problems(['A', 'B', 'C', 'A'], [2, 3, 4, 5]) == (
        'DMU <A> appears more than once, in rows 2 and 5.')
    assert describe_name_problems(['A', '', ''], [2, 3, 9]) == (
        'Rows 3 and 9 have no DMU name.')
    assert describe_name_problems([1, '1'], [2, 3]) == (
        'DMU <1> appears more than once, in rows 2 and 3.')
    assert describe_name_problems(['A', 'B'], [2, 3]) is None


@pytest.mark.parametrize('names, message', [
    ([''], 'Row 2 has no DMU name.'),
    (['', '', ''], 'Rows 2, 3 and 4 have no DMU name.'),
    ([''] * 7, 'Rows 2, 3, 4 and 4 more have no DMU name.'),
    (['A'] * 5, 'DMU <A> appears more than once, in rows 2, 3, 4 and 2 '
                'more.'),
    ([2019.0, '2019'],
     'DMU <2019> appears more than once, in rows 2 and 3.'),
    (list('AABBCC'),
     'DMU <A> appears more than once, in rows 2 and 3; DMU <B> appears more '
     'than once, in rows 4 and 5; DMU <C> appears more than once, in rows 6 '
     'and 7.'),
    (list('ABCDEFG') * 2,
     'DMU <A> appears more than once, in rows 2 and 9; DMU <B> appears more '
     'than once, in rows 3 and 10; DMU <C> appears more than once, in rows 4 '
     'and 11; and 4 more.'),
    (['A', '', 'A'], 'Row 3 has no DMU name. DMU <A> appears more than once, '
                     'in rows 2 and 4.'),
])
def test_describe_many_name_problems(names, message):
    rows = range(2, len(names) + 2)
    assert describe_name_problems(names, rows) == message


@pytest.mark.parametrize('text, message', [
    ('DMU,I1,O1\nA,2,3\n,1,4\nC,3,5\n', 'Row 3 has no DMU name.'),
    # the rows are the file's, blank lines included
    ('\nDMU,I1,O1\nA,2,3\n\nB,1,4\nA,3,5\n',
     'DMU <A> appears more than once, in rows 3 and 6.'),
    # names are checked before values
    ('DMU,I1,O1\nA,2,3\n,abc,4\n', 'Row 3 has no DMU name.'),
    ('DMU,I1,O1\nA,2,3\nA,,4\n',
     'DMU <A> appears more than once, in rows 2 and 3.'),
])
def test_command_line_stops_for_a_name_problem(tmp_path, capsys, text,
                                               message):
    params = _params(_csv(tmp_path, text))
    run = RunMethodTerminal(params, '', 'csv', str(tmp_path))
    run.run(params)
    assert capsys.readouterr().out == message + '\n'
    assert run.has_errors
    # no results are written
    assert list(tmp_path.glob('*.csv')) == [tmp_path / 'data.csv']


def test_footer_without_values_is_left_out_with_a_warning(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,2,3\nB,1,4\n\nSource: Stats NZ,,\n'))
    assert ('Warning: 1 DMU(s) left out because of missing values: '
            'Source: Stats NZ (no value for I1, O1)') in output
    assert 'Successfully solved given DEA models.' in output
    assert written


def test_note_left_of_the_table_is_left_out_with_a_warning(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, ',DMU,I1,O1\n,A,2,3\n,B,1,4\n,C,3,5\n\nSource: Stats NZ\n'))
    assert ('Warning: 1 DMU(s) left out because of missing values: '
            'Source: Stats NZ (no value for I1, O1)') in output
    assert 'Successfully solved given DEA models.' in output
    # csv results are one folder with a file per sheet
    scores = (written[0] / 'EfficiencyScores.csv').read_text('utf-8-sig')
    assert 'Source' not in scores
    assert all('\n{0},'.format(name) in scores for name in 'ABC')


def test_value_without_a_name_beside_a_note_stops_the_run(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, ',DMU,I1,O1\n,A,2,3\n,,4,\nSource: Stats NZ\n'))
    assert output == 'Row 3 has no DMU name.\n'
    assert written == []


def _scores(written):
    return (written[0] / 'EfficiencyScores.csv').read_text('utf-8-sig')


def test_column_without_heading_is_warned_about_and_not_used(tmp_path,
                                                            capsys):
    (tmp_path / 'with').mkdir()
    (tmp_path / 'without').mkdir()
    output, written = _run(tmp_path / 'with', capsys, _csv(
        tmp_path / 'with', 'DMU,I1,,O1\nA,2,x,3\nB,1,-7,4\nC,3,,5\n'))
    assert output.startswith(
        'Warning: Column C has values but no heading, so it was not used.\n')
    assert output.count('Warning') == 1
    assert 'Successfully solved given DEA models.' in output
    expected_output, expected = _run(tmp_path / 'without', capsys, _csv(
        tmp_path / 'without', 'DMU,I1,O1\nA,2,3\nB,1,4\nC,3,5\n'))
    assert 'Warning' not in expected_output
    assert _scores(written) == _scores(expected)


def test_dmu_with_values_only_without_a_heading_is_left_out(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1,\nA,2,3,\nB,1,4,\nTotal,,,7\n'))
    assert 'Column D has values but no heading, so it was not used.' in output
    assert ('1 DMU(s) left out because of missing values: '
            'Total (no value for I1, O1)') in output
    assert 'Total' not in _scores(written)


@pytest.mark.parametrize('notes', [
    ',,,,Source:,Stats NZ\n',
    # two such rows are not a repeated name either
    ',,,,Source:,Stats NZ\n\n,,,,Checked:,2025\n',
])
def test_nameless_row_without_values_under_a_heading_does_not_stop(
        tmp_path, capsys, notes):
    (tmp_path / 'with').mkdir()
    (tmp_path / 'without').mkdir()
    table = 'DMU,I1,O1\nA,2,3\nB,1,4\nC,3,5\n'
    output, written = _run(tmp_path / 'with', capsys,
                           _csv(tmp_path / 'with', table + '\n' + notes))
    assert output.startswith(
        'Warning: Column E has values but no heading, so it was not used.\n'
        'Warning: Column F has values but no heading, so it was not used.\n'
        '*')
    assert 'Successfully solved given DEA models.' in output
    _, expected = _run(tmp_path / 'without', capsys,
                       _csv(tmp_path / 'without', table))
    assert _scores(written) == _scores(expected)


def test_nameless_row_with_a_value_under_a_heading_still_stops(tmp_path,
                                                              capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,2,3\n,,4,,Source:,Stats NZ\n'))
    assert output.endswith('Row 3 has no DMU name.\n')
    assert written == []


def test_lone_value_without_a_heading_does_not_stop(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,,O1\nA,2,5,3\nB,1,6,4\n,,7\n'))
    assert output.startswith(
        'Warning: Column C has values but no heading, so it was not used.\n*')
    assert 'Successfully solved given DEA models.' in output
    assert written


@pytest.mark.parametrize('mode, message', [
    ('', 'Warning: 2 DMU(s) left out because of missing values: '
         'B (no value for I2); D (no value for O1, I1, I2)\n'),
    ('dummy values',
     'Warning: 1 DMU(s) left out because of no value for any input or for '
     'any output: D (no value for O1, I1, I2)\n'
     'Warning: 1 missing value(s) replaced by dummy values, which the models '
     'leave out (Kuosmanen 2009): B (no value for I2)\n'),
])
def test_short_csv_rows_have_missing_values(tmp_path, capsys, mode, message):
    # rows B and D end early; B still has an output
    params = _params(_csv(
        tmp_path, 'DMU,O1,I1,I2\nA,3,2,1\nB,4,1\nC,5,3,2\nD\n'),
        inputs='I1;I2')
    if mode:
        params.update_parameter('MISSING_VALUES', mode)
    RunMethodTerminal(params, '', 'csv', str(tmp_path)).run(params)
    output = capsys.readouterr().out
    assert output.startswith(message + '*')
    assert 'Successfully solved given DEA models.' in output


def test_command_line_stops_for_a_title_left_of_the_names(tmp_path, capsys):
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'Bank data,,,\n,DMU,I1,O1\n,A,2,1\n,B,4,3\n'))
    assert output == (
        'Row 1 looks like a title, not headings. Delete it, so that the '
        'headings are in the first row.\n')
    assert written == []


@pytest.mark.parametrize('text', [
    'Bank branches 2025\nDMU,I1,O1\nA,2,3\nB,1,4\n',
    # nothing is said about the headings, names or values below the title
    'Bank branches 2025\nDMU,I1,,O1\nA,2,5,3\nA,abc,6,4\n,1,1,1\n'])
def test_command_line_stops_for_a_title(tmp_path, capsys, text):
    params = tmp_path / 'params.txt'
    params.write_text(''.join(
        '<{0}> {{{1}}}\n'.format(name, value) for name, value
        in _params(_csv(tmp_path, text)).params.items() if value))
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    assert main(str(params), 'csv', str(out_dir)) == 1
    message = ('Row 1 looks like a title, not headings. Delete it, so that '
               'the headings are in the first row.\n')
    output = capsys.readouterr().out
    assert output.endswith(message)
    # after the list of parameters there is only the message
    assert output[:-len(message)].splitlines()[-1].startswith('<')
    assert list(out_dir.iterdir()) == []


def test_describe_bad_cells():
    rows = [['A', 2, 5], ['D', 3, '8,5']]
    assert describe_bad_cells(['I1', 'I2'], rows, {'I1', 'I2'}) == (
        'DMU <D> has <8,5> for category <I2>, which is not a number. '
        'Correct it, or stop using I2.')
    assert describe_bad_cells(['I1', 'I2'], rows, {'I1'}) is None


@pytest.mark.parametrize('value, sentence', [
    (-5.0, 'the value -5.0 for category <I>. Values must not be negative.'),
    (-5, 'the value -5.0 for category <I>. Values must not be negative.'),
    ('-5', 'the value -5 for category <I>. Values must not be negative.'),
    (float('nan'), 'the value nan for category <I>. Values must be finite '
                   'numbers.'),
    ('inf', 'the value inf for category <I>. Values must be finite numbers.'),
    (datetime.datetime(2025, 3, 1), '<2025-03-01> for category <I>, which '
                                    'is not a number.'),
    ('a\n b', '<a b> for category <I>, which is not a number.'),
    ('x' * 200, '<' + 'x' * 79 + '\u2026> for category <I>, which is not a '
                'number.'),
])
def test_bad_value_is_shown_as_typed(value, sentence):
    assert describe_bad_cells(['I'], [['D', value]], {'I'}) == (
        'DMU <D> has ' + sentence + ' Correct it, or stop using I.')


@pytest.mark.parametrize('value', [0, '0', 5, 2.5, '1e3', ' 5 ', True, '', None,
                                   '  '])
def test_values_that_are_not_bad(value):
    assert describe_bad_cells(['I'], [['D', value]], {'I'}) is None


def test_five_bad_cells():
    rows = [['A', 'x', 1], ['B', 1, -1], ['C', 'y', 'z'], ['D', 2, 'w'], ['E']]
    assert describe_bad_cells(['I2', 'I3'], rows, {'I2', 'I3'}) == (
        'DMU <A> has <x> for category <I2>, which is not a number. '
        'DMU <B> has the value -1.0 for category <I3>. Values must not be '
        'negative. '
        'DMU <C> has <y> for category <I2>, which is not a number. '
        'There are 2 more like this. Correct them, or stop using I2, I3.')
    assert describe_bad_cells(['I2', 'I3'], rows[:3], {'I2', 'I3'}) == (
        'DMU <A> has <x> for category <I2>, which is not a number. '
        'DMU <B> has the value -1.0 for category <I3>. Values must not be '
        'negative. '
        'DMU <C> has <y> for category <I2>, which is not a number. '
        'There is 1 more like this. Correct them, or stop using I2, I3.')


@pytest.mark.parametrize('bad', ['abc', '-1', 'nan', 'inf'])
def test_command_line_ignores_bad_values_in_columns_not_chosen(tmp_path,
                                                              capsys, bad):
    (tmp_path / 'with').mkdir()
    (tmp_path / 'without').mkdir()
    output, written = _run(tmp_path / 'with', capsys, _csv(
        tmp_path / 'with',
        'DMU,I1,X,O1\nA,2,{0},3\nB,1,4,4\nC,3,,5\n'.format(bad)))
    assert 'Successfully solved given DEA models.' in output
    _, expected = _run(tmp_path / 'without', capsys, _csv(
        tmp_path / 'without', 'DMU,I1,O1\nA,2,3\nB,1,4\nC,3,5\n'))
    assert _scores(written) == _scores(expected)


def test_command_line_stops_before_missing_values(tmp_path, capsys):
    # A would be left out for its missing I1, but its O1 cannot be used
    output, written = _run(tmp_path, capsys, _csv(
        tmp_path, 'DMU,I1,O1\nA,,x\nB,1,4\n'))
    assert output == ('DMU <A> has <x> for category <O1>, which is not a '
                      'number. Correct it, or stop using O1.\n')
    assert written == []


def test_a_category_is_named_once_in_the_ending():
    assert describe_bad_cells(['I1', 'I1'], [['D', 'x', 'y']], {'I1'}) == (
        'DMU <D> has <x> for category <I1>, which is not a number. '
        'DMU <D> has <y> for category <I1>, which is not a number. '
        'Correct them, or stop using I1.')


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
@pytest.mark.parametrize('rows', [
    'A,4e12,2e-4,3\nB,5e12,3e-4,5\n',
    # DMU sizes differ greatly. A is solved first and B stops the run
    'A,4,2,3\nB,134217728,1e-7,5\n'])
def test_command_line_stops_for_units_too_far_apart_for_a_price_ratio(
        tmp_path, capsys, rows, dea_form):
    params = _params(_csv(tmp_path, 'DMU,I1,I2,O1\n' + rows), inputs='I1;I2')
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('PRICE_RATIO_RESTRICTIONS', '1 >= I1/I2')
    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    RunMethodTerminal(params, '', 'csv', str(out_dir)).run(params)
    output = capsys.readouterr().out
    assert output.endswith(
        "Price ratio restriction <1 >= I1/I2> can't be used, because its "
        'bound is far too large or far too small for the values of I1 and '
        'I2. Check that the bound is in the units of the data, then correct '
        'it or remove the restriction.\n')
    assert not list(out_dir.iterdir())
