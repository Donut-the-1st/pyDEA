''' This module contains classes that implement VRS multiplier model,
    multiplier model with disposable variables and with various
    kind of weight restrictions.
'''
import pulp

from pyDEA.core.utils.lp_utils import (add_to_constraint, get_constraint,
                                      remove_from_constraint,
                                      set_constraint_coefficient,
                                      set_constraint_rhs,
                                      set_expression_coefficient)

from pyDEA.core.models.multiplier_model_base import MultiplierModelBase
from pyDEA.core.data_processing.data_scales import (get_ratio_coefficients,
                                                   scaled_bounds)
from pyDEA.core.data_processing.solution import SolutionWithVRS
from pyDEA.core.utils.dea_utils import RTS_NDRS, RTS_NIRS, RTS_VRS
from pyDEA.core.utils.dea_utils import add_virtual_restriction_warnings
from pyDEA.core.utils.dea_utils import is_restriction_relaxed
from pyDEA.core.utils.dea_utils import (check_categories,
                                        check_some_categories_discretionary)


class MultiplierModelVRSDecorator(MultiplierModelBase):
    ''' This class is a concrete implementation of VRS multiplier model.
        It also implements the NIRS and NDRS models, in which the VRS
        variable is restricted in sign.

        The VRS variable w enters the objective with coefficient 1 and the
        DMU constraints with coefficient multiplier. It is the dual of the
        envelopment constraint on the sum of lambdas, so it is free under
        VRS and, under NIRS (sum of lambdas <= 1), multiplier * w <= 0:
        w <= 0 in the input-oriented model (max u*y_o + w) and w >= 0 in
        the output-oriented model (min v*x_o + w). Under NDRS (sum of
        lambdas >= 1) the signs are reversed.

        Attributes:
            _model_to_decorate (MultiplierModelBase): multiplier model.
            _vrs_variable (pulp.LpVariable): VRS variable.
            multiplier (int): 1 for input-oriented model, -1 for output-
                oriented model.
            rts (str): VRS, NIRS or NDRS.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model
                that needs to be decorated with VRS constraint.
            rts (str, optional): VRS, NIRS or NDRS. Defaults to VRS.
    '''
    def __init__(self, model_to_decorate, rts=RTS_VRS):
        if rts not in (RTS_VRS, RTS_NIRS, RTS_NDRS):
            raise ValueError('Unexpected returns to scale <{0}>'.format(rts))
        self._model_to_decorate = model_to_decorate
        self._vrs_variable = None
        self.rts = rts
        self.multiplier = 1
        if (self._model_to_decorate._concrete_model.get_orientation() ==
                'output'):
            self.multiplier = -1

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _get_vrs_variable_bounds(self):
        ''' Returns the bounds of the VRS variable.

            Returns:
                tuple of (double or None, double or None): lower and
                    upper bound, None if unbounded.
        '''
        if self.rts == RTS_VRS:
            return None, None
        # NIRS: multiplier * w <= 0; NDRS: multiplier * w >= 0
        nonpositive = (self.rts == RTS_NIRS) == (self.multiplier == 1)
        if nonpositive:
            return None, 0
        return 0, None

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model

        low_bound, up_bound = self._get_vrs_variable_bounds()
        self._vrs_variable = self.lp_model.add_variable(
            'VRS_variable', low_bound, up_bound, pulp.LpContinuous)
        self._model_to_decorate.lp_model.objective += self._vrs_variable

        for dmu_constraint in self._model_to_decorate._dmu_constraint_names.keys():
            add_to_constraint(get_constraint(self.lp_model, dmu_constraint),
                              self.multiplier * self._vrs_variable)

    def _update_lp(self, dmu_code):
        ''' Updates LP with coefficients corresponding to a given DMU.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._update_lp(dmu_code)

    def _create_solution(self):
        ''' Creates SolutionWithVRS instead of usual Solution in order to
            add extra information about VRS dual variable.

            Returns:
                SolutionWithVRS: solution that is able to store extra
                    information about VRS dual variable.
        '''
        basic_solution = super()._create_solution()
        return SolutionWithVRS(basic_solution, self.rts)

    def _fill_solution(self, dmu_code, model_solution):
        ''' Adds value of dual variable corresponding to VRS constraint to
            model_solution.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        self._model_to_decorate._fill_solution(dmu_code, model_solution)
        model_solution.add_VRS_dual(dmu_code, self._vrs_variable.varValue)

    def _get_efficiency_score(self, lambda_variable, obj_value=None):
        ''' Returns efficiency score based on a given lambda variable.

            Args:
                lambda_variable (double): value of the lambda variable.
                obj_value (double, optional): objective value to use
                    instead of the value of the objective function.

            Returns:
                double: efficiency spyDEA.core.
        '''
        return self._model_to_decorate._get_efficiency_score(
            lambda_variable, obj_value)


class MultiplierModelWithDisposableCategories(MultiplierModelBase):
    ''' Implements multiplier model with disposable categories.

        Attributes:
            _model_to_decorate (MultiplierModelBase): multiplier model.
            weakly_disposable_categories (set of str): set of weakly
                disposable categories.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            weakly_disposable_categories (set of str): set of weakly
                disposable categories.
    '''
    def __init__(self, model_to_decorate, weakly_disposable_categories):
        self._model_to_decorate = model_to_decorate
        assert(weakly_disposable_categories)
        self.weakly_disposable_categories = weakly_disposable_categories

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model
        self._change_lower_bound(self._model_to_decorate._input_variables)
        self._change_lower_bound(self._model_to_decorate._output_variables)

    def _update_lp(self, dmu_code):
        ''' Updates LP with coefficients corresponding to a given DMU.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._update_lp(dmu_code)

    def _change_lower_bound(self, variables):
        ''' Changes lower bound for variables corresponding to weakly
            disposable categories.

            Args:
                variables (dict of str to pulp.LpVariable): dictionary of
                    pulp variables than maps variable names to pulp variables.
        '''
        for category, var in variables.items():
            if category in self.weakly_disposable_categories:
                var.lowBound = None

    def _create_solution(self):
        ''' Creates solution object.

            Returns:
                Solution: allocated solution.
        '''
        return self._model_to_decorate._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        self._model_to_decorate._fill_solution(dmu_code, model_solution)

    def _get_efficiency_score(self, lambda_variable, obj_value=None):
        ''' Returns efficiency score based on a given lambda variable.

            Args:
                lambda_variable (double): value of the lambda variable.
                obj_value (double, optional): objective value to use
                    instead of the value of the objective function.

            Returns:
                double: efficiency spyDEA.core.
        '''
        return self._model_to_decorate._get_efficiency_score(
            lambda_variable, obj_value)


class MultiplierModelWithNonDiscVarsForDecoration(MultiplierModelBase):
    ''' Abstract base class that implements multiplier model with
        non-discretionary variables.

        A category that is also weakly disposable has an equality row
        without the radial factor in the envelopment form (the
        non-controllable model of Cooper, Seiford & Tone). Its weight is
        then free in sign, as set by MultiplierModelWithDisposableCategories;
        the weight of any other non-discretionary category is >= 0.

        Attributes:
            _model_to_decorate (MultiplierModelBase): multiplier model.
            categories (set of str): set of non-discretionary categories.
            weakly_disposable_categories (set of str): set of weakly
                disposable categories.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            categories (set of str): set of non-discretionary categories.
            weakly_disposable_categories (set of str, optional): set of
                weakly disposable categories. Defaults to None.
    '''
    def __init__(self, model_to_decorate, categories,
                 weakly_disposable_categories=None):
        assert(categories)
        self._model_to_decorate = model_to_decorate
        self.categories = categories
        self.weakly_disposable_categories = set(
            weakly_disposable_categories or ())

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model
        dmu_code = self._get_first_dmu()
        variables = self._get_variables()
        sum_vars = pulp.lpSum(
            [var * self._model_to_decorate.input_data.own_value(
                dmu_code, category)
                for category, var in variables.items()
                if category in self.categories])
        self.lp_model.objective += -sum_vars
        for category, var in variables.items():
            if (category in self.categories and
                    category not in self.weakly_disposable_categories):
                var.lowBound = 0
        # the equality constraint contains only discretionary categories
        equality_constraint = get_constraint(self.lp_model,
                                             'equality_constraint')
        for category, var in variables.items():
            if category in self.categories:
                remove_from_constraint(equality_constraint, var)

    def _update_lp(self, dmu_code):
        ''' Updates LP with coefficients corresponding to a given DMU.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._concrete_model.update_objective(
            self.input_data, dmu_code, self._input_variables,
            self._output_variables, self.lp_model)
        in_vars = self._get_input_variables()
        out_vars = self._get_output_variables()
        self._model_to_decorate._concrete_model.update_equality_constraint(
            self.input_data, dmu_code, in_vars, out_vars, self.lp_model)
        variables = self._get_variables()
        objective = self.lp_model.objective
        for category, var in variables.items():
            if category in self.categories:
                set_expression_coefficient(
                    objective, var,
                    -self._model_to_decorate.input_data.own_value(
                        dmu_code, category))
        # LpProblem.objective returns a copy
        self.lp_model.objective = objective
        self._update_missing_inputs(dmu_code)

    def _get_variables(self):
        ''' Returns proper variables.

            Returns:
                dict of str to pulp.LpVariable: dictionary of
                    pulp variables than maps variable names to pulp variables.

        '''
        raise NotImplementedError()

    def _get_input_variables(self):
        ''' Returns pulp variables that correspond to input categories.

            Returns:
                dict of str to pulp.LpVariable: dictionary of
                    pulp variables than maps variable names to pulp variables.
        '''
        return self._model_to_decorate._input_variables

    def _get_output_variables(self):
        ''' Returns pulp variables that correspond to output categories.

            Returns:
                dict of str to pulp.LpVariable: dictionary of
                    pulp variables than maps variable names to pulp variables.
        '''
        return self._model_to_decorate._output_variables

    def _create_solution(self):
        ''' Creates solution object.

            Returns:
                Solution: allocated solution.
        '''
        return self._model_to_decorate._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        self._model_to_decorate._fill_solution(dmu_code, model_solution)

    def _get_efficiency_score(self, lambda_variable, obj_value=None):
        ''' Returns efficiency score based on a given lambda variable.

            Args:
                lambda_variable (double): value of the lambda variable.
                obj_value (double, optional): objective value to use
                    instead of the value of the objective function.

            Returns:
                double: efficiency spyDEA.core.
        '''
        return self._model_to_decorate._get_efficiency_score(
            lambda_variable, obj_value)


class MultiplierModelInputOrientedWithNonDiscVars(
        MultiplierModelWithNonDiscVarsForDecoration):
    ''' Implements input-oriented multiplier model with non-discretionary
        variables.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            categories (set of str): set of non-discretionary categories.
            weakly_disposable_categories (set of str, optional): set of
                weakly disposable categories. Defaults to None.

        Raises:
            ValueError: if a category is not an input category, or if
                every input category is non-discretionary.
    '''
    def __init__(self, model_to_decorate, categories,
                 weakly_disposable_categories=None):
        super(MultiplierModelInputOrientedWithNonDiscVars, self).__init__(
            model_to_decorate, categories, weakly_disposable_categories)
        input_categories = self._model_to_decorate.input_data.input_categories
        check_categories(categories, input_categories,
                         'For input-oriented model only input categories'
                         ' can be non-discretionary')
        check_some_categories_discretionary(categories, input_categories,
                                            'input')

    def _get_variables(self):
        ''' See base class.
        '''
        return self._model_to_decorate._input_variables

    def _get_input_variables(self):
        ''' See base class.
        '''
        out_dict = {key: var for key, var in
                    self._model_to_decorate._input_variables.items()
                    if key not in self.categories}
        return out_dict


class MultiplierModelOutputOrientedWithNonDiscVars(
        MultiplierModelWithNonDiscVarsForDecoration):
    ''' Implements output-oriented multiplier model with non-discretionary
        variables.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            categories (set of str): set of non-discretionary categories.
            weakly_disposable_categories (set of str, optional): set of
                weakly disposable categories. Defaults to None.

        Raises:
            ValueError: if a category is not an output category, or if
                every output category is non-discretionary.
    '''
    def __init__(self, model_to_decorate, categories,
                 weakly_disposable_categories=None):
        super(MultiplierModelOutputOrientedWithNonDiscVars, self).__init__(
            model_to_decorate, categories, weakly_disposable_categories)
        output_categories = self._model_to_decorate.input_data.output_categories
        check_categories(categories, output_categories,
                         'For output-oriented model only output categories'
                         ' can be non-discretionary')
        check_some_categories_discretionary(categories, output_categories,
                                            'output')

    def _get_variables(self):
        ''' See base class.
        '''
        return self._model_to_decorate._output_variables

    def _get_output_variables(self):
        ''' See base class.
        '''
        return {key: var for key, var in
                self._model_to_decorate._output_variables.items()
                if key not in self.categories}


class MultiplierModelWithWeigthRestrictionsBase(MultiplierModelBase):
    ''' Abstract base class that implements basic operations
        of multiplier model with weight restrictions.

        Attributes:
            _model_to_decorate (MultiplierModelBase): multiplier model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
    '''
    def __init__(self, model_to_decorate, bounds):
        self._model_to_decorate = model_to_decorate
        self.bounds = bounds
        # (category, constraint name, variable, bound for scaled data) of
        # each restriction
        self._restrictions = []

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model
        self._restrictions = []
        dmu_code = self._get_first_dmu()

        # constraints are named by number: PuLP changes some characters of
        # a name, such as spaces, and would not find a constraint named
        # after a category again
        for count, (category, (lower_bound, upper_bound)) in enumerate(
                self._get_model_bounds().items()):

            multiplier = self._get_multiplier(dmu_code, category)
            variable = self._model_to_decorate._input_variables.get(category,
                                                                    None)
            if variable is None:
                variable = self._model_to_decorate._output_variables[category]

            if lower_bound is not None:
                constraint_name = '{0}_lower_bound_constraint_{1}'.format(
                    self._get_constraint_prefix_name(), count)
                self.lp_model += (multiplier * variable >= lower_bound,
                                  constraint_name)
                self._restrictions.append((category, constraint_name,
                                           variable, lower_bound))

            if upper_bound is not None:
                constraint_name = '{0}_upper_bound_constraint_{1}'.format(
                    self._get_constraint_prefix_name(), count)
                self.lp_model += (multiplier * variable <= upper_bound,
                                  constraint_name)
                self._restrictions.append((category, constraint_name,
                                           variable, upper_bound))

    def _update_lp(self, dmu_code):
        ''' Updates existing linear program with coefficients corresponding
            to a given DMU: the multiplier of each restriction (see
            _get_multiplier). A restriction on a category that the DMU has
            no value for is relaxed (see is_restriction_relaxed): it becomes
            0 * w >= 0 or 0 * w <= 0.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._update_lp(dmu_code)
        if not self._has_dmu_specific_restrictions():
            return
        for category, constraint_name, variable, bound in self._restrictions:
            constraint = get_constraint(self.lp_model, constraint_name)
            if is_restriction_relaxed(self.input_data, dmu_code, [category]):
                set_constraint_coefficient(constraint, variable, 0)
                set_constraint_rhs(constraint, 0)
            else:
                set_constraint_coefficient(
                    constraint, variable,
                    self._get_multiplier(dmu_code, category))
                set_constraint_rhs(constraint, bound)

    def _has_dmu_specific_restrictions(self):
        ''' Returns True if a restriction can change from one DMU to the
            next: always with virtual weight restrictions, whose multiplier
            is the DMU's value, and with missing values (see
            is_restriction_relaxed).
        '''
        return bool(self.input_data.missing_values)

    def _create_solution(self):
        ''' Creates solution object.

            Returns:
                Solution: allocated solution.
        '''
        return self._model_to_decorate._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        self._model_to_decorate._fill_solution(dmu_code, model_solution)

    def _get_efficiency_score(self, lambda_variable, obj_value=None):
        ''' Returns efficiency score based on a given lambda variable.

            Args:
                lambda_variable (double): value of the lambda variable.
                obj_value (double, optional): objective value to use
                    instead of the value of the objective function.

            Returns:
                double: efficiency spyDEA.core.
        '''
        return self._model_to_decorate._get_efficiency_score(
            lambda_variable, obj_value)

    def _get_multiplier(self, input_category):
        ''' Returns a proper multiplier given input category.

            Args:
                input_category (str): input category.

            Returns:
                double: multiplier.
        '''
        raise NotImplementedError()

    def _get_model_bounds(self):
        ''' Returns the bounds for scaled data (see data_scales).

            Returns:
                dict of str to tuple of double, double: bounds.
        '''
        raise NotImplementedError()

    def _get_constraint_prefix_name(self):
        ''' Returns prefix of a constraint name.

            Returns:
                str: prefix of a constraint name.
        '''
        raise NotImplementedError()


class MultiplierModelWithAbsoluteWeightRestrictions(
        MultiplierModelWithWeigthRestrictionsBase):
    ''' Implements multiplier model with absolute weight restrictions.
    '''
    def _get_multiplier(self, dmu_code, category):
        ''' See base class.
        '''
        return 1

    def _get_model_bounds(self):
        ''' See base class.
        '''
        return scaled_bounds(self.input_data.scales, self.bounds)

    def _get_constraint_prefix_name(self):
        ''' See base class.
        '''
        return 'Absolute'


class MultiplierModelWithVirtualWeightRestrictions(
        MultiplierModelWithWeigthRestrictionsBase):
    ''' Implements multiplier model with virtual weight restrictions.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
    '''
    def _get_multiplier(self, dmu_code, category):
        ''' See base class.
        '''
        return self._model_to_decorate.input_data.own_value(
            dmu_code, category)

    def _get_model_bounds(self):
        ''' See base class. Scales do not change a virtual weight.
        '''
        return self.bounds

    def _get_constraint_prefix_name(self):
        ''' See base class.
        '''
        return 'Virtual'

    def _has_dmu_specific_restrictions(self):
        ''' See base class.
        '''
        return True

    def _fill_solution(self, dmu_code, model_solution):
        ''' See base class. Also explains virtual weight restrictions that
            cannot be met by this DMU.
        '''
        super()._fill_solution(dmu_code, model_solution)
        add_virtual_restriction_warnings(self.input_data, self.bounds,
                                         dmu_code, model_solution)


class MultiplierModelWithPriceRatioConstraints(MultiplierModelBase):
    ''' Implements multiplier model with price ratio restrictions.

        Attributes:
            _model_to_decorate (MultiplierModelBase): multiplier model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
            further_bounds (list): bounds that are used as well, see
                further_ratio_bounds.
            restriction_texts (dict): the restrictions as the user wrote them,
                see get_ratio_texts.

        Args:
            model_to_decorate (MultiplierModelBase): multiplier model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
            further_bounds (list, optional): bounds that are used as well, see
                further_ratio_bounds. Defaults to none.
            restriction_texts (dict, optional): the restrictions as the user
                wrote them, for messages, see get_ratio_texts.
    '''
    def __init__(self, model_to_decorate, bounds, further_bounds=(),
                 restriction_texts=None):
        self._model_to_decorate = model_to_decorate
        self.bounds = bounds
        self.further_bounds = further_bounds
        self.restriction_texts = restriction_texts or dict()
        # (constraint name, category in numerator, its variable and
        # coefficient, category in denominator, its variable and coefficient)
        # of each restriction
        self._restrictions = []

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model
        self._restrictions = []
        restrictions = get_ratio_coefficients(
            self.input_data.scales,
            [*self.bounds.items(), *self.further_bounds],
            self.restriction_texts)
        # constraints are named by number, as in
        # MultiplierModelWithWeigthRestrictionsBase
        for count, ((category_in_nom, category_in_denom),
                    (lower, upper)) in enumerate(restrictions):

            variable_in_nom = self._model_to_decorate._input_variables.get(
                category_in_nom, None)
            if variable_in_nom is None:
                variable_in_nom = self._model_to_decorate._output_variables[
                    category_in_nom]

            variable_in_denom = self._model_to_decorate._input_variables.get(
                category_in_denom, None)
            if variable_in_denom is None:
                variable_in_denom = self._model_to_decorate._output_variables[
                    category_in_denom]

            if lower is not None:
                multiplier, lower_bound = lower
                name = 'Price_ratio_lower_bound_constraint_{0}'.format(count)
                self.lp_model += (multiplier * variable_in_nom >=
                                  variable_in_denom * lower_bound, name)
                self._restrictions.append(
                    (name, category_in_nom, variable_in_nom, multiplier,
                     category_in_denom, variable_in_denom, -lower_bound))
            if upper is not None:
                multiplier, upper_bound = upper
                name = 'Price_ratio_upper_bound_constraint_{0}'.format(count)
                self.lp_model += (multiplier * variable_in_nom <=
                                  variable_in_denom * upper_bound, name)
                self._restrictions.append(
                    (name, category_in_nom, variable_in_nom, multiplier,
                     category_in_denom, variable_in_denom, -upper_bound))

    def _update_lp(self, dmu_code):
        ''' Updates existing linear program with coefficients corresponding
            to a given DMU. A restriction on a category that the DMU has no
            value for is relaxed (see is_restriction_relaxed): its
            coefficients become 0.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._update_lp(dmu_code)
        if not self.input_data.missing_values:
            return  # no restriction is ever relaxed
        for (name, category_in_nom, variable_in_nom, nom_coefficient,
             category_in_denom, variable_in_denom,
             denom_coefficient) in self._restrictions:
            relaxed = is_restriction_relaxed(
                self.input_data, dmu_code,
                [category_in_nom, category_in_denom])
            constraint = get_constraint(self.lp_model, name)
            set_constraint_coefficient(constraint, variable_in_nom,
                                       0 if relaxed else nom_coefficient)
            set_constraint_coefficient(constraint, variable_in_denom,
                                       0 if relaxed else denom_coefficient)

    def _create_solution(self):
        ''' Creates solution object.

            Returns:
                Solution: allocated solution.
        '''
        return self._model_to_decorate._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        self._model_to_decorate._fill_solution(dmu_code, model_solution)

    def _get_efficiency_score(self, lambda_variable, obj_value=None):
        ''' Returns efficiency score based on a given lambda variable.

            Args:
                lambda_variable (double): value of the lambda variable.
                obj_value (double, optional): objective value to use
                    instead of the value of the objective function.

            Returns:
                double: efficiency spyDEA.core.
        '''
        return self._model_to_decorate._get_efficiency_score(
            lambda_variable, obj_value)
