import os
import shutil
import subprocess
import sys
import csv
import math
import pytest
from openpyxl import Workbook, load_workbook

from pyDEA.main import main
from pyDEA.core.data_processing.parameters import (
    Parameters, parse_parameters_from_file)
from pyDEA.core.utils.dea_utils import auto_name_if_needed
from pyDEA.core.utils.run_routine import RunMethodTerminal


def check_result_workbook(filename):
    workbook = load_workbook(filename, data_only=True)
    try:
        assert {'EfficiencyScores', 'Peers', 'InputOutputWeights',
                'Targets', 'Parameters'} <= set(workbook.sheetnames)
        rows = list(workbook['EfficiencyScores'].values)
        assert rows[1][:2] == ('DMU', 'Efficiency')
        results = rows[2:]
        assert len(results) == 11
        assert {row[0] for row in results} == set('ABCDEFGHIJK')
        for row in results:
            assert isinstance(row[1], (int, float))
            assert math.isfinite(row[1]) and 0 < row[1] <= 1 + 1e-7
    finally:
        workbook.close()


def test_main_correct_params():
    filename = 'tests/params_new_format.txt'
    params = parse_parameters_from_file(filename)
    auto_name = auto_name_if_needed(params, 'xlsx')
    main(filename)
    assert os.path.exists(auto_name) is True
    check_result_workbook(auto_name)
    os.remove(auto_name)


def test_main_output_format():
    filename = 'tests/params_new_format.txt'
    params = parse_parameters_from_file(filename)
    auto_name = auto_name_if_needed(params, 'xlsx')
    main(filename, output_format='xlsx')
    assert os.path.exists(auto_name) is True
    check_result_workbook(auto_name)
    os.remove(auto_name)


def test_main_output_dir():
    filename = 'tests/params_new_format.txt'
    params = parse_parameters_from_file(filename)
    auto_name = auto_name_if_needed(params, 'xlsx')
    output_dir = 'tests'
    main(filename, output_format='xlsx', output_dir=output_dir)
    output_name = os.path.join(output_dir, auto_name)
    assert os.path.exists(output_name) is True
    check_result_workbook(output_name)
    os.remove(output_name)


def test_main_different_sheet():
    filename = 'tests/params_to_test_main.txt'
    main(filename, output_format='', sheet_name_usr='Sheet2')
    assert os.path.exists('haha') is True
    with open('haha/EfficiencyScores.csv', encoding='utf-8-sig',
              newline='') as stream:
        rows = [row for row in csv.reader(stream) if row]
    assert rows[0] == ['input orientation, VRS']
    assert rows[1][:2] == ['DMU', 'Efficiency']
    assert len(rows[2:]) == 5
    assert {row[0] for row in rows[2:]} == set('abcde')
    assert all(float(row[1]) == 1 for row in rows[2:])
    shutil.rmtree('haha')


def test_main_csv():
    filename = 'tests/params_to_test_main_csv.txt'
    params = parse_parameters_from_file(filename)
    auto_name = auto_name_if_needed(params, 'xlsx')
    main(filename, sheet_name_usr='haha')
    assert os.path.exists(auto_name) is True
    check_result_workbook(auto_name)
    os.remove(auto_name)


@pytest.mark.parametrize('model_type', ['', 'SBM'])
def test_results_show_dmu_names_as_typed(tmp_path, model_type):
    names = [2019, 2.5, '001', 'E', 1000.0]
    book = Workbook()
    for row in (['DMU', 'I1', 'I2', 'O1'], [2019, 0, 2, 5], [2.5, 4, 1, 3],
                ['001', 5, 5, 5], ['E', 6, 6, 2], [1000.0, 7, 7, None]):
        book.active.append(row)
    data_file = str(tmp_path / 'names.xlsx')
    book.save(data_file)
    params = Parameters()
    for name, value in (
            ('DATA_FILE', data_file), ('INPUT_CATEGORIES', 'I1;I2'),
            ('OUTPUT_CATEGORIES', 'O1'), ('DEA_FORM', 'env'),
            ('RETURN_TO_SCALE', 'VRS'), ('ORIENTATION', 'input'),
            ('MODEL_TYPE', model_type), ('PEEL_THE_ONION', 'yes'),
            ('OUTPUT_FILE', str(tmp_path / 'out.csv'))):
        params.update_parameter(name, value)

    RunMethodTerminal(params, '', 'csv', '').run(params)

    sheets = {}
    for sheet_file in (tmp_path / 'out').glob('*.csv'):
        with open(sheet_file, newline='') as stream:
            sheets[sheet_file.stem] = list(csv.reader(stream))
    written = {'2019', '2.5', '001', 'E'}
    for sheet in ('EfficiencyScores', 'Peers', 'InputOutputWeights',
                  'Targets', 'OnionRank', 'PeerCount'):
        assert written <= {row[0] for row in sheets[sheet] if row}, sheet
    # csv files have no empty cell for the column left out before Peer
    assert {row[1] for row in sheets['Peers'][3:] if row} <= written
    assert set(sheets['PeerCount'][2][1:]) <= written
    assert ['1000', 'O1'] in sheets['Parameters']
    if model_type == 'SBM':
        assert any(row and row[0].startswith('2019: SBM')
                   for row in sheets['Targets'])


def _run_number_names(tmp_path, output_file, **parameters):
    book = Workbook()
    for row in (['DMU', 'I1', 'O1', 'O2'], [2019, 2, 5, None],
                [2.5, 4, 3, 2], ['001', 5, 5, 5]):
        book.active.append(row)
    data_file = str(tmp_path / 'names.xlsx')
    book.save(data_file)
    params = Parameters()
    for name, value in dict(
            DATA_FILE=data_file, INPUT_CATEGORIES='I1',
            OUTPUT_CATEGORIES='O1;O2', DEA_FORM='env',
            RETURN_TO_SCALE='CRS', ORIENTATION='input',
            OUTPUT_FILE=str(tmp_path / output_file), **parameters).items():
        params.update_parameter(name, value)
    RunMethodTerminal(params, '', 'xlsx', '').run(params)


def test_xlsx_results_keep_a_number_name_as_a_number(tmp_path):
    _run_number_names(tmp_path, 'out.xlsx', MISSING_VALUES='dummy values')
    book = load_workbook(tmp_path / 'out.xlsx')
    rows = list(book['EfficiencyScores'].values)
    assert [row[0] for row in rows[2:]] == [2019, 2.5, '001']
    assert (2019, 'O2') in [row[:2] for row in book['Parameters'].values]


def test_dummy_values_list_writes_a_number_name_without_decimals(tmp_path):
    _run_number_names(tmp_path, 'out.csv', MISSING_VALUES='dummy values')
    with open(tmp_path / 'out' / 'Parameters.csv', newline='') as stream:
        rows = list(csv.reader(stream))
    assert ['2019', 'O2'] in rows


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _write_run(tmp_path, data, **parameters):
    ''' Writes csv data and a parameters file for it, and returns the path
        to the parameters file.
    '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text(data)
    values = dict(
        DATA_FILE=data_file, INPUT_CATEGORIES='x', OUTPUT_CATEGORIES='y',
        DEA_FORM='env', RETURN_TO_SCALE='VRS', ORIENTATION='input',
        OUTPUT_FILE=tmp_path / 'out.csv')
    values.update(parameters)
    params_file = tmp_path / 'params.txt'
    params_file.write_text(''.join(
        '<{0}> {{{1}}}\n'.format(name, value)
        for name, value in values.items()))
    return str(params_file)


TEXT_CELL = 'DMU,x,y\nA,1,10\nB,many,1\n'


@pytest.mark.parametrize('data', [
    'DMU,x,y\nA,1,10\nB,4,1\n',
    # B is left out with a warning
    'DMU,x,y\nA,1,10\nB,,1\n'], ids=['good', 'warning'])
def test_main_returns_0_without_errors(tmp_path, data):
    assert main(_write_run(tmp_path, data), 'csv') == 0
    assert (tmp_path / 'out' / 'EfficiencyScores.csv').exists()


def test_main_returns_1_for_a_text_cell(tmp_path, capsys):
    assert main(_write_run(tmp_path, TEXT_CELL), 'csv') == 1
    assert 'many' in capsys.readouterr().out


def test_main_returns_1_when_peel_the_onion_stops_early(tmp_path, capsys):
    # with this weight restriction B has no valid score, so only A gets a
    # tier; the results are still written
    params_file = _write_run(
        tmp_path, 'DMU,x,y\nA,1,10\nB,4,1\nC,2,5\n',
        VIRTUAL_WEIGHT_RESTRICTIONS='y >= 0.5', PEEL_THE_ONION='yes')
    assert main(params_file, 'csv') == 1
    assert 'Peel the onion stopped early' in capsys.readouterr().out
    assert (tmp_path / 'out' / 'OnionRank.csv').exists()


THREE_COLUMNS = 'DMU,x,y,z\nA,1,10,3\nB,4,1,2\nC,,5,1\n'


def _shown_messages(capsys):
    ''' Returns what main printed after the parameters.
    '''
    return [line for line in capsys.readouterr().out.splitlines()
            if not line.startswith(('Params file', '<'))]


def test_main_stops_on_restrictions_that_cannot_be_used(tmp_path, capsys):
    params_file = _write_run(
        tmp_path, THREE_COLUMNS,
        ABS_WEIGHT_RESTRICTIONS='z <= 1; x <= 5; Staf <= 0.05')
    assert main(params_file, 'csv') == 1
    # nothing about C, which has a missing value
    assert _shown_messages(capsys) == [
        "2 weight restrictions can't be used. Correct or delete them, then "
        'run again.',
        'Absolute <z <= 1>: z is not chosen as an input or output.',
        'Absolute <Staf <= 0.05>: There is no column called Staf.']
    assert not (tmp_path / 'out').exists()


def test_main_asks_for_inputs_and_outputs_before_restrictions(tmp_path,
                                                              capsys):
    params_file = _write_run(tmp_path, THREE_COLUMNS, OUTPUT_CATEGORIES='',
                             ABS_WEIGHT_RESTRICTIONS='Staf <= 0.05')
    assert main(params_file, 'csv') == 1
    assert _shown_messages(capsys) == [
        'Warning: 1 DMU(s) left out because of missing values: '
        'C (no value for x)',
        'Both input and output categories must be specified']


TWO_INPUTS = 'DMU,I1,I2,O1\nA,1,4,1\nB,4,1,1\nC,4,4,1\nD,2,8,1\n'


@pytest.mark.parametrize('restriction', [
    {'ABS_WEIGHT_RESTRICTIONS': 'I1 <= 0.3'},
    {'VIRTUAL_WEIGHT_RESTRICTIONS': 'I1 >= 0.2'}],
    ids=['absolute', 'virtual'])
def test_main_stops_two_phase_with_restrictions(tmp_path, capsys,
                                                restriction):
    params_file = _write_run(
        tmp_path, TWO_INPUTS, INPUT_CATEGORIES='I1; I2',
        OUTPUT_CATEGORIES='O1', MAXIMIZE_SLACKS='yes', **restriction)
    assert main(params_file, 'csv') == 1
    assert _shown_messages(capsys) == [
        "Two phase can't be used with absolute or virtual weight "
        'restrictions, because its peers and targets would be wrong. Turn '
        'off two phase, or remove the restrictions.']
    assert not (tmp_path / 'out').exists()


def test_main_two_phase_with_price_ratio_keeps_first_phase(tmp_path):
    scores = []
    for two_phase in ('', 'yes'):
        run_dir = tmp_path / ('two' if two_phase else 'one')
        run_dir.mkdir()
        params_file = _write_run(
            run_dir, TWO_INPUTS, INPUT_CATEGORIES='I1; I2',
            OUTPUT_CATEGORIES='O1', MAXIMIZE_SLACKS=two_phase,
            PRICE_RATIO_RESTRICTIONS='I1/I2 <= 2')
        assert main(params_file, 'csv') == 0
        with open(run_dir / 'out' / 'EfficiencyScores.csv',
                  encoding='utf-8-sig', newline='') as stream:
            rows = [row for row in csv.reader(stream) if row]
        scores.append({row[0]: float(row[1]) for row in rows[2:6]})
    assert set(scores[0]) == set('ABCD')
    assert scores[1] == pytest.approx(scores[0], abs=1e-6)


@pytest.mark.parametrize('inputs, outputs', [
    ('x; y', 'z'), ('x', 'y; z')], ids=['input', 'output'])
def test_main_stops_on_a_categorical_variable_in_use(tmp_path, capsys,
                                                     inputs, outputs):
    params_file = _write_run(
        tmp_path, 'DMU,x,y,z\nA,1,1,10\nB,4,2,1\n', INPUT_CATEGORIES=inputs,
        OUTPUT_CATEGORIES=outputs, CATEGORICAL_CATEGORY='y')
    assert main(params_file, 'csv') == 1
    assert _shown_messages(capsys) == [
        "Category <y> can't be the categorical variable, because it is also "
        'an input or output.']
    assert not (tmp_path / 'out').exists()


def test_main_stops_on_a_categorical_variable_not_in_the_data(tmp_path,
                                                             capsys):
    params_file = _write_run(tmp_path, 'DMU,x,y\nA,1,10\nB,4,1\n',
                             CATEGORICAL_CATEGORY='group')
    assert main(params_file, 'csv') == 1
    assert _shown_messages(capsys) == ['Category <group> does not exist']
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_contradicting_bounds_run_without_a_valid_score(tmp_path, dea_form):
    params_file = _write_run(
        tmp_path, 'DMU,I1,O1\nA,1,10\nB,4,1\n', DEA_FORM=dea_form,
        INPUT_CATEGORIES='I1', OUTPUT_CATEGORIES='O1',
        MULTIPLIER_MODEL_TOLERANCE='0', RETURN_TO_SCALE='CRS',
        ABS_WEIGHT_RESTRICTIONS='I1 >= 5; I1 <= 1')
    assert main(params_file, 'csv') == 0
    with open(tmp_path / 'out' / 'EfficiencyScores.csv', encoding='utf-8-sig',
              newline='') as stream:
        rows = [row for row in csv.reader(stream) if row]
    expected = 'Unbounded' if dea_form == 'env' else 'Infeasible'
    assert [row[:2] for row in rows[2:]] == [['A', expected], ['B', expected]]


@pytest.mark.parametrize('restriction, messages', [
    ('x <= 5', ['SBM cannot be combined with weight restrictions']),
    ('Staf <= 5', ["1 weight restriction can't be used. Correct or delete "
                   'it, then run again.',
                   'Absolute <Staf <= 5>: There is no column called Staf.'])])
def test_sbm_with_restrictions(tmp_path, capsys, restriction, messages):
    params_file = _write_run(tmp_path, 'DMU,x,y\nA,1,10\nB,4,1\n',
                             MODEL_TYPE='SBM',
                             ABS_WEIGHT_RESTRICTIONS=restriction)
    assert main(params_file, 'csv') == 1
    assert _shown_messages(capsys) == messages


@pytest.mark.parametrize('data, exit_code', [
    ('DMU,x,y\nA,1,10\nB,4,1\n', 0), (TEXT_CELL, 1)], ids=['good', 'error'])
def test_command_line_exit_code(tmp_path, data, exit_code):
    result = subprocess.run(
        [sys.executable, '-m', 'pyDEA.main', _write_run(tmp_path, data),
         'csv'], cwd=tmp_path, env=dict(os.environ, PYTHONPATH=REPO_ROOT),
        capture_output=True)
    assert result.returncode == exit_code, result.stderr
