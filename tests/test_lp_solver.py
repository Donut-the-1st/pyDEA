''' Tests for the LP solver used by pyDEA (get_lp_solver, solve_lp) and for
    the LP helper functions in pyDEA.core.utils.lp_utils.
'''
import math

import highspy
import pulp
import pytest

from pyDEA.core.utils import dea_utils
from pyDEA.core.utils.lp_utils import (
    LP_STATUS_INFEASIBLE, LP_STATUS_INFEASIBLE_OR_UNBOUNDED,
    LP_STATUS_NOT_SOLVED, LP_STATUS_OPTIMAL,
    LP_STATUS_UNBOUNDED, LP_STATUS_UNDEFINED, add_to_constraint, finite_bound,
    get_constraint, in_name_order, lp_status_text, remove_from_constraint,
    set_constraint_coefficient, set_objective_coefficient)


def _terms(expression):
    return {var.name: coeff for var, coeff in expression.items()}


def _small_lp(sense):
    ''' max 3x + 2y s.t. x + y <= 4, 2x + y <= 6, or
        min 3x + 2y s.t. x + y >= 4, 2x + y >= 6.
        Both have the solution x = y = 2 and dual values 1 and 1.
    '''
    lp_model = pulp.LpProblem('small_lp', sense)
    x = lp_model.add_variable('x', 0)
    y = lp_model.add_variable('y', 0)
    lp_model += 3 * x + 2 * y
    if sense == pulp.LpMaximize:
        lp_model += (x + y <= 4, 'c1')
        lp_model += (2 * x + y <= 6, 'c2')
    else:
        lp_model += (x + y >= 4, 'c1')
        lp_model += (2 * x + y >= 6, 'c2')
    return lp_model, x, y


@pytest.mark.parametrize('sense', [pulp.LpMaximize, pulp.LpMinimize])
def test_dual_values_have_textbook_signs(sense):
    # get_lp_solver() must return dual values with the same sign
    # convention for both senses (PuLP issue #21)
    lp_model, x, y = _small_lp(sense)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert x.varValue == pytest.approx(2)
    assert y.varValue == pytest.approx(2)
    assert pulp.value(lp_model.objective) == pytest.approx(10)
    for name in ('c1', 'c2'):
        assert get_constraint(lp_model, name).pi == pytest.approx(1)
    # sense and objective are restored
    assert lp_model.sense == sense
    assert _terms(lp_model.objective) == {'x': 3, 'y': 2}


def test_maximisation_lp_is_restored_if_solver_fails(monkeypatch):
    def failing_solve(self, lp, **kwargs):
        raise pulp.PulpSolverError('solver failed')

    monkeypatch.setattr(pulp.HiGHS, 'actualSolve', failing_solve)
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    with pytest.raises(pulp.PulpSolverError):
        dea_utils.solve_lp(lp_model)
    assert lp_model.sense == pulp.LpMaximize
    assert _terms(lp_model.objective) == {'x': 3, 'y': 2}


def test_solve_lp_returns_and_stores_status():
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    assert dea_utils.get_lp_status(lp_model) == LP_STATUS_NOT_SOLVED
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert dea_utils.get_lp_status(lp_model) == LP_STATUS_OPTIMAL

    infeasible = pulp.LpProblem('infeasible', pulp.LpMinimize)
    z = infeasible.add_variable('z', 0)
    infeasible += z
    infeasible += (z <= -1, 'c')
    assert dea_utils.solve_lp(infeasible) == LP_STATUS_INFEASIBLE
    assert dea_utils.get_lp_status(infeasible) == LP_STATUS_INFEASIBLE


def test_infeasible_or_unbounded_status(monkeypatch):
    # PuLP reports HiGHS's "infeasible or unbounded" as undefined, like a
    # solver error; solve_lp tells them apart
    def undefined(self, lp, result=None):
        return pulp.LpSolveStatus.Undefined, False

    monkeypatch.setattr(pulp.HiGHS, 'findSolutionValues', undefined)
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_UNDEFINED
    monkeypatch.setattr(
        dea_utils, '_highs_model_status',
        lambda lp: highspy.HighsModelStatus.kUnboundedOrInfeasible)
    assert (dea_utils.solve_lp(lp_model) ==
            LP_STATUS_INFEASIBLE_OR_UNBOUNDED)
    assert (dea_utils.get_lp_status(lp_model) ==
            LP_STATUS_INFEASIBLE_OR_UNBOUNDED)


@pytest.mark.parametrize('code, text', [
    (LP_STATUS_NOT_SOLVED, 'Not Solved'), (LP_STATUS_OPTIMAL, 'Optimal'),
    (LP_STATUS_INFEASIBLE, 'Infeasible'), (LP_STATUS_UNBOUNDED, 'Unbounded'),
    (LP_STATUS_UNDEFINED, 'Not solved: solver error'),
    (LP_STATUS_INFEASIBLE_OR_UNBOUNDED, 'Infeasible or unbounded'),
    (-4, 'Not solved: time limit reached'),
    (-5, 'Not solved: memory limit reached'),
    (-6, 'Not solved: node limit reached'),
    (-7, 'Not solved: gap limit reached'),
    (-8, 'Not solved: iteration limit reached'),
    (-9, 'Not solved: solution limit reached'),
    (-10, 'Not solved: interrupted'),
    (-11, 'Not solved: stopped'),
    (-12, 'Not solved: numerical error')])
def test_lp_status_text(code, text):
    # these texts appear in solution files
    assert lp_status_text(code) == text


def test_every_pulp_status_has_text():
    for status in pulp.LpSolveStatus:
        assert not lp_status_text(status).startswith('Unknown')


def test_lp_status_text_of_unknown_code():
    assert lp_status_text(-99) == 'Unknown status -99'


def test_get_lp_solver_returns_same_solver():
    assert dea_utils.get_lp_solver() is dea_utils.get_lp_solver()
    assert dea_utils.get_lp_solver() is dea_utils.get_lp_solver({})


def test_solver_is_highs_with_fixed_options():
    solver = dea_utils.get_lp_solver()
    assert isinstance(solver, pulp.HiGHS)
    assert solver.msg is False
    assert solver.threads == dea_utils.HIGHS_THREADS
    assert solver.optionsDict['solver'] == 'simplex'
    assert solver.optionsDict['random_seed'] == 0


def test_get_lp_solver_with_options():
    options = {'primal_feasibility_tolerance': 1e-10}
    solver = dea_utils.get_lp_solver(options)
    assert solver is dea_utils.get_lp_solver(dict(options))
    assert solver is not dea_utils.get_lp_solver()
    assert solver.optionsDict['primal_feasibility_tolerance'] == 1e-10
    assert 'primal_feasibility_tolerance' not in (
        dea_utils.get_lp_solver().optionsDict)
    assert solver.msg is False
    assert solver.threads == dea_utils.HIGHS_THREADS
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    assert dea_utils.solve_lp(lp_model, options) == LP_STATUS_OPTIMAL
    assert pulp.value(lp_model.objective) == pytest.approx(10)
    for name in ('c1', 'c2'):
        assert get_constraint(lp_model, name).pi == pytest.approx(1)


def test_solves_with_different_options_in_a_row():
    # HiGHS keeps the thread count of the first solve in a process: every
    # solver must ask for the same number, or HiGHS does not solve the LP
    option_sets = [None, {'primal_feasibility_tolerance': 1e-10},
                   {'presolve': 'off'}, {'simplex_scale_strategy': 0}, None]
    for options in option_sets:
        for sense in (pulp.LpMaximize, pulp.LpMinimize):
            lp_model, x, y = _small_lp(sense)
            assert dea_utils.solve_lp(lp_model, options) == LP_STATUS_OPTIMAL
            assert pulp.value(lp_model.objective) == pytest.approx(10)


def test_unknown_solver_option_raises():
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    with pytest.raises(pulp.PulpSolverError):
        dea_utils.solve_lp(lp_model, {'no_such_option': 1})


def test_constraint_and_objective_helpers():
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    constraint = get_constraint(lp_model, 'c1')
    set_constraint_coefficient(constraint, x, 2.5)
    add_to_constraint(constraint, -3 * y)
    assert _terms(get_constraint(lp_model, 'c1')) == {'x': 2.5, 'y': -2}
    remove_from_constraint(get_constraint(lp_model, 'c1'), y)
    assert _terms(get_constraint(lp_model, 'c1')) == {'x': 2.5}
    set_objective_coefficient(lp_model, y, 7)
    assert _terms(lp_model.objective) == {'x': 3, 'y': 7}
    with pytest.raises(KeyError):
        get_constraint(lp_model, 'no_such_constraint')


def test_finite_bound():
    assert finite_bound(None) is None
    assert finite_bound(-math.inf) is None
    assert finite_bound(math.inf) is None
    assert finite_bound(0) == 0
    lp_model = pulp.LpProblem('bounds', pulp.LpMinimize)
    free = lp_model.add_variable('free', None, None)
    assert finite_bound(free.lowBound) is None
    assert finite_bound(free.upBound) is None


def test_in_name_order_matches_pulp_variable_names():
    indices = ['b', 'a b', 'a_c', 'a+a', 'A', 'dmu_10', 'dmu_9']
    lp_model = pulp.LpProblem('names', pulp.LpMinimize)
    variables = lp_model.add_variable_dicts('v', indices, 0)
    by_name = sorted(indices, key=lambda index: variables[index].name)
    assert in_name_order(indices) == by_name


# The VRS super efficiency LP of dmu_53 in dataFromDEAbook_page181.xlsx
# (input orientation), with its rows and columns in the order a string-hash
# order gave them: (output 0, output 1, input 0, input 1, VRS row) and
# (score, lambdas). It is infeasible; HiGHS 1.16.1's dual simplex reports
# "unknown" for it.
_UNKNOWN_LP_COLUMNS = [
    (101225, 97775, -3008, -20980), (100407, 46243, -3534, -25361),
    (215616, 176661, -8836, -40796), (217615, 182576, -5376, -37562),
    (167278, 98880, -4982, -33088), (193393, 136701, -4775, -39122),
    (256575, 225138, -8046, -42958), (312877, 257370, -8554, -48955),
    (227099, 165274, -6147, -45514), (321623, 203989, -8366, -55140),
    (341743, 174270, -13479, -68037), (130580, 135871, -3985, -25643),
    (168473, 133655, -4324, -26978)]


def _unknown_status_lp():
    lp_model = pulp.LpProblem('unknown_status_lp', pulp.LpMinimize)
    score = lp_model.add_variable('a_score', 0)
    lambdas = [lp_model.add_variable('lambda_{0:02d}'.format(count), 0)
               for count in range(len(_UNKNOWN_LP_COLUMNS))]
    lp_model += score
    rows = list(zip(*_UNKNOWN_LP_COLUMNS))
    lp_model += (pulp.lpDot(rows[0], lambdas) >= 487539, 'r0')
    lp_model += (pulp.lpDot(rows[1], lambdas) >= 322990, 'r1')
    lp_model += (21808 * score + pulp.lpDot(rows[2], lambdas) >= 0, 'r2')
    lp_model += (78302 * score + pulp.lpDot(rows[3], lambdas) >= 0, 'r3')
    lp_model += (pulp.lpSum(lambdas) == 1, 'r4')
    return lp_model


def test_dual_simplex_unknown_status_is_resolved_with_primal_simplex():
    # the default solver alone does not settle this LP
    lp_model = _unknown_status_lp()
    lp_model.solve(dea_utils.get_lp_solver())
    assert (dea_utils._highs_model_status(lp_model) ==
            highspy.HighsModelStatus.kUnknown)
    # solve_lp solves it again with primal simplex
    lp_model = _unknown_status_lp()
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_INFEASIBLE
    assert dea_utils.get_lp_status(lp_model) == LP_STATUS_INFEASIBLE
