''' Tests for the LP solver used by pyDEA (get_lp_solver, solve_lp) and for
    the LP helper functions in pyDEA.core.utils.lp_utils.
'''
import math
import os
import sys

import pulp
import pytest

from pyDEA.core.utils import dea_utils
from pyDEA.core.utils.lp_utils import (
    LP_STATUS_INFEASIBLE, LP_STATUS_NOT_SOLVED, LP_STATUS_OPTIMAL,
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
    # for maximisation problems, PuLP 4 returns dual values with the wrong
    # sign; get_lp_solver() must return correct ones for both senses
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

    monkeypatch.setattr(pulp.COIN_CMD, 'actualSolve', failing_solve)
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


@pytest.mark.parametrize('code, text', [
    (LP_STATUS_NOT_SOLVED, 'Not Solved'), (LP_STATUS_OPTIMAL, 'Optimal'),
    (LP_STATUS_INFEASIBLE, 'Infeasible'), (LP_STATUS_UNBOUNDED, 'Unbounded'),
    (LP_STATUS_UNDEFINED, 'Undefined')])
def test_lp_status_text(code, text):
    # these texts appear in solution files and must not change
    assert lp_status_text(code) == text


def test_lp_status_text_of_unknown_code():
    assert isinstance(lp_status_text(-99), str)


@pytest.mark.skipif(os.name != 'nt', reason='Windows only')
def test_cbc_is_started_without_console_window(monkeypatch):
    # pyDEA's GUI and the packaged exe have no console; without
    # CREATE_NO_WINDOW, Windows creates one for every LP (one per DMU)
    dea_utils.get_lp_solver()
    coin_module = sys.modules[pulp.COIN_CMD.__module__]
    shim = coin_module.subprocess
    assert isinstance(shim, dea_utils._NoConsoleSubprocess)

    creation_flags = []
    real_popen = shim._module.Popen

    def spy_popen(*args, **kwargs):
        creation_flags.append(kwargs.get('creationflags', 0))
        return real_popen(*args, **kwargs)

    monkeypatch.setattr(shim._module, 'Popen', spy_popen)
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert creation_flags
    for flags in creation_flags:
        assert flags & shim._module.CREATE_NO_WINDOW


@pytest.mark.skipif(os.name != 'nt', reason='Windows only')
def test_solver_works_if_console_cannot_be_hidden(monkeypatch):
    # if a future PuLP does not launch CBC through a module-level
    # subprocess any more, the shim is skipped instead of failing
    coin_module = sys.modules[pulp.COIN_CMD.__module__]
    monkeypatch.delattr(coin_module, 'subprocess')
    monkeypatch.setattr(dea_utils, '_lp_solver', None)
    assert dea_utils._hide_cbc_console() is False
    assert dea_utils.get_lp_solver() is not None


def test_get_lp_solver_returns_same_solver():
    assert dea_utils.get_lp_solver() is dea_utils.get_lp_solver()


def test_get_lp_solver_with_options():
    options = ('primalTolerance 1e-10',)
    solver = dea_utils.get_lp_solver(options)
    assert solver is dea_utils.get_lp_solver(list(options))
    assert solver is not dea_utils.get_lp_solver()
    assert solver.options == list(options)
    assert not dea_utils.get_lp_solver().options
    assert solver.msg is False
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    assert dea_utils.solve_lp(lp_model, options) == LP_STATUS_OPTIMAL
    assert pulp.value(lp_model.objective) == pytest.approx(10)
    for name in ('c1', 'c2'):
        assert get_constraint(lp_model, name).pi == pytest.approx(1)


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
