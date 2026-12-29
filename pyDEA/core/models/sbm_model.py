''' This module contains the slacks-based measure (SBM) model of
    Tone (2001).

    Tone, K. (2001). A slacks-based measure of efficiency in data
    envelopment analysis. European Journal of Operational Research 130(3),
    498-509.
'''
import pulp

from pyDEA.core.data_processing.solution import SolutionWithVRS
from pyDEA.core.utils.dea_utils import (RETURNS_TO_SCALE, RTS_CRS, RTS_NDRS,
                                       RTS_NIRS)
from pyDEA.core.models.missing_inputs import MissingInputs
from pyDEA.core.models.model_base import ModelBase
from pyDEA.core.utils.dea_utils import (ZERO_TOLERANCE, get_lp_status,
                                       is_negligible_value)
from pyDEA.core.utils.lp_utils import (LP_STATUS_OPTIMAL, LP_STATUS_UNBOUNDED,
                                      get_constraint,
                                      in_name_order, set_constraint_coefficient,
                                      set_objective_coefficient)

# orientations of the SBM model
SBM_INPUT = 'input'
SBM_OUTPUT = 'output'
SBM_NON_ORIENTED = 'non'

NORMALISATION_CONSTRAINT = 'normalisation'
VRS_CONSTRAINT = 'VRS_constraint'

# values of t at or below this are taken as t = 0; it matches the default
# primal feasibility tolerance of HiGHS, so solver noise around 0 counts
T_ZERO_TOLERANCE = 1e-7


class SBMModel(ModelBase):
    ''' Implements the slacks-based measure (SBM) model in the envelopment
        form, with the Charnes-Cooper transformation, so that one linear
        program covers all three orientations::

            min  t - a * sum(S-_i / x_io)
            s.t. t + b * sum(S+_r / y_ro) = 1
                 t * x_io - sum(x_ij * L_j) - S-_i = 0      for inputs
                 sum(y_rj * L_j) - S+_r - t * y_ro = 0      for outputs
                 sum(L_j) - t = 0                           (VRS only)
                 sum(L_j) - t <= 0                          (NIRS only)
                 sum(L_j) - t >= 0                          (NDRS only)
                 t, L, S-, S+ >= 0

        The input-oriented model has b = 0 (so t = 1), the output-oriented
        model has a = 0, and the non-oriented model uses both. The weights
        a = 1/m and b = 1/s are spread over the categories that enter the
        averages of the DMU under consideration (see _average_categories).
        The efficiency score is the optimal objective value, lambda
        variables are L / t and slacks are S / t.

        Weakly disposable categories have no slack variable (their
        constraint is an equality) and do not enter the averages.
        Non-discretionary categories keep their slack variable but do not
        enter the averages.

        Duals of the input and output constraints are reported as input
        and output weights (v and u). For the non-oriented model and CRS,
        the efficiency score equals 1 - sum(v * x_o) + sum(u * y_o).

        Attributes:
            orientation (str): SBM_INPUT, SBM_OUTPUT or SBM_NON_ORIENTED.
            rts (str): returns to scale: CRS, VRS, NIRS or NDRS.
            weakly_disposable_categories (set of str): categories without
                slack variables.
            non_discretionary_categories (set of str): categories that do
                not enter the averages.
            zero_data_categories (dict of str to list of str): for the DMUs
                solved so far, maps DMU code to categories whose value is
                zero and that are therefore left out of the averages of that
                DMU.

        Args:
            input_data (InputData): object that stores all input data.
            orientation (str): SBM_INPUT, SBM_OUTPUT or SBM_NON_ORIENTED.
            rts (str): returns to scale: CRS, VRS, NIRS or NDRS.
            weakly_disposable_categories (set of str, optional): weakly
                disposable categories. Defaults to None.
            non_discretionary_categories (set of str, optional):
                non-discretionary categories. Defaults to None.
    '''
    def __init__(self, input_data, orientation, rts,
                 weakly_disposable_categories=None,
                 non_discretionary_categories=None):
        super().__init__(input_data)
        if orientation not in (SBM_INPUT, SBM_OUTPUT, SBM_NON_ORIENTED):
            raise ValueError('Unexpected SBM orientation <{0}>'.format(
                orientation))
        if rts not in RETURNS_TO_SCALE:
            raise ValueError('Unexpected returns to scale <{0}>'.format(rts))
        self.orientation = orientation
        self.rts = rts
        self.weakly_disposable_categories = set(
            weakly_disposable_categories or ())
        self.non_discretionary_categories = set(
            non_discretionary_categories or ())
        self.zero_data_categories = dict()
        self._variables = dict()
        self._slacks = dict()
        self._constraints = dict()

    def _create_solution(self):
        ''' Allocates solution object; SolutionWithVRS is used under VRS,
            NIRS and NDRS to store the dual of the constraint on the sum of
            lambda variables.

            Returns:
                Solution: created solution object.
        '''
        solution = super()._create_solution()
        if self.rts != RTS_CRS:
            solution = SolutionWithVRS(solution, self.rts)
        return solution

    def _has_slack(self, category):
        ''' Returns True if a given category gets a slack variable.
        '''
        return category not in self.weakly_disposable_categories

    def _average_categories(self, dmu_code, categories):
        ''' Returns the categories that enter the average of slack ratios
            of a given DMU: those with a slack variable that are not
            non-discretionary and whose value for this DMU is not zero or
            missing (see InputData.is_missing).
            A value so close to 0 that it acts as 0 in the LP (see
            is_negligible_value) is treated as zero: its slack ratio
            S / x_io would get a coefficient too large for the solver.

            Args:
                dmu_code (str): DMU code.
                categories (list of str): input or output categories.

            Returns:
                tuple of (list of str, list of str): categories that enter
                    the average, and categories left out because their value
                    is zero or negligible.
        '''
        averaged = []
        zero = []
        for category in categories:
            if (not self._has_slack(category) or
                    category in self.non_discretionary_categories):
                continue
            if self.input_data.is_missing(dmu_code, category):
                # a dummy value stands for a missing value (Kuosmanen
                # 2009): its slack ratio must not count, as the weight of
                # the dummy value does not count in radial models
                continue
            if is_negligible_value(self.input_data, dmu_code, category):
                zero.append(category)
            else:
                averaged.append(category)
        return averaged, zero

    def _create_lp(self):
        ''' Creates the linear program; the coefficients that depend on the
            DMU under consideration are set by _update_lp.
        '''
        self._variables.clear()
        self._slacks.clear()
        self._constraints.clear()
        self._missing_inputs = MissingInputs(self.input_data)
        self.lp_model = pulp.LpProblem('SBM_model_{0}_oriented'.format(
            self.orientation), pulp.LpMinimize)
        t_var = self.lp_model.add_variable('t', 0, None, pulp.LpContinuous)
        self._variables['t'] = t_var
        lambda_variables = self.lp_model.add_variable_dicts(
            'lambda', in_name_order(self.input_data.DMU_codes), 0, None,
            pulp.LpContinuous)
        self._variables.update(lambda_variables)
        input_slacks = self.lp_model.add_variable_dicts(
            'input_slack', in_name_order(
                [category for category in self.input_data.input_categories
                 if self._has_slack(category)]),
            0, None, pulp.LpContinuous)
        output_slacks = self.lp_model.add_variable_dicts(
            'output_slack', in_name_order(
                [category for category in self.input_data.output_categories
                 if self._has_slack(category)]),
            0, None, pulp.LpContinuous)
        self._slacks.update(input_slacks)
        self._slacks.update(output_slacks)

        # objective and normalisation coefficients of the slacks are set
        # for each DMU in _update_lp, they start at zero
        self.lp_model += (t_var + pulp.lpSum(
            0 * slack for slack in input_slacks.values()),
            'SBM_efficiency_score')
        self.lp_model += (t_var + pulp.lpSum(
            0 * slack for slack in output_slacks.values()) == 1,
            NORMALISATION_CONSTRAINT)

        for count, category in enumerate(self.input_data.input_categories):
            expression = -pulp.lpSum(
                lambda_variables[dmu] *
                self.input_data.model_value(dmu, category)
                for dmu in self.input_data.DMU_codes) + 0 * t_var
            if category in input_slacks:
                expression -= input_slacks[category]
            name = 'constraint_input_{0}'.format(count)
            self.lp_model += (expression == 0, name)
            self._constraints[category] = name

        for count, category in enumerate(self.input_data.output_categories):
            expression = pulp.lpSum(
                lambda_variables[dmu] *
                self.input_data.model_value(dmu, category)
                for dmu in self.input_data.DMU_codes) + 0 * t_var
            if category in output_slacks:
                expression -= output_slacks[category]
            name = 'constraint_output_{0}'.format(count)
            self.lp_model += (expression == 0, name)
            self._constraints[category] = name

        if self.rts != RTS_CRS:
            # lambda variables are L / t, so sum(L) - t has the sign of
            # sum(lambda) - 1
            expression = pulp.lpSum(lambda_variables[dmu] for dmu in
                                    self.input_data.DMU_codes) - t_var
            if self.rts == RTS_NIRS:
                constraint = expression <= 0
            elif self.rts == RTS_NDRS:
                constraint = expression >= 0
            else:
                constraint = expression == 0
            self.lp_model += (constraint, VRS_CONSTRAINT)

    def _update_lp(self, dmu_code):
        ''' Sets the coefficients that depend on a given DMU: the
            coefficient of t in the input and output constraints, the
            objective coefficients of input slacks and the normalisation
            coefficients of output slacks.

            Args:
                dmu_code (str): DMU code.
        '''
        t_var = self._variables['t']
        own_value = self.input_data.own_value
        for category in self.input_data.input_categories:
            constraint = get_constraint(self.lp_model,
                                        self._constraints[category])
            set_constraint_coefficient(constraint, t_var,
                                       own_value(dmu_code, category))
        for category in self.input_data.output_categories:
            constraint = get_constraint(self.lp_model,
                                        self._constraints[category])
            set_constraint_coefficient(constraint, t_var,
                                       -own_value(dmu_code, category))

        zero_categories = []
        averaged_inputs, zero = self._average_categories(
            dmu_code, self.input_data.input_categories)
        if self.orientation != SBM_OUTPUT:
            zero_categories.extend(zero)
        else:
            averaged_inputs = []
        averaged_outputs, zero = self._average_categories(
            dmu_code, self.input_data.output_categories)
        if self.orientation != SBM_INPUT:
            zero_categories.extend(zero)
        else:
            averaged_outputs = []
        if zero_categories:
            self.zero_data_categories[dmu_code] = zero_categories
        else:
            self.zero_data_categories.pop(dmu_code, None)

        for category in self.input_data.input_categories:
            slack = self._slacks.get(category)
            if slack is None:
                continue
            value = 0
            if category in averaged_inputs:
                value = -1 / (len(averaged_inputs) *
                              own_value(dmu_code, category))
            set_objective_coefficient(self.lp_model, slack, value)

        normalisation = get_constraint(self.lp_model,
                                       NORMALISATION_CONSTRAINT)
        for category in self.input_data.output_categories:
            slack = self._slacks.get(category)
            if slack is None:
                continue
            value = 0
            if category in averaged_outputs:
                value = 1 / (len(averaged_outputs) *
                             own_value(dmu_code, category))
            set_constraint_coefficient(normalisation, slack, value)
        # missing inputs coded by dummy values (see MissingInputs)
        self._missing_inputs.update_envelopment(
            self.lp_model, dmu_code, self._variables, self._constraints)

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        model_solution.orientation = self.orientation
        model_solution.model_type = 'SBM'
        lp_status = get_lp_status(self.lp_model)
        t_value = None
        if lp_status == LP_STATUS_OPTIMAL:
            t_value = self._variables['t'].varValue
            if t_value is None or t_value <= T_ZERO_TOLERANCE:
                # t = 0 is optimal only when outputs can grow without
                # bound for no inputs, for example when a DMU with zero
                # inputs and positive outputs is in the reference set
                # under CRS or NDRS: lambda variables and slacks (L / t
                # and S / t) are then unbounded and the score tends to 0
                lp_status = LP_STATUS_UNBOUNDED
                model_solution.add_numerical_warning(
                    dmu_code, 'SBM: the lambda variables and slacks of this '
                    'DMU are unbounded (t = 0); its efficiency score tends '
                    'to 0. This happens when a DMU with zero inputs and '
                    'positive outputs is in the reference set')
        model_solution.add_lp_status(dmu_code, lp_status)
        if lp_status != LP_STATUS_OPTIMAL:
            return
        lambda_variables = dict()
        for dmu in self.input_data.DMU_codes:
            var = self._variables.get(dmu, None)
            if var is None or var.varValue is None:
                continue
            # the tolerance applies to the solver's value L, not to
            # lambda = L / t: t is at most 1, so dividing first would
            # scale solver noise in L up into phantom peers
            if abs(var.varValue) > ZERO_TOLERANCE:
                lambda_variables[dmu] = var.varValue / t_value
        model_solution.add_efficiency_score(
            dmu_code, pulp.value(self.lp_model.objective))
        model_solution.add_lambda_variables(dmu_code, lambda_variables)
        # weights of scaled data are converted to the user's units (see
        # data_scales)
        scales = self.input_data.scales
        for category in self.input_data.input_categories:
            model_solution.add_input_dual(dmu_code, category, get_constraint(
                self.lp_model, self._constraints[category]).pi /
                scales.of(category))
        for category in self.input_data.output_categories:
            model_solution.add_output_dual(dmu_code, category, get_constraint(
                self.lp_model, self._constraints[category]).pi /
                scales.of(category))
        if self.rts != RTS_CRS:
            model_solution.add_VRS_dual(dmu_code, get_constraint(
                self.lp_model, VRS_CONSTRAINT).pi)
        for category in self.zero_data_categories.get(dmu_code, []):
            value = self.input_data.coefficients[dmu_code, category]
            if value == 0:
                description = 'is zero'
            else:
                description = 'is close to 0 ({0})'.format(value)
            model_solution.add_numerical_warning(
                dmu_code, 'SBM: {0} {1} and is left out of the average '
                'of slack ratios of this DMU'.format(category, description))
