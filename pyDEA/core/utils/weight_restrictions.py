''' This module contains the rules for weight restrictions: how the text of
    one is read into its parts, and whether these can be used with the chosen
    inputs and outputs. The models use only the parts.

    Attributes:
        Restriction (namedtuple): the parts of a weight restriction: kind
            (str, a key of RESTRICTION_KINDS), categories (tuple of str: one
            category, or the numerator and the denominator of a price ratio),
            is_lower (bool: True for a lower bound, False for an upper bound)
            and bound (double).
        RESTRICTION_KINDS (dict of str to str): name of each kind of weight
            restriction, by its parameter.
        MAX_RESTRICTION_BOUND (double): the bound of a weight restriction
            must be less than this, because HiGHS takes bounds and objective
            coefficients of 1e20 or more as infinite.
'''
from collections import namedtuple
import math

Restriction = namedtuple('Restriction', 'kind categories is_lower bound')

RESTRICTION_KINDS = {'ABS_WEIGHT_RESTRICTIONS': 'Absolute',
                     'VIRTUAL_WEIGHT_RESTRICTIONS': 'Virtual',
                     'PRICE_RATIO_RESTRICTIONS': 'Price ratio'}

MAX_RESTRICTION_BOUND = 1e20


def parse_restriction_bound(value, constraint):
    ''' Converts the bound of a weight restriction to a number.

        Args:
            value (str): text of the bound.
            constraint (str): the whole restriction, for messages.

        Returns:
            double: the bound.

        Raises:
            ValueError: if the bound is not a number, not finite, or too
                large for the solver (MAX_RESTRICTION_BOUND or more).
    '''
    try:
        bound = float(value)
    except ValueError:
        raise ValueError('Weight restriction <{0}> needs a number as its '
                         'bound, not <{1}>'.format(constraint,
                                                   value.strip()))
    if not math.isfinite(bound):
        raise ValueError('Weight restriction <{0}> needs a finite number as '
                         'its bound'.format(constraint))
    if abs(bound) >= MAX_RESTRICTION_BOUND:
        raise ValueError('The bound of weight restriction <{0}> is too large '
                         'for the solver: it must be less than {1:g}'.format(
                             constraint, MAX_RESTRICTION_BOUND))
    return bound


def _split_categories(side, kind, names):
    ''' Returns the categories in one side of a weight restriction. A /
        separates the two categories of a price ratio, unless the whole side
        is the name of a category. If it can be both, it is a price ratio
        among the price ratio restrictions.
    '''
    categories = tuple(category.strip() for category in side.split('/'))
    if side in names and not (
            kind == 'PRICE_RATIO_RESTRICTIONS' and len(categories) == 2 and
            all(category in names for category in categories)):
        return (side,)
    return categories


def _is_number(text):
    try:
        float(text)
    except ValueError:
        return False
    return True


def find_category_side(sides, upper, kind, names):
    ''' Returns the index of the side of a weight restriction that has the
        category or price ratio; the other side is its bound. This is the
        side that names columns of the data. If both do, it is the one whose
        other side is a number, because a column can be called like the bound.
        For the same reason, a number that names a column is the bound if the
        other side is neither a number nor a column. If no side names
        columns, it is the side that is not a number. The left side is used
        if that does not decide it.

        Args:
            sides (list of str): the two sides.
            upper (int): index of the side that is less than the other. It
                is used if both sides name columns and both or none are
                numbers.
            kind (str): parameter the weight restriction belongs to.
            names (collection of str): names of all columns.
    '''
    naming = [index for index in (upper, 1 - upper)
              if all(category in names for category in
                     _split_categories(sides[index], kind, names))]
    for index in naming:
        if _is_number(sides[1 - index]):
            return index
    if len(naming) == 1 and _is_number(sides[naming[0]]):
        return 1 - naming[0]
    if naming:
        return naming[0]
    return int(_is_number(sides[0]) and not _is_number(sides[1]))


def read_restriction(text, kind, names):
    ''' Reads the text of a weight restriction into its parts. Whether these
        can be used is checked by find_restriction_problem.

        Args:
            text (str): the weight restriction.
            kind (str): parameter it belongs to, e.g. ABS_WEIGHT_RESTRICTIONS.
            names (collection of str): names of all columns of the data.

        Returns:
            Restriction: its parts.

        Raises:
            ValueError: if the text cannot be read; the message says why.

        Example:
            >>> read_restriction('I1/I2 >= 5', 'PRICE_RATIO_RESTRICTIONS',
                                 ['I1', 'I2', 'O1'])
            >>> Restriction(kind='PRICE_RATIO_RESTRICTIONS',
                            categories=('I1', 'I2'), is_lower=True, bound=5.0)
    '''
    if '<=' in text:
        sign, upper = '<=', 0
    elif '>=' in text:
        sign, upper = '>=', 1
    else:
        raise ValueError('Unexpected constraint type,'
                         ' supported types >= and <=')
    cannot_parse = 'Cannot parse constraint: {0}'.format(text)
    sides = [side.strip() for side in text.split(sign)]
    if len(sides) != 2:
        raise ValueError(cannot_parse)
    index = find_category_side(sides, upper, kind, names)
    categories = _split_categories(sides[index], kind, names)
    if (len(categories) > 2 or '' in categories or
            any('>=' in category and category not in names
                for category in categories)):
        raise ValueError(cannot_parse)
    return Restriction(kind, categories, index != upper,
                       parse_restriction_bound(sides[1 - index], text))


def find_restriction_problem(restriction, names, chosen):
    ''' Checks if a weight restriction can be used.

        Args:
            restriction (Restriction): the weight restriction.
            names (collection of str): names of all columns of the data.
            chosen (collection of str): the inputs and outputs.

        Returns:
            str: why it cannot be used, None if it can.
    '''
    problems = []
    # a category that is on both sides of a ratio is described once
    for category in dict.fromkeys(restriction.categories):
        if category not in names:
            problems.append('There is no column called {0}.'.format(category))
        elif '/' in category:
            problems.append("{0} can't be used in a weight restriction, "
                            'because its name contains a /.'.format(category))
        elif category not in chosen:
            problems.append('{0} is not chosen as an input or output.'.format(
                category))
    if problems:
        return ' '.join(problems)
    is_ratio = len(restriction.categories) == 2
    if restriction.kind == 'PRICE_RATIO_RESTRICTIONS':
        if not is_ratio:
            return ('This is not a price ratio. Move it to the absolute or '
                    'virtual restrictions.')
    elif is_ratio:
        return ('This is a price ratio. Move it to the price ratio '
                'restrictions.')
    return None


def check_restriction(text, kind, names, chosen):
    ''' Checks if the text of a weight restriction can be read and used.

        Args:
            text (str): the weight restriction.
            kind (str): parameter it belongs to, e.g. ABS_WEIGHT_RESTRICTIONS.
            names (collection of str): names of all columns of the data.
            chosen (collection of str): the inputs and outputs.

        Returns:
            str: why it cannot be used, None if it can.
    '''
    try:
        restriction = read_restriction(text, kind, names)
    except ValueError as err:
        return str(err)
    return find_restriction_problem(restriction, names, chosen)


def describe_restriction_problems(params, names):
    ''' Describes the weight restrictions that cannot be used.

        Args:
            params (Parameters): parameters with the weight restrictions, the
                inputs and the outputs.
            names (collection of str): names of all columns of the data.

        Returns:
            str: a line that says what to do, then a line for each weight
                restriction that cannot be used; None if all can be used.
    '''
    chosen = (params.get_set_of_parameters('INPUT_CATEGORIES') |
              params.get_set_of_parameters('OUTPUT_CATEGORIES'))
    lines = []
    for kind, kind_name in RESTRICTION_KINDS.items():
        for text in params.get_list_of_parameters(kind):
            problem = check_restriction(text, kind, names, chosen)
            if problem is not None:
                lines.append('{0} <{1}>: {2}'.format(kind_name, text, problem))
    if not lines:
        return None
    if len(lines) == 1:
        summary = ("1 weight restriction can't be used. Correct or delete "
                   'it, then run again.')
    else:
        summary = ("{0} weight restrictions can't be used. Correct or delete "
                   'them, then run again.'.format(len(lines)))
    return '\n'.join([summary] + lines)


def bounds_of(restrictions):
    ''' Returns the bounds that weight restrictions of one kind set. If there
        are several lower or several upper bounds on the same category or
        price ratio, only one is returned: the largest lower bound and the
        smallest upper bound. This is the strictest, except on some price
        ratios, see further_ratio_bounds.

        Args:
            restrictions (iterable of Restriction): the weight restrictions.

        Returns:
            dict of str to tuple of double,
                double or dict of tuple of str,
                str to tuple of double, double:
                lower and upper bound of each category or price ratio, None
                for a bound that is not set.

        Example:
            >>> kind = 'ABS_WEIGHT_RESTRICTIONS'
            >>> bounds_of([Restriction(kind, ('I1',), True, 2),
                           Restriction(kind, ('I1',), False, 10),
                           Restriction(kind, ('I1',), False, 12)])
            >>> {'I1': (2, 10)}
    '''
    lower = dict()
    upper = dict()
    for restriction in restrictions:
        categories = restriction.categories
        key = categories if len(categories) == 2 else categories[0]
        bounds, stricter = ((lower, max) if restriction.is_lower
                            else (upper, min))
        bounds[key] = stricter(bounds.get(key, restriction.bound),
                               restriction.bound)
    return {key: (lower.get(key), upper.get(key))
            for key in [*lower, *upper]}


def further_ratio_bounds(restrictions, bounds, weakly_disposable_categories):
    ''' Returns the bounds on price ratios that must be used as well as those
        of bounds_of. The models use a bound b on A/B as a bound b * wB on the
        weight wA. Only the weight of a weakly disposable category can be
        negative, and if wB is, a larger upper bound or a smaller lower bound
        is the stricter one. So if B is weakly disposable, every different
        bound is used.

        Args:
            restrictions (iterable of Restriction): the price ratio
                restrictions.
            bounds (dict of tuple of str, str to tuple of double, double):
                what bounds_of returns for them.
            weakly_disposable_categories (collection of str): the weakly
                disposable categories.

        Returns:
            list of tuple of tuple of str, str and tuple of double, double:
                price ratio and its lower and upper bound, one of them None,
                in the order of the restrictions.

        Example:
            >>> kind = 'PRICE_RATIO_RESTRICTIONS'
            >>> restrictions = [Restriction(kind, ('I1', 'I2'), False, 2),
                                Restriction(kind, ('I1', 'I2'), False, 10)]
            >>> further_ratio_bounds(restrictions, bounds_of(restrictions),
                                     ['I2'])
            >>> [(('I1', 'I2'), (None, 10))]
    '''
    further = []
    for restriction in restrictions:
        ratio, bound = restriction.categories, restriction.bound
        if ratio[1] not in weakly_disposable_categories:
            continue
        lower, upper = bounds[ratio]
        if bound == (lower if restriction.is_lower else upper):
            continue
        entry = (ratio, (bound, None) if restriction.is_lower
                 else (None, bound))
        if entry not in further:
            further.append(entry)
    return further
