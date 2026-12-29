''' This module contains an abstract base class for all
    models.
'''

from pyDEA.core.data_processing.solution import Solution
from pyDEA.core.utils.dea_utils import check_input_and_output_categories
from pyDEA.core.utils.dea_utils import solve_lp


def do_nothing():
    ''' Helper function. Does nothing.
    '''
    pass


class ModelBase(object):
    ''' Abstract base class for some of the DEA models.

        Attributes:
            input_data (InputData): object that stores all input data.
            update_dmu_str_var (func): function that updates
                solution progress.
            lp_model (pulp.LpProblem): pulp LP.

        Args:
            input_data (InputData): object that stores all input data.
            update_str (func, optional): function that updates
                solution progress. Defaults to a function that does nothing.
    '''
    def __init__(self, input_data, update_str=do_nothing):
        self.input_data = input_data
        self.update_dmu_str_var = update_str
        self.lp_model = None

    def run(self):
        ''' Solves a given problem.
        '''
        check_input_and_output_categories(self.input_data)
        model_solution = self._create_solution()
        self._run_dmus(self.input_data.DMU_codes, model_solution)
        return model_solution

    def _run_dmus(self, dmu_codes, model_solution):
        ''' Solves the LPs of given DMUs, compared with all DMUs in
            input_data.DMU_codes, and stores their solutions.

            One LP is created and then updated for each DMU. If DMU sizes
            differ greatly, the LP is created again for each DMU, with the
            DMU's own scales (see data_scales). The scales of the columns are
            put back at the end, also after an error.

            Args:
                dmu_codes (set of str): codes of the DMUs to solve.
                model_solution (Solution): solution.
        '''
        scales = self.input_data.scales
        if not scales.differ_greatly:
            self._create_lp()
        try:
            # a fixed order: with model reuse (dea_utils.LP_REUSE) each solve
            # starts from the previous DMU's solution, so the set's order,
            # which changes between runs, would change which of several
            # optimal weights and lambdas are reported
            for dmu_code in sorted(dmu_codes):
                if scales.differ_greatly:
                    scales.use_dmu(dmu_code)
                    self._create_lp()
                self.run_for_one_DMU(dmu_code, model_solution)
                # self.lp_model.writeLP("dmu_{0}.txt".format(dmu_code))
                self.update_dmu_str_var()
        finally:
            scales.use_dmu(None)

    def _get_first_dmu(self):
        ''' Returns the DMU that an LP is created for, before _update_lp
            changes it for the DMU to solve: with a DMU's own scales that DMU
            itself (super efficiency leaves it out of DMU_codes), otherwise
            any DMU.

            Returns:
                str: DMU code.
        '''
        dmu_code = self.input_data.scales.dmu_code
        if dmu_code is None:
            dmu_code = next(iter(self.input_data.DMU_codes))
        return dmu_code

    def _create_solution(self):
        ''' Allocates solution object.

            Returns:
                (Solution): created solution object.
        '''
        return Solution(self.input_data)

    def run_for_one_DMU(self, dmu_code, model_solution):
        ''' Solves LP for a given DMU and stores solution.

            Args:
                dmu_code (str): DMU code.
                model_solution (Solution): solution.
        '''
        self._update_lp(dmu_code)
        # the LP was solved for the previous DMU and only edited since:
        # HiGHS can update its model instead of building it again
        solve_lp(self.lp_model, reuse=True)
        self._fill_solution(dmu_code, model_solution)

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.
            Must be implemented in derived classes.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        raise NotImplementedError()

    def _create_lp(self):
        ''' Creates initial linear program. Must be implemented in derived
            classes.
        '''
        raise NotImplementedError()

    def _update_lp(self, dmu_code):
        ''' Updates existing linear program with coefficients corresponding
            to a given DMU. Must be implemented in derived classes.

            Args:
                dmu_code (str): DMU code.
        '''
        raise NotImplementedError()
