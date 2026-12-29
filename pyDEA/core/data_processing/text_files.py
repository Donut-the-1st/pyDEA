''' This module contains functions that read and write text files (csv data
    and results, parameters files) in the same encodings on every computer.

    Files are written as UTF-8, csv files with the marker (U+FEFF) that
    Excel looks for. They are read as UTF-8, or as Windows-1252 if they are
    not valid UTF-8.
'''

import codecs

_SAME_NUMBER = 'pydea_same_number'


def _decode_as_same_number(error):
    ''' Codec error handler: reads each byte that has no character as the
        character of the same number, as web browsers do.
    '''
    undefined = error.object[error.start:error.end]
    return ''.join(map(chr, undefined)), error.end


codecs.register_error(_SAME_NUMBER, _decode_as_same_number)


def read_text(file_name):
    ''' Reads a whole text file.

        Args:
            file_name (str): path to the file.

        Returns:
            str: content of the file without the UTF-8 marker, with every
                line break (\\r\\n, \\r or \\n) as \\n, as a file opened in
                text mode gives it.
    '''
    with open(file_name, 'rb') as stream:
        raw = stream.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252', errors=_SAME_NUMBER)
    return text.replace('\r\n', '\n').replace('\r', '\n')


def open_csv(file_name, newline=None):
    ''' Opens a csv file for writing, as UTF-8 with the marker.

        Args:
            file_name (str): path to the file.
            newline (str, optional): see open. Defaults to None.

        Returns:
            file object: the open file.
    '''
    return open(file_name, 'w', encoding='utf-8-sig', newline=newline)


def open_parameters(file_name):
    ''' Opens a parameters file for writing, as UTF-8 without the marker.

        Args:
            file_name (str): path to the file.

        Returns:
            file object: the open file.
    '''
    return open(file_name, 'w', encoding='utf-8')
