''' This module contains functions that check the solution of a multiplier
    model LP returned by the solver and, if necessary, select another,
    numerically well-behaved optimal solution.

    Why this is needed: the optimal face of a multiplier model can be
    unbounded along directions that involve free variables (the VRS
    intercept, weights of weakly disposable categories) or weights of
    categories that are zero for the DMU under consideration. A simplex
    solver may then return a vertex with very large weights (CBC, used
    before HiGHS, returned weights of about 1e10). At such magnitudes the
    weights lose their precision: they no longer satisfy the constraints
    or reproduce the optimal objective value within the tolerances below.

    The functions below detect such solutions (check_primal), compute a
    certified optimal objective value from the dual solution
    (certified_dual_bound) and select, among all optimal solutions, one with
    the smallest scaled sum of absolute weights (select_bounded_solution).
    Every point of the optimal face is a valid set of DEA multipliers, so
    this selection does not change efficiency scores; the choice of the
    particular optimal point is arbitrary.

    A second problem has the same symptoms: with badly scaled data, a
    solver that checks feasibility on its internally scaled problem may
    return a slightly infeasible point and a non-optimal dual solution as
    optimal (CBC did this on tests/dataFromDEAbook_page181.xlsx and
    tests/Book1.xlsx). Then the objective value itself is wrong. Before the
    selection above, such LPs are solved again with stricter solver
    options (STRICT_SOLVER_OPTIONS, MultiplierModelBase.
    _resolve_if_inaccurate), using is_solution_consistent, save_solution
    and restore_solution.
'''
import pulp

from pyDEA.core.utils.dea_utils import solve_lp
from pyDEA.core.utils.lp_utils import (LP_STATUS_OPTIMAL, finite_bound,
                                      list_constraints)

# relative tolerance for objective gap and constraint violations
FEASIBILITY_TOLERANCE = 1e-5
# maximum allowed ratio between the sum of absolute terms of a row and its
# value: the absolute error of a recomputed row grows with this ratio times
# the relative precision of the reported values (about 1e-8 for CBC's text
# output, which this limit was set for; HiGHS reports doubles)
MAX_CANCELLATION_RATIO = 1e6
# relative tolerance used when checking signs of dual values
DUAL_SIGN_TOLERANCE = 1e-6
# relative tolerances of the objective bound in the second stage
SECOND_STAGE_TOLERANCES = (1e-9, 1e-7, 1e-5)
# HiGHS options tried, in this order, when a solution fails the checks
# below (see MultiplierModelBase._resolve_if_inaccurate). The simplex method
# checks feasibility on the scaled (and presolved) problem with absolute
# tolerances of 1e-7. With data of very different magnitudes, a point that
# passes there may violate the original constraints, and its dual solution
# may not be optimal. Each set adds to the previous one: feasibility
# tolerances of 1e-10, then presolve off, then scaling off.
_STRICT_TOLERANCES = {'primal_feasibility_tolerance': 1e-10,
                      'dual_feasibility_tolerance': 1e-10}
STRICT_SOLVER_OPTIONS = (
    _STRICT_TOLERANCES,
    dict(_STRICT_TOLERANCES, presolve='off'),
    dict(_STRICT_TOLERANCES, presolve='off', simplex_scale_strategy=0),
)


def _sense_sign(lp_model):
    ''' Returns 1 for minimisation problems and -1 for maximisation problems.
    '''
    return 1 if lp_model.sense == pulp.LpMinimize else -1


def certified_dual_bound(lp_model):
    ''' Computes the optimal objective value of a solved LP from its dual
        solution and checks that the dual solution is feasible, which makes
        the computed value a bound on the optimal objective value (weak
        duality). Reduced costs are recomputed from the dual values instead
        of being taken from the solver.

        Args:
            lp_model (pulp.LpProblem): solved linear program.

        Returns:
            tuple of (double, double, bool): dual objective value, the sum of
                absolute values of its terms (at least 1, used for scaling
                tolerances), and True if the dual solution passed all checks.
    '''
    sign = _sense_sign(lp_model)
    constraints = list_constraints(lp_model)
    max_pi = 1.0
    for constraint in constraints:
        if constraint.pi is not None:
            max_pi = max(max_pi, abs(constraint.pi))
    sign_tolerance = DUAL_SIGN_TOLERANCE * max_pi

    is_ok = True
    terms = []
    column_sums = dict()
    column_abs_sums = dict()
    for constraint in constraints:
        pi = constraint.pi or 0
        if (constraint.sense == pulp.LpConstraintLE and
                sign * pi > sign_tolerance):
            is_ok = False
        if (constraint.sense == pulp.LpConstraintGE and
                sign * pi < -sign_tolerance):
            is_ok = False
        terms.append(pi * (-constraint.constant))
        for var, coeff in constraint.items():
            column_sums[var] = column_sums.get(var, 0) + pi * coeff
            column_abs_sums[var] = (column_abs_sums.get(var, 0) +
                                    abs(pi * coeff))

    objective = lp_model.objective
    variables = set(column_sums.keys()) | set(objective.keys())
    for var in variables:
        cost = objective.get(var, 0)
        reduced_cost = cost - column_sums.get(var, 0)
        # dual values are reported with limited precision, so the error of
        # a recomputed reduced cost grows with the size of its terms
        cost_tolerance = DUAL_SIGN_TOLERANCE * max(
            1.0, abs(cost) + column_abs_sums.get(var, 0))
        signed_cost = sign * reduced_cost
        low_bound = finite_bound(var.lowBound)
        up_bound = finite_bound(var.upBound)
        if low_bound is not None and up_bound is not None:
            bound = low_bound if signed_cost >= 0 else up_bound
        elif low_bound is not None:
            if signed_cost < -cost_tolerance:
                is_ok = False
            bound = low_bound
        elif up_bound is not None:
            if signed_cost > cost_tolerance:
                is_ok = False
            bound = up_bound
        else:
            if abs(reduced_cost) > cost_tolerance:
                is_ok = False
            bound = 0
        terms.append(reduced_cost * bound)

    z_star = sum(terms) + objective.constant
    scale = max(1.0, sum(abs(term) for term in terms))
    return z_star, scale, is_ok


def check_primal(lp_model, z_star=None):
    ''' Checks the variable values of a solved LP: feasibility of all
        constraints and bounds, agreement of the objective value with a given
        reference value, and absence of large cancellations, which indicate
        that the values reported by the solver have lost their precision.

        Args:
            lp_model (pulp.LpProblem): solved linear program.
            z_star (double, optional): reference optimal objective value.
                If None, the objective value is not compared.

        Returns:
            tuple of (bool, dict): True if all checks passed, and a dictionary
                with the objective value recomputed from the variable values
                ('objective'), its relative gap to z_star ('gap'), the worst
                relative violation ('violation') and the worst cancellation
                ratio ('cancellation').
    '''
    info = dict(objective=None, gap=0.0, violation=0.0, cancellation=0.0)
    lp_objective = lp_model.objective
    constraints = list_constraints(lp_model)
    variables = set(lp_objective.keys())
    for constraint in constraints:
        variables.update(constraint.keys())
    if any(var.varValue is None for var in variables):
        return False, info

    worst_violation = 0.0
    worst_cancellation = 0.0
    for constraint in constraints:
        activity = sum(coeff * var.varValue
                       for var, coeff in constraint.items())
        abs_terms = sum(abs(coeff * var.varValue)
                        for var, coeff in constraint.items())
        rhs = -constraint.constant
        residual = activity - rhs
        if constraint.sense == pulp.LpConstraintLE:
            violation = max(0.0, residual)
        elif constraint.sense == pulp.LpConstraintGE:
            violation = max(0.0, -residual)
        else:
            violation = abs(residual)
        worst_violation = max(worst_violation,
                              violation / max(1.0, abs(rhs)))
        worst_cancellation = max(worst_cancellation, abs_terms / max(
            1.0, abs(activity), abs(rhs)))

    # a bound violation changes every row that contains the variable by the
    # violation times the coefficient, so it is scaled by the largest
    # coefficient of the variable (e.g. a weight of -4e-7 of an input of
    # order 300 changes the normalisation constraint by about 1e-4)
    column_scales = dict()
    for expression in [lp_objective] + constraints:
        for var, coeff in expression.items():
            column_scales[var] = max(column_scales.get(var, 1.0), abs(coeff))
    for var in variables:
        low_bound = finite_bound(var.lowBound)
        up_bound = finite_bound(var.upBound)
        column_scale = column_scales.get(var, 1.0)
        if low_bound is not None and var.varValue < low_bound:
            worst_violation = max(worst_violation, (
                low_bound - var.varValue) * column_scale /
                max(1.0, abs(low_bound)))
        if up_bound is not None and var.varValue > up_bound:
            worst_violation = max(worst_violation, (
                var.varValue - up_bound) * column_scale /
                max(1.0, abs(up_bound)))

    objective = (sum(coeff * var.varValue
                     for var, coeff in lp_objective.items()) +
                 lp_objective.constant)
    abs_objective_terms = sum(abs(coeff * var.varValue)
                              for var, coeff in lp_objective.items())
    worst_cancellation = max(worst_cancellation, abs_objective_terms /
                             max(1.0, abs(objective)))

    info['objective'] = objective
    info['violation'] = worst_violation
    info['cancellation'] = worst_cancellation
    is_ok = (worst_violation <= FEASIBILITY_TOLERANCE and
             worst_cancellation <= MAX_CANCELLATION_RATIO)
    if z_star is not None:
        info['gap'] = abs(objective - z_star) / max(1.0, abs(z_star))
        is_ok = is_ok and info['gap'] <= FEASIBILITY_TOLERANCE
    return is_ok, info


def is_solution_consistent(lp_model):
    ''' Checks a solved LP with certified_dual_bound and check_primal.

        Args:
            lp_model (pulp.LpProblem): solved linear program.

        Returns:
            bool: True if the dual solution is feasible and the variable
                values are feasible, numerically reliable and give the
                objective value of the dual solution.
    '''
    z_star, scale, dual_ok = certified_dual_bound(lp_model)
    if not dual_ok:
        return False
    is_ok, info = check_primal(lp_model, z_star)
    return is_ok


def _all_variables(lp_model):
    ''' Returns all variables of the objective and constraints of an LP.
    '''
    variables = set(lp_model.objective.keys())
    for constraint in list_constraints(lp_model):
        variables.update(constraint.keys())
    return variables


def save_solution(lp_model):
    ''' Returns the solution of a solved LP (status, variable values, reduced
        costs, dual values and slacks), so that it can be restored with
        restore_solution after the LP is solved again.

        Args:
            lp_model (pulp.LpProblem): solved linear program.

        Returns:
            tuple: saved solution.
    '''
    variables = {var: (var.varValue, var.dj)
                 for var in _all_variables(lp_model)}
    constraints = {constraint: (constraint.pi, constraint.slack)
                   for constraint in list_constraints(lp_model)}
    statuses = {name: getattr(lp_model, name) for name in
                ('status', 'sol_status', 'pydea_lp_status')
                if hasattr(lp_model, name)}
    return variables, constraints, statuses


def restore_solution(lp_model, solution):
    ''' Restores a solution saved with save_solution.

        Args:
            lp_model (pulp.LpProblem): linear program.
            solution (tuple): solution returned by save_solution for
                lp_model.
    '''
    variables, constraints, statuses = solution
    for var, (value, reduced_cost) in variables.items():
        var.varValue = value
        var.dj = reduced_cost
    for constraint, (pi, slack) in constraints.items():
        constraint.pi = pi
        constraint.slack = slack
    for name, value in statuses.items():
        setattr(lp_model, name, value)


def select_bounded_solution(lp_model, z_star, scale, variable_scales):
    ''' Among all optimal solutions of a solved LP, selects one with the
        smallest sum of scaled absolute variable values. A second LP is
        built from a copy of the given LP, with a constraint that fixes the
        objective at its optimal value z_star (within a small tolerance,
        which is increased if the second LP cannot be solved) and a new
        objective. The copy's variables are matched to the variables of the
        given LP by name, and the selected values are written into the
        variables of the given LP. If no tolerance yields a valid solution,
        the original variable values are restored.

        Args:
            lp_model (pulp.LpProblem): solved linear program.
            z_star (double): optimal objective value of lp_model.
            scale (double): scale of z_star used for the tolerance, see
                certified_dual_bound.
            variable_scales (dict of pulp.LpVariable to double): positive
                penalty of each variable of lp_model; variables not in the
                dictionary get penalty 1.

        Returns:
            bool: True if a valid solution was selected.
    '''
    variables = set(lp_model.objective.keys())
    for constraint in list_constraints(lp_model):
        variables.update(constraint.keys())
    variables = sorted(variables, key=lambda var: var.name)
    original_values = {var: var.varValue for var in variables}

    for relative_tolerance in SECOND_STAGE_TOLERANCES:
        tolerance = relative_tolerance * scale
        # the copy has its own variables, matched to lp_model's by name
        second_stage = lp_model.deepcopy()
        second_stage.name = 'Multiplier_model_weight_selection'
        copies = second_stage.variablesDict()
        objective = second_stage.objective
        if lp_model.sense == pulp.LpMinimize:
            second_stage += (objective <= z_star + tolerance,
                             'stage_two_objective')
        else:
            second_stage += (objective >= z_star - tolerance,
                             'stage_two_objective')
        second_stage.sense = pulp.LpMinimize
        penalty_terms = []
        for var in variables:
            copy = copies[var.name]
            penalty = variable_scales.get(var, 1.0)
            if penalty <= 0:
                penalty = 1.0
            low_bound = finite_bound(var.lowBound)
            if low_bound is not None and low_bound >= 0:
                penalty_terms.append(penalty * copy)
            else:
                abs_var = second_stage.add_variable(
                    'abs_value_{0}'.format(var.name), lowBound=0)
                second_stage += (abs_var - copy >= 0,
                                 'abs_pos_{0}'.format(var.name))
                second_stage += (abs_var + copy >= 0,
                                 'abs_neg_{0}'.format(var.name))
                penalty_terms.append(penalty * abs_var)
        second_stage.objective = pulp.lpSum(penalty_terms)
        if solve_lp(second_stage) == LP_STATUS_OPTIMAL:
            for var in variables:
                var.varValue = copies[var.name].varValue
            is_ok, info = check_primal(lp_model, z_star)
            if is_ok:
                return True

    for var, value in original_values.items():
        var.varValue = value
    return False
