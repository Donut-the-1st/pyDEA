import pytest
import os

import pyDEA.core.data_processing.parameters as parameters


def test_extract_comment():
    assert parameters.extract_comment('some line') == 'some line'
    assert (parameters.extract_comment(
            'line with comment # here comes comment') ==
            'line with comment ')
    assert parameters.extract_comment('# only comment is present') == ''


def test_validate_string():
    assert parameters.validate_string('', parameters.VALID_PARAM_NAME) is False
    assert parameters.validate_string(
        'abc', parameters.VALID_PARAM_NAME) is True
    assert (parameters.validate_string('abc something',
            parameters.VALID_PARAM_NAME)
            is True)
    assert parameters.validate_string(
        ' space', parameters.VALID_PARAM_NAME) is False
    assert parameters.validate_string(
        '     ', parameters.VALID_PARAM_NAME) is False
    assert (parameters.validate_string(r'\home\path\file.txt  ',
                                       parameters.VALID_PARAM_VALUE) is True)
    assert (parameters.validate_string(r' \home\path\file.txt  ',
                                       parameters.VALID_PARAM_VALUE) is False)
    assert (parameters.validate_string(r'some random chars:\\/.&8?!',
                                       parameters.VALID_PARAM_VALUE) is True)
    assert (parameters.validate_string(r'',
                                       parameters.VALID_PARAM_VALUE) is True)
    assert (parameters.validate_string(r'new value',
                                       parameters.VALID_PARAM_VALUE) is True)
    assert (parameters.validate_string(r'some > name',
                                       parameters.VALID_PARAM_NAME) is False)
    assert (parameters.validate_string(r'some = name',
                                       parameters.VALID_PARAM_NAME) is False)
    assert (parameters.validate_string(r'some < name',
                                       parameters.VALID_PARAM_NAME) is False)
    assert (parameters.validate_string(r'some / name',
                                       parameters.VALID_PARAM_NAME) is False)


def test_parameters_update_parameter():
    p = parameters.Parameters()
    p.update_parameter('DEA_FORM', 'value1')
    assert p.get_parameter_value('DEA_FORM') == 'value1'
    p.update_parameter('INPUT_CATEGORIES', 'new value')
    assert p.get_parameter_value('INPUT_CATEGORIES') == 'new value'
    p.update_parameter('INPUT_CATEGORIES', '')
    assert p.get_parameter_value('INPUT_CATEGORIES') == ''
    with pytest.raises(KeyError) as excinfo:
        p.update_parameter('param2', 'value2')
    assert str(excinfo.value) == ("'Parameter param2 does not exists in"
                                  " the dictionary'")
    with pytest.raises(ValueError) as excinfo:
        p.update_parameter('INPUT_CATEGORIES', '   ')
    assert str(excinfo.value) == ('Trying to update parameter '
                                  '<INPUT_CATEGORIES> with not valid '
                                  'value <   >')


def test_parameters_get_parameter_value():
    allParams = parameters.Parameters()
    allParams.update_parameter('INPUT_CATEGORIES', 'value1')
    assert allParams.get_parameter_value('INPUT_CATEGORIES') == 'value1'
    with pytest.raises(KeyError) as excinfo:
        allParams.get_parameter_value('Param2')
    assert str(excinfo.value) == "'Param2'"


def test_file_write_and_read_valid_parameters():
    p = parameters.Parameters()
    p.update_parameter('DEA_FORM', 'value1')
    p.update_parameter('INPUT_CATEGORIES', 'some long value')
    p.update_parameter('OUTPUT_CATEGORIES', 'some/linux/type/path/file.txt')
    p.update_parameter('DATA_FILE', '\some\Windows\like\path\p.txt')
    filename = 'test_valid_params.params'
    parameters.write_parameters_to_file(p, filename)
    paramsFromFile = parameters.parse_parameters_from_file(filename)
    for key, value in p.params.items():
        assert key in paramsFromFile.params
        assert paramsFromFile.params[key] == value
    os.remove(filename)


def check_one_invalid_parameter(param_and_value):
    filename = 'test_invalid_params.params'
    file_with_params = open(filename, 'w')
    file_with_params.write(param_and_value + '\n')
    file_with_params.close()
    with pytest.raises(ValueError) as excinfo:
        parameters.parse_parameters_from_file(filename)
    assert str(excinfo.value) == ('File {filename} does not contain any valid'
                                  ' parameter values'.format(filename=filename))
    os.remove(filename)


def test_file_read_not_valid_parameters():
    check_one_invalid_parameter('< not valid name> {aha}')
    check_one_invalid_parameter('<param1> {    }')
    check_one_invalid_parameter('<param1> {   not valid value }')
    check_one_invalid_parameter('<param1> {\t % _\//}')


def test_file_read_comments():
    filename = 'test_params_with_comments.params'
    file_with_params = open(filename, 'w')
    file_with_params.write('#<tricky> {one}\n')
    file_with_params.write('<DATA_FILE>{value1}#<tricky> {one}\n')
    file_with_params.write('<DEA_FORM> {value2} #<tricky> {one}\n')
    file_with_params.write('   <INPUT_CATEGORIES>     \t {long one with spaces} \t'
                           ' # <tricky> {one}\n')
    file_with_params.write('\n')
    file_with_params.write('#<param1>{value1}#<tricky> {one}\n')
    file_with_params.write('<OUTPUT_CATEGORIES>{aha} #\n')
    file_with_params.write('<RETURN_TO_SCALE>{} #\n')
    file_with_params.write('#\n')
    file_with_params.close()
    p = parameters.parse_parameters_from_file(filename)
    # assert len(p.params) == 5
    assert 'DATA_FILE' in p.params
    assert p.params['DATA_FILE'] == 'value1'
    assert 'DEA_FORM' in p.params
    assert p.params['DEA_FORM'] == 'value2'
    assert 'INPUT_CATEGORIES' in p.params
    assert p.params['INPUT_CATEGORIES'] == 'long one with spaces'
    assert 'OUTPUT_CATEGORIES' in p.params
    assert p.params['OUTPUT_CATEGORIES'] == 'aha'
    assert p.params['RETURN_TO_SCALE'] == ''

    os.remove(filename)


def test_get_set_of_parameters():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1; i2; i3')
    s = p.get_set_of_parameters('INPUT_CATEGORIES')
    assert len(s) == 3
    assert 'i1' in s
    assert 'i2' in s
    assert 'i3' in s
    p.update_parameter('OUTPUT_CATEGORIES',
                       'i1;   i  2  ; ;  i3;    ;;;;;;;;;;')
    s = p.get_set_of_parameters('OUTPUT_CATEGORIES')
    assert len(s) == 3
    assert 'i1' in s
    assert 'i  2' in s
    assert 'i3' in s
    p.update_parameter('INPUT_CATEGORIES', 'i1')
    s = p.get_set_of_parameters('INPUT_CATEGORIES')
    assert len(s) == 1
    assert 'i1' in s
    p.update_parameter('OUTPUT_CATEGORIES', '')
    s = p.get_set_of_parameters('OUTPUT_CATEGORIES')
    assert len(s) == 0


def test_change_category_name():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1; i2; i3')
    p.change_category_name('i1', 'newInput')
    assert 'newInput' in p.get_set_of_parameters('INPUT_CATEGORIES')
    assert 'i1' not in p.get_set_of_parameters('INPUT_CATEGORIES')

    p.update_parameter('INPUT_CATEGORIES', 'i1; i2; i3')
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'i1 <= 9; i2 >= 7; 0 <= i3')
    p.change_category_name('i1', 'newInput')
    assert 'newInput' in p.get_set_of_parameters('INPUT_CATEGORIES')
    assert 'i1' not in p.get_set_of_parameters('INPUT_CATEGORIES')
    assert 'newInput <= 9' in p.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert 'i1 <= 9' not in p.get_set_of_parameters('ABS_WEIGHT_RESTRICTIONS')

    p.update_parameter('INPUT_CATEGORIES', 'i1; i2; i3')
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'i1 <= 9; i2 >= 7; 0 <= i3')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS', 'i1/i2 >= 2; r/  i1 <= 7')
    p.update_parameter('CATEGORICAL_CATEGORY', 'category')
    p.change_category_name('i1', 'newInput')
    assert 'newInput' in p.get_set_of_parameters('INPUT_CATEGORIES')
    assert 'i1' not in p.get_set_of_parameters('INPUT_CATEGORIES')
    assert 'newInput <= 9' in p.get_set_of_parameters(
        'ABS_WEIGHT_RESTRICTIONS')
    assert 'i1 <= 9' not in p.get_set_of_parameters('ABS_WEIGHT_RESTRICTIONS')
    assert 'newInput/i2 >= 2' in p.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS')
    assert 'i1/i2 >= 2' not in p.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS')
    assert 'r/newInput <= 7' in p.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS')
    assert 'r/  i1 <= 7' not in p.get_set_of_parameters(
        'PRICE_RATIO_RESTRICTIONS')
    assert p.get_parameter_value('CATEGORICAL_CATEGORY') == 'category'


def test_change_category_names_at_once():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1; i2; i3')
    p.update_parameter('OUTPUT_CATEGORIES', 'o1')
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'i1 <= 9; 0 <= o1; i3 >= 1')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS', 'i1/i2 >= 2; o1 / i3 <= 7')
    p.update_parameter('CATEGORICAL_CATEGORY', 'c')
    p.change_category_names({'i1': 'i2', 'i2': 'c', 'c': 'o1', 'o1': 'i1'})
    for name, values in (
            ('INPUT_CATEGORIES', {'i2', 'c', 'i3'}),
            ('OUTPUT_CATEGORIES', {'i1'}),
            ('ABS_WEIGHT_RESTRICTIONS', {'i2 <= 9', '0 <= i1', 'i3 >= 1'}),
            ('PRICE_RATIO_RESTRICTIONS', {'i2/c >= 2', 'i1/i3 <= 7'}),
            ('CATEGORICAL_CATEGORY', {'o1'})):
        assert p.get_set_of_parameters(name) == values


def test_model_type_round_trip_and_old_files():
    # MODEL_TYPE is saved and read back like any other parameter
    p = parameters.Parameters()
    p.update_parameter('MODEL_TYPE', 'SBM')
    filename = 'test_model_type.params'
    parameters.write_parameters_to_file(p, filename)
    assert parameters.parse_parameters_from_file(filename).params[
        'MODEL_TYPE'] == 'SBM'
    os.remove(filename)
    # a file written before MODEL_TYPE existed leaves it empty (radial)
    filename = 'test_without_model_type.params'
    with open(filename, 'w') as file_with_params:
        file_with_params.write('<DEA_FORM> {env}\n')
    assert parameters.parse_parameters_from_file(filename).params[
        'MODEL_TYPE'] == ''
    os.remove(filename)


def test_restrictions_that_cannot_be_split_are_left_as_they_are():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1; i2')
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', '0.1 <= i1 <= 5; i1 <= 9')
    p.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', 'i1 = 3; i2 >= 1')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS',
                       'a/b/i1 >= 2; i1 >= 3; i2/i1 <= 7')
    p.change_category_names({'i1': 'i2', 'i2': 'i1'})
    for name, values in (
            ('INPUT_CATEGORIES', {'i1', 'i2'}),
            ('ABS_WEIGHT_RESTRICTIONS', {'0.1 <= i1 <= 5', 'i2 <= 9'}),
            ('VIRTUAL_WEIGHT_RESTRICTIONS', {'i1 = 3', 'i1 >= 1'}),
            ('PRICE_RATIO_RESTRICTIONS',
             {'a/b/i1 >= 2', 'i1 >= 3', 'i1/i2 <= 7'})):
        assert p.get_set_of_parameters(name) == values


def test_a_rename_that_fails_changes_no_parameter(monkeypatch):
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS', 'i1/i2 >= 2')
    before = dict(p.params)

    def fail(value):
        raise RuntimeError
    monkeypatch.setattr(parameters.dea_utils, 'get_price_ratio_categories',
                        fail)
    with pytest.raises(RuntimeError):
        p.change_category_names({'i1': 'x'})
    assert p.params == before


def test_only_the_two_categories_of_a_price_ratio_are_renamed():
    p = parameters.Parameters()
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', 'i1/i2 <= 9')
    p.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', '0.1 <= i1/i2')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS', 'i1/i2 >= 3')
    # a category called like the ratio of two others
    p.change_category_name('i1/i2', 'o1/i2')
    assert p.get_parameter_value('PRICE_RATIO_RESTRICTIONS') == 'i1/i2 >= 3;'
    assert p.get_parameter_value('ABS_WEIGHT_RESTRICTIONS') == 'o1/i2 <= 9;'
    assert p.get_parameter_value(
        'VIRTUAL_WEIGHT_RESTRICTIONS') == '0.1 <= o1/i2;'


def test_leave_out_restrictions_that_name_a_category():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1; i2')
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                       'i1 <= 9; 2 <= i2; i2/i1 <= 4; 0.1 <= i2 <= 5')
    p.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', 'i2 >= 1')
    p.update_parameter('PRICE_RATIO_RESTRICTIONS',
                       'i1/i2 >= 2; 7 >= i2 / o1; i1/o1 <= 3')
    left_out = p.leave_out_restrictions({'i2'})
    assert sorted(left_out) == [
        (restriction, 'i2') for restriction in (
            '2 <= i2', '7 >= i2 / o1', 'i1/i2 >= 2', 'i2 >= 1')]
    for name, values in (
            ('INPUT_CATEGORIES', {'i1', 'i2'}),
            # another category, and one that cannot be split
            ('ABS_WEIGHT_RESTRICTIONS',
             {'i1 <= 9', 'i2/i1 <= 4', '0.1 <= i2 <= 5'}),
            ('VIRTUAL_WEIGHT_RESTRICTIONS', set()),
            ('PRICE_RATIO_RESTRICTIONS', {'i1/o1 <= 3'})):
        assert p.get_set_of_parameters(name) == values
    assert p.leave_out_restrictions({'i2'}) == []


def test_change_category_names_keeps_the_order_of_restrictions():
    p = parameters.Parameters()
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                       'z <= 1; i1 <= 9; bad; a >= 1; bad; i1 <= x')
    p.change_category_name('i1', 'b')
    assert p.get_list_of_parameters('ABS_WEIGHT_RESTRICTIONS') == [
        'z <= 1', 'b <= 9', 'bad', 'a >= 1', 'bad', 'b <= x']


def test_change_category_names_leaves_the_bound():
    p = parameters.Parameters()
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                       '0.05 >= 1; 1 <= 0.05; i1 >= 1; 2 >= 1')
    p.change_category_names({'1': 'Staff', 'i1': '1'}, ['1', 'i1', 'o1'])
    assert p.get_list_of_parameters('ABS_WEIGHT_RESTRICTIONS') == [
        '0.05 >= Staff', 'Staff <= 0.05', '1 >= 1', '2 >= Staff']


def test_leave_out_restrictions_keeps_the_order_and_the_bounds():
    p = parameters.Parameters()
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS',
                       'z <= 1; 0.05 >= 1; i1 >= 1; a <= 1; z >= 0.1')
    assert p.leave_out_restrictions({'1'}, ['z', 'i1', 'a']) == [
        ('0.05 >= 1', '1')]
    assert p.get_list_of_parameters('ABS_WEIGHT_RESTRICTIONS') == [
        'z <= 1', 'i1 >= 1', 'a <= 1', 'z >= 0.1']
    # 0.05 is the bound of the column called 1
    p.update_parameter('ABS_WEIGHT_RESTRICTIONS', '1 >= 0.05')
    assert p.leave_out_restrictions({'0.05'}, ['1']) == []


def test_change_category_names_keeps_a_categorical_name_whole():
    p = parameters.Parameters()
    p.update_parameter('INPUT_CATEGORIES', 'i1')
    p.update_parameter('CATEGORICAL_CATEGORY', 'a;b')
    p.change_category_names({'i1': 'i2'})
    assert p.get_parameter_value('CATEGORICAL_CATEGORY') == 'a;b'
    p.change_category_names({'a;b': 'ab'})
    assert p.get_parameter_value('CATEGORICAL_CATEGORY') == 'ab'


@pytest.mark.parametrize('line, result', [
    ('<A> {# Doctors;Nurses}', '<A> {# Doctors;Nurses}'),
    ('<A> {a#b} # note {c}', '<A> {a#b} '),
    ('# <A> {x}', ''), ('<A>{v}#<B> {w}', '<A>{v}'),
    ('<A> {x # note', '<A> {x ')])
def test_a_comment_starts_outside_the_braces(line, result):
    assert parameters.extract_comment(line) == result


def test_values_with_the_comment_sign_read_back_as_saved(tmp_path):
    values = {
        'DATA_FILE': r'C:\runs #2\data#1.xlsx',
        'OUTPUT_FILE': r'C:\runs #2\#result.xlsx',
        'INPUT_CATEGORIES': '# Doctors;Nurses',
        'OUTPUT_CATEGORIES': 'Patients #',
        'CATEGORICAL_CATEGORY': 'a#b',
        'ABS_WEIGHT_RESTRICTIONS': '# Doctors <= 5; Nurses <= 7 # note',
        'PRICE_RATIO_RESTRICTIONS': '# Doctors/Nurses >= 2'}
    params = parameters.Parameters()
    for name, value in values.items():
        params.update_parameter(name, value)
    filename = str(tmp_path / 'params.txt')
    parameters.write_parameters_to_file(params, filename)
    read = parameters.parse_parameters_from_file(filename)
    assert read.params == params.params


def test_a_file_written_by_hand_with_comments(tmp_path):
    lines = [
        '# options for the run {all}',
        '<DEA_FORM> {env} # or {multi}',
        '',
        '  # between the parameters: <ORIENTATION> {output}',
        '<ORIENTATION> {input}# <ORIENTATION> {output}',
        '<INPUT_CATEGORIES> {I1; I2} \t# the inputs, see {O1}',
        '#<OUTPUT_CATEGORIES> {I1}',
        '<OUTPUT_CATEGORIES> {O1} # }',
        '<RETURN_TO_SCALE> {CRS} # {',
        '<PEEL_THE_ONION> {} # {yes}',
        '<MAXIMIZE_SLACKS> {yes # the brace is missing']
    filename = tmp_path / 'params.txt'
    filename.write_bytes('\r\n'.join(lines + ['']).encode('utf-8'))
    read = parameters.parse_parameters_from_file(str(filename))
    expected = parameters.Parameters()
    for name, value in (('DEA_FORM', 'env'), ('ORIENTATION', 'input'),
                        ('INPUT_CATEGORIES', 'I1; I2'),
                        ('OUTPUT_CATEGORIES', 'O1'),
                        ('RETURN_TO_SCALE', 'CRS')):
        expected.update_parameter(name, value)
    assert read.params == expected.params
