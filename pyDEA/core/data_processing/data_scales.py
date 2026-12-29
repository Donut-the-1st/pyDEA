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
    - a bound on the price ratio A/B, multiplied by a / b (the whole
      restriction is then multiplied by a number that keeps its coefficients
      in the solver's range, see get_ratio_multiplier);
    - the multiplier tolerance of A's weight, multiplied by a;
    - the slack of A in the second phase of two phase counted a times (all
      then divided by the same number), so that the sum of slacks in the
      user's units is still what is maximised. Where scales are more than
      about a million times apart, slacks in the smallest ones count more,
      because the solver could miss them otherwise.

    A weight of A in a solved model is divided by a before it is stored in
    the solution. Scores, lambda variables and targets need no conversion.
    So everything outside the models is in the user's units.

    When DMU sizes differ greatly (see DataScales.differ_greatly), the
    values of a small DMU are still small after this. Each DMU is then
    solved with scales of its own, close to its own values (see
    DataScales.use_dmu and ModelBase._run_dmus).
'''
import math

# each DMU gets its own scales if the largest value of an input or output is
# more than this many times the smallest one that counts
SIZE_RATIO_LIMIT = 10000

# a value counts only if it is more than this many times the largest value of
# its input or output. HiGHS refuses matrix entries of 1e15 or more, so
# values further apart than this cannot all be kept
SMALLEST_COUNTED_RATIO = 1e-14

# a value of SMALLEST_UNSCALED_VALUE or less counts only if it is more than
# this many times what the DMU's relative size suggests: one value close to 0
# in a DMU of ordinary size acts as 0, but the values of a DMU that is small
# in every column count
SMALLEST_OWN_RATIO = 1e-9

# HiGHS takes matrix entries of this or less as 0, also without any scaling. A
# larger value is never taken as 0 because of the DMU's size: it can look too
# small only because another DMU has a very large value in that column
SMALLEST_UNSCALED_VALUE = 1e-9

# a DMU's own scale is at most this many times the smallest value that counts.
# HiGHS takes matrix entries of 1e-9 or less as 0, and this keeps that value
# at about 1e-8 or more after scaling
LARGEST_OWN_SCALE_RATIO = 2.0 ** 26

# a price ratio restriction is used as it is if its converted bound is at most
# this and at least 1 / this. The larger coefficient of any other is about this
LARGEST_RATIO_COEFFICIENT = 2.0 ** 20

# the smaller coefficient of a price ratio restriction is never below this,
# because HiGHS takes matrix entries of 1e-9 or less as 0
SMALLEST_RATIO_COEFFICIENT = 2.0 ** -29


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
        While a DMU is set with use_dmu, the scales are its own.

        Attributes:
            dmu_code (str): code of the DMU whose own scales are used, None
                while the scales of the columns are used.
            differ_greatly (bool): True if DMU sizes differ greatly: in an
                input or output, the largest value is more than
                SIZE_RATIO_LIMIT times the smallest one that counts. Zeros,
                dummy values and values too close to 0 (see
                _get_counted_values) do not count. It is decided from all
                DMUs of the data, as the scales are.

        Args:
            input_data (InputData): input data.
    '''
    def __init__(self, input_data):
        # absolute values that are not missing, by category and DMU code
        values = {category: dict() for category in
                  input_data.input_categories | input_data.output_categories}
        for (dmu_code, category), value in input_data.coefficients.items():
            if (category in values and
                    not input_data.is_missing(dmu_code, category)):
                values[category][dmu_code] = abs(value)
        self._largest = {category: max(column.values(), default=0)
                         for category, column in values.items()}
        self._column_scales = {category: nearest_power_of_two(value)
                               for category, value in self._largest.items()}
        self._relative_sizes = dict()
        self._counted_values = self._get_counted_values(values)
        # the smallest value that counts, of each category that has one
        self._smallest = {category: min(column.values()) for category, column
                          in self._counted_values.items() if column}
        self.differ_greatly = any(
            self._largest[category] / smallest > SIZE_RATIO_LIMIT
            for category, smallest in self._smallest.items())
        self.use_dmu(None)

    def _get_counted_values(self, values):
        ''' Returns the values that count, and stores the relative size of
            each DMU that has one: the largest of its values above
            SMALLEST_COUNTED_RATIO, each divided by the largest value of its
            category. A value counts if it is above that ratio, and above
            SMALLEST_OWN_RATIO or SMALLEST_UNSCALED_VALUE.

            Args:
                values (dict of str to dict of str to double): absolute
                    values that are not missing, by category and DMU code.

            Returns:
                dict of str to dict of str to double: the values that count,
                    in the same form.
        '''
        candidates = {
            category: {dmu_code: value for dmu_code, value in column.items()
                       if value > SMALLEST_COUNTED_RATIO *
                       self._largest[category]}
            for category, column in values.items()}
        for category, column in candidates.items():
            for dmu_code, value in column.items():
                self._relative_sizes[dmu_code] = max(
                    self._relative_sizes.get(dmu_code, 0),
                    value / self._largest[category])
        return {
            category: {dmu_code: value for dmu_code, value in column.items()
                       if value / self._largest[category] >
                       SMALLEST_OWN_RATIO * self._relative_sizes[dmu_code] or
                       value > SMALLEST_UNSCALED_VALUE}
            for category, column in candidates.items()}

    def use_dmu(self, dmu_code):
        ''' Changes the scales to those of a given DMU: for each input and
            output, the power of 2 nearest to the DMU's size in it. That is
            its own value or, if that is 0, missing or too close to 0, the
            largest value times the DMU's relative size (see
            _get_counted_values; 1 if it has none), so that the scale suits
            the DMU's other scales. LARGEST_OWN_SCALE_RATIO limits it.

            The LP must then be created again, and the scales must stay
            until its solution is stored.

            Args:
                dmu_code (str): DMU code, or None to go back to the scales
                    of the columns.
        '''
        self.dmu_code = dmu_code
        self._scales = self._column_scales
        if dmu_code is None:
            return
        relative_size = self._relative_sizes.get(dmu_code, 1)
        # a category without any value that counts keeps the scale 1
        self._scales = dict(self._column_scales)
        for category, smallest in self._smallest.items():
            size = self._counted_values[category].get(dmu_code)
            if size is None:
                size = self._largest[category] * relative_size
            self._scales[category] = nearest_power_of_two(
                min(size, smallest * LARGEST_OWN_SCALE_RATIO))

    def of(self, category):
        ''' Returns the scale of a given category that is used now.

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


def get_ratio_multiplier(bound):
    ''' Returns the number that a price ratio restriction is multiplied by.
        A restriction A/B <= bound has the coefficients 1 and bound. If the
        units of A and B are very different, the converted bound can be so
        large that HiGHS refuses it, or so small that HiGHS takes it as 0,
        which would change the restriction. Multiplying both coefficients by
        the same power of 2 changes nothing else.

        Args:
            bound (double): bound for scaled data.

        Returns:
            double: power of 2, 1 for bounds that need no change; None if one
                of the coefficients would be below SMALLEST_RATIO_COEFFICIENT.

        Example:
            >>> get_ratio_multiplier(2.0 ** 40)
            9.5367431640625e-07
    '''
    size = abs(bound)
    if (size == 0 or 1 / LARGEST_RATIO_COEFFICIENT <= size <=
            LARGEST_RATIO_COEFFICIENT):
        return 1.0
    if math.isinf(size):
        return None
    multiplier = LARGEST_RATIO_COEFFICIENT / max(
        1.0, nearest_power_of_two(size))
    if multiplier * min(1.0, size) < SMALLEST_RATIO_COEFFICIENT:
        return None
    return multiplier


def get_ratio_coefficients(scales, bounds, texts):
    ''' Converts the bounds of price ratio restrictions to the coefficients of
        the restrictions on the weights of scaled data. A restriction
        A/B <= bound is used as m * wA <= c * wB, where wA and wB are the
        weights, and in the same way for >=.

        Args:
            scales (DataScales): scales of the data.
            bounds (list): pairs of a price ratio and its (lower, upper)
                bounds, as in the items of what get_restriction_bounds
                returns.
            texts (dict): the restrictions as the user wrote them, see
                get_ratio_texts. One that is not there is described.

        Returns:
            list: pairs of a price ratio and its (lower, upper) coefficients,
                in the same order. Each is the pair (m, c), None for a bound
                that is not set.

        Raises:
            ValueError: if a restriction cannot be used, because its bound is
                far too large or too small for the scales of A and B.
    '''
    converted = []
    for (ratio, original), (_, scaled) in zip(bounds,
                                              scaled_bounds(scales, bounds)):
        coefficients = []
        for is_lower, old, bound in zip((True, False), original, scaled):
            if bound is None:
                coefficients.append(None)
                continue
            multiplier = get_ratio_multiplier(bound)
            # a bound can also become 0 only because it is so small
            if multiplier is None or (bound == 0 and old != 0):
                text = texts.get((ratio, is_lower, old)) or (
                    '{0}/{1} {2} {3:g}'.format(
                        *ratio, '>=' if is_lower else '<=', old))
                raise ValueError(
                    "Price ratio restriction <{0}> can't be used, because "
                    'its bound is far too large or far too small for the '
                    'values of {1} and {2}. Check that the bound is in the '
                    'units of the data, then correct it or remove the '
                    'restriction.'.format(text, *ratio))
            coefficients.append((multiplier, multiplier * bound))
        converted.append((ratio, tuple(coefficients)))
    return converted


def _times(bound, factor):
    ''' Returns a bound times a factor. A bound that is not set (None) or 0
        stays as it is.
    '''
    return bound * factor if bound else bound
