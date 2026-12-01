'''Regression tests for finite, feasible multiplier solutions and their peers.

Ported from edanssandes/pyDEA (araith/pyDEA#12), adapted to this branch's
check_multiplier_solution_consistent helper and the PuLP 3 API. The CBC
retry tests of the original are not ported, because this branch resolves
inconsistent weights with a second-stage LP instead (see
multiplier_solution_check).
'''
import pytest

from pyDEA.core.data_processing.input_data import InputData
from pyDEA.core.models.multiplier_model import MultiplierOutputOrientedModel
from pyDEA.core.models.multiplier_model_base import MultiplierModelBase
from pyDEA.core.models.multiplier_model_decorators import (
    MultiplierModelVRSDecorator, MultiplierModelWithDisposableCategories)
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from tests.test_CRS_env_input_oriented_model import data
from tests.utils_for_tests import check_multiplier_solution_consistent

DMUS = ['A', 'B', 'C', 'D', 'E']


def check_output_multiplier_solution(solution, data, weak=(), vrs=False,
                                     dmus=DMUS):
    check_multiplier_solution_consistent(
        solution, data, dmus, 'output', vrs=vrs, free_categories=set(weak))


@pytest.fixture(params=[(False, ()), (False, ('x1',)),
                        (True, ()), (True, ('q',))])
def multiplier_solution(data, request):
    vrs, weak = request.param
    model = MultiplierModelBase(data, 1e-12, MultiplierOutputOrientedModel())
    if weak:
        model = MultiplierModelWithDisposableCategories(model, set(weak))
    if vrs:
        model = MultiplierModelVRSDecorator(model)
    return model.run(), data, weak, vrs


def test_output_multiplier_primal_dual_validity(multiplier_solution):
    solution, data, weak, vrs = multiplier_solution
    check_output_multiplier_solution(solution, data, weak, vrs)


@pytest.mark.parametrize('corruption', ['negative_input', 'nan_output',
                                        'wrong_objective', 'negative_peer'])
def test_validity_check_rejects_corrupted_solution(multiplier_solution,
                                                  corruption):
    solution, data, weak, vrs = multiplier_solution
    code = data._DMU_user_name_to_code['E']
    if corruption == 'negative_input':
        solution.input_duals[code]['x2'] = -1
    elif corruption == 'nan_output':
        solution.output_duals[code]['q'] = float('nan')
    elif corruption == 'wrong_objective':
        solution.efficiency_scores[code] = 0.1
    else:
        solution.add_lambda_variables(code, {code: -1})
    with pytest.raises(AssertionError):
        check_output_multiplier_solution(solution, data, weak, vrs)


def test_validity_check_accepts_alternative_optimal_vrs_weights(data):
    model = MultiplierModelVRSDecorator(
        MultiplierModelBase(data, 0, MultiplierOutputOrientedModel()))
    solution = model.run()
    code = data._DMU_user_name_to_code['E']
    solution.input_duals[code].update(x1=0.1, x2=0.2)
    solution.add_VRS_dual(code, 0)
    check_output_multiplier_solution(solution, data, vrs=True)


def test_large_output_coefficients_give_valid_vrs_solution(request):
    # Eight significant digits in CBC's solution file can produce a row
    # violation of about 1.5e-6 on this data, although the internal
    # solution is feasible.
    request.addfinalizer(clean_up_pickled_files)
    data = InputData()
    for name, inputs, outputs in [('A', 1, 1456),
                                  ('B', 37.58, 18080),
                                  ('C', 2, 423)]:
        data.add_coefficient(name, 'x', inputs)
        data.add_coefficient(name, 'y', outputs)
    data.add_input_category('x')
    data.add_output_category('y')
    base = MultiplierModelBase(data, 0, MultiplierOutputOrientedModel())
    model = MultiplierModelVRSDecorator(base)
    solution = model.run()
    code = data._DMU_user_name_to_code['C']
    expected_expansion = (1456 + (18080 - 1456) / (37.58 - 1)) / 423
    assert solution.efficiency_scores[code] == pytest.approx(
        1 / expected_expansion, abs=1e-8)
    check_output_multiplier_solution(solution, data, vrs=True,
                                     dmus=['A', 'B', 'C'])
    assert solution.get_numerical_warnings() == {}
