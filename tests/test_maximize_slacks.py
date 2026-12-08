from openpyxl import Workbook
from pyDEA.core.data_processing.xlsx_workbook import XlsxWorkbook
import datetime

from pyDEA.core.models.maximize_slacks import MaximizeSlacksModel
from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.models.envelopment_model import EnvelopmentModelInputOriented
from pyDEA.core.data_processing.read_data import read_data, convert_to_dictionary
from pyDEA.core.data_processing.read_data import construct_input_data_instance
from pyDEA.core.data_processing.read_data import validate_data
from pyDEA.core.models.envelopment_model_decorators import DefaultConstraintCreator
from pyDEA.core.models.envelopment_model_decorators import DisposableVarsConstraintCreator
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelVRSDecorator
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.data_processing.write_data import FileWriter
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.dea_utils import clean_up_pickled_files

import tests.utils_for_tests as utils_for_tests


def test_maximize_slacks_usual():
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/DEA_example_data.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    data = construct_input_data_instance(categories, coefficients)
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_output_category('O1')
    data.add_output_category('O2')
    model = EnvelopmentModelBase(data,
                                 EnvelopmentModelInputOriented(
                                     generate_upper_bound_for_efficiency_score),
                                 DefaultConstraintCreator())
    model = MaximizeSlacksModel(model)

    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()

    utils_for_tests.check_optimal_solution_status_and_sizes(
        model_solution, data)
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    utils_for_tests.check_efficiency_scores(dmus, [1, 0.6293930364504673,
                                                   0.8547969378816541,
                                                   1, 0.42106748781113684,
                                                   1, 1, 0.7576690895651103,
                                                   52 / 63, 0.5, 1],
                                            model_solution, data)

    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_max_slacks_output')
    clean_up_pickled_files()


def test_maximize_slacks_usual_weakly_disposable_vars():
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/DEA_example2_data.csv')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    assert has_same_dmus is False
    assert validate_data(categories, coefficients) is True
    data = construct_input_data_instance(categories, coefficients)
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_input_category('I3')
    data.add_output_category('O1')
    data.add_output_category('O2')
    model = EnvelopmentModelVRSDecorator(
        EnvelopmentModelBase(data,
                             EnvelopmentModelInputOriented(
                                 generate_upper_bound_for_efficiency_score),
                             DisposableVarsConstraintCreator(
                             set(['I2', 'O1']))))
    model = MaximizeSlacksModel(model)
    start_time = datetime.datetime.now()
    model_solution = model.run()
    end_time = datetime.datetime.now()
    utils_for_tests.check_optimal_solution_status_and_sizes(
        model_solution, data)
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    utils_for_tests.check_efficiency_scores(dmus, [1, 0.8699861687413555, 1, 1,
                                                   1, 1, 1, 1, 1,
                                                   0.6386573955723709, 1],
                                            model_solution, data)
    work_book = XlsxWorkbook()
    writer = FileWriter(Parameters(), work_book, datetime.datetime.today(),
                       (end_time - start_time).total_seconds())
    writer.write_data(model_solution)
    work_book.save('tests/test_max_slacks_weakly_disp_vars_output')
    clean_up_pickled_files()


def test_phase_two_status_comes_from_its_own_solve(monkeypatch):
    # the phase-2 LP is a copy of the phase-1 LP; the copy does not carry
    # the phase-1 status, and the second solution gets the status of the
    # phase-2 solve
    import pyDEA.core.models.maximize_slacks as maximize_slacks
    from pyDEA.core.utils.dea_utils import get_lp_status
    from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE,
                                          LP_STATUS_NOT_SOLVED,
                                          LP_STATUS_OPTIMAL)
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/DEA_example_data.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    data = construct_input_data_instance(categories, coefficients)
    data.add_input_category('I1')
    data.add_input_category('I2')
    data.add_output_category('O1')
    data.add_output_category('O2')
    model = MaximizeSlacksModel(EnvelopmentModelBase(
        data,
        EnvelopmentModelInputOriented(
            generate_upper_bound_for_efficiency_score),
        DefaultConstraintCreator()))
    statuses_before_solve = []

    def failing_solve_lp(lp_model, options=None):
        statuses_before_solve.append(get_lp_status(lp_model))
        lp_model.pydea_lp_status = LP_STATUS_INFEASIBLE
        return LP_STATUS_INFEASIBLE

    monkeypatch.setattr(maximize_slacks, 'solve_lp', failing_solve_lp)
    first_solution = model.run()
    second_solution = model.second_solution
    assert statuses_before_solve == [LP_STATUS_NOT_SOLVED] * len(
        data.DMU_codes)
    for dmu_code in data.DMU_codes:
        assert first_solution.lp_status[dmu_code] == LP_STATUS_OPTIMAL
        assert second_solution.lp_status[dmu_code] == LP_STATUS_INFEASIBLE
    clean_up_pickled_files()
