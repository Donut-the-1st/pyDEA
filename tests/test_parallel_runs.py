''' Tests that pyDEA runs started at the same time from the same working
    folder do not interfere: each process keeps its pickled lambda values
    in its own temporary folder.
'''
import os
import subprocess
import sys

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
