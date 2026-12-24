''' This module implements function to write data to xlsx file.
'''

import csv
import os

from pyDEA.core.data_processing.file_format import (
    detect_file_format, load_xlsx_workbook, CSV, XLSX)
from pyDEA.core.data_processing.text_files import open_csv
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook, XlsxSheet
from pyDEA.core.data_processing.solution_text_writer import OneCsvWriter


def create_workbook(output_file, file_format=None):
    ''' Creates a proper instance of data file writer depending on file format.
        Supported formats are: xlsx and csv.

        Args:
            output_file (str): file name.
            file_format (str, optional): format to write. Defaults to None,
                in which case it is found with
                file_format.detect_file_format, and a new file with no
                extension is written as xlsx.

        Returns:
            (XlsxWorkbook or OneCsvWriter): created data file
                writer instance.

        Raises:
            ValueError: if a file with not supported extension was provided.
    '''
    if file_format is None:
        try:
            file_format = detect_file_format(output_file, XLSX)
        except ValueError:
            raise ValueError('File {0} has unsupported output format'.format
                             (output_file))
    if file_format == XLSX:
        work_book = XlsxWorkbook()
    else:
        work_book = OneCsvWriter(output_file)
    return work_book


def save_data_to_xlsx(data_file, categories, data, sheet_name='Data'):
    ''' Writes input data to xlsx-file.

        Args:
            data_file (str): name of new or existing file where data will
                be written.
            categories (list of str): the first line that will be written
                to file, it must contain category names and might also
                contain name of DMUs as the first element.
            data (list of list of int, float or str): list with data,
                for example

                >> data = [['A', 1, 2, 3], ['B', 2, "a", 5], ['C', 0]]
            sheet_name (str, optional): name of the sheet where the data
                will be written, if the existing sheet name is specified,
                data will be overwritten on this sheet, defaults to "Data".

        Returns:
            str: title of the sheet that was written, which can differ from
                sheet_name, or an empty string for a CSV file.

        Note:
            A file with no extension keeps the format its content shows
            if it exists, and is written as xlsx if it is new.

        Raises:
            ValueError: if sheet_name is empty string or None, or any
                empty value for xlsx files.
    '''
    try:
        file_format = detect_file_format(data_file, XLSX)
    except ValueError:
        raise ValueError('File {0} has unsupported output format'.format
                         (data_file))
    if file_format == CSV:
        # Input data must round-trip without the solution report's rounding.
        with open_csv(data_file, newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(categories)
            writer.writerows(data)
        return ''

    if not sheet_name:
        raise ValueError('Sheet name is not specified')

    work_book = create_workbook(data_file, file_format)
    if os.path.isfile(data_file):
        # Keep the other sheets, copying cached values rather than formulas.
        work_book.workbook = load_xlsx_workbook(data_file, data_only=True)
        work_book.nb_sheets = len(work_book.workbook.sheetnames)
    if work_book.nb_sheets and sheet_name in work_book.workbook.sheetnames:
        ws = work_book.workbook[sheet_name]
        # delete_rows leaves merged ranges where they are, and a value
        # written into one, other than in its first cell, would be lost
        for merged_range in list(ws.merged_cells.ranges):
            ws.unmerge_cells(str(merged_range))
        ws.delete_rows(1, amount=ws.max_row)
        work_sheet = XlsxSheet(ws)
    else:
        work_sheet = work_book.add_sheet(sheet_name)

    # save categories
    for count, category in enumerate(categories):
        work_sheet.write(0, count,
                         category.strip() if isinstance(category, str)
                         else category)

    # save data
    row_index = 1
    for values in data:
        for col, coeff in enumerate(values):
            val = coeff
            # the first column has the DMU names, which are kept as typed.
            # True and False stay as they are, and so does what float()
            # refuses, such as text or a date
            if col and not isinstance(coeff, bool):
                try:
                    val = float(coeff)
                except (TypeError, ValueError):
                    pass
            work_sheet.write(row_index, col, val)
        row_index += 1
    work_book.save(data_file)
    # a sheet added beside one that differs only in case gets another title
    return work_sheet.name
