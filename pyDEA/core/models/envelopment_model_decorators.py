''' This module contains classes that implement VRS envelopment model,
    envelopment model with disposable variables and with various
    kind of weight restrictions.
'''
import pulp

from pyDEA.core.utils.lp_utils import (add_to_constraint, get_constraint,
                                      set_constraint_coefficient,
                                      set_objective_coefficient)

from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.data_processing.data_scales import (get_ratio_coefficients,
                                                   scaled_bounds)
from pyDEA.core.data_processing.solution import SolutionWithVRS
from pyDEA.core.utils.dea_utils import RTS_NDRS, RTS_NIRS, RTS_VRS
from pyDEA.core.utils.dea_utils import add_virtual_restriction_warnings
from pyDEA.core.utils.dea_utils import is_restriction_relaxed


class EnvelopmentModelVRSDecorator(EnvelopmentModelBase):
    ''' This class is a concrete implementation of VRS envelopment model.
        It also implements the NIRS and NDRS models, whose constraint on
        the sum of lambda variables is an inequality.

        Attributes:
            _model_to_decorate (EnvelopmentModelBase): envelopment model.
            rts (str): VRS (sum of lambdas = 1), NIRS (sum of lambdas <= 1)
                or NDRS (sum of lambdas >= 1).

        Args:
            model_to_decorate (EnvelopmentModelBase): envelopment model
                that needs to be decorated with VRS constraint.
            rts (str, optional): VRS, NIRS or NDRS. Defaults to VRS.
    '''
    def __init__(self, model_to_decorate, rts=RTS_VRS):
        if rts not in (RTS_VRS, RTS_NIRS, RTS_NDRS):
            raise ValueError('Unexpected returns to scale <{0}>'.format(rts))
        self._model_to_decorate = model_to_decorate
        self.rts = rts

    def __getattr__(self, name):
        return getattr(self._model_to_decorate, name)

    def _create_lp(self):
        ''' Creates initial LP.
        '''
        self._model_to_decorate._create_lp()
        self.lp_model = self._model_to_decorate.lp_model
        variables = [self._model_to_decorate._variables[dmu_code] for dmu_code
                     in self.input_data.DMU_codes]
        sum_of_lambdas = pulp.lpSum(variables)
        if self.rts == RTS_NIRS:
            constraint = sum_of_lambdas <= 1
        elif self.rts == RTS_NDRS:
            constraint = sum_of_lambdas >= 1
        else:
            constraint = sum_of_lambdas == 1
        self._model_to_decorate.lp_model += (constraint, 'VRS_constraint')
        self.lp_model = self._model_to_decorate.lp_model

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
        model_solution.add_VRS_dual(
            dmu_code, get_constraint(self.lp_model, 'VRS_constraint').pi)

    def _update_lp(self, dmu_code):
        ''' Updates LP with coefficients corresponding to a given DMU.

            Args:
                dmu_code (str): DMU code.
        '''
        self._model_to_decorate._update_lp(dmu_code)

    def _add_constraints_for_outputs(self, variables, dmu_code,
                                     obj_variable):
        ''' Adds constraints for outputs to linear program.

            Args:
                variables (dict of str to pulp.LpVariable): a dictionary
                    that maps DMU codes to pulp.LpVariable, created with
                    LpProblem.add_variable_dicts.
                dmu_code (str): DMU code for which LP is being created.
                obj_variable (pulp.LpVariable): LP variable that is optimised
                    (either efficiency score or inverse of efficiency score).
        '''
        self._model_to_decorate._add_constraints_for_outputs(variables,
                                                             dmu_code,
                                                             obj_variable)

    def _add_constraints_for_inputs(self, variables,
                                    dmu_code, obj_variable):
        ''' Adds constraints for inputs to LP.

            Args:
                variables (dict of {str: pulp.LpVariable}): a dictionary that
                    maps DMU codes to pulp.LpVariable, created with
                    LpProblem.add_variable_dicts.
                dmu_code (str): DMU code for which LP is being created.
                obj_variable (pulp.LpVariable): LP variable that is optimised
                    (either efficiency score or inverse of efficiency score).
        '''
        self._model_to_decorate._add_constraints_for_inputs(variables,
                                                            dmu_code,
                                                            obj_variable)

    def _process_duals(self, dmu_code, categories, func):
        ''' Helper function that adds duals to solution using given method func.
            Helps to avoid code duplication.

            Args:
                dmu_code (str): DMU code under consideration.
                categories (list of str): list of either input or output
                    categories.
                func (function): a function that accepts DMU code, category and
                    dual variable value and adds it to solution.
        '''
        self._model_to_decorate._process_duals(dmu_code, categories, func)


class DefaultConstraintCreator(object):
    ''' This is a helper class that creates constraints for envelopment model
        with strongly disposable categories.
    '''
    def create(self, lhs, rhs, category):
        ''' By default all categories are strongly disposable.
            Hence all constraints have the form lhs >= rhs.

            Args:
                lhs (pulp.LpAffineExpression): left hand side of the constraint.
                rhs (pulp.LpAffineExpression): right hand side of the
                    constraint.
                category(str): input or output category (it is not used by
                    this class).
        '''
        return lhs >= rhs


class DisposableVarsConstraintCreator(object):
    ''' This is a helper class that creates constraints for envelopment model
        with weakly disposable categories.

        Attributes:
            weakly_disposable_categories (set of str): list of weakly
                disposable categories.

        Args:
            weakly_disposable_categories (list of str): list of weakly
                disposable categories.
    '''
    def __init__(self, weakly_disposable_categories):
        assert(weakly_disposable_categories)
        self.weakly_disposable_categories = weakly_disposable_categories

    def create(self, lhs, rhs, category):
        ''' If category is weakly disposable, returns constraint of the form
            lhs == rhs, otherwise: lhs >= rhs.

            Args:
                lhs (pulp.LpAffineExpression): left hand side of the constraint.
                rhs (pulp.LpAffineExpression): right hand side of the
                    constraint.
                category (str): input or output category.
        '''
        if category in self.weakly_disposable_categories:
            return lhs == rhs
        return lhs >= rhs


class EnvelopmentModelWithAbsoluteWeightRestrictions(EnvelopmentModelBase):
    ''' This class implements envelopment model with absolute weight
        restrictions.

        Attributes:
            model (EnvelopmentModelBase): envelopment model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
            new_vars_lb (dict of str to pulp.LpVariable): dictionary that maps
                category name to a pulp variable.
            new_vars_ub (dict of str to pulp.LpVariable): dictionary that maps
                category name to a pulp variable.

        Args:
            model_to_decorate (EnvelopmentModelBase): envelopment model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
    '''
    def __init__(self, model_to_decorate, bounds):
        self.model = model_to_decorate
        self.bounds = bounds
        # the bounds for scaled data, set for each LP
        self._model_bounds = dict()
        self.new_vars_lb = dict()
        self.new_vars_ub = dict()
        self._multiplier = None

    def __getattr__(self, name):
        return getattr(self.model, name)

    def _create_lp(self):
        ''' See base class.
        '''
        self.model._create_lp()
        self.lp_model = self.model.lp_model
        self.new_vars_lb.clear()
        self.new_vars_ub.clear()
        self._model_bounds = self._get_model_bounds()
        dmu_code = self._get_first_dmu()

        if self._concrete_model.get_orientation() == 'input': 
            self._multiplier = 1
        else:
            self._multiplier = -1

        # make objective variable unrestricted 
        self._variables['obj_var'].lowBound = None
        self._variables['obj_var'].upBound = None

        for category, (lower_bound, upper_bound) in (
                self._model_bounds.items()):
            if lower_bound is not None:
                variable = self.lp_model.add_variable(
                    '{0}_category_{1}_lb'.format(
                        self._get_var_name(), category),
                    None, 0, pulp.LpContinuous)
                self.new_vars_lb[category] = variable
                name = self.model._constraints[category]
                set_constraint_coefficient(
                    get_constraint(self.lp_model, name), variable,
                    self._get_constraint_coefficient(dmu_code, category))
                self.lp_model.objective += (self._get_objective_coefficient(
                                            dmu_code, category,
                                            lower_bound) * variable)

            if upper_bound is not None:
                variable = self.lp_model.add_variable(
                    '{0}_category_{1}_ub'.format(self._get_var_name(),
                                                 category),
                    0, None, pulp.LpContinuous)
                self.new_vars_ub[category] = variable
                name = self.model._constraints[category]
                set_constraint_coefficient(
                    get_constraint(self.lp_model, name), variable,
                    self._get_constraint_coefficient(dmu_code, category))
                self.lp_model.objective += (self._get_objective_coefficient(
                                            dmu_code, category,
                                            upper_bound) * variable)
        #if self._multiplier == -1:
            # add constraint that objective function is >= 1 for
            # output-oriented model
         #   self.lp_model += self.lp_model.objective >= 1


    def _update_lp(self, dmu_code):
        ''' See base class.
        '''
        self.model._update_lp(dmu_code)
        for category, (lower_bound, upper_bound) in (
                self._model_bounds.items()):
            name = self.model._constraints[category]
            constraint = get_constraint(self.lp_model, name)
            coefficient = self._get_constraint_coefficient(dmu_code, category)
            if lower_bound is not None:
                variable = self.new_vars_lb[category]
                set_constraint_coefficient(constraint, variable, coefficient)
                set_objective_coefficient(
                    self.lp_model, variable, self._get_objective_coefficient(
                        dmu_code, category, lower_bound))

            if upper_bound is not None:
                variable = self.new_vars_ub[category]
                set_constraint_coefficient(constraint, variable, coefficient)
                set_objective_coefficient(
                    self.lp_model, variable, self._get_objective_coefficient(
                        dmu_code, category, upper_bound))

    def _create_solution(self):
        ''' See base class.
        '''
        return self.model._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' See base class.
        '''
        self.model._fill_solution(dmu_code, model_solution)

    def _get_model_bounds(self):
        ''' Returns the bounds for scaled data (see data_scales).

            Returns:
                dict of str to tuple of double, double: bounds.
        '''
        return scaled_bounds(self.input_data.scales, self.bounds)

    def _get_multiplier(self, dmu_code, category):
        ''' Returns a multiplier used in the model objective function.

            Args:
                dmu_code (str): DMU code.
                category (str): category name.
        '''
        return self._multiplier

    def _get_objective_coefficient(self, dmu_code, category, bound):
        ''' Returns the objective coefficient of a restriction's variable:
            the bound times the multiplier, or 0 if the restriction is
            relaxed for the DMU (see _get_constraint_coefficient).

            Args:
                dmu_code (str): DMU code.
                category (str): category name.
                bound (double): bound of the restriction.

            Returns:
                double: coefficient.
        '''
        if is_restriction_relaxed(self.input_data, dmu_code, [category]):
            return 0
        return self._get_multiplier(dmu_code, category) * bound

    def _get_constraint_coefficient(self, dmu_code, category):
        ''' Returns the coefficient of the restriction's variables in the
            constraint of a given category. It is 1 for absolute weight
            restrictions: their variables are the duals of the bounds
            lower_bound <= w and w <= upper_bound on the weight w of the
            category in the multiplier form.

            It is 0 if the DMU has no value for the category (see
            is_restriction_relaxed): with no coefficients the variable has
            no effect, which relaxes the restriction.

            Args:
                dmu_code (str): DMU code.
                category (str): category name.

            Returns:
                double: coefficient.
        '''
        if is_restriction_relaxed(self.input_data, dmu_code, [category]):
            return 0
        return self._get_restriction_coefficient(dmu_code, category)

    def _get_restriction_coefficient(self, dmu_code, category):
        ''' Returns the coefficient of the restriction's variables in the
            constraint of a given category when the restriction is not
            relaxed (see _get_constraint_coefficient): 1 for absolute
            weight restrictions.

            Args:
                dmu_code (str): DMU code.
                category (str): category name.

            Returns:
                double: coefficient.
        '''
        return 1

    def _get_var_name(self):
        ''' Returns base for a variable name.

            Returns:
                str: base for a variable name.
        '''
        return 'abs'

    def _add_constraints_for_outputs(self, variables, dmu_code,
                                     obj_variable):
        ''' See base class.
        '''
        self.model._add_constraints_for_outputs(variables, dmu_code,
                                                obj_variable)

    def _add_constraints_for_inputs(self, variables,
                                    dmu_code, obj_variable):
        ''' See base class.
        '''
        self.model._add_constraints_for_inputs(variables, dmu_code,
                                               obj_variable)

    def _process_duals(self, dmu_code, categories, func):
        ''' See base class.
        '''
        self.model._process_duals(dmu_code, categories, func)


class EnvelopmentModelWithVirtualWeightRestrictions(
        EnvelopmentModelWithAbsoluteWeightRestrictions):
    ''' This class implements envelopment model with virtual weight
        restrictions.
    '''
    def _get_model_bounds(self):
        ''' See base class. Scales do not change a virtual weight.
        '''
        return self.bounds

    def _get_restriction_coefficient(self, dmu_code, category):
        ''' Returns the value of the category for a given DMU. The
            restriction's variables are the duals of the virtual weight
            bounds lower_bound <= x * w and x * w <= upper_bound of the
            multiplier form, where x is this value and w the weight of the
            category, so x is their coefficient in the category's
            constraint.

            Dividing the objective coefficients by x instead, as earlier
            versions did, is the same LP only for x > 0: it failed with a
            division by zero for x = 0 and with infinite coefficients for x
            close to 0. With x = 0 a lower bound cannot be met (the
            multiplier LP is infeasible and this LP is unbounded), and an
            upper bound has no effect, as in the multiplier form.

            Args:
                dmu_code (str): DMU code.
                category (str): category name.

            Returns:
                double: coefficient.
        '''
        return self.model.input_data.own_value(dmu_code, category)

    def _fill_solution(self, dmu_code, model_solution):
        ''' See base class. Also explains virtual weight restrictions that
            cannot be met by this DMU.
        '''
        super()._fill_solution(dmu_code, model_solution)
        add_virtual_restriction_warnings(self.model.input_data, self.bounds,
                                         dmu_code, model_solution)

    def _get_var_name(self):
        ''' Returns base for a variable name.

            Returns:
                str: base for a variable name.
        '''
        return 'virtual'


class EnvelopmentModelWithPriceRatioConstraints(EnvelopmentModelBase):
    ''' This class implements envelopment model with price ratio weight
        restrictions.

        Attributes:
            model (EnvelopmentModelBase): envelopment model.
            bounds (dict): dictionary with parsed values of constraints
                (dict of str to tuple of double, double or dict of tuple
                of str, str to tuple of double, double).
            further_bounds (list): bounds that are used as well, see
                further_ratio_bounds.
            restriction_texts (dict): the restrictions as the user wrote them,
                see get_ratio_texts.

        Args:
            model_to_decorate (EnvelopmentModelBase): envelopment model.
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
        self.model = model_to_decorate
        self.bounds = bounds
        self.further_bounds = further_bounds
        self.restriction_texts = restriction_texts or dict()
        # (variable, category in numerator, its coefficient, category in
        # denominator, its coefficient) of each restriction
        self._restriction_columns = []

    def __getattr__(self, name):
        return getattr(self.model, name)

    def _create_lp(self):
        ''' See base class.
        '''
        self.model._create_lp()
        self.lp_model = self.model.lp_model
        self._restriction_columns = []

        # make objective variable unrestricted
        self._variables['obj_var'].lowBound = None
        self._variables['obj_var'].upBound = None

        # create variables. Those of further_bounds end in a number, so that
        # each name is used once. Their values are not used, so it does not
        # matter that their coefficients can be multiplied by a number
        suffixes = [''] * len(self.bounds) + [
            '_{0}'.format(count)
            for count in range(1, len(self.further_bounds) + 1)]
        restrictions = get_ratio_coefficients(
            self.input_data.scales,
            [*self.bounds.items(), *self.further_bounds],
            self.restriction_texts)
        for (((category_in_nom, category_in_denom), (lower, upper)),
             suffix) in zip(restrictions, suffixes):
            if lower is not None:
                multiplier, lower_bound = lower
                variable = self.lp_model.add_variable(
                    'price_ratio_category_{0}_{1}_lb{2}'.format(
                        category_in_nom, category_in_denom, suffix),
                    0, None, pulp.LpContinuous)
                name = self.model._constraints[category_in_nom]
                add_to_constraint(get_constraint(self.lp_model, name),
                                  -multiplier * variable)
                name = self.model._constraints[category_in_denom]
                add_to_constraint(get_constraint(self.lp_model, name),
                                  lower_bound * variable)
                self._restriction_columns.append(
                    (variable, category_in_nom, -multiplier,
                     category_in_denom, lower_bound))

            if upper is not None:
                multiplier, upper_bound = upper
                variable = self.lp_model.add_variable(
                    'price_ratio_category_{0}_{1}_ub{2}'.format(
                        category_in_nom, category_in_denom, suffix),
                    0, None, pulp.LpContinuous)
                name = self.model._constraints[category_in_nom]
                add_to_constraint(get_constraint(self.lp_model, name),
                                  multiplier * variable)
                name = self.model._constraints[category_in_denom]
                add_to_constraint(get_constraint(self.lp_model, name),
                                  -upper_bound * variable)
                self._restriction_columns.append(
                    (variable, category_in_nom, multiplier,
                     category_in_denom, -upper_bound))

    def _create_solution(self):
        ''' See base class.
        '''
        return self.model._create_solution()

    def _fill_solution(self, dmu_code, model_solution):
        ''' See base class.
        '''
        self.model._fill_solution(dmu_code, model_solution)

    def _update_lp(self, dmu_code):
        ''' See base class. A restriction on a category that the DMU has
            no value for is relaxed (see is_restriction_relaxed): its
            variable gets no coefficients, so it has no effect.
        '''
        self.model._update_lp(dmu_code)
        if not self.input_data.missing_values:
            return  # no restriction is ever relaxed
        for (variable, category_in_nom, nom_coefficient, category_in_denom,
             denom_coefficient) in self._restriction_columns:
            relaxed = is_restriction_relaxed(
                self.input_data, dmu_code,
                [category_in_nom, category_in_denom])
            for category, coefficient in ((category_in_nom, nom_coefficient),
                                          (category_in_denom,
                                           denom_coefficient)):
                set_constraint_coefficient(
                    get_constraint(self.lp_model,
                                   self.model._constraints[category]),
                    variable, 0 if relaxed else coefficient)

    def _add_constraints_for_outputs(self, variables, dmu_code,
                                     obj_variable):
        ''' See base class.
        '''
        self.model._add_constraints_for_outputs(variables, dmu_code,
                                                obj_variable)

    def _add_constraints_for_inputs(self, variables,
                                    dmu_code, obj_variable):
        ''' See base class.
        '''
        self.model._add_constraints_for_inputs(variables, dmu_code,
                                               obj_variable)

    def _process_duals(self, dmu_code, categories, func):
        ''' See base class.
        '''
        self.model._process_duals(dmu_code, categories, func)
