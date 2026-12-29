''' This module contains the class responsible for implementing a
    two-phase model.
'''
import pulp

from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.utils.dea_utils import ZERO_TOLERANCE
from pyDEA.core.utils.dea_utils import solve_lp
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE_OR_UNBOUNDED,
                                      LP_STATUS_OPTIMAL, LP_STATUS_UNBOUNDED,
                                      add_to_constraint, get_constraint)

# relative tolerance used to fix the phase-1 objective variable in phase 2
PHASE_ONE_OBJECTIVE_TOLERANCE = 1e-7

# smallest objective coefficient of a slack in phase 2, as a share of the
# largest. HiGHS fails on some LPs with coefficients of about 1e8 or more, and
# takes a gain of up to 1e-7 as 0, so the smallest coefficient is made 1 and
# this keeps the largest at 2**20 or less
SMALLEST_SLACK_SHARE = 2.0 ** -20

# written on the Targets sheet for each DMU it applies to
UNBOUNDED_SECOND_PHASE_NOTE = (
    'The second phase has no solution, because a slack can grow without '
    'limit. A price ratio restriction can cause this, for example if a bound '
    'of 0 gives a category a weight of 0. The scores of the first phase are '
    'not affected.')


class MaximizeSlacksModel(EnvelopmentModelBase):
    ''' Implements a two-phase model.

        Attributes:
            strongly_disposal_input_categories (set of str): set
                of strongly disposal, discretionary input categories:
                the inputs whose slacks phase 2 maximises.
            strongly_disposal_output_categories (set of str): set
                of strongly disposal, discretionary output categories:
                the outputs whose slacks phase 2 maximises.
            model (EnvelopmentModelBase): envelopment model used in
                two-phase model.
            second_solution (Solution): solution obtained after second
                phase.
            has_price_ratios (bool): True if the model has price ratio
                restrictions.

        Args:
            model (EnvelopmentModelBase): envelopment model.
            weakly_disposable_categories (set of str, optional): set
                of weakly disposal categories. Defaults to None.
            non_discretionary_categories (set of str, optional): set
                of non-discretionary categories. Defaults to None.
            has_price_ratios (bool, optional): True if the model has price
                ratio restrictions. Defaults to False.

        Note:
            As in Banker & Morey (1986) and Cooper, Seiford & Tone, the
            slacks of non-discretionary categories are not maximised: their
            constraints keep the inequality of phase 1, so their slack has
            objective weight 0. It is still reported, as the difference
            between target and original value on the Targets sheet.
    '''
    def __init__(self, model, weakly_disposable_categories=None,
                 non_discretionary_categories=None,
                 has_price_ratios=False):
        excluded = set(weakly_disposable_categories or ()).union(
            non_discretionary_categories or ())
        input_categories = model.input_data.input_categories
        self.strongly_disposal_input_categories = input_categories.difference(
            excluded)
        output_categories = model.input_data.output_categories
        self.strongly_disposal_output_categories = output_categories.difference(
            excluded)
        self.model = model
        self.second_solution = None
        self.has_price_ratios = has_price_ratios

    def __getattr__(self, name):
        return getattr(self.model, name)

    def run_for_one_DMU(self, dmu_code, model_solution):
        ''' Solves phase 1 for a given DMU, then phase 2: with the phase-1
            objective variable (theta or phi) fixed, maximises the sum of
            slacks of all strongly disposable, discretionary categories.

            Phase 2 is built from a copy of the phase-1 LP after it has
            been updated for this DMU, so every decorator (VRS, weight
            restrictions, super efficiency) is already applied to it.
            The second solution gets the phase-1 efficiency score and duals,
            and the phase-2 LP status and lambda variables.

            Note:
                With price ratio restrictions (absolute and virtual weight
                restrictions are refused), their extra variables stay in the
                copied constraints. Phase 2 can then be unbounded, and the DMU
                gets a note that says so.
        '''
        self.model.run_for_one_DMU(dmu_code, model_solution)
        assert self.second_solution is not None
        # super efficiency with a single DMU solves no LP, so there is
        # nothing to copy from the LP and no phase 2 to solve
        solved_without_lp = getattr(self.model, 'is_solved_without_lp', None)
        if solved_without_lp is not None and solved_without_lp():
            self.model._fill_solution_one_dmu(dmu_code, self.second_solution)
            return
        # copies phase-1 status, efficiency, lambdas and duals (including
        # those added by decorators) into the second solution
        self.model._fill_solution(dmu_code, self.second_solution)
        # the status in the solution, not in the LP: an optimal phase-1 LP
        # with a negative score has no score to fix in phase 2
        if self.second_solution.lp_status[dmu_code] != LP_STATUS_OPTIMAL:
            return

        lp_phase_two, phase_two_variables = self._create_phase_two_lp(
            dmu_code)
        lp_status = solve_lp(lp_phase_two)
        self.second_solution.add_lp_status(dmu_code, lp_status)
        if lp_status == LP_STATUS_OPTIMAL:
            lambda_variables = dict()
            for dmu in self.input_data.DMU_codes:
                var = self.model._variables.get(dmu, None)
                if var is None:
                    continue
                # the copy has its own variables, which hold the phase-2
                # values; the phase-1 variables still hold phase-1 values.
                # Names identify the copies.
                var = phase_two_variables.get(var.name, None)
                if (var is not None and var.varValue is not None and
                        abs(var.varValue) > ZERO_TOLERANCE):
                    lambda_variables[dmu] = var.varValue
            self.second_solution.add_lambda_variables(dmu_code,
                                                      lambda_variables)
        elif self.has_price_ratios and lp_status in (
                LP_STATUS_UNBOUNDED, LP_STATUS_INFEASIBLE_OR_UNBOUNDED):
            # the solution of phase 1 is feasible in phase 2. A DMU with
            # outputs but no inputs can be the cause too
            self.second_solution.add_numerical_warning(
                dmu_code, UNBOUNDED_SECOND_PHASE_NOTE)

    def _create_phase_two_lp(self, dmu_code):
        ''' Creates the phase-2 LP from the phase-1 LP that has just been
            solved for the current DMU. The slack of a category that the
            DMU has no value for (a dummy value stands for it, see
            InputData.is_missing) is not maximised: it has no meaning (see
            models.missing_inputs). Each slack counts as many times as the
            scale of its category, so that the sum of slacks in the user's
            units is maximised (see data_scales). Where scales are more than
            about a million times apart, slacks in the smallest ones count
            more (see SMALLEST_SLACK_SHARE).

            Args:
                dmu_code (str): code of the current DMU.

            Returns:
                tuple of (pulp.LpProblem, dict of str to pulp.LpVariable):
                    phase-2 LP, and its variables by name.
        '''
        lp_phase_two = self.model.lp_model.deepcopy()
        variables = lp_phase_two.variablesDict()
        input_slacks = lp_phase_two.add_variable_dicts(
            'input_slack', self.strongly_disposal_input_categories,
            0, None, pulp.LpContinuous)
        output_slacks = lp_phase_two.add_variable_dicts(
            'output_slack', self.strongly_disposal_output_categories,
            0, None, pulp.LpContinuous)
        lp_phase_two.sense = pulp.LpMaximize
        # the scale of a missing category must not change the other shares
        scales = {category: self.input_data.scales.of(category)
                  for category in [*input_slacks, *output_slacks]
                  if not self.input_data.is_missing(dmu_code, category)}
        largest = max(scales.values(), default=1)
        shares = {category: max(scale / largest, SMALLEST_SLACK_SHARE)
                  for category, scale in scales.items()}
        smallest = min(shares.values(), default=1)
        lp_phase_two.objective = pulp.lpSum(
            [shares[category] / smallest * slack
             for category, slack in
             list(input_slacks.items()) + list(output_slacks.items())
             if category in shares])

        # constraints of both inputs and outputs have the form expr >= 0,
        # the slack is the surplus: expr - slack = 0
        for category, slack in list(input_slacks.items()) + list(
                output_slacks.items()):
            constraint = get_constraint(lp_phase_two,
                                        self.model._constraints[category])
            add_to_constraint(constraint, -slack)
            constraint.sense = pulp.LpConstraintEQ

        # Fix the efficiency score (or its inverse) at its phase-1 value.
        # The phase-1 value is only accurate to the solver's tolerances (and
        # CBC, used before HiGHS, reported 8 significant digits, e.g. 11/9
        # as 1.2222222), so fixing it exactly can make phase 2 infeasible; a
        # narrow band around it is allowed instead.
        obj_var = self.model._variables['obj_var']
        obj_value = obj_var.varValue
        band = PHASE_ONE_OBJECTIVE_TOLERANCE * max(1.0, abs(obj_value))
        obj_var_phase_two = variables[obj_var.name]
        lp_phase_two += (obj_var_phase_two >= obj_value - band,
                         'phase_one_objective_lower')
        lp_phase_two += (obj_var_phase_two <= obj_value + band,
                         'phase_one_objective_upper')
        return lp_phase_two, variables

    # we need to explicitly redirect all calls to model since this class
    # inherits from EnvelopmentModelBase and all methods are defined there.
    # Some of them might be redefined by children classes. To ensure children
    # redefined methods are called, we have to explicitly redirect calls to
    # stored model.
    def _create_lp(self):
        ''' See base class.
        '''
        self.model._create_lp()

    def _update_lp(self, dmu_code):
        ''' See base class.
        '''
        self.model._update_lp(dmu_code)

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

    def _fill_solution(self, dmu_code, model_solution):
        ''' See base class.
        '''
        self.model._fill_solution(dmu_code, model_solution)

    def _create_solution(self):
        ''' See base class.
        '''
        self.second_solution = self.model._create_solution()
        return self.model._create_solution()
