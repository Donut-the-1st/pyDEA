''' Tests for re-solving an edited LP with the HiGHS model kept
    (solve_lp(lp, reuse=True), dea_utils.LP_REUSE) and for the optimality
    certificate that checks such solutions (is_certified_optimal).
'''
import types

import highspy
import numpy as np
import pulp
import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance, convert_to_dictionary, read_data)
from pyDEA.core.utils import dea_utils
from pyDEA.core.utils.lp_utils import (
    LP_STATUS_OPTIMAL, LP_STATUS_UNDEFINED, get_constraint,
    set_constraint_coefficient)
from pyDEA.core.utils.model_builder import build_models


DEFAULT_LP_REUSE = dea_utils.LP_REUSE


@pytest.fixture(autouse=True)
def hot_start(monkeypatch):
    ''' Tests use hot starts unless they set another mode. '''
    monkeypatch.setattr(dea_utils, 'LP_REUSE', 'hot')
    monkeypatch.setattr(dea_utils, 'lp_reuse_counts',
                        {'reused': 0, 'rejected': 0})


def _small_lp(sense):
    ''' max 3x + 2y s.t. x + y <= 4, 2x + y <= 6, or
        min 3x + 2y s.t. x + y >= 4, 2x + y >= 6.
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


def _solution(lp_model):
    return ({var.name: var.varValue for var in lp_model.variables()},
            {name: get_constraint(lp_model, name).pi for name in ('c1', 'c2')},
            pulp.value(lp_model.objective))


def test_default_mode_is_valid():
    assert DEFAULT_LP_REUSE in dea_utils.LP_REUSE_MODES


@pytest.mark.parametrize('mode', ['hot', 'cold'])
@pytest.mark.parametrize('sense', [pulp.LpMaximize, pulp.LpMinimize])
def test_edited_lp_is_updated_in_place(monkeypatch, mode, sense):
    monkeypatch.setattr(dea_utils, 'LP_REUSE', mode)
    lp_model, x, y = _small_lp(sense)
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    assert not lp_model.pydea_model_reused
    highs = lp_model.solverModel

    set_constraint_coefficient(get_constraint(lp_model, 'c1'), x, 2)
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    assert lp_model.pydea_model_reused
    assert lp_model.solverModel is highs
    assert dea_utils.lp_reuse_counts == {'reused': 1, 'rejected': 0}
    reused = _solution(lp_model)
    # sense and objective are restored, as after a solve from scratch
    assert lp_model.sense == sense
    assert {v.name: c for v, c in lp_model.objective.items()} == {
        'x': 3, 'y': 2}

    # the same values, dual signs included, as a solve from scratch
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert not lp_model.pydea_model_reused
    fresh = _solution(lp_model)
    assert reused[0] == pytest.approx(fresh[0], abs=1e-12)
    assert reused[1] == pytest.approx(fresh[1], abs=1e-12)
    assert reused[2] == pytest.approx(fresh[2], abs=1e-12)


def test_cold_mode_drops_the_basis(monkeypatch):
    def iterations(mode):
        monkeypatch.setattr(dea_utils, 'LP_REUSE', mode)
        lp_model, x, y = _small_lp(pulp.LpMinimize)
        dea_utils.solve_lp(lp_model, reuse=True)
        # a new objective that the last optimal basis still solves
        lp_model.objective = 3 * x + 2.5 * y
        assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
        assert lp_model.pydea_model_reused
        return lp_model.solverModel.getInfo().simplex_iteration_count

    assert iterations('hot') == 0
    assert iterations('cold') > 0


def test_off_mode_builds_the_model_again(monkeypatch):
    monkeypatch.setattr(dea_utils, 'LP_REUSE', 'off')
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model, reuse=True)
    highs = lp_model.solverModel
    set_constraint_coefficient(get_constraint(lp_model, 'c1'), x, 2)
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    assert not lp_model.pydea_model_reused
    assert lp_model.solverModel is not highs
    assert dea_utils.lp_reuse_counts == {'reused': 0, 'rejected': 0}


def test_without_reuse_the_model_is_built_again():
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    highs = lp_model.solverModel
    set_constraint_coefficient(get_constraint(lp_model, 'c1'), x, 2)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert not lp_model.pydea_model_reused
    assert lp_model.solverModel is not highs


def test_other_options_build_the_model_again():
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model, reuse=True)
    options = {'primal_feasibility_tolerance': 1e-10}
    assert (dea_utils.solve_lp(lp_model, options, reuse=True) ==
            LP_STATUS_OPTIMAL)
    assert not lp_model.pydea_model_reused
    # back to the default options: built again, then updated
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    assert not lp_model.pydea_model_reused
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    assert lp_model.pydea_model_reused


def test_rejected_solution_is_solved_again_from_scratch(monkeypatch):
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    dea_utils.solve_lp(lp_model, reuse=True)
    checked = []

    def failing_check(lp_model, tolerance=None):
        checked.append(lp_model.pydea_model_reused)
        return False

    monkeypatch.setattr(dea_utils, 'is_certified_optimal', failing_check)
    set_constraint_coefficient(get_constraint(lp_model, 'c1'), x, 2)
    assert dea_utils.solve_lp(lp_model, reuse=True) == LP_STATUS_OPTIMAL
    # the solution of the updated model is checked, then the fresh build's
    # and those of the strict re-solves (see test_strict_resolve_*)
    assert checked == [True] + [False] * (
        1 + len(dea_utils.STRICT_SOLVER_OPTIONS))
    assert not lp_model.pydea_model_reused
    assert not lp_model.pydea_certified
    assert dea_utils.lp_reuse_counts == {'reused': 1, 'rejected': 1}
    assert lp_model.pydea_lp_status == LP_STATUS_OPTIMAL
    # max 3x + 2y s.t. 2x + y <= 4, 2x + y <= 6: x = 0, y = 4
    assert y.varValue == pytest.approx(4)
    assert get_constraint(lp_model, 'c1').pi == pytest.approx(2)


def test_non_optimal_status_of_updated_model_is_solved_again(monkeypatch):
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model, reuse=True)
    # infeasible: x + y >= 4 with x, y <= 1
    x.upBound = 1
    y.upBound = 1
    status = dea_utils.solve_lp(lp_model, reuse=True)
    assert status != LP_STATUS_OPTIMAL
    assert dea_utils.lp_reuse_counts == {'reused': 1, 'rejected': 1}
    assert not lp_model.pydea_model_reused
    assert lp_model.pydea_lp_status == status


@pytest.mark.parametrize('sense', [pulp.LpMaximize, pulp.LpMinimize])
def test_optimal_solution_is_certified(sense):
    lp_model, x, y = _small_lp(sense)
    dea_utils.solve_lp(lp_model)
    measures = dea_utils.certificate_measures(lp_model)
    assert set(measures) == {'primal', 'dual', 'gap'}
    assert max(measures.values()) < 1e-12
    assert dea_utils.is_certified_optimal(lp_model)


def _with_solution(lp_model, col_value, row_dual):
    ''' A stand-in for lp_model whose HiGHS solution is replaced. '''
    highs = lp_model.solverModel
    solution = types.SimpleNamespace(
        value_valid=True, dual_valid=True,
        col_value=np.array(col_value, dtype=float),
        row_dual=np.array(row_dual, dtype=float))
    solver_model = types.SimpleNamespace(getLp=highs.getLp,
                                         getSolution=lambda: solution)
    return types.SimpleNamespace(solverModel=solver_model)


def _column_order(lp_model):
    return [var.name for var in sorted(lp_model.variables(),
                                       key=lambda var: var.id)]


def test_wrong_solutions_are_not_certified():
    # min 3x + 2y s.t. x + y >= 4, 2x + y >= 6: optimum x = y = 2, duals 1, 1
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    assert _column_order(lp_model) == ['x', 'y']
    rows = [constraint.name for constraint in sorted(
        lp_model.constraints(), key=lambda constraint: constraint.id)]
    assert rows == ['c1', 'c2']

    def measures(col_value, row_dual):
        return dea_utils.certificate_measures(
            _with_solution(lp_model, col_value, row_dual))

    assert max(measures([2, 2], [1, 1]).values()) < 1e-12
    # feasible, but not optimal: the dual values do not prove it optimal
    assert measures([3, 3], [1, 1])['gap'] > 1e-3
    # infeasible point
    assert measures([1, 1], [1, 1])['primal'] > 1e-3
    # a dual value of the wrong sign for a >= row
    assert measures([2, 2], [-1, 3])['dual'] > 1e-3
    # a negative reduced cost on a column with no upper bound
    assert measures([2, 2], [3, 1])['dual'] > 1e-3
    for wrong in (([3, 3], [1, 1]), ([1, 1], [1, 1]), ([2, 2], [-1, 3])):
        assert not dea_utils.is_certified_optimal(
            _with_solution(lp_model, *wrong))


def test_no_certificate_without_dual_values():
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    highs = lp_model.solverModel
    solution = types.SimpleNamespace(value_valid=True, dual_valid=False)
    stand_in = types.SimpleNamespace(solverModel=types.SimpleNamespace(
        getLp=highs.getLp, getSolution=lambda: solution))
    assert dea_utils.certificate_measures(stand_in) is None
    assert not dea_utils.is_certified_optimal(stand_in)


def _hospital_models(dea_form):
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
    models, all_params = build_models(params, model_input)
    return models


def _dense(highs):
    ''' The HiGHS model as dense arrays, for comparison. '''
    lp = highs.getLp()
    matrix = np.zeros((lp.num_row_, lp.num_col_))
    start = list(lp.a_matrix_.start_)
    for col in range(lp.num_col_):
        for k in range(start[col], start[col + 1]):
            matrix[lp.a_matrix_.index_[k], col] = lp.a_matrix_.value_[k]
    return [np.array(values) for values in (
        lp.col_cost_, lp.col_lower_, lp.col_upper_, lp.row_lower_,
        lp.row_upper_)] + [matrix, np.array([lp.offset_])]


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_models_reuse_the_highs_model_between_dmus(monkeypatch, dea_form):
    scores = {}
    for mode in ('off', 'cold', 'hot'):
        monkeypatch.setattr(dea_utils, 'LP_REUSE', mode)
        monkeypatch.setattr(dea_utils, 'lp_reuse_counts',
                            {'reused': 0, 'rejected': 0})
        scores[mode] = []
        for model in _hospital_models(dea_form):
            solution = model.run()
            scores[mode].append(solution.efficiency_scores)
            if mode == 'off':
                continue
            # the model PuLP updated is the model a fresh build gives
            updated = _dense(model.lp_model.solverModel)
            dea_utils.solve_lp(model.lp_model)
            fresh = _dense(model.lp_model.solverModel)
            for updated_part, fresh_part in zip(updated, fresh):
                assert np.array_equal(updated_part, fresh_part)
        if mode != 'off':
            # 4 models of 14 DMUs: all but the first solve of each reuse
            # the HiGHS model (multiplier models may also solve again with
            # other options, which builds the model again)
            assert dea_utils.lp_reuse_counts['reused'] >= 4 * 13 - 4
            # a few hot starts may fail (HiGHS 1.16 returns status
            # "unknown" for one DMU of the CRS envelopment models here);
            # those LPs are solved again from scratch
            assert (dea_utils.lp_reuse_counts['rejected'] <=
                    dea_utils.lp_reuse_counts['reused'] // 10)
    for mode in ('cold', 'hot'):
        for reused, built in zip(scores[mode], scores['off']):
            assert reused.keys() == built.keys()
            for dmu in built:
                assert reused[dmu] == pytest.approx(built[dmu], abs=1e-12)


def test_certificate_rejects_a_maximisation_model():
    # HiGHS only ever sees minimisation problems from _DEASolver; a model
    # in another sense is not certified
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    highs = lp_model.solverModel
    lp = highs.getLp()
    lp.sense_ = highspy.ObjSense.kMaximize
    solution = highs.getSolution()
    stand_in = types.SimpleNamespace(solverModel=types.SimpleNamespace(
        getLp=lambda: lp, getSolution=lambda: solution))
    assert solution.value_valid and solution.dual_valid
    assert dea_utils.certificate_measures(stand_in) is None


def _with_int64_matrix(lp_model):
    ''' A stand-in for lp_model whose HiGHS matrix positions and indices
        are int64 arrays, whatever the interpreter's bitness.
    '''
    highs = lp_model.solverModel
    lp = highs.getLp()
    matrix = types.SimpleNamespace(
        format_=lp.a_matrix_.format_,
        start_=np.array(lp.a_matrix_.start_, dtype=np.int64),
        index_=np.array(lp.a_matrix_.index_, dtype=np.int64),
        value_=np.array(lp.a_matrix_.value_, dtype=np.float64))
    stand_in_lp = types.SimpleNamespace(
        sense_=lp.sense_, a_matrix_=matrix, col_cost_=lp.col_cost_,
        col_lower_=lp.col_lower_, col_upper_=lp.col_upper_,
        row_lower_=lp.row_lower_, row_upper_=lp.row_upper_)
    solution = highs.getSolution()
    return types.SimpleNamespace(solverModel=types.SimpleNamespace(
        getLp=lambda: stand_in_lp, getSolution=lambda: solution))


def test_certificate_accepts_int64_matrix_indices():
    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    measures = dea_utils.certificate_measures(_with_int64_matrix(lp_model))
    assert max(measures.values()) < 1e-12


def test_certificate_uses_numpy_index_type(monkeypatch):
    # On 32-bit Python numpy's index type is int32, and np.repeat and
    # np.bincount refuse int64 counts and indices (they cast them with the
    # 'safe' rule). Emulate that on any interpreter: make int32 the index
    # type and check every index argument as 32-bit numpy would.
    monkeypatch.setattr(dea_utils, '_INDEX_DTYPE', np.int32)

    def as_index(array):
        return np.asarray(array).astype(np.int32, casting='safe')

    real_np = dea_utils.np
    checked = types.SimpleNamespace(**{
        name: getattr(real_np, name) for name in dir(real_np)
        if not name.startswith('__')})
    checked.repeat = lambda a, repeats: real_np.repeat(a, as_index(repeats))
    checked.bincount = lambda x, **kwargs: real_np.bincount(as_index(x),
                                                            **kwargs)
    monkeypatch.setattr(dea_utils, 'np', checked)

    lp_model, x, y = _small_lp(pulp.LpMinimize)
    dea_utils.solve_lp(lp_model)
    measures = dea_utils.certificate_measures(_with_int64_matrix(lp_model))
    assert max(measures.values()) < 1e-12


def test_strict_resolve_after_uncertified_fresh_solve(monkeypatch):
    # issue 13: a fresh build's optimal solution that fails the check is
    # solved again with each of STRICT_SOLVER_OPTIONS until one passes
    monkeypatch.setattr(dea_utils, 'strict_solves',
                        {'started': 0, 'uncertified': 0})
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    results = iter([False, False, True])
    options_seen = []
    original_get_lp_solver = dea_utils.get_lp_solver

    def fake_check(lp_model, tolerance=None):
        return next(results)

    def recording_get_lp_solver(options=None):
        options_seen.append(dict(options or {}))
        return original_get_lp_solver(options)

    monkeypatch.setattr(dea_utils, 'is_certified_optimal', fake_check)
    monkeypatch.setattr(dea_utils, 'get_lp_solver', recording_get_lp_solver)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert options_seen == [{}] + [dict(options) for options in
                                   dea_utils.STRICT_SOLVER_OPTIONS[:2]]
    assert lp_model.pydea_certified
    assert dea_utils.strict_solves == {'started': 1, 'uncertified': 0}
    # max 3x + 2y s.t. x + y <= 4, 2x + y <= 6: x = 2, y = 2
    assert y.varValue == pytest.approx(2)


def test_certified_fresh_solve_is_not_solved_again(monkeypatch):
    monkeypatch.setattr(dea_utils, 'strict_solves',
                        {'started': 0, 'uncertified': 0})
    lp_model, _, _ = _small_lp(pulp.LpMinimize)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert lp_model.pydea_certified
    assert dea_utils.strict_solves == {'started': 0, 'uncertified': 0}


def test_dual_sign_violation_is_measured_against_row_coefficients():
    ''' Issue 13: a row dual of the wrong sign must be measured against
        the row's coefficients. min t s.t. 5e6 t - 5e6 l >= 0, t - l >= 0,
        l = 1 has the optimum t = 1. The duals (-3e-10, 1 + 1.5e-3, 1)
        give zero reduced costs and no gap; only the first dual has the
        wrong sign. Unscaled that is 3e-10, below CERTIFICATE_TOLERANCE,
        but it changes the reduced costs of t and l by 1.5e-3, against
        column sizes of 1 + 1 + 1.5e-3 + (1 + 1.5e-3).
    '''
    lp_model = pulp.LpProblem('scaled', pulp.LpMinimize)
    t = lp_model.add_variable('t', None, None)
    lam = lp_model.add_variable('lam', 0, None)
    lp_model += t
    lp_model += (5e6 * t - 5e6 * lam >= 0, 'big')
    lp_model += (t - lam >= 0, 'small')
    lp_model += (lam == 1, 'fix')
    dea_utils.solve_lp(lp_model)
    assert dea_utils.is_certified_optimal(lp_model)
    highs = lp_model.solverModel
    solution = highs.getSolution()
    # rows are passed to HiGHS in the order they were added
    lp = highs.getLp()
    assert list(lp.row_lower_) == [0, 0, 1]
    assert max(abs(value) for value in lp.a_matrix_.value_) == 5e6
    solution.row_dual = [-3e-10, 1 + 1.5e-3, 1.0]
    highs.setSolution(solution)
    measures = dea_utils.certificate_measures(lp_model)
    assert measures['primal'] < 1e-12
    assert measures['gap'] < 1e-12
    assert measures['dual'] == pytest.approx(1.5e-3 / (3 + 3e-3),
                                             rel=1e-6)
    assert not dea_utils.is_certified_optimal(lp_model)


def test_strict_resolve_keeps_an_optimal_solution(monkeypatch):
    # when no strict solve is certified and the last one is not optimal,
    # the LP is solved again with the last options that gave an optimum
    monkeypatch.setattr(dea_utils, 'strict_solves',
                        {'started': 0, 'uncertified': 0})
    lp_model, x, y = _small_lp(pulp.LpMaximize)
    options_seen = []
    original_get_lp_solver = dea_utils.get_lp_solver
    original_lp_status = dea_utils._lp_status

    def recording_get_lp_solver(options=None):
        options_seen.append(dict(options or {}))
        return original_get_lp_solver(options)

    def lp_status(lp_model, result):
        status = original_lp_status(lp_model, result)
        # the last strict solve (scaling off) fails
        if options_seen[-1] == dict(dea_utils.STRICT_SOLVER_OPTIONS[-1]):
            return LP_STATUS_UNDEFINED
        return status

    monkeypatch.setattr(dea_utils, 'is_certified_optimal',
                        lambda lp_model, tolerance=None: False)
    monkeypatch.setattr(dea_utils, 'get_lp_solver', recording_get_lp_solver)
    monkeypatch.setattr(dea_utils, '_lp_status', lp_status)
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    strict = [dict(options) for options in dea_utils.STRICT_SOLVER_OPTIONS]
    assert options_seen == [{}] + strict + [strict[-2]]
    assert not lp_model.pydea_certified
    assert dea_utils.strict_solves == {'started': 1, 'uncertified': 1}
    assert y.varValue == pytest.approx(2)
