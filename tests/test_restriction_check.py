import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.run_routine import RunMethodBase
from pyDEA.core.utils.weight_restrictions import (
    Restriction, bounds_of, check_restriction, describe_restriction_problems,
    find_restriction_problem, further_ratio_bounds, read_restriction)

NAMES = ['I1', 'I2', 'I3', 'O1', 'Cost/unit']
CHOSEN = ['I1', 'I2', 'O1', 'Cost/unit']
ABS, VIRTUAL, RATIO = ('ABS_WEIGHT_RESTRICTIONS',
                       'VIRTUAL_WEIGHT_RESTRICTIONS',
                       'PRICE_RATIO_RESTRICTIONS')


@pytest.mark.parametrize('kind, text, problem', [
    (ABS, 'I1 <= 0', None),
    (VIRTUAL, '0.1 <= O1', None),
    (RATIO, 'I1/I2 >= 2', None),
    (ABS, 'Staf <= 0.05', 'There is no column called Staf.'),
    (ABS, '0.05 >= Staf', 'There is no column called Staf.'),
    (VIRTUAL, 'I3 >= 0.1', 'I3 is not chosen as an input or output.'),
    (RATIO, 'I3/Staf >= 1', 'I3 is not chosen as an input or output. '
                            'There is no column called Staf.'),
    (ABS, 'I1/I2 <= 5', 'This is a price ratio. Move it to the price ratio '
                        'restrictions.'),
    (RATIO, 'I1 <= 5', 'This is not a price ratio. Move it to the absolute '
                       'or virtual restrictions.'),
    (ABS, 'Cost/unit <= 5', "Cost/unit can't be used in a weight "
                            'restriction, because its name contains a /.'),
    (RATIO, 'Cost/unit/I2 <= 5',
     'Cannot parse constraint: Cost/unit/I2 <= 5'),
    (ABS, 'I1 = 2', 'Unexpected constraint type, supported types >= and <='),
    (ABS, '0 <= I1 <= 5', 'Cannot parse constraint: 0 <= I1 <= 5'),
    (ABS, '<= 5', 'Cannot parse constraint: <= 5'),
    (RATIO, 'I1/ <= 5', 'Cannot parse constraint: I1/ <= 5'),
    (ABS, 'I1 >= 1 <= 5', 'Cannot parse constraint: I1 >= 1 <= 5'),
    (ABS, '5 <= 1 >= I1', 'Cannot parse constraint: 5 <= 1 >= I1'),
    (RATIO, 'I1/I2 >= 1 <= 5', 'Cannot parse constraint: I1/I2 >= 1 <= 5'),
    (ABS, 'I1 <= abc', 'Weight restriction <I1 <= abc> needs a number as '
                       'its bound, not <abc>'),
    (ABS, '5/2 >= I1', 'Weight restriction <5/2 >= I1> needs a number as '
                       'its bound, not <5/2>'),
    (ABS, 'I1 <= inf', 'Weight restriction <I1 <= inf> needs a finite '
                       'number as its bound'),
])
def test_check_restriction(kind, text, problem):
    assert check_restriction(text, kind, NAMES, CHOSEN) == problem


@pytest.mark.parametrize('kind, text, categories, is_lower, bound', [
    (ABS, 'I1 <= 5', ('I1',), False, 5),
    (ABS, '5 >= I1', ('I1',), False, 5),
    (VIRTUAL, 'I1 >= -1', ('I1',), True, -1),
    (VIRTUAL, '0.1 <= I1', ('I1',), True, 0.1),
    (RATIO, 'I1 / O1 >= 2', ('I1', 'O1'), True, 2),
    (RATIO, '2 >= I1/O1', ('I1', 'O1'), False, 2),
    # no side names a column
    (ABS, 'Staf <= 5', ('Staf',), False, 5),
    (ABS, '5 <= Staf', ('Staf',), True, 5),
    (ABS, '7 <= 5', ('7',), False, 5),
])
def test_read_restriction(kind, text, categories, is_lower, bound):
    assert read_restriction(text, kind, NAMES) == Restriction(
        kind, categories, is_lower, bound)


def test_a_column_named_by_a_number_is_told_from_the_bound():
    assert read_restriction('0.05 >= 1', ABS, ['1', 'O1']) == Restriction(
        ABS, ('1',), False, 0.05)


@pytest.mark.parametrize('chosen', [['I1', 'I2'], ['I1', 'I2', '2020']])
@pytest.mark.parametrize('kind, text, categories, is_lower', [
    (RATIO, 'I1/I2 >= 2020', ('I1', 'I2'), True),
    (RATIO, '2020 <= I1/I2', ('I1', 'I2'), True),
    (RATIO, 'I1/I2 <= 2020', ('I1', 'I2'), False),
    (RATIO, '2020 >= I1/I2', ('I1', 'I2'), False),
    (ABS, 'I1 >= 2020', ('I1',), True),
    (ABS, '2020 <= I1', ('I1',), True),
    (ABS, 'I1 <= 2020', ('I1',), False),
    (ABS, '2020 >= I1', ('I1',), False)])
def test_a_bound_that_is_also_the_name_of_a_column(kind, text, categories,
                                                   is_lower, chosen):
    names = ['I1', 'I2', '2020']
    assert read_restriction(text, kind, names) == Restriction(
        kind, categories, is_lower, 2020)
    assert check_restriction(text, kind, names, chosen) is None


@pytest.mark.parametrize('text, names, category, is_lower, bound', [
    ('2020 <= 5', ['I1', '2020'], '2020', False, 5),
    ('5 >= 2020', ['I1', '2020'], '2020', False, 5),
    ('2020 >= 5', ['I1', '2020'], '2020', True, 5),
    ('5 <= 2020', ['I1', '2020'], '2020', True, 5),
    # both sides are columns: the one that is less
    ('2020 <= 5', ['5', '2020'], '2020', False, 5),
    ('2020 >= 5', ['5', '2020'], '5', False, 2020)])
def test_a_restriction_on_a_column_named_by_a_number(text, names, category,
                                                     is_lower, bound):
    assert read_restriction(text, ABS, names) == Restriction(
        ABS, (category,), is_lower, bound)


def test_a_column_with_an_operator_in_its_name():
    names = ['Size >= 1', 'O1']
    assert check_restriction('Size >= 1 <= 5', ABS, names, names) is None


def test_a_column_named_like_a_price_ratio():
    names = ['I1', 'I2', 'I1/I2']
    assert check_restriction('I1/I2 >= 3', RATIO, names, names) is None
    assert check_restriction('I1/I2 >= 3', ABS, names, names) == (
        "I1/I2 can't be used in a weight restriction, because its name "
        'contains a /.')


def test_find_restriction_problem_needs_no_text():
    good = Restriction(RATIO, ('I1', 'I2'), True, 2)
    assert find_restriction_problem(good, NAMES, CHOSEN) is None
    assert find_restriction_problem(good._replace(categories=('I1', 'I3')),
                                    NAMES, CHOSEN) == (
        'I3 is not chosen as an input or output.')


def test_bounds_of():
    assert bounds_of([
        Restriction(ABS, ('I1',), False, 5),
        Restriction(ABS, ('I2',), True, 0),
        Restriction(ABS, ('I1',), False, 7),
        Restriction(ABS, ('I1',), True, 1),
        Restriction(ABS, ('I1',), True, 2)]) == {
            'I1': (2, 5), 'I2': (0, None)}
    assert bounds_of([Restriction(RATIO, ('I1', 'I2'), True, 2)]) == {
        ('I1', 'I2'): (2, None)}
    assert bounds_of([]) == {}


def test_further_ratio_bounds():
    restrictions = [
        Restriction(RATIO, ('I1', 'I2'), is_lower, bound)
        for is_lower, bound in [(False, 7), (False, 5), (True, 1), (False, 7),
                                (True, 2), (False, 6), (True, 2)]]
    restrictions.append(Restriction(RATIO, ('I2', 'O1'), False, 3))
    bounds = bounds_of(restrictions)
    assert bounds == {('I1', 'I2'): (2, 5), ('I2', 'O1'): (None, 3)}
    assert further_ratio_bounds(restrictions, bounds, {'I2', 'O1'}) == [
        (('I1', 'I2'), (None, 7)), (('I1', 'I2'), (1, None)),
        (('I1', 'I2'), (None, 6))]
    # the weight of I2 can't be negative
    assert further_ratio_bounds(restrictions, bounds, {'I1', 'O1'}) == []


def _parameters(**values):
    params = Parameters()
    for name, value in dict(INPUT_CATEGORIES='I1; I2', OUTPUT_CATEGORIES='O1',
                            **values).items():
        params.update_parameter(name, value)
    return params


def test_describe_restriction_problems():
    assert describe_restriction_problems(_parameters(), NAMES) is None
    params = _parameters(ABS_WEIGHT_RESTRICTIONS='I1 <= 5; O1 >= 0',
                         PRICE_RATIO_RESTRICTIONS='I1/I2 >= 2')
    assert describe_restriction_problems(params, NAMES) is None
    params = _parameters(PRICE_RATIO_RESTRICTIONS='I1/I2 >= 2; I1 >= 2')
    assert describe_restriction_problems(params, NAMES) == (
        "1 weight restriction can't be used. Correct or delete it, then run "
        'again.\n'
        'Price ratio <I1 >= 2>: This is not a price ratio. Move it to the '
        'absolute or virtual restrictions.')
    params = _parameters(
        ABS_WEIGHT_RESTRICTIONS='Staf <= 0.05; I1 <= 5; A <= 1',
        VIRTUAL_WEIGHT_RESTRICTIONS='I3 >= 0.1')
    assert describe_restriction_problems(params, NAMES) == (
        "3 weight restrictions can't be used. Correct or delete them, then "
        'run again.\n'
        'Absolute <Staf <= 0.05>: There is no column called Staf.\n'
        'Absolute <A <= 1>: There is no column called A.\n'
        'Virtual <I3 >= 0.1>: I3 is not chosen as an input or output.')


def test_get_list_of_parameters_keeps_the_order():
    params = _parameters(ABS_WEIGHT_RESTRICTIONS='c <= 1;; a <= 1 ; b <= 1;')
    assert params.get_list_of_parameters('ABS_WEIGHT_RESTRICTIONS') == [
        'c <= 1', 'a <= 1', 'b <= 1']
    assert params.get_list_of_parameters('CATEGORICAL_CATEGORY') == []


@pytest.mark.parametrize('text, is_lower', [
    ('Staf >= 2020', True), ('2020 <= Staf', True),
    ('Staf <= 2020', False), ('2020 >= Staf', False)])
def test_a_column_named_like_the_bound_of_an_unknown_column(text, is_lower):
    names = ['I1', 'I2', '2020']
    assert read_restriction(text, ABS, names) == Restriction(
        ABS, ('Staf',), is_lower, 2020)
    assert check_restriction(text, ABS, names, names) == (
        'There is no column called Staf.')


def test_a_column_named_like_the_bound_of_an_unknown_ratio():
    names = ['I1', 'I2', '2020']
    assert check_restriction('I1/Staf >= 2020', RATIO, names, names) == (
        'There is no column called Staf.')
    # the side that names a column has a bound that is not a number
    assert check_restriction('I1 <= many', ABS, names, names) == (
        'Weight restriction <I1 <= many> needs a number as its bound, not '
        '<many>')


class RunWithoutHeadings(RunMethodBase):
    ''' Defines only what RunMethodBase requires.
    '''
    def __init__(self):
        self.messages = []
        self.solutions = []

    def get_categories(self):
        return ['I1', 'I2', 'O1']

    def get_coefficients(self):
        return {'A': [2, 5, 1], 'B': [4, 2, 3], 'C': [3, 3, 2]}, False

    def show_error(self, message):
        self.messages.append(message)

    show_warning = show_error

    def validate_weights_if_needed(self):
        pass

    def init_before_run(self, nb_models, coefficients):
        pass

    def decorate_model(self, model_obj):
        return model_obj

    def post_process_solutions(self, solutions, *args):
        self.solutions = solutions


@pytest.mark.parametrize('restriction, messages, nb_solutions', [
    ('I1 <= 5', [], 1),
    ('Staf <= 5', ["1 weight restriction can't be used. Correct or delete "
                   'it, then run again.\nAbsolute <Staf <= 5>: There is no '
                   'column called Staf.'], 0)])
def test_a_run_class_without_headings(restriction, messages, nb_solutions):
    params = Parameters()
    for name, value in (
            ('INPUT_CATEGORIES', 'I1;I2'), ('OUTPUT_CATEGORIES', 'O1'),
            ('DEA_FORM', 'env'), ('ORIENTATION', 'input'),
            ('RETURN_TO_SCALE', 'CRS'), ('MULTIPLIER_MODEL_TOLERANCE', '0'),
            ('ABS_WEIGHT_RESTRICTIONS', restriction)):
        params.update_parameter(name, value)
    run_method = RunWithoutHeadings()
    run_method.run(params)
    assert run_method.messages == messages
    assert len(run_method.solutions) == nb_solutions
