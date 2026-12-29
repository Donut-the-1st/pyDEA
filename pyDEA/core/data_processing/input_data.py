''' This module contains a class for storing input data.
'''
from pyDEA.core.data_processing.data_scales import DataScales


class InputData:

    ''' This class stores input data and provides some useful methods to
        add input data and to access it.

        Attributes:
            DMU_codes (set of str): set of internal codes of DMUs.
                All codes are assigned automatically when DMUs are added.
            DMU_code_to_user_name (dict of str to str): dictionary that maps
                internal DMU codes to DMU names provided by the user.
            _DMU_user_name_to_code (dict of str to str): dictionary that
                maps DMU names to internal DMU codes. It is useful for
                adding new DMUs and for unit tests.
            DMU_codes_in_added_order (list of str): list of DMU codes
                in the order they were added.
            categories (set of str): set of all categories (input and
                output).
            coefficients (dict of tuple of str, str to double}): dictionary
                that maps internal DMU code and category to the
                corresponding coefficient, e.g. {(DMU, category) : value}.
            output_categories (set of str): set of output categories.
            input_categories (set of str): set of input categories.
            _count (int): internal variable used to generate DMU codes.
            left_out_dmus (list of tuple of str, list of str): DMUs that
                were left out of the data because of missing values, by user
                name, each with the categories it has no value for (see
                read_data.leave_out_missing_values).
            missing_values (set of tuple of str, str): (DMU code, category)
                pairs whose value is missing and was replaced by a dummy
                value (see read_data.code_missing_values).
            _scales (DataScales): see scales; None until it is needed.
    '''
    def __init__(self):
        self.DMU_codes = set()
        self.DMU_code_to_user_name = dict()
        self._DMU_user_name_to_code = dict()  # intended to use
        # only in this class for adding new DMUs
        self.DMU_codes_in_added_order = []
        self.categories = set()  # all categories
        self.coefficients = dict()
        self.output_categories = set()
        self.input_categories = set()
        self._count = 0
        self.left_out_dmus = []
        self.missing_values = set()
        self._scales = None

    def add_coefficient(self, dmu_user_name, category_name, value):
        ''' Adds coefficient value corresponding to DMU and
            category to the internal data structure.
            Updates other containers that
            store DMUs and categories. If given pair of DMU and category already
            exist, KeyError is raised.

            Args:
                dmu_user_name (str): DMU name.
                category_name (str): category (input or output).
                value (double): coefficient value.

            Raises:
                KeyError: if a pair of dmu_user_name and category_name
                    has already been added before
        '''
        # if dmu_user_name is alread in the self._DMU_user_name_to_code
        # corresponding dmu_code is returned.
        # if dmu_user_name is not in self._DMU_user_name_to_code
        # new code will be generated and added to
        # self._DMU_user_name_to_code
        # self._generate_next_DMU_code() is executed every time,
        # so codes are not consecutive.
        dmu_code = self._DMU_user_name_to_code.setdefault(
            dmu_user_name, self._generate_next_DMU_code())

        key = (dmu_code, category_name)
        if key in self.coefficients:
            raise KeyError('Pair ({dmu}, {category}) is already recorded'.
                           format(dmu=dmu_code, category=category_name))

        self.coefficients[key] = value
        self._scales = None

        if dmu_code not in self.DMU_codes:
            self.DMU_codes_in_added_order.append(dmu_code)

        self.DMU_codes.add(dmu_code)
        self.DMU_code_to_user_name.setdefault(dmu_code, dmu_user_name)
        self.categories.add(category_name)

    def mark_missing(self, dmu_user_name, category_name):
        ''' Records that the value of a given DMU and category is missing
            and was replaced by a dummy value (see
            read_data.code_missing_values).

            Args:
                dmu_user_name (str): DMU name as given by the user.
                category_name (str): category name.
        '''
        self.missing_values.add((self._DMU_user_name_to_code[dmu_user_name],
                                 category_name))
        self._scales = None

    def is_missing(self, dmu_code, category_name):
        ''' Returns True if the value of a given DMU and category is
            missing (a dummy value stands for it, see mark_missing).

            Args:
                dmu_code (str): DMU code.
                category_name (str): category name.
        '''
        return (dmu_code, category_name) in self.missing_values

    @property
    def scales(self):
        ''' The scales that the models divide the data by (DataScales). They
            are computed when first needed, and again after a value, a
            missing value or a chosen category is added.
        '''
        if self._scales is None:
            self._scales = DataScales(self)
        return self._scales

    def model_value(self, dmu_code, category_name):
        ''' Returns the value of a given DMU and category as the models use
            it: divided by the scale of the category (see data_scales). The
            models read the data of their LPs through this method and
            own_value.

            Args:
                dmu_code (str): DMU code.
                category_name (str): category name.

            Returns:
                float: value.
        '''
        return (self.coefficients[dmu_code, category_name] /
                self.scales.of(category_name))

    def own_value(self, dmu_code, category_name):
        ''' Returns the value that a model puts in for the DMU that is
            being scored: its model_value, or 0 if it is missing, so that
            the category does not count for this DMU (see
            models.missing_inputs).

            Args:
                dmu_code (str): DMU code.
                category_name (str): category name.

            Returns:
                float: value.
        '''
        if self.is_missing(dmu_code, category_name):
            return 0
        return self.model_value(dmu_code, category_name)

    def _generate_next_DMU_code(self):
        ''' Generates a code for new DMU in the following format: {dmu_number}.

            Returns:
                str: generated DMU code.
        '''
        self._count += 1
        return 'dmu_{index}'.format(index=self._count)

    def get_dmu_user_name(self, dmu_code):
        ''' Returns DMU user name given DMU code.

            Args:
                dmu_code (str): DMU code.

            Returns:
                str: DMU name.

            Raises:
                KeyError: if dmu_code does not exist.
        '''
        return self.DMU_code_to_user_name[dmu_code]

    def add_input_category(self, category_name):
        ''' Adds given category to the set of input categories.

            Args:
                category_name (str): name of the input category.

            Raises:
                KeyError: if category_name is not present among existing
                    categories.
        '''
        self._check_if_category_exists(category_name)
        if category_name in self.output_categories:
            raise ValueError('Category: {category} was previously added'
                             ' to output categories'.format(
                             category=category_name))
        self.input_categories.add(category_name)
        self._scales = None

    def add_output_category(self, category_name):
        ''' Adds given category to the set of output categories.

            Args:
                category_name (str): name of the output category.

            Raises:
                KeyError: if category_name is not present among existing
                    categories.
        '''
        self._check_if_category_exists(category_name)
        if category_name in self.input_categories:
            raise ValueError('Category: {category} was previously added'
                             ' to input categories'.format(
                             category=category_name))
        self.output_categories.add(category_name)
        self._scales = None

    def _check_if_category_exists(self, category_name):
        ''' Helper function that raises KeyError if a given category is not
            present in the list of categories.

            Args:
                category_name (str): category (input or output).

            Raises:
                KeyError: if category_name is not in the set of existing
                    categories.
        '''
        if category_name not in self.categories:
            raise KeyError('{category} is not present in categories list'.
                           format(category=category_name))

    def print_coefficients(self):
        ''' Prints all coefficients on the screen.
        '''
        for item in self.coefficients.items():
            print('DMU: {0}, category: {1}, value: {2}'.
                  format(item[0][0], item[0][1], item[1]))
        for dmu_code in self.DMU_codes:
            print('DMU code:{code}'.format(code=dmu_code))
        for item in self.DMU_code_to_user_name.items():
            print('DMU code: {code}, name: {name}'.
                  format(code=item[0], name=item[1]))
        for category in self.categories:
            print('category: {category}'.format(category=category))
