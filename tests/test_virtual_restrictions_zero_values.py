''' Tests of virtual weight restrictions on a category in which a DMU has
    the value 0 or a value close to 0 (issue 5). The envelopment form used
    to divide by the value; it must now give the same results as the
    multiplier form, of which it is the dual.
'''
from collections import OrderedDict

import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import construct_input_data_instance
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE,
                                      LP_STATUS_OPTIMAL, LP_STATUS_UNBOUNDED)
from pyDEA.core.utils.model_builder import build_models

CATEGORIES = ['I1', 'I2', 'O1', 'O2']


def _data(b_value):
    coefficients = OrderedDict([
        ('A', [2, 5, 3, 1]),
        ('B', [1, 2, b_value, 2]),
        ('C', [3, 1, 5, 4]),
        ('D', [4, 3, 2, 2]),
    ])
    return construct_input_data_instance(CATEGORIES, coefficients)


def _solve(b_value, form, orientation, restrictions):
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'I1; I2')
    params.update_parameter('OUTPUT_CATEGORIES', 'O1; O2')
    params.update_parameter('DEA_FORM', form)
    params.update_parameter('RETURN_TO_SCALE', 'CRS')
    params.update_parameter('ORIENTATION', orientation)
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('VIRTUAL_WEIGHT_RESTRICTIONS', restrictions)
    input_data = _data(b_value)
    models, _ = build_models(params, input_data)
    (model,) = models
    solution = model.run()
    by_name = {input_data.get_dmu_user_name(dmu): dmu
               for dmu in input_data.DMU_codes}
    return solution, by_name


@pytest.mark.parametrize('orientation', ['input', 'output'])
@pytest.mark.parametrize('b_value', [0, 1e-310, 1e-12, 4])
@pytest.mark.parametrize('restrictions', [
    'O1 >= 0.1', 'O1 <= 0.5', 'O1 >= 0.1; O2 <= 0.7; I2 >= 0.2',
    'O1 >= 0', 'O1 <= 0', 'O1 >= 0; O2 <= 0; I2 <= 0'])
def test_envelopment_matches_multiplier(orientation, b_value, restrictions):
    env, names = _solve(b_value, 'env', orientation, restrictions)
    multi, _ = _solve(b_value, 'multi', orientation, restrictions)
    for name, dmu in names.items():
        env_status = env.lp_status[dmu]
        multi_status = multi.lp_status[dmu]
        if multi_status == LP_STATUS_OPTIMAL:
            assert env_status == LP_STATUS_OPTIMAL, name
            assert env.get_efficiency_score(dmu) == pytest.approx(
                multi.get_efficiency_score(dmu), abs=1e-7), name
        else:
            # an infeasible multiplier LP has an unbounded dual
            assert multi_status == LP_STATUS_INFEASIBLE, name
            assert env_status == LP_STATUS_UNBOUNDED, name


@pytest.mark.parametrize('form', ['env', 'multi'])
@pytest.mark.parametrize('b_value', [0, 1e-310])
def test_lower_bound_on_zero_value_is_explained(form, b_value):
    solution, names = _solve(b_value, form, 'input', 'O1 >= 0.1')
    b = names['B']
    assert solution.lp_status[b] != LP_STATUS_OPTIMAL
    assert solution.get_numerical_warnings(b) == [
        'Virtual weight restriction O1 >= 0.1 cannot be met: the value of '
        'O1 is 0 or close to 0 for this DMU']
    for name in 'ACD':
        assert solution.lp_status[names[name]] == LP_STATUS_OPTIMAL
        assert solution.get_numerical_warnings(names[name]) == []


@pytest.mark.parametrize('form', ['env', 'multi'])
def test_lower_bound_of_0_on_zero_value_is_no_cause(form):
    # I1 >= 5 cannot be met, because the virtual inputs add up to 1. O1 >= 0
    # is met by B, whose O1 is 0
    solution, names = _solve(0, form, 'input', 'O1 >= 0; I1 >= 5')
    b = names['B']
    assert solution.lp_status[b] != LP_STATUS_OPTIMAL
    assert solution.get_numerical_warnings(b) == []


@pytest.mark.parametrize('form', ['env', 'multi'])
def test_upper_bound_on_zero_value_has_no_effect(form):
    restricted, names = _solve(0, form, 'input', 'O1 <= 0.5')
    b = names['B']
    assert restricted.lp_status[b] == LP_STATUS_OPTIMAL
    assert restricted.get_numerical_warnings(b) == []
