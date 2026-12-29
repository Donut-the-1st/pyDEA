''' This module contains the scales that the models divide inputs and outputs
    by. HiGHS works with absolute tolerances (it takes a matrix entry of 1e-9
    or less as 0, for example), so data in extreme units would give wrong
    scores.

    The models see each value divided by the scale of its category (see
    InputData.model_value). The scale is a power of 2 close to the largest
    value, so dividing by it does not round. If category A is divided by a,
    and B by b, the models use:

    - an absolute bound on the weight of A, multiplied by a;
    - a virtual bound as it is;
    - a bound on the price ratio A/B, multiplied by a / b;
    - the multiplier tolerance of A's weight, multiplied by a;
    - the slack of A in the second phase of two phase counted a times (all
      then divided by the same number), so that the sum of slacks in the
      user's units is still what is maximised. Where scales are more than
      about a million times apart, slacks in the smallest ones count more,
      because the solver could miss them otherwise.

    A weight of A in a solved model is divided by a before it is stored in
    the solution. Scores, lambda variables and targets need no conversion.
    So everything outside the models is in the user's units.
'''
import math


def nearest_power_of_two(largest):
    ''' Returns the power of 2 nearest to a given value, by ratio. It is
        computed from the value's own exponent, because a logarithm could
        be rounded to the wrong side.

        Args:
            largest (double): value, 0 or more.

        Returns:
            double: power of 2 between 2**-1022 and 2**1023, 1 for 0 and
                for a value that is not finite.

        Example:
            >>> nearest_power_of_two(1.4)
            1.0
            >>> nearest_power_of_two(3)
            4.0
    '''
    if largest == 0:
        return 1.0
    # largest = mantissa * 2**exponent, with 0.5 <= mantissa < 1
    mantissa, exponent = math.frexp(largest)
    if mantissa < math.sqrt(0.5):
        exponent -= 1
    return 2.0 ** min(max(exponent, -1022), 1023)


class DataScales(object):
    ''' The scale of each input and output: the power of 2 nearest to its
        largest absolute value over all DMUs of the data, also those that
        are out of play in a model (super efficiency, peel the onion,
        categorical DMUs). Dummy values of missing data do not count.

        Args:
            input_data (InputData): input data.
    '''
    def __init__(self, input_data):
        largest = dict.fromkeys(
            input_data.input_categories | input_data.output_categories, 0)
        for (dmu_code, category), value in input_data.coefficients.items():
            if (category in largest and
                    not input_data.is_missing(dmu_code, category)):
                largest[category] = max(largest[category], abs(value))
        self._scales = {category: nearest_power_of_two(value)
                        for category, value in largest.items()}

    def of(self, category):
        ''' Returns the scale of a given category.

            Args:
                category (str): category name.

            Returns:
                double: scale, 1 for a category that is neither an input
                    nor an output (such as the categorical variable).
        '''
        return self._scales.get(category, 1.0)


def scaled_bounds(scales, bounds):
    ''' Converts the bounds of absolute or price ratio restrictions to bounds
        on the weights of scaled data. (Virtual bounds do not change.)

        Args:
            scales (DataScales): scales of the data.
            bounds (dict or list): bounds by category or by price ratio, as
                returned by get_restriction_bounds (dict) or
                get_further_ratio_bounds (list of pairs).

        Returns:
            dict or list: the converted bounds, in the same form and order.
    '''
    if isinstance(bounds, dict):
        return dict(scaled_bounds(scales, bounds.items()))
    converted = []
    for key, (lower_bound, upper_bound) in bounds:
        if isinstance(key, tuple):
            factor = scales.of(key[0]) / scales.of(key[1])
        else:
            factor = scales.of(key)
        converted.append((key, (_times(lower_bound, factor),
                                _times(upper_bound, factor))))
    return converted


def _times(bound, factor):
    ''' Returns a bound times a factor. A bound that is not set (None) or 0
        stays as it is.
    '''
    return bound * factor if bound else bound
