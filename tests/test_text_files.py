import pytest
from openpyxl import load_workbook

from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook


@pytest.mark.parametrize('text', ['=1+1', '#N/A'])
@pytest.mark.parametrize('method', ['write', 'write_name'])
def test_text_is_stored_as_text(tmp_path, method, text):
    book = XlsxWorkbook()
    getattr(book.add_sheet('S'), method)(0, 0, text)
    book.save(str(tmp_path / 't.xlsx'))
    cell = load_workbook(tmp_path / 't.xlsx').active['A1']
    assert (cell.value, cell.data_type) == (text, 's')
