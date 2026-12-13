from tkinter import Tk
import pytest

from pyDEA.main_gui import MainFrame

import tests.utils_for_tests as utils_for_tests


@pytest.fixture
def main_frame(request):
    parent = Tk()
    main_frame = MainFrame(parent)
    request.addfinalizer(parent.destroy)
    return main_frame


def test_run_gui(main_frame):
    filename = 'tests/params_new_format.txt'

    def get_params():
        return filename
    main_frame.params_frame._get_filename_for_load = get_params

    def get_sheet_name(names):
        return 'Sheet1'
    main_frame.data_frame.data_tab.call_dialog = get_sheet_name
    main_frame.params_frame.load_file()
    main_frame.run()
    model_solutions = main_frame.data_frame.solution_tab.model_solutions
    assert len(model_solutions) == 1
    model_solution = model_solutions[0]
    model_input = model_solution._input_data
    utils_for_tests.check_optimal_solution_status_and_sizes(model_solution,
                                                            model_input)
    dmus = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
    utils_for_tests.check_efficiency_scores(dmus, [1, 0.8699861687413559, 1,
                                                   0.9556133543683109,
                                                   0.85,
                                                   1, 1, 60 / 71, 1,
                                                   0.524, 0.8905852417302799],
                                            model_solution, model_input)


def test_progress_bar_does_not_wrap_around(main_frame):
    # A ttk progress bar stepped past its maximum wraps around to zero;
    # extra solves (peel the onion re-solves a model for each tier) must
    # leave it nearly full instead.
    main_frame.progress_bar['value'] = 0
    main_frame.increment = 30
    for _ in range(5):
        main_frame.on_dmu_change()
    value = float(main_frame.progress_bar['value'])
    assert 99 < value < 100
