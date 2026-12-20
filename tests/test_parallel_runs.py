''' Tests that pyDEA runs started at the same time from the same working
    folder do not interfere: each process keeps its pickled lambda values
    in its own temporary folder, and claims its own automatic output name.
'''
import os
import subprocess
import sys

import pytest
from openpyxl import load_workbook

from pyDEA.core.utils import dea_utils

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env():
    env = dict(os.environ)
    env['PYTHONPATH'] = REPO_ROOT + os.pathsep + env.get('PYTHONPATH', '')
    return env


def test_tmp_folder_is_private_to_the_process():
    folder = dea_utils.TMP_FOLDER
    assert os.path.isabs(folder)
    assert str(os.getpid()) in os.path.basename(folder)
    assert not os.path.abspath(folder).startswith(os.getcwd() + os.sep)


def test_tmp_folder_is_removed_when_the_process_exits():
    code = ('from pyDEA.core.data_processing.solution import Solution\n'
            'from pyDEA.core.data_processing.input_data import InputData\n'
            'from pyDEA.core.utils import dea_utils\n'
            'data = InputData()\n'
            'data.add_coefficient("A", "x", 1)\n'
            'data.add_input_category("x")\n'
            'solution = Solution(data)\n'
            'dmu = next(iter(data.DMU_codes))\n'
            'solution.add_lambda_variables(dmu, {dmu: 1})\n'
            'import os\n'
            'assert os.path.isdir(dea_utils.TMP_FOLDER)\n'
            'print(dea_utils.TMP_FOLDER)\n')
    result = subprocess.run([sys.executable, '-c', code], env=_env(),
                            capture_output=True, text=True, check=True)
    folder = result.stdout.strip()
    assert folder
    assert not os.path.exists(folder)


def test_simultaneous_runs_in_the_same_folder():
    nb_runs = 4
    processes = []
    for i in range(nb_runs):
        out_dir = 'out_{0}'.format(i)
        os.makedirs(out_dir)
        processes.append(subprocess.Popen(
            [sys.executable, '-m', 'pyDEA.main',
             'tests/params_to_test_main_csv.txt', 'csv', out_dir],
            env=_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True))
    outputs = [process.communicate(timeout=300)[0] for process in processes]
    for process, output in zip(processes, outputs):
        assert process.returncode == 0, output
        assert 'Successfully solved given DEA models.' in output, output
    scores = []
    for i in range(nb_runs):
        out_dir = 'out_{0}'.format(i)
        (result_dir,) = os.listdir(out_dir)
        with open(os.path.join(out_dir, result_dir,
                               'EfficiencyScores.csv')) as stream:
            scores.append(stream.read())
    assert all(score == scores[0] for score in scores)
    assert scores[0].count('\n') > 10


@pytest.mark.parametrize('output_format', ['csv', 'xlsx'])
def test_simultaneous_runs_with_the_same_output_folder(output_format):
    # each run claims its own automatic output name: before, the runs
    # picked the same name, csv runs failed and xlsx runs saved over each
    # other's workbook
    nb_runs = 4
    os.makedirs('out')
    processes = [subprocess.Popen(
        [sys.executable, '-m', 'pyDEA.main',
         'tests/params_to_test_main_csv.txt', output_format, 'out'],
        env=_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True) for _ in range(nb_runs)]
    outputs = [process.communicate(timeout=300)[0] for process in processes]
    for process, output in zip(processes, outputs):
        assert process.returncode == 0, output
        assert 'Successfully solved given DEA models.' in output, output
    names = ['DEA_example2_data_result'] + [
        'DEA_example2_data_result_{0}'.format(i) for i in range(1, nb_runs)]
    if output_format == 'xlsx':
        assert sorted(os.listdir('out')) == [name + '.xlsx'
                                             for name in names]
        for name in names:
            workbook = load_workbook(os.path.join('out', name + '.xlsx'))
            assert 'EfficiencyScores' in workbook.sheetnames
            workbook.close()
    else:
        assert sorted(os.listdir('out')) == names
        for name in names:
            files = sorted(os.listdir(os.path.join('out', name)))
            assert 'EfficiencyScores.csv' in files
            assert not any('_' in file_name for file_name in files)


def test_create_unique_file_claims_free_names(tmp_path):
    name = str(tmp_path / 'result.xlsx')
    assert dea_utils.create_unique_file(name) == name
    assert dea_utils.create_unique_file(name) == str(
        tmp_path / 'result_1.xlsx')
    assert os.path.getsize(name) == 0
    folder_name = str(tmp_path / 'data.csv')
    assert dea_utils.create_unique_file(folder_name, folder=True) == (
        folder_name)
    assert (tmp_path / 'data').is_dir()
    assert dea_utils.create_unique_file(folder_name, folder=True) == str(
        tmp_path / 'data_1.csv')
    assert (tmp_path / 'data_1').is_dir()
