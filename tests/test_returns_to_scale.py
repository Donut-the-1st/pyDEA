from types import SimpleNamespace

import pytest

from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.data_processing.read_data import (
    construct_input_data_instance,
    convert_to_dictionary,
    read_data,
)
from pyDEA.core.utils.dea_utils import clean_up_pickled_files
from pyDEA.core.utils.dea_utils import create_params_str
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL
from pyDEA.core.utils.model_builder import build_models
from pyDEA.core.utils.run_routine import (
    derive_returns_to_scale_classification,
)


class FakeSolution:
    def __init__(self, names, scores, lambda_sums):
        codes = list(names)
        self._input_data = SimpleNamespace(
            DMU_codes_in_added_order=codes,
            DMU_code_to_user_name=names,
        )
        self.efficiency_scores = scores
        self._lambda_sums = lambda_sums

    def get_lambda_variables(self, dmu_code):
        return {'lambda': self._lambda_sums[dmu_code]}


def test_derive_returns_to_scale_classification():
    names = {
        'equal': 'Equal',
        'irs': 'IRS',
        'drs': 'DRS',
    }
    crs_scores = {'equal': 0.8, 'irs': 0.7, 'drs': 0.6}
    vrs_scores = {'equal': 0.8 + 5e-11, 'irs': 0.8, 'drs': 0.9}
    crs_lambda_sums = {'equal': 0.5, 'irs': 0.75, 'drs': 1.25}
    vrs_lambda_sums = {dmu_code: 1 for dmu_code in names}

    param_strs = []
    solutions = []
    for orientation in ('input orientation', 'output orientation'):
        param_strs.extend((
            orientation + ', CRS',
            orientation + ', VRS',
        ))
        solutions.extend((
            FakeSolution(names, crs_scores, crs_lambda_sums),
            FakeSolution(names, vrs_scores, vrs_lambda_sums),
        ))

    derive_returns_to_scale_classification(param_strs, solutions)

    expected = {'equal': 'CRS', 'irs': 'IRS', 'drs': 'DRS'}
    for solution in solutions:
        assert solution.return_to_scale == expected


def test_derive_returns_to_scale_classification_missing_scores():
    # A DMU whose LP was not solved has no efficiency score; it must get no
    # classification, whichever of the two solutions lacks the score.
    names = {
        'irs': 'IRS',
        'no_crs': 'NoCRS',
        'no_vrs': 'NoVRS',
        'no_both': 'NoBoth',
    }
    crs_scores = {'irs': 0.7, 'no_vrs': 0.6}
    vrs_scores = {'irs': 0.8, 'no_crs': 0.9}
    lambda_sums = {'irs': 0.75}

    solutions = [FakeSolution(names, crs_scores, lambda_sums),
                 FakeSolution(names, vrs_scores, lambda_sums)]
    derive_returns_to_scale_classification(
        ['input orientation, CRS', 'input orientation, VRS'], solutions)

    for solution in solutions:
        assert solution.return_to_scale == {'irs': 'IRS'}


@pytest.fixture
def remove_pickled_files(request):
    request.addfinalizer(clean_up_pickled_files)


@pytest.mark.parametrize('dea_form', ['env', 'multi'])
def test_derive_returns_to_scale_classification_with_zero_data(
        dea_form, remove_pickled_files):
    # DMU F has a zero output, so the output oriented LPs for it are not
    # solved and it has no efficiency score (this used to raise KeyError).
    categories, xls_data, dmu_name, sheet_name = read_data(
        'tests/with_zeros.xlsx')
    coefficients, has_same_dmus = convert_to_dictionary(xls_data)
    model_input = construct_input_data_instance(categories, coefficients)
    params = Parameters()
    params.update_parameter('INPUT_CATEGORIES', 'rein')
    params.update_parameter('OUTPUT_CATEGORIES', 'aus')
    params.update_parameter('DEA_FORM', dea_form)
    params.update_parameter('RETURN_TO_SCALE', 'both')
    params.update_parameter('ORIENTATION', 'both')
    params.update_parameter('MULTIPLIER_MODEL_TOLERANCE', '0')

    models, all_params = build_models(params, model_input)
    solutions = [model.run() for model in models]
    param_strs = [create_params_str(model_params)
                  for model_params in all_params]
    codes = {name: code for code, name in
             model_input.DMU_code_to_user_name.items()}
    for solution, param_str in zip(solutions, param_strs):
        if param_str.startswith('output orientation'):
            assert solution.lp_status[codes['F']] != LP_STATUS_OPTIMAL
            assert codes['F'] not in solution.efficiency_scores

    derive_returns_to_scale_classification(param_strs, solutions)

    expected = {
        'input orientation': {'B': 'CRS', 'C': 'IRS', 'D': 'DRS',
                              'E': 'DRS', 'F': 'IRS', 'G': 'DRS'},
        'output orientation': {'B': 'CRS', 'C': 'DRS', 'D': 'DRS',
                               'E': 'DRS', 'G': 'DRS'},
    }
    for solution, param_str in zip(solutions, param_strs):
        orientation = param_str.split(',')[0]
        classification = {
            model_input.DMU_code_to_user_name[dmu_code]: value
            for dmu_code, value in solution.return_to_scale.items()}
        assert classification == expected[orientation]

