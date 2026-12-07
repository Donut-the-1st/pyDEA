''' This module decides which file format (xlsx or csv) a data or solution
    file uses, so that reading and saving agree on it.

    The rules are the same everywhere:

    1. A path ending in .xlsx or .csv (in any letter case) has that format.
    2. A path with no extension that names an existing file has the format
       its content shows: an xlsx file is a zip archive holding
       xl/workbook.xml, and any other file is read as csv.
    3. A path with no extension that does not exist yet (a new file being
       saved) has the default format the caller gives.
    4. Any other extension is not supported and raises ValueError.

    Attributes:
        XLSX (str): name of the xlsx format.
        CSV (str): name of the csv format.
        SUPPORTED_FORMATS (tuple of str): all supported formats.
'''

import os
import zipfile

from openpyxl import load_workbook

XLSX = 'xlsx'
CSV = 'csv'
SUPPORTED_FORMATS = (XLSX, CSV)

_ZIP_SIGNATURE = b'PK\x03\x04'


def _format_from_extension(file_name):
    ''' Returns the format named by the file extension.

        Args:
            file_name (str): path to the file.

        Returns:
            str or None: XLSX or CSV if the extension names one of them,
                None if there is no extension.

        Raises:
            ValueError: if the file has an extension that is not supported.
    '''
    extension = os.path.splitext(file_name)[1]
    if not extension:
        return None
    extension = extension[1:].lower()
    if extension in SUPPORTED_FORMATS:
        return extension
    raise ValueError('.{0} format is not supported'.format(extension))


def _format_from_content(file_name):
    ''' Returns the format of an existing file judging by its content.

        Args:
            file_name (str): path to an existing file.

        Returns:
            str: XLSX if the file is an xlsx workbook, CSV otherwise.

        Raises:
            ValueError: if the file is a zip archive that is not an
                xlsx workbook.
    '''
    with open(file_name, 'rb') as stream:
        signature = stream.read(len(_ZIP_SIGNATURE))
    if signature != _ZIP_SIGNATURE:
        return CSV
    try:
        with zipfile.ZipFile(file_name) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile:
        names = []
    if 'xl/workbook.xml' in names:
        return XLSX
    raise ValueError('File {0} is an archive but not an xlsx workbook'.format(
        file_name))


def detect_file_format(file_name, default_format=None):
    ''' Returns the format of a data or solution file.

        See the module description for the rules.

        Args:
            file_name (str): path to the file.
            default_format (str, optional): format used for a path with no
                extension that does not exist yet. Defaults to None, in which
                case such a path raises ValueError.

        Returns:
            str: XLSX or CSV.

        Raises:
            ValueError: if the format is not supported or cannot be
                determined.
    '''
    file_format = _format_from_extension(file_name)
    if file_format is not None:
        return file_format
    if os.path.isfile(file_name):
        return _format_from_content(file_name)
    if default_format is not None:
        if default_format not in SUPPORTED_FORMATS:
            raise ValueError('{0} is not supported format'.format(
                default_format))
        return default_format
    raise ValueError('Cannot determine format of {0}: it has no extension '
                     'and does not exist'.format(file_name))


def load_xlsx_workbook(file_name, **kwargs):
    ''' Opens an xlsx workbook whatever its file name is.

        openpyxl refuses file names that do not end in a known extension,
        so the file is handed to it as an open stream instead.

        Args:
            file_name (str): path to the xlsx file.
            **kwargs: passed to openpyxl.load_workbook. Do not pass
                read_only=True: the stream is closed on return.

        Returns:
            openpyxl.workbook.workbook.Workbook: loaded workbook.
    '''
    with open(file_name, 'rb') as stream:
        return load_workbook(stream, **kwargs)
