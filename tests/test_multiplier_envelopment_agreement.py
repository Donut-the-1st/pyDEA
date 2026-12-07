''' Regression test: the multiplier and envelopment forms must give the same
    efficiency scores.

    With the data of tests/dataFromDEAbook_page181.xlsx (outputs of order
    1e5), CBC returned points that violate constraints of the multiplier LP
    by up to about 2% for some DMUs, because it checks feasibility on its
    internally scaled problem, and reported them as optimal. The scores of
    H2, H4 and H12 were wrong by up to about 1% (e.g. output oriented CRS,
    H12: 0.979731 instead of 0.968954). Such LPs are now solved again with
    stricter solver options, see
    MultiplierModelBase._resolve_if_inaccurate.

    The same problem affected almost all DMUs of tests/Book1.xlsx (1000
    DMUs, output of order 1e7) in output orientation, where scores of 1 were
    returned instead of e.g. 0.35. That data set is too large for a unit
    test; it was checked by hand (all 4000 scores of the standard models
    agree with the envelopment form to 1e-6).
'''
import pulp
import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, convert_to_dictionary, read_data)
from pyDEA.core.models import multiplier_model_base
from pyDEA.core.models.multiplier_solution_check import (
    STRICT_SOLVER_OPTIONS, check_primal, is_solution_consistent,
    restore_solution, save_solution)
from pyDEA.core.utils import dea_utils
from pyDEA.core.utils.dea_utils import create_params_str
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE, LP_STATUS_OPTIMAL,
                                      get_constraint)
from pyDEA.core.utils.model_builder import build_models


def _solve_models(dea_form, super_efficiency):
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/dataFromDEAbook_page181.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    model_input = construct_input_data_instance(categories, coefficients)
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'Doctors; Nurses')
    params.update_parameter('OUTPUT_CATEGORIES', 'Outpatients; Inpatients')
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('RETURN_TO_SCALE', 'both')
    params.update_parameter('ORIENTATION', 'both')
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter('USE_SUPER_EFFICIENCY', super_efficiency)
    models, all_params = build_models(params, model_input)
    scores = {}
    warnings = {}
    for model, model_params in zip(models, all_params):
        solution = model.run()
        model_str = create_params_str(model_params)
        scores[model_str] = {
            model_input.DMU_code_to_user_name[dmu_code]: score
            for dmu_code, score in solution.efficiency_scores.items()}
        if dea_form == 'multi':
            warnings[model_str] = solution.get_numerical_warnings()
    return scores, warnings


@pytest.mark.parametrize('super_efficiency', ['', 'yes'])
def test_multiplier_scores_match_envelopment(super_efficiency):
    envelopment, _ = _solve_models('env', super_efficiency)
    multiplier, warnings = _solve_models('multi', super_efficiency)
    assert len(envelopment) == 4
    assert set(multiplier) == set(envelopment)
    for model_str, env_scores in envelopment.items():
        assert warnings[model_str] == {}, model_str
        multi_scores = multiplier[model_str]
        assert set(multi_scores) == set(env_scores), model_str
        for dmu_name, env_score in env_scores.items():
            assert multi_scores[dmu_name] == pytest.approx(
                env_score, abs=1e-6), (model_str, dmu_name)


def test_known_scores():
    # values of the envelopment form, confirmed by independent solves
    for dea_form in ('env', 'multi'):
        scores, _ = _solve_models(dea_form, '')
        assert scores['output orientation, CRS']['H12'] == pytest.approx(
            0.968954, abs=1e-6)
        assert scores['output orientation, CRS']['H4'] == pytest.approx(
            0.701828, abs=1e-6)
        assert scores['output orientation, VRS']['H4'] == pytest.approx(
            0.781547, abs=1e-6)


def test_inconsistent_solution_is_kept_if_strict_solves_fail(monkeypatch):
    # if no stricter solver setting helps, the original solution is
    # restored and handled as before. HiGHS solves these LPs accurately, so
    # the consistency check is forced to fail, and so are the strict solves.
    strict_solves = []

    def failing_solve_lp(lp_model, options=None):
        strict_solves.append(options)
        lp_model.pydea_lp_status = LP_STATUS_INFEASIBLE
        for var in lp_model.variables():
            var.varValue = None
        return LP_STATUS_INFEASIBLE

    with monkeypatch.context() as patch:
        patch.setattr(multiplier_model_base, 'solve_lp', failing_solve_lp)
        patch.setattr(multiplier_model_base, 'is_solution_consistent',
                      lambda lp_model: False)
        multiplier, warnings = _solve_models('multi', '')
    assert strict_solves
    assert all(strict_solves)
    envelopment, _ = _solve_models('env', '')
    for model_str, env_scores in envelopment.items():
        for dmu_name, env_score in env_scores.items():
            assert multiplier[model_str][dmu_name] == pytest.approx(
                env_score, abs=1e-6), (model_str, dmu_name)


def test_save_and_restore_solution():
    lp_model = pulp.LpProblem('small_lp', pulp.LpMinimize)
    x = lp_model.add_variable('x', 0)
    y = lp_model.add_variable('y', 0)
    lp_model += 3 * x + 2 * y
    lp_model += (x + y >= 4, 'c1')
    lp_model += (2 * x + y >= 6, 'c2')
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert is_solution_consistent(lp_model)
    saved = save_solution(lp_model)
    values = (x.varValue, y.varValue, get_constraint(lp_model, 'c1').pi,
              get_constraint(lp_model, 'c2').pi)

    x.varValue = 100
    get_constraint(lp_model, 'c1').pi = -5
    lp_model.pydea_lp_status = LP_STATUS_INFEASIBLE
    assert not is_solution_consistent(lp_model)

    restore_solution(lp_model, saved)
    assert (x.varValue, y.varValue, get_constraint(lp_model, 'c1').pi,
            get_constraint(lp_model, 'c2').pi) == values
    assert dea_utils.get_lp_status(lp_model) == LP_STATUS_OPTIMAL
    assert is_solution_consistent(lp_model)


def test_bound_violation_is_scaled_by_coefficients():
    # a weight of -1e-6 multiplied by data of order 1e3 changes the
    # normalisation constraint by 1e-3, which must be detected
    lp_model = pulp.LpProblem('scaled_bound', pulp.LpMaximize)
    v = lp_model.add_variable('v', 0)
    w = lp_model.add_variable('w', 0)
    lp_model += 2 * w
    lp_model += (1000 * v + w == 1, 'normalisation')
    v.varValue = -1e-6
    w.varValue = 1.001
    is_ok, info = check_primal(lp_model)
    assert not is_ok
    assert info['violation'] == pytest.approx(1e-3)
    # without the bound violation the solution is accepted
    v.varValue = 0
    w.varValue = 1
    assert check_primal(lp_model)[0]


def test_price_ratio_multiplier_score_of_h11():
    # CBC from cbcbox 2.929 returned an infeasible point labelled optimal
    # for this LP (0.86518); see pulp4-cbc-issue-repro.py
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/dataFromDEAbook_page181.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    model_input = construct_input_data_instance(categories, coefficients)
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'Doctors; Nurses')
    params.update_parameter('OUTPUT_CATEGORIES', 'Outpatients; Inpatients')
    params.update_parameter('DEA_FORM', 'multi')
    params.update_parameter('RETURN_TO_SCALE', 'CRS')
    params.update_parameter('ORIENTATION', 'input')
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')
    params.update_parameter(
        'PRICE_RATIO_RESTRICTIONS',
        'Nurses/Doctors >= 0.2; Nurses/Doctors <= 5; '
        'Inpatients/Outpatients >= 0.2; Inpatients/Outpatients <= 5')
    models, all_params = build_models(params, model_input)
    solution = models[0].run()
    h11 = model_input._DMU_user_name_to_code['H11']
    assert solution.efficiency_scores[h11] == pytest.approx(0.8494263,
                                                            abs=1e-7)
    assert solution.get_numerical_warnings() == {}


@pytest.mark.parametrize('options', STRICT_SOLVER_OPTIONS)
def test_strict_solver_options_are_accepted(options):
    lp_model = pulp.LpProblem('small_lp', pulp.LpMaximize)
    x = lp_model.add_variable('x', 0)
    y = lp_model.add_variable('y', 0)
    lp_model += 3 * x + 2 * y
    lp_model += (x + y <= 4, 'c1')
    lp_model += (2 * x + y <= 6, 'c2')
    assert dea_utils.solve_lp(lp_model, options) == LP_STATUS_OPTIMAL
    assert is_solution_consistent(lp_model)
