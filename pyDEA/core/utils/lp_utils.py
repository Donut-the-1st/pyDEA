''' This module contains helper functions for building and editing PuLP
    linear programs, and the LP status codes and texts used by pyDEA.

    PuLP 3 and PuLP 4 differ in how an existing constraint or the objective
    is edited: in PuLP 3 the terms of a constraint live in constraint.expr,
    in PuLP 4 they are edited on the constraint itself, and LpProblem.objective
    returns a new expression every time it is read. All edits of existing
    constraints and of the objective go through the functions below.

    Attributes:
        LP_STATUS_NOT_SOLVED, LP_STATUS_OPTIMAL, LP_STATUS_INFEASIBLE,
        LP_STATUS_UNBOUNDED, LP_STATUS_UNDEFINED (int): LP status codes,
            the same values as PuLP's status codes.
'''
import math

import pulp

LP_STATUS_NOT_SOLVED = 0
LP_STATUS_OPTIMAL = 1
LP_STATUS_INFEASIBLE = -1
LP_STATUS_UNBOUNDED = -2
LP_STATUS_UNDEFINED = -3

# texts shown to the user (solution files and GUI)
_LP_STATUS_TEXT = {
    LP_STATUS_NOT_SOLVED: 'Not Solved',
    LP_STATUS_OPTIMAL: 'Optimal',
    LP_STATUS_INFEASIBLE: 'Infeasible',
    LP_STATUS_UNBOUNDED: 'Unbounded',
    LP_STATUS_UNDEFINED: 'Undefined',
}


def lp_status_text(lp_status):
    ''' Returns the text displayed to the user for a given LP status code.

        Args:
            lp_status (int): LP status code.

        Returns:
            str: status text.
    '''
    lp_status = int(lp_status)
    text = _LP_STATUS_TEXT.get(lp_status)
    if text is None:
        # status codes that only newer PuLP versions return (e.g. time limit)
        status_enum = getattr(pulp, 'LpSolveStatus', None)
        try:
            text = status_enum(lp_status).name
        except (TypeError, ValueError):
            text = 'Unknown status {0}'.format(lp_status)
    return text


# characters that PuLP replaces by '_' in variable names
_ILLEGAL_NAME_CHARS = str.maketrans('-+[] ->/', '________')


def in_name_order(indices):
    ''' Sorts indices of variables created with LpProblem.add_variable_dicts
        in the order of the variable names PuLP generates for them.

        PuLP 4 passes variables to the solver in the order they were created,
        PuLP 3 sorted by name. The order can decide which of several optimal
        solutions the solver returns, so pyDEA creates variables in name
        order to get the same solutions with both versions.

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
    expr = getattr(constraint, 'expr', None)
    if expr is not None:  # PuLP 3
        expr[variable] = value
    else:
        constraint[variable] = value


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
    expr = getattr(constraint, 'expr', None)
    if expr is not None:  # PuLP 3
        if variable in expr:
            del expr[variable]
    else:
        del constraint[variable]


def set_objective_coefficient(lp_model, variable, value):
    ''' Sets the coefficient of a given variable in the objective function
        of an LP. In PuLP 4, LpProblem.objective returns a copy, so the
        changed expression is assigned back.

        Args:
            lp_model (pulp.LpProblem): linear program.
            variable (pulp.LpVariable): variable.
            value (double): new coefficient.
    '''
    objective = lp_model.objective
    objective[variable] = value
    lp_model.objective = objective


def finite_bound(bound):
    ''' Returns a given variable bound, or None if the variable has no such
        bound. PuLP 3 uses None for a missing bound, PuLP 4 uses infinity.

        Args:
            bound (double or None): lowBound or upBound of a variable.

        Returns:
            double or None: the bound if it is finite, otherwise None.
    '''
    if bound is None or not math.isfinite(bound):
        return None
    return bound
