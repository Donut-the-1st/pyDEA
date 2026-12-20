''' Tests of the LP helper functions in pyDEA.core.utils.lp_utils.
'''
import pulp
import pytest

from pyDEA.core.utils.lp_utils import (set_expression_coefficient,
                                      set_objective_coefficient)


def _lp_with_objective():
    lp_model = pulp.LpProblem('test', pulp.LpMinimize)
    x = lp_model.add_variable('x', 0)
    t = lp_model.add_variable('t', 0)
    lp_model += t + 0 * x
    return lp_model, x, t


@pytest.mark.parametrize('large', [-1e20, -1e17, 1e200, -1e300])
def test_set_objective_coefficient_after_large_value_is_exact(large):
    # PuLP 4 adds new - old to the coefficient, which loses a small new
    # value after a large old one (issue 7: SBM scores of other DMUs)
    lp_model, x, t = _lp_with_objective()
    set_objective_coefficient(lp_model, x, large)
    assert lp_model.objective[x] == large
    set_objective_coefficient(lp_model, x, -1 / 3)
    assert lp_model.objective[x] == -1 / 3
    assert lp_model.objective[t] == 1


def test_set_objective_coefficient_is_exact_for_ordinary_values():
    lp_model, x, _ = _lp_with_objective()
    values = [0.1, 0.7, 1 / 3, 2 / 7, 1e-5, 12345.678, -0.3]
    for old in values:
        for new in values:
            set_objective_coefficient(lp_model, x, old)
            set_objective_coefficient(lp_model, x, new)
            assert lp_model.objective[x] == new


@pytest.mark.parametrize('value', [float('inf'), float('-inf'),
                                   float('nan')])
def test_set_expression_coefficient_refuses_non_finite_values(value):
    lp_model, x, _ = _lp_with_objective()
    objective = lp_model.objective
    with pytest.raises(ValueError):
        set_expression_coefficient(objective, x, value)
