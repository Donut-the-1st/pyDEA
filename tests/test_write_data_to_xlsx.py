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


# All three score 1, so a DMU can have itself or C as its peer. The first
# phase takes any of these, the second the one with the largest slacks: C.
@pytest.mark.parametrize('dmus, two_phase, peer_counts', [
    ([('A', 5), ('B', 4), ('C', 6)], 'yes', [[2, 0, 1], [0, 0, 3]]),
    ([('C', 6), ('A', 5), ('B', 4)], '', [[3, 0, 0]])])
def test_each_peer_count_is_under_its_dmu(tmp_path, dmus, two_phase,
                                          peer_counts):
    data_file = tmp_path / 'data.csv'
    data_file.write_text('DMU,I1,O1\n' + ''.join(
        '{0},1,{1}\n'.format(name, output) for name, output in dmus))
    params = Parameters()
    for name, value in (
            ('DATA_FILE', str(data_file)), ('INPUT_CATEGORIES', 'I1'),
            ('OUTPUT_CATEGORIES', 'O1'), ('DEA_FORM', 'env'),
            ('RETURN_TO_SCALE', 'VRS'), ('ORIENTATION', 'input'),
            ('MAXIMIZE_SLACKS', two_phase),
            ('OUTPUT_FILE', str(tmp_path / 'out.xlsx'))):
        params.update_parameter(name, value)

    RunMethodTerminal(params, '', 'xlsx', '').run(params)

    rows = list(load_workbook(tmp_path / 'out.xlsx')['PeerCount'].values)
    names = [name for name, _ in dmus]
    headings = [list(row[1:]) for row in rows if row[0] == 'Efficient Peers']
    assert headings == [names] * len(peer_counts)
    counts = [i for i, row in enumerate(rows) if row[0] == 'Peer count']
    assert [list(rows[i][1:]) for i in counts] == peer_counts
    for i in counts:  # each count is the number of lambdas above it
        lambdas = [row[1:] for row in rows[i - len(dmus):i]]
        assert list(rows[i][1:]) == [
            sum(value != '-' for value in column)
            for column in zip(*lambdas)]
