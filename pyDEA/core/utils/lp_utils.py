''' This module contains helper functions for building and editing PuLP
    linear programs, and the LP status codes and texts used by pyDEA.

    LpProblem.objective returns a new expression every time it is read, and
    PuLP records edits of an LP so that a resolve can update the model the
    solver already holds. All edits of existing constraints and of the
    objective go through the functions below.

    Attributes:
        LP_STATUS_NOT_SOLVED, LP_STATUS_OPTIMAL, LP_STATUS_INFEASIBLE,
        LP_STATUS_UNBOUNDED, LP_STATUS_UNDEFINED (int): LP status codes,
            the same values as PuLP's status codes.
        LP_STATUS_INFEASIBLE_OR_UNBOUNDED (int): pyDEA's code for an LP
            that HiGHS proved infeasible or unbounded without saying which.
        LP_STATUS_NEGATIVE_SCORE (int): pyDEA's code for a DMU whose LP
            is optimal but has a negative optimal value, which is not an
            efficiency score (see Solution.add_efficiency_score_if_valid).
'''
import math

LP_STATUS_NOT_SOLVED = 0
LP_STATUS_OPTIMAL = 1
LP_STATUS_INFEASIBLE = -1
LP_STATUS_UNBOUNDED = -2
LP_STATUS_UNDEFINED = -3
# pyDEA's own code, not a PuLP status: HiGHS proved that the LP is
# infeasible or unbounded, but not which (PuLP reports this as undefined)
LP_STATUS_INFEASIBLE_OR_UNBOUNDED = -100
# pyDEA's own code, not a PuLP status: the LP is optimal, but its optimal
# value is negative. This happens only under VRS with weight restrictions
# that allow free production (Podinovski and Bouzdine-Chameeva, 2013)
LP_STATUS_NEGATIVE_SCORE = -101

# texts shown to the user (solution files and GUI). Codes -4 to -12 are
# PuLP 4's statuses for a solver that stopped early; they can only occur
# with solver limits, which pyDEA does not set.
_LP_STATUS_TEXT = {
    LP_STATUS_NOT_SOLVED: 'Not Solved',
    LP_STATUS_OPTIMAL: 'Optimal',
    LP_STATUS_INFEASIBLE: 'Infeasible',
    LP_STATUS_UNBOUNDED: 'Unbounded',
    LP_STATUS_UNDEFINED: 'Not solved: solver error',
    LP_STATUS_INFEASIBLE_OR_UNBOUNDED: 'Infeasible or unbounded',
    LP_STATUS_NEGATIVE_SCORE: 'No valid score: weight restrictions are '
                              'inconsistent with the data',
    -4: 'Not solved: time limit reached',
    -5: 'Not solved: memory limit reached',
    -6: 'Not solved: node limit reached',
    -7: 'Not solved: gap limit reached',
    -8: 'Not solved: iteration limit reached',
    -9: 'Not solved: solution limit reached',
    -10: 'Not solved: interrupted',
    -11: 'Not solved: stopped',
    -12: 'Not solved: numerical error',
}


def lp_status_text(lp_status):
    ''' Returns the text displayed to the user for a given LP status code.

        Args:
            lp_status (int): LP status code.

        Returns:
            str: status text.
    '''
    lp_status = int(lp_status)
    return _LP_STATUS_TEXT.get(lp_status,
                               'Unknown status {0}'.format(lp_status))


# characters that PuLP replaces by '_' in variable names
_ILLEGAL_NAME_CHARS = str.maketrans('-+[] ->/', '________')


def in_name_order(indices):
    ''' Sorts indices of variables created with LpProblem.add_variable_dicts
        in the order of the variable names PuLP generates for them.

        PuLP passes variables to the solver in the order they were created
        (PuLP 3 sorted them by name). The order can decide which of several
        optimal solutions the solver returns, so pyDEA creates variables in
        name order.

        Args:
            indices (iterable of str): indices, e.g. category names.

        Returns:
            list of str: sorted indices.
    '''
    return sorted(indices, key=lambda index: str(index).translate(
        _ILLEGAL_NAME_CHARS))


def list_constraints(lp_model):
    ''' Returns a list of all constraints of a given LP.

        Args:
            lp_model (pulp.LpProblem): linear program.

        Returns:
            list of pulp.LpConstraint: constraints.
    '''
    return list(lp_model.constraints())


def get_constraint(lp_model, name):
    ''' Returns the constraint of a given LP with a given name.

        Args:
            lp_model (pulp.LpProblem): linear program.
            name (str): constraint name.

        Returns:
            pulp.LpConstraint: constraint.

        Raises:
            KeyError: if there is no constraint with this name.
    '''
    constraint = lp_model.get_constraint_by_name(name)
    if constraint is None:
        raise KeyError(name)
    return constraint


def set_constraint_coefficient(constraint, variable, value):
    ''' Sets the coefficient of a given variable in a constraint that is
        already part of an LP.

        Args:
            constraint (pulp.LpConstraint): constraint.
            variable (pulp.LpVariable): variable.
            value (double): new coefficient.
    '''
    constraint[variable] = value


def get_constraint_coefficient(constraint, variable):
    ''' Returns the coefficient of a given variable in a constraint that is
        already part of an LP. LpConstraint.get finds a variable by its
        name, which two variables can share, because PuLP replaces some
        characters of a name, such as spaces, by an underscore.

        Args:
            constraint (pulp.LpConstraint): constraint.
            variable (pulp.LpVariable): variable.

        Returns:
            double: coefficient, 0 if the variable is not in the constraint.
    '''
    for constraint_variable, value in constraint.items():
        if constraint_variable.id == variable.id:
            return value
    return 0


def set_constraint_rhs(constraint, value):
    ''' Sets the right-hand side of a constraint that is already part of
        an LP.

        Args:
            constraint (pulp.LpConstraint): constraint.
            value (double): new right-hand side.
    '''
    constraint.changeRHS(value)


def add_to_constraint(constraint, expression):
    ''' Adds a given expression (e.g. coefficient * variable) to the left-hand
        side of a constraint that is already part of an LP.

        Args:
            constraint (pulp.LpConstraint): constraint.
            expression (pulp.LpAffineExpression or pulp.LpVariable):
                expression without a constant term.
    '''
    constraint.addInPlace(expression)


def remove_from_constraint(constraint, variable):
    ''' Removes a given variable from a constraint that is already part
        of an LP.

        Args:
            constraint (pulp.LpConstraint): constraint.
            variable (pulp.LpVariable): variable.
    '''
    del constraint[variable]


def set_expression_coefficient(expression, variable, value):
    ''' Sets the coefficient of a given variable in an expression (such
        as an LP's objective) exactly.

        PuLP 4's LpAffineExpression.__setitem__ does not replace the
        coefficient: it adds the difference between the new and the old
        value. In floating point, old + (new - old) can differ from new, and
        after a very large old value (for example -1e20) a small new value
        (-1/3) is lost entirely and becomes 0. Setting the coefficient to 0
        first makes the second step exact, because old - old is exactly 0.

        Args:
            expression (pulp.LpAffineExpression): expression to change.
            variable (pulp.LpVariable): variable.
            value (double): new coefficient, a finite number.

        Raises:
            ValueError: if value is infinite or NaN; once stored, such a
                coefficient could not be changed again (inf - inf is NaN).
    '''
    if not math.isfinite(value):
        raise ValueError('Cannot set the coefficient of {0} to {1}'.format(
            variable.name, value))
    expression[variable] = 0
    expression[variable] = value


def set_objective_coefficient(lp_model, variable, value):
    ''' Sets the coefficient of a given variable in the objective function
        of an LP exactly (see set_expression_coefficient).
        LpProblem.objective returns a copy, so the changed expression is
        assigned back.

        Args:
            lp_model (pulp.LpProblem): linear program.
            variable (pulp.LpVariable): variable.
            value (double): new coefficient.
    '''
    objective = lp_model.objective
    set_expression_coefficient(objective, variable, value)
    lp_model.objective = objective


def finite_bound(bound):
    ''' Returns a given variable bound, or None if the variable has no such
        bound (PuLP uses infinity for a missing bound; None is also
        accepted).

        Args:
            bound (double or None): lowBound or upBound of a variable.

        Returns:
            double or None: the bound if it is finite, otherwise None.
    '''
    if bound is None or not math.isfinite(bound):
        return None
    return bound
