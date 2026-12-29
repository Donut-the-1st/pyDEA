''' Tests for the note on the Targets sheet about a second phase that has no
    solution because of price ratio restrictions.

    B/A <= 0 makes the weight of B 0, so the slack of B has no limit in the
    second phase. The score of the first phase uses A only: O/A, relative to
    the largest O/A, which is 1.
'''
import csv

import pytest

from pyDEA.core.data_processing.parameters import (Parameters,
                                                   write_parameters_to_file)
from pyDEA.main import main

DATA = 'DMU,A,B,O\nP,1,2,1\nQ,2,1,1\nS,4,4,2\nT,3,6,2\n'
NOTE = ('The second phase has no solution, because a slack can grow without '
        'limit. A price ratio restriction can cause this, for example if a '
        'bound of 0 gives a category a weight of 0. The scores of the first '
        'phase are not affected.')
SCORES = {'P': '1.000000', 'Q': '0.500000', 'S': '0.500000', 'T': '0.666667'}


def _sheets(tmp_path, data=DATA, **options):
    ''' Runs the command line and returns the rows of the efficiency and
        targets sheets, each split into first and second phase.
    '''
    (tmp_path / 'data.csv').write_text(data)
    params = Parameters()
    for name, value in {
            'DATA_FILE': str(tmp_path / 'data.csv'),
            'INPUT_CATEGORIES': 'A;B', 'OUTPUT_CATEGORIES': 'O',
            'DEA_FORM': 'env', 'RETURN_TO_SCALE': 'CRS',
            'ORIENTATION': 'input', 'MULTIPLIER_MODEL_TOLERANCE': '0',
            'MAXIMIZE_SLACKS': 'yes', **options}.items():
        params.update_parameter(name, value)
    file_name = tmp_path / 'params.txt'
    write_parameters_to_file(params, str(file_name))
    main(str(file_name), 'csv', str(tmp_path))
    phases = []
    for sheet in ('EfficiencyScores', 'Targets'):
        path, = tmp_path.rglob(sheet + '.csv')
        with open(str(path), encoding='utf-8-sig', newline='') as file:
            rows = [row for row in csv.reader(file) if row]
        start = [index for index, row in enumerate(rows)
                 if row[0].endswith('second phase')]
        split = start[0] if start else len(rows)
        phases.append((rows[:split], rows[split:]))
    return phases


def _notes(rows):
    return [row[0] for row in rows if 'second phase has no' in row[0]]


@pytest.mark.parametrize('orientation', ['input', 'output'])
def test_each_dmu_gets_the_note(tmp_path, orientation):
    scores, targets = _sheets(tmp_path, ORIENTATION=orientation,
                              PRICE_RATIO_RESTRICTIONS='B/A <= 0')
    assert dict(scores[0][2:]) == SCORES
    assert dict(scores[1][2:]) == dict.fromkeys(SCORES, 'Unbounded')
    assert _notes(targets[0]) == []
    # between the title and the headings, as the notes of SBM
    assert [row[0] for row in targets[1][1:5]] == [
        name + ': ' + NOTE for name in SCORES]
    assert targets[1][5][:2] == ['DMU', 'Category']
    assert [row[:2] for row in targets[1][6:]] == [
        [name, 'Unbounded'] for name in SCORES]


def test_no_note_if_the_second_phase_is_solved(tmp_path):
    _, targets = _sheets(tmp_path, PRICE_RATIO_RESTRICTIONS='B/A <= 0.5')
    assert _notes(targets[0] + targets[1]) == []


def test_no_note_without_two_phase(tmp_path):
    _, targets = _sheets(tmp_path, PRICE_RATIO_RESTRICTIONS='B/A <= 0',
                         MAXIMIZE_SLACKS='')
    assert _notes(targets[0] + targets[1]) == []


def test_no_note_without_price_ratios(tmp_path):
    # Z makes an output from nothing, so the slack of O has no limit; that is
    # not because of a restriction
    scores, targets = _sheets(tmp_path, DATA + 'Z,0,0,1\n')
    assert _notes(targets[0] + targets[1]) == []
    assert ['P', 'Unbounded'] in scores[1]


def test_the_note_names_price_ratios_as_a_possible_cause(tmp_path):
    # Z is the cause here, as above, and not the restriction
    _, targets = _sheets(tmp_path, DATA + 'Z,0,0,1\n',
                         PRICE_RATIO_RESTRICTIONS='B/A <= 5')
    assert 'P: ' + NOTE in _notes(targets[1])


def test_the_note_does_not_call_scores_of_0_valid(tmp_path):
    # O/A <= 0 makes the weight of the only output 0
    scores, targets = _sheets(tmp_path, PRICE_RATIO_RESTRICTIONS='O/A <= 0')
    assert dict(scores[0][2:]) == dict.fromkeys(SCORES, '0.000000')
    assert _notes(targets[1]) == [name + ': ' + NOTE for name in SCORES]


@pytest.mark.parametrize('options', [
    {'PEEL_THE_ONION': 'yes'}, {'USE_SUPER_EFFICIENCY': 'yes'},
    {'CATEGORICAL_CATEGORY': 'L'}])
def test_the_note_is_written_once_with_other_options(tmp_path, options):
    _, targets = _sheets(tmp_path, 'DMU,A,B,O,L\nP,1,2,1,1\nQ,2,1,1,1\n'
                         'S,4,4,2,2\nT,3,6,2,2\n',
                         PRICE_RATIO_RESTRICTIONS='B/A <= 0', **options)
    assert _notes(targets[0]) == []
    assert _notes(targets[1]) == [name + ': ' + NOTE for name in SCORES]
