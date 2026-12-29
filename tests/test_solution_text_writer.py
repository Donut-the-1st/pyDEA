import os
import shutil

from pyDEA.core.data_processing.solution_text_writer import TxtWriter, SolutionTextWriter
from pyDEA.core.utils.dea_utils import format_data


class SimpleWriter(object):

    def __init__(self):
        self.text = []

    def write(self, data):
        self.text.append(data)


def test_add_sheet():
    folder_name = os.path.join('tests', 'tmp_test_solution_writer')
    txt_writer = TxtWriter(folder_name)
    file_name = 'sheet1_test'
    txt_writer.add_sheet(file_name)
    assert len(txt_writer.tabs) == 1
    assert len(txt_writer.tab_writers) == 1
    assert os.path.exists(os.path.join(folder_name, 'sheet1_test.csv')) is True
    txt_writer.add_sheet('hahasecond')
    assert len(txt_writer.tabs) == 2
    assert len(txt_writer.tab_writers) == 2
    assert os.path.exists(os.path.join(folder_name, 'hahasecond.csv')) is True
    for file_ref in txt_writer.tabs:
        file_ref.close()
    shutil.rmtree(folder_name)


def test_save():
    folder_name = os.path.join('tests', 'tmp_test_solution_writer2')
    txt_writer = TxtWriter(folder_name)
    txt_writer.add_sheet('1')
    txt_writer.add_sheet('2')
    txt_writer.add_sheet('3')
    assert len(txt_writer.tab_writers) == 3
    names = []
    for i in range(3):
        name = 'name{0}'.format(i + 1)
        txt_writer.tab_writers[i][1].name = name
        names.append(name)
    # name does not matter, it is picked up from tab_writers
    txt_writer.save('haha')
    for name in names:
        assert os.path.exists(os.path.join(
            folder_name, '{0}.csv'.format(name))) is True
    shutil.rmtree(folder_name)


def test_existing_folder():
    folder_name = os.path.join('tests', 'tmp_test_solution_writer3')
    txt_writer = TxtWriter(folder_name)
    txt_writer = TxtWriter(folder_name)  # second call should not fail,
    # and should refer to the same folder
    assert os.path.exists(folder_name)
    shutil.rmtree(folder_name)


def test_write():
    saved_text = SimpleWriter()
    writer = SolutionTextWriter(';', saved_text.write)
    writer.write(0, 0, 'text')
    assert len(saved_text.text) == 2
    assert saved_text.text[0] == '\n'
    assert saved_text.text[1] == 'text'
    writer.write(0, 1, '1.5')
    assert len(saved_text.text) == 4
    assert saved_text.text[2] == ';'
    assert saved_text.text[3] == format_data('1.5')
    writer.write(1, 0, 10.5)
    assert len(saved_text.text) == 6
    assert saved_text.text[4] == '\n'
    assert saved_text.text[5] == format_data(10.5)


def _write_row(values):
    simple_writer = SimpleWriter()
    writer = SolutionTextWriter(',', simple_writer.write)
    for column, value in enumerate(values):
        writer.write(0, column, value)
    # the writer starts every row, the first one too, with a line break
    return ''.join(simple_writer.text)[1:]


def test_text_with_comma_or_quote_is_quoted():
    # issue 12: the model label and names with commas split into cells
    assert _write_row(['input orientation, CRS']) == '"input orientation, CRS"'
    assert _write_row(['B, Ltd', 0.5]) == '"B, Ltd",0.500000'
    assert _write_row(['say "hi"']) == '"say ""hi"""'
    assert _write_row(['two\nlines']) == '"two\nlines"'


def test_formula_like_text_is_prefixed():
    assert _write_row(['=HYPERLINK("http://example.invalid","x")']) == (
        '"\'=HYPERLINK(""http://example.invalid"",""x"")"')
    assert _write_row(['@SUM(A1)', '+A1', '-A', '\tx']) == (
        "'@SUM(A1),'+A1,'-A,'\tx")


def test_numbers_are_written_unchanged():
    assert _write_row([-1.25, 0, 3, 'plain', '-2.5']) == (
        '-1.250000,0.000000,3.000000,plain,-2.5')


def test_solution_csv_reads_back_as_written(tmp_path):
    import csv
    folder_name = str(tmp_path / 'csv_out')
    txt_writer = TxtWriter(folder_name)
    writer = txt_writer.add_sheet('sheet')
    rows = [['input orientation, CRS'], ['DMU', 'Efficiency'],
            ['B, Ltd', 0.5], ['=1+1', 1]]
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            writer.write(row_index, column, value)
    for file_ref in txt_writer.tabs:
        file_ref.close()
    with open(os.path.join(folder_name, 'sheet.csv'), encoding='utf-8-sig',
              newline='') as stream:
        read_rows = [row for row in csv.reader(stream) if row]
    assert read_rows == [['input orientation, CRS'], ['DMU', 'Efficiency'],
                         ['B, Ltd', '0.500000'], ["'=1+1", '1.000000']]


def test_single_character_is_not_prefixed():
    # the peers sheet writes '-' for a DMU that is not a peer
    assert _write_row(['-', '=', 'A']) == '-,=,A'


def test_display_writer_does_not_escape():
    output = []
    writer = SolutionTextWriter('\t', output.append, escape=False)
    writer.write(0, 0, '=A1')
    writer.write(0, 1, 'say "hi"')
    writer.write(0, 2, 'a\tb')
    assert ''.join(output)[1:] == '=A1\tsay "hi"\ta\tb'


def test_text_that_reads_as_a_number_is_kept():
    assert _write_row(['001', '1', '1e3', 0.5]) == '001,1,1e3,0.500000'


def test_number_names_have_no_decimals():
    text = []
    writer = SolutionTextWriter(',', text.append)
    writer.write_name(0, 0, 2019)
    writer.write_name(1, 0, 2.5)
    assert ''.join(text) == '\n2019\n2.5'
