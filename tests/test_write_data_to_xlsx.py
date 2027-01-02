import pytest
from openpyxl import Workbook, load_workbook
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
import datetime

from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.run_routine import RunMethodTerminal

from tests.test_CRS_env_input_oriented_model import data
from tests.test_CRS_env_input_oriented_model import model


def test_write_data_xlsx(model):
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    work_book = XlsxWorkbook()
    params = Parameters()
    writer = FileWriter(params, work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_output.xlsx')


def _peer_count_rows(tmp_path, lines, **options):
    ''' Runs the data, input-oriented and in the envelopment form, and
        returns the rows of the PeerCount sheet, to 9 decimals. '''
    data_file = tmp_path / 'data.csv'
    data_file.write_text('\n'.join(lines) + '\n')
    params = Parameters()
    for name, value in {
            'DATA_FILE': str(data_file), 'INPUT_CATEGORIES': 'I1',
            'OUTPUT_CATEGORIES': 'O1', 'DEA_FORM': 'env',
            'ORIENTATION': 'input', 'OUTPUT_FILE': str(tmp_path / 'out.xlsx'),
            **options}.items():
        params.update_parameter(name, value)
    RunMethodTerminal(params, '', 'xlsx', '').run(params)
    return [[round(value, 9) if isinstance(value, float) else value
             for value in row]
            for row in load_workbook(tmp_path / 'out.xlsx')['PeerCount'].values]


# All three score 1, so a DMU can have itself or C as its peer. The first
# phase takes any of these, the second the one with the largest slacks: C.
@pytest.mark.parametrize('dmus, two_phase, peer_counts', [
    ([('A', 5), ('B', 4), ('C', 6)], 'yes', [[2, 0, 1], [0, 0, 3]]),
    ([('C', 6), ('A', 5), ('B', 4)], '', [[3, 0, 0]])])
def test_each_peer_count_is_under_its_dmu(tmp_path, dmus, two_phase,
                                          peer_counts):
    rows = _peer_count_rows(
        tmp_path, ['DMU,I1,O1'] + ['{0},1,{1}'.format(*dmu) for dmu in dmus],
        RETURN_TO_SCALE='VRS', MAXIMIZE_SLACKS=two_phase)
    names = [name for name, _ in dmus]
    headings = [list(row[1:]) for row in rows if row[0] == 'Peers']
    assert headings == [names] * len(peer_counts)
    counts = [i for i, row in enumerate(rows) if row[0] == 'Peer count']
    assert [list(rows[i][1:]) for i in counts] == peer_counts
    for i in counts:  # each count is the number of lambdas above it
        lambdas = [row[1:] for row in rows[i - len(dmus):i]]
        assert list(rows[i][1:]) == [
            sum(value != '-' for value in column)
            for column in zip(*lambdas)]


NOTE = ('These peers score below 1, so they are not examples of best '
        'practice: ')


def test_a_peer_that_is_not_efficient_has_a_column_and_a_note(tmp_path):
    # without A, the best of the others is B, which scores 0.75
    rows = _peer_count_rows(
        tmp_path, ['DMU,I1,O1', 'A,1,4', 'B,1,3', 'C,1,2'],
        RETURN_TO_SCALE='CRS', USE_SUPER_EFFICIENCY='yes')
    assert rows[1:] == [
        [NOTE + 'B', None, None], ['Peers', 'A', 'B'], ['DMU', None, None],
        ['A', '-', 1.333333333], ['B', 0.75, '-'], ['C', 0.5, '-'],
        ['Peer count', 2, 1]]


def test_each_lambda_is_under_its_peer(tmp_path):
    # T uses no I2 in its weights, so A is as good a peer as B, though A
    # scores 0.5
    rows = _peer_count_rows(
        tmp_path, ['DMU,I1,I2,O1', 'A,0,10,1', 'B,0,5,1', 'M,1,1,3',
                   'T,1,100,2'],
        INPUT_CATEGORIES='I1;I2', RETURN_TO_SCALE='VRS')
    assert rows[1:] == [
        [NOTE + 'A', None, None, None], ['Peers', 'A', 'B', 'M'],
        ['DMU', None, None, None], ['A', '-', 1, '-'], ['B', '-', 1, '-'],
        ['M', '-', '-', 1], ['T', 0.5, '-', 0.5], ['Peer count', 1, 2, 2]]


def test_peers_without_a_score_have_columns_and_a_note_of_their_own(tmp_path):
    # no other DMU makes as much as A, so it can't be compared with the
    # others, but it is the best there is
    rows = _peer_count_rows(
        tmp_path, ['DMU,I1,O1', 'B,1,3', 'A,1,4'],
        RETURN_TO_SCALE='VRS', USE_SUPER_EFFICIENCY='yes')
    assert rows[1:] == [
        ['These peers have no score: A', None, None], ['Peers', 'B', 'A'],
        ['DMU', None, None], ['B', '-', 1], ['A', 'Infeasible', None],
        ['Peer count', 0, 1]]
