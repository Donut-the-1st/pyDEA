import pytest
from openpyxl import Workbook
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
import datetime

from pyDEA.core.models.super_efficiency_model import SupperEfficiencyModel
from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.models.peel_the_onion import peel_the_onion_method
from pyDEA.core.models.envelopment_model import EnvelopmentModelInputOriented
from pyDEA.core.models.envelopment_model_decorators import DefaultConstraintCreator
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelVRSDecorator
from pyDEA.core.models.bound_generators import generate_supper_efficiency_upper_bound
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance,
    convert_to_dictionary,
    read_data,
)
from pyDEA.core.models import model_base
from pyDEA.core.utils.dea_utils import create_params_str
from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE,
                                      LP_STATUS_INFEASIBLE_OR_UNBOUNDED)
from pyDEA.core.utils.model_builder import build_models

import tests.utils_for_tests as utils_for_tests
from tests.utils_for_tests import DEA_example2_data
from tests.utils_for_tests import categorical_data


def test_super_efficiency_medium(DEA_example2_data):
    data = DEA_example2_data
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_input_category('I3')
    data.add_output_category('O1')
    data.add_output_category('O2')
    model = EnvelopmentModelBase(
        data,
        EnvelopmentModelInputOriented(generate_supper_efficiency_upper_bound),
        DefaultConstraintCreator())
    super_efficiency_model = SupperEfficiencyModel(model)
    start_time = datetime.datetime.now()
    solution = super_efficiency_model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_optimal_solution_status_and_sizes(solution, data)
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    utils_for_tests.check_efficiency_scores(
        dmus,
        [1.652173892, 0.6485875732, 0.909247759,
         1.116838534, 0.5490716156, 2.485294106,
         1.244945494, 0.824120607, 2.299898658,
         0.6267333816, 1.088235274],
        solution, data, 1e-6)
    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(solution)
    work_book.save('tests/test_super_efficiency_output')


def test_super_efficiency_with_VRS(DEA_example2_data):
    data = DEA_example2_data
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_input_category('I3')
    data.add_output_category('O1')
    data.add_output_category('O2')
    model = EnvelopmentModelBase(
        data,
        EnvelopmentModelInputOriented(generate_supper_efficiency_upper_bound),
        DefaultConstraintCreator())
    model = EnvelopmentModelVRSDecorator(model)
    super_efficiency_model = SupperEfficiencyModel(model)
    start_time = datetime.datetime.now()
    solution = super_efficiency_model.run()
    end_time = datetime.datetime.now()
    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(solution)
    work_book.save('tests/test_super_efficiency_with_VRS')


def test_superefficiency_and_peel_the_onion(categorical_data):
    categorical_data.add_input_category('rein')
    categorical_data.add_output_category('aus')
    model = EnvelopmentModelBase(
        categorical_data,
        EnvelopmentModelInputOriented(generate_supper_efficiency_upper_bound),
        DefaultConstraintCreator())
    super_efficiency_model = SupperEfficiencyModel(model)
    standard_model = EnvelopmentModelBase(
        categorical_data,
        EnvelopmentModelInputOriented(
            generate_upper_bound_for_efficiency_score),
        DefaultConstraintCreator())
    _, standard_ranks, standard_state = peel_the_onion_method(
        standard_model)
    assert standard_state is True

    # tiers decided by super efficiency itself (no tier model) are the
    # same under CRS
    model_solution, ranks, state = peel_the_onion_method(
        super_efficiency_model)
    assert state is True
    assert dict(ranks) == dict(standard_ranks)
    assert ranks.super_efficiency is None

    model_solution, ranks, state = peel_the_onion_method(
        super_efficiency_model, standard_model, super_efficiency_model)
    assert state is True
    assert dict(ranks) == dict(standard_ranks)
    assert set(ranks.super_efficiency) == set(ranks)
    for dmu_code, rank in ranks.items():
        if rank == 1:
            assert (ranks.super_efficiency[dmu_code] ==
                    model_solution.get_efficiency_score(dmu_code))
            assert ranks.super_efficiency[dmu_code] >= 1 - 1e-7


def _solve_super_efficiency_models(dea_form):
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
    params.update_parameter('USE_SUPER_EFFICIENCY', 'yes')
    models, all_params = build_models(params, model_input)
    results = {}
    for model, model_params in zip(models, all_params):
        solution = model.run()
        results[create_params_str(model_params)] = {
            model_input.DMU_code_to_user_name[dmu_code]: score
            for dmu_code, score in solution.efficiency_scores.items()}
    return results


def test_multiplier_super_efficiency_scores_match_envelopment():
    # super efficiency scores greater than 1 must not be set to 1 in the
    # multiplier form
    envelopment = _solve_super_efficiency_models('env')
    multiplier = _solve_super_efficiency_models('multi')
    assert set(multiplier) == set(envelopment)
    for model_str, env_scores in envelopment.items():
        multi_scores = multiplier[model_str]
        # DMUs with infeasible VRS super efficiency LPs have no score
        assert set(multi_scores) == set(env_scores), model_str
        for dmu_name, env_score in env_scores.items():
            # scores of inefficient DMUs are not affected by super
            # efficiency; all scores are compared in
            # test_multiplier_envelopment_agreement.py
            if env_score < 1:
                continue
            assert multi_scores[dmu_name] > 1, (model_str, dmu_name)
            assert multi_scores[dmu_name] == pytest.approx(
                env_score, abs=1e-5), (model_str, dmu_name)
    assert 'H14' not in envelopment['input orientation, VRS']
    assert 'H1' not in envelopment['output orientation, VRS']
    assert envelopment['input orientation, VRS']['H10'] == pytest.approx(
        1.4706, abs=1e-4)
    assert max(multiplier['input orientation, CRS'].values()) > 1


def test_infeasible_or_unbounded_super_efficiency_lp_gives_no_score(
        monkeypatch):
    # HiGHS may prove in presolve that an LP has no optimal solution
    # without saying whether it is infeasible or unbounded. Such DMUs get
    # no super efficiency score, like DMUs with infeasible LPs.
    real_solve_lp = model_base.solve_lp
    statuses = []

    def solve_lp(lp_model, options=None, **kwargs):
        status = real_solve_lp(lp_model, options, **kwargs)
        if status == LP_STATUS_INFEASIBLE:
            status = LP_STATUS_INFEASIBLE_OR_UNBOUNDED
            lp_model.pydea_lp_status = status
        statuses.append(status)
        return status

    monkeypatch.setattr(model_base, 'solve_lp', solve_lp)
    envelopment = _solve_super_efficiency_models('env')
    assert LP_STATUS_INFEASIBLE_OR_UNBOUNDED in statuses
    assert 'H14' not in envelopment['input orientation, VRS']
    assert 'H1' not in envelopment['output orientation, VRS']
    assert envelopment['input orientation, VRS']['H10'] == pytest.approx(
        1.4706, abs=1e-4)
