''' This module contains various utility functions and constants.

    Attributes:

        FILE_TYPES (list of tuple of str, str): list of supported
            input file parameters. 'All files' allows picking files with
            no extension, whose format is found from their content.
        SOLUTION_XLSX_FILE (list of tuple of str, str): list of
            supported solution file formats (xlsx).
        TEXT_FOR_PANEL (str): text displayed in the label on the data tab before
            path to input data file.
        TEXT_FOR_FILE_LBL (str): text displayed in the label on the solution tab
            before path to input data file.
        ZERO_TOLERANCE (double): is used to check if a value is non-zero. All
            values greater than ZERO_TOLERANCE are considered to be strictly
            positive.
        VALID_COEFF (int): constant used to indicate valid data entry.
        WARNING_COEFF (int): constant used to indicate valid data entry that
            is zero.
        NOT_VALID_COEFF (int): constant used to indicate invalid data entry.
        EMPTY_COEFF (int): constant used to indicate empty data entry.
        CELL_DESTROY (int): constant used to indicate that cell of a table was
            destroyed.
        CHANGE_CATEGORY_NAME (int): constant used to indicate that name of the
            category was changed.
        INPUT_OBSERVER (int): constant used to indicate the observer for input
            categories.
        OUTPUT_OBSERVER (int): constant used to indicate the observer for
            output categories.
        XPAD_VALUE (int): horizontal padding.
        YPAD_VALUE (int): vertical padding.
        bg_color (hex): background colour for all widgets.
        TMP_FOLDER (str): folder where the pickled files of this process
            are stored and then removed. It is a new folder in the system's
            temporary directory for each process, so that runs started at
            the same time from the same working folder do not overwrite
            each other's files. It is created when first needed and removed
            when the process exits.
'''

from tkinter import StringVar
from tkinter import ALL
import atexit
import math
import os
import shutil
import tempfile
import uuid
from importlib.resources import files
import logging
from logging.config import fileConfig

import highspy
import numpy as np
import pulp

from pyDEA.core.utils.lp_utils import (LP_STATUS_INFEASIBLE_OR_UNBOUNDED,
                                      LP_STATUS_NOT_SOLVED,
                                      LP_STATUS_OPTIMAL,
                                      LP_STATUS_UNDEFINED)

LOG_FILE = 'logging_config.ini'
PACKAGE = 'pyDEA'

FILE_TYPES = [('Excel (xlsx)', '*.xlsx'),
              ('Text CSV', '*.csv'),
              ('All files', '*')]
SOLUTION_XLSX_FILE = [('Excel (xlsx)', '*.xlsx')]
TEXT_FOR_PANEL = 'File: '
TEXT_FOR_FILE_LBL = 'Data from file: '

ZERO_TOLERANCE = 1e-10

VALID_COEFF = 1
WARNING_COEFF = 0
NOT_VALID_COEFF = -1
EMPTY_COEFF = -2
CELL_DESTROY = -3
CHANGE_CATEGORY_NAME = -4

INPUT_OBSERVER = 1
OUTPUT_OBSERVER = 2

XPAD_VALUE = 10
YPAD_VALUE = 5

bg_color = '#E8E9FA'

TMP_FOLDER = os.path.join(tempfile.gettempdir(), 'pyDEA_{0}_{1}'.format(
    os.getpid(), uuid.uuid4().hex))
atexit.register(shutil.rmtree, TMP_FOLDER, ignore_errors=True)


class ObserverStringVar(StringVar):
    ''' This class extends StringVar and adds two data structures to it for
        storing input and output categories.

        Attributes:
            output_categories (list of str): list with output categories
            input_categories (list of str): list with input categories
    '''
    def __init__(self, *args, **kw):
        StringVar.__init__(self, *args, **kw)
        self.output_categories = []
        self.input_categories = []


# Number of threads HiGHS may use. HiGHS creates its thread pool at the
# first solve in a process and keeps it: a later solve that asks for a
# different number of threads is not carried out (status "not solved").
# So every solver pyDEA creates passes this same value. The simplex method
# used for DEA LPs runs on one thread anyway.
HIGHS_THREADS = 1

# How solve_lp(lp, reuse=True) solves an LP that HiGHS has solved before
# and that was edited since (as ModelBase.run does for each DMU):
#   'hot':  update the HiGHS model in place and start from the last basis;
#   'cold': update the HiGHS model in place, but start without a basis;
#   'off':  build the HiGHS model again, as for solve_lp(lp).
# With 'hot' and 'cold', every solution of an updated model is checked (see
# is_certified_optimal) and the LP is solved again from scratch if the check
# fails: HiGHS can return a wrong optimum after a hot start (HiGHS issue
# #3294), and on tests/dataFromDEAbook_page181.xlsx HiGHS 1.16 returns
# status "unknown" after one hot start.
# Efficiency scores are the same in every mode. With 'hot', degenerate LPs
# (efficient DMUs) can end at another optimal vertex than with a fresh
# build, so their weights, duals and lambdas can differ between modes.
LP_REUSE_MODES = ('hot', 'cold', 'off')

# HiGHS options of the second solve when HiGHS ends with model status
# "unknown" (see solve_lp). HiGHS 1.16.1's dual simplex can prove an LP
# infeasible on the scaled model and then return "unknown" for the
# original one: it did for the VRS super efficiency LP of dmu_53 in
# tests/dataFromDEAbook_page181.xlsx, in some row and column orders.
# Primal simplex returns "infeasible" for it.
PRIMAL_SIMPLEX_OPTIONS = {'simplex_strategy': 4}
LP_REUSE = 'hot'

# HiGHS options tried, in this order, when an optimal solution of a fresh
# build fails is_certified_optimal (see solve_lp). The simplex method checks
# feasibility on the scaled (and presolved) problem with absolute
# tolerances of 1e-7. With data of very different magnitudes (values from
# 10 to 5e6), a solution that passes there can be primal feasible but not
# optimal: in issue 13 a row dual of -3e-9 on an input row with values up
# to 5e6 left the efficiency score of an envelopment LP 5.5e-4 too high.
# Each set adds to the previous one: feasibility tolerances of 1e-10, then
# presolve off, then scaling off.
_STRICT_TOLERANCES = {'primal_feasibility_tolerance': 1e-10,
                      'dual_feasibility_tolerance': 1e-10}
STRICT_SOLVER_OPTIONS = (
    _STRICT_TOLERANCES,
    dict(_STRICT_TOLERANCES, presolve='off'),
    dict(_STRICT_TOLERANCES, presolve='off', simplex_scale_strategy=0),
)

# Relative tolerance of is_certified_optimal for primal and dual
# feasibility and for the gap between the primal and dual objectives. On
# the test data (including the 1000-DMU Book1) every measure stays below
# 1e-12, after hot starts as well as fresh builds. A solution that fails
# only costs a solve from scratch.
CERTIFICATE_TOLERANCE = 1e-9

# HiGHS options set for every DEA LP: the dual simplex method (which also
# gives a basic solution with dual values), and a fixed random seed so that
# results are the same on every run
_FIXED_HIGHS_OPTIONS = {'solver': 'simplex', 'random_seed': 0}


class _DEASolver(pulp.HiGHS):
    ''' HiGHS solver used for all DEA linear programs.

        Maximisation problems are passed to HiGHS as minimisation of the
        negated objective, and the signs of the dual values (constraint.pi)
        are flipped back afterwards; the LP's sense and objective are
        restored. This keeps dual values in one sign convention, whatever
        convention PuLP or the solver uses for maximisation problems (PuLP
        issue #21). Reduced costs and the objective value stored in PuLP's
        solve statistics are not converted; pyDEA uses neither.
    '''
    def actualSolve(self, lp, **kwargs):
        ''' Solves a given LP, see class description.
        '''
        return self._solve_as_minimisation(super().actualSolve, lp, **kwargs)

    def actualResolve(self, lp, **kwargs):
        ''' Solves a given LP again, updating the model HiGHS already holds
            (see pulp.LpProblem.resolve), see class description.
        '''
        return self._solve_as_minimisation(super().actualResolve, lp,
                                           **kwargs)

    def buildSolverModel(self, lp):
        ''' Builds the HiGHS model of a given LP from scratch.
        '''
        lp.pydea_model_reused = False
        super().buildSolverModel(lp)

    def applyChanges(self, lp, changes):
        ''' Updates the HiGHS model of a given LP with the edits made since
            its last solve (see pulp.LpProblem.resolve). With LP_REUSE set to
            'cold', the basis of the last solve is dropped afterwards.
        '''
        super().applyChanges(lp, changes)
        lp.pydea_model_reused = True
        if LP_REUSE == 'cold':
            lp.solverModel.clearSolver()

    @staticmethod
    def _solve_as_minimisation(solve, lp, **kwargs):
        if lp.sense != pulp.LpMaximize:
            return solve(lp, **kwargs)
        objective = lp.objective
        lp.sense = pulp.LpMinimize
        lp.objective = -objective
        try:
            result = solve(lp, **kwargs)
        finally:
            lp.objective = objective
            lp.sense = pulp.LpMaximize
        for constraint in lp.constraints():
            if constraint.pi is not None:
                constraint.pi = -constraint.pi
        return result


# solvers by their additional HiGHS options, see get_lp_solver
_lp_solvers = dict()


def get_lp_solver(options=None):
    ''' Returns the solver used for all DEA linear programs: HiGHS (through
        highspy, in the same process), with its output switched off.

        Args:
            options (dict of str to object, optional): additional HiGHS
                options, such as {'primal_feasibility_tolerance': 1e-10}.
                The same instance is returned for the same options. An
                unknown option or invalid value raises pulp.PulpSolverError
                when an LP is solved.

        Returns:
            pulp.LpSolver: solver instance to pass to LpProblem.solve().

        Raises:
            RuntimeError: if HiGHS (highspy) is not available.
    '''
    options = dict(options or {})
    key = tuple(sorted(options.items()))
    solver = _lp_solvers.get(key)
    if solver is not None:
        return solver
    solver_options = dict(_FIXED_HIGHS_OPTIONS)
    solver_options.update(options)
    solver = _DEASolver(msg=False, threads=HIGHS_THREADS, **solver_options)
    if not solver.available():
        raise RuntimeError('The HiGHS solver is not available. Install '
                           'PuLP with HiGHS: pip install "pulp[highs]".')
    _lp_solvers[key] = solver
    return solver


# counts of solve_lp(lp, reuse=True) calls that updated a HiGHS model in
# place ('reused'), and of those whose solution was rejected and solved
# again from scratch ('rejected'); for diagnostics and tests
lp_reuse_counts = {'reused': 0, 'rejected': 0}
# number of LPs solved again with STRICT_SOLVER_OPTIONS, and of those for
# which no solution passed is_certified_optimal (see solve_lp)
strict_solves = {'started': 0, 'uncertified': 0}


def solve_lp(lp_model, options=None, reuse=False):
    ''' Solves a given LP with the solver returned by get_lp_solver().
        The status is also stored in the LP (see get_lp_status), because
        model decorators share the LP, but not their attributes.

        Args:
            lp_model (pulp.LpProblem): linear program.
            options (dict of str to object, optional): additional HiGHS
                options, see get_lp_solver.
            reuse (bool, optional): if True, and the LP was last solved
                with the same options and only edited since, the HiGHS
                model is updated instead of built again, as LP_REUSE says.
                The solution of an updated model is accepted only if it is
                optimal and passes is_certified_optimal; otherwise the LP is
                solved again from scratch. Defaults to False.

        If HiGHS ends with model status "unknown" (it could not settle the
        LP), the LP is solved again from scratch with primal simplex
        (PRIMAL_SIMPLEX_OPTIONS) before a solver error is reported.

        An optimal solution of a fresh build that fails is_certified_optimal
        is solved again with each of STRICT_SOLVER_OPTIONS in turn, until
        one passes. If none does, the last optimal solution is kept, a
        warning is logged and lp_model.pydea_certified is False.

        Returns:
            int: LP status code (see pyDEA.core.utils.lp_utils).
    '''
    solver = get_lp_solver(options)
    fresh = True
    if reuse and LP_REUSE != 'off':
        status = _lp_status(lp_model, lp_model.resolve(solver))
        if getattr(lp_model, 'pydea_model_reused', False):
            lp_reuse_counts['reused'] += 1
            if (status == LP_STATUS_OPTIMAL and
                    is_certified_optimal(lp_model)):
                fresh = False
            else:
                lp_reuse_counts['rejected'] += 1
                logging.getLogger().info(
                    'Solution of an updated HiGHS model (status %s) was '
                    'rejected; solving the LP again from scratch.', status)
                status = _lp_status(lp_model, lp_model.solve(solver))
    else:
        status = _lp_status(lp_model, lp_model.solve(solver))
    lp_model.pydea_certified = True
    if (fresh and status == LP_STATUS_OPTIMAL and
            not is_certified_optimal(lp_model)):
        status = _solve_strictly(lp_model, options)
    if (status == LP_STATUS_UNDEFINED and
            _highs_model_status(lp_model) ==
            highspy.HighsModelStatus.kUnknown):
        primal_options = dict(options or {})
        primal_options.update(PRIMAL_SIMPLEX_OPTIONS)
        if primal_options != dict(options or {}):
            logging.getLogger().info(
                'HiGHS returned status unknown; solving the LP again with '
                'primal simplex.')
            status = _lp_status(
                lp_model, lp_model.solve(get_lp_solver(primal_options)))
    lp_model.pydea_lp_status = status
    return status


def _solve_strictly(lp_model, options):
    ''' Solves an LP whose optimal solution failed is_certified_optimal
        again with each of STRICT_SOLVER_OPTIONS (added to the given
        options) until a solution passes. See solve_lp.

        Args:
            lp_model (pulp.LpProblem): linear program.
            options (dict of str to object): HiGHS options of the first
                solve, or None.

        Returns:
            int: LP status code of the last solve.
    '''
    strict_solves['started'] += 1
    optimal_options = options
    status = LP_STATUS_OPTIMAL
    for strict_options in STRICT_SOLVER_OPTIONS:
        all_options = dict(options or {})
        all_options.update(strict_options)
        status = _lp_status(lp_model,
                            lp_model.solve(get_lp_solver(all_options)))
        if status == LP_STATUS_OPTIMAL:
            if is_certified_optimal(lp_model):
                return status
            optimal_options = all_options
    if status != LP_STATUS_OPTIMAL:
        # never report an LP that has an optimal solution as failed: solve
        # it again with the last options that gave one
        status = _lp_status(lp_model,
                            lp_model.solve(get_lp_solver(optimal_options)))
    strict_solves['uncertified'] += 1
    lp_model.pydea_certified = False
    logging.getLogger().warning(
        'HiGHS could not return a certified optimal solution of LP %s '
        '(status %s), even with stricter options; it may be inaccurate.',
        lp_model.name, status)
    return status


def _lp_status(lp_model, result):
    ''' Returns pyDEA's status code of a solve.

        Args:
            lp_model (pulp.LpProblem): linear program just solved by HiGHS.
            result (pulp.LpSolveStats): what solve() or resolve() returned.

        Returns:
            int: LP status code (see pyDEA.core.utils.lp_utils).
    '''
    status = int(result.status)
    if (status == LP_STATUS_UNDEFINED and
            _highs_model_status(lp_model) ==
            highspy.HighsModelStatus.kUnboundedOrInfeasible):
        status = LP_STATUS_INFEASIBLE_OR_UNBOUNDED
    return status


def is_certified_optimal(lp_model, tolerance=None):
    ''' Checks the last HiGHS solution of a given LP independently of the
        solver: the primal values must satisfy the rows and bounds of the
        model HiGHS holds, the dual values must be feasible for its dual,
        and the primal and dual objective values must agree. Together these
        prove the solution optimal, up to the tolerance.

        Row activities and reduced costs are recomputed from the model's
        matrix, not taken from HiGHS. Violations and the gap are measured
        relative to 1 plus the magnitude of the terms they are made of.

        Args:
            lp_model (pulp.LpProblem): linear program just solved by HiGHS
                (always a minimisation problem for HiGHS, see _DEASolver).
            tolerance (double, optional): relative tolerance, defaults to
                CERTIFICATE_TOLERANCE.

        Returns:
            bool: True if the solution is certified optimal.
    '''
    measures = certificate_measures(lp_model)
    if measures is None:
        return False
    if tolerance is None:
        tolerance = CERTIFICATE_TOLERANCE
    return max(measures.values()) <= tolerance


def certificate_measures(lp_model):
    ''' Returns the measures checked by is_certified_optimal.

        Args:
            lp_model (pulp.LpProblem): linear program just solved by HiGHS.

        Returns:
            dict of str to double: largest relative primal infeasibility
                ('primal'), largest relative dual infeasibility ('dual') and
                relative gap between primal and dual objective ('gap'); None
                if HiGHS has no primal and dual solution or the model is a
                maximisation problem.
    '''
    highs = lp_model.solverModel
    solution = highs.getSolution()
    lp = highs.getLp()
    if (not solution.value_valid or not solution.dual_valid or
            lp.sense_ != highspy.ObjSense.kMinimize):
        return None
    matrix = lp.a_matrix_
    if matrix.format_ != highspy.MatrixFormat.kColwise:
        return None
    inf = highspy.kHighsInf
    x = np.asarray(solution.col_value, dtype=np.float64)
    y = np.asarray(solution.row_dual, dtype=np.float64)
    cost = np.asarray(lp.col_cost_, dtype=np.float64)
    col_lower = np.asarray(lp.col_lower_, dtype=np.float64)
    col_upper = np.asarray(lp.col_upper_, dtype=np.float64)
    row_lower = np.asarray(lp.row_lower_, dtype=np.float64)
    row_upper = np.asarray(lp.row_upper_, dtype=np.float64)
    num_row = len(row_lower)
    num_col = len(x)
    # positions and indices in numpy's index type (np.repeat and
    # np.bincount accept no other on 32-bit Python, where it is int32)
    start = np.asarray(matrix.start_).astype(_INDEX_DTYPE)
    rows = np.asarray(matrix.index_).astype(_INDEX_DTYPE)[:start[-1]]
    values = np.asarray(matrix.value_, dtype=np.float64)[:start[-1]]
    cols = np.repeat(np.arange(num_col, dtype=_INDEX_DTYPE), np.diff(start))

    # primal feasibility of rows and columns
    terms = values * x[cols]
    activity = np.bincount(rows, weights=terms, minlength=num_row)
    row_size = 1 + np.bincount(rows, weights=np.abs(terms),
                               minlength=num_row)
    row_violation = np.maximum(row_lower - activity, activity - row_upper)
    col_violation = np.maximum(col_lower - x, x - col_upper)
    primal = max(_largest(row_violation / row_size),
                 _largest(col_violation / (1 + np.abs(x))))

    # dual feasibility: a positive dual (reduced cost) needs a finite lower
    # bound, a negative one a finite upper bound
    dual_terms = values * y[rows]
    reduced_cost = cost - np.bincount(cols, weights=dual_terms,
                                      minlength=num_col)
    col_size = 1 + np.abs(cost) + np.bincount(cols,
                                              weights=np.abs(dual_terms),
                                              minlength=num_col)
    row_bound = np.where(y > 0, row_lower, row_upper)
    col_bound = np.where(reduced_cost > 0, col_lower, col_upper)
    row_unbounded = np.abs(row_bound) >= inf
    col_unbounded = np.abs(col_bound) >= inf
    # a row dual of the wrong sign changes the reduced cost of each column
    # in the row by its coefficient times the dual, so the change is
    # measured against the column's size, as reduced costs are: in issue 13
    # a dual of -3e-9 on a row with coefficients up to 5e6 left the score
    # 5.5e-4 too high, though |y| / (1 + |y|) looked negligible
    wrong_sign_dual = np.where(row_unbounded, np.abs(y), 0)
    wrong_sign_effect = np.bincount(
        cols, weights=np.abs(values) * wrong_sign_dual[rows],
        minlength=num_col)
    dual = max(_largest(wrong_sign_dual / (1 + wrong_sign_dual)),
               _largest(wrong_sign_effect / col_size),
               _largest(np.where(col_unbounded, np.abs(reduced_cost), 0) /
                        col_size))

    # gap between the primal and dual objective values
    primal_terms = cost * x
    dual_parts = np.concatenate((
        y * np.where(row_unbounded, 0, row_bound),
        reduced_cost * np.where(col_unbounded, 0, col_bound)))
    gap = (abs(primal_terms.sum() - dual_parts.sum()) /
           (1 + np.abs(primal_terms).sum() + np.abs(dual_parts).sum()))
    return {'primal': primal, 'dual': dual, 'gap': gap}


# numpy's index type: int64 on 64-bit Python, int32 on 32-bit Python
_INDEX_DTYPE = np.intp


def _largest(array):
    ''' Largest value of an array, 0 for an empty array or if all values
        are negative, infinity if a value is NaN.
    '''
    if not len(array):
        return 0.0
    if np.isnan(array).any():
        return float('inf')
    return max(0.0, float(array.max()))


def _highs_model_status(lp_model):
    ''' Returns HiGHS's own status of the last solve of a given LP.

        PuLP reports HiGHS's "infeasible or unbounded" (the LP has no
        optimal solution, but HiGHS did not establish which of the two
        holds, typically in presolve) as undefined, together with solver
        errors; this status tells them apart.

        Args:
            lp_model (pulp.LpProblem): linear program solved by HiGHS.

        Returns:
            highspy.HighsModelStatus: model status.
    '''
    return lp_model.solverModel.getModelStatus()


def get_lp_status(lp_model):
    ''' Returns the status of the last solve_lp() call for a given LP.

        Args:
            lp_model (pulp.LpProblem): linear program.

        Returns:
            int: LP status code (see pyDEA.core.utils.lp_utils), "not solved"
                if the LP was not solved with solve_lp().
    '''
    return getattr(lp_model, 'pydea_lp_status', LP_STATUS_NOT_SOLVED)


def get_logger():
    ''' Gets a logger with all configuration specified in file ini-file.

        Returns:
            logger: configured logger
    '''
    # opening the resource raises a clear FileNotFoundError if it is
    # missing, unlike passing a path, which fileConfig silently skips
    with files(PACKAGE).joinpath(LOG_FILE).open('r') as logfile:
        fileConfig(logfile)
    return logging.getLogger()


def change_to_unique_name_if_needed(file_name):
    ''' Given a file name, this function checks if there is a file with
        such a name, and generates a new unique name if the file exists.

        Args:
            file_name (str): file name

        Returns:
            str: if given file does not exist, this file name is returned.
                If given file exists, the unique incremented file name is
                returned.
    '''
    if os.path.exists(file_name):
        i = 1
        base_name, file_extension = os.path.splitext(file_name)
        file_name = '{0}_{1}{2}'.format(base_name, i, file_extension)
        while os.path.exists(file_name):
            i += 1
            file_name = '{0}_{1}{2}'.format(base_name, i, file_extension)
    return file_name


def create_unique_file(file_name, folder=False):
    ''' Creates an empty file with a given name, or with the first free
        name that change_to_unique_name_if_needed would give (file_1.ext,
        file_2.ext, ...) if the name is taken.

        The file is created with exclusive access, so two processes that
        write to the same folder at the same time never get the same name
        (checking first and creating afterwards leaves a gap in which
        another process can take the name).

        Args:
            file_name (str): file name.
            folder (bool, optional): True to create a folder named as the
                file without its extension instead (csv output, see
                TxtWriter). A name is free if neither the file nor the
                folder exists. Defaults to False.

        Returns:
            str: name of the file, with its extension also if a folder was
                created.
    '''
    base_name, file_extension = os.path.splitext(file_name)
    candidate = file_name
    i = 0
    while True:
        try:
            if folder:
                if os.path.exists(candidate):
                    raise FileExistsError(candidate)
                os.mkdir(os.path.splitext(candidate)[0])
            else:
                open(candidate, 'x').close()
            return candidate
        except FileExistsError:
            i += 1
            candidate = '{0}_{1}{2}'.format(base_name, i, file_extension)


def clean_up_pickled_files():
    ''' Removes p-files from temporary folder.

        PuLP writes its own temporary (mps, sol) files to the system temp
        directory and deletes them itself, so no other cleanup is needed.
    '''
    if os.path.exists(TMP_FOLDER):
        filelist = [f for f in os.listdir(TMP_FOLDER) if f.endswith('.p')]
        for f in filelist:
            os.remove(os.path.join(TMP_FOLDER, f))


def format_data(data):
    ''' Formats floating point number to 6 digits. Text is kept as it
        is, also when it reads as a number (a DMU name such as '001').

        Args:
            data (str or double): data that must be formatted

        Returns:
            str: formatted data.

        Example:
            >>> format_data(1.222222222222222)
            >>> '1.222222'
            >>> format_data('str')
            >>> 'str'
            >>> format_data(0.123456789)
            >>> '0.123457'
            >>> format_data('0.05')
            >>> '0.05'
    '''
    if isinstance(data, str):
        return data
    try:
        float_data = float(data)
    except ValueError:
        return str(data)
    else:
        return '%.6f' % float_data


def auto_name_if_needed(params, output_format, new_output_dir='',
                        claim=False):
    ''' Creates an automatic name for solution file based on current
        parameter values, if OUTPUT_FILE is empty or set to auto.

        Args:
            params (Parameters): parameters
            output_format (str): output format of solution file that
                should be used. Allowed values: xlsx, csv
            new_output_dir (str, optional): directory where solution must be
                stored. It should be specified if it is different from current
                folder. Defaults to empty string.
            claim (bool, optional): True to claim an automatic name with
                create_unique_file: an empty xlsx file that the workbook is
                saved over, or the folder that csv files are written to (see
                TxtWriter). Another run in the same folder at the same time
                then picks another name. Defaults to False: the name is only
                checked, and may be taken by the time it is used.

        Returns:
            str: automatic name if OUTPUT_FILE is empty or set to auto in
                parameters.

        Raises:
            ValueError: if output_format is not 'xlsx' or 'csv'.
    '''
    output_name = params.get_parameter_value('OUTPUT_FILE')
    if output_name.lower() == 'auto' or output_name.strip() == '':
        input_file_name = params.get_parameter_value('DATA_FILE')
        input_base_name = os.path.basename(input_file_name)
        input_base_name, ext_tmp = os.path.splitext(input_base_name)
        ext = output_format
        if ext not in ['xlsx', 'csv']:
            raise ValueError('{0} is not supported output format'.format(ext))
        output_name = os.path.join(new_output_dir,
                                   input_base_name + '_result.' + ext)
        if claim:
            output_name = create_unique_file(output_name,
                                             folder=(ext == 'csv'))
        else:
            output_name = change_to_unique_name_if_needed(output_name)
    return output_name


def calculate_nb_pages(nb_data_rows, nb_table_rows):
    ''' Calculates number of pages given number of data rows and number of rows
        in the table.

        Note:
            first row is reserved for categories.

        Args:
            nb_data_rows (int): number of data rows.

                Warning:
                    It must be a positive number. Otherwise the function
                    will return incorrect value.

            nb_table_rows (int): number of rows in the table.

                Warning:
                    It must be a positive number. Otherwise the function
                    will return incorrect value.

        Returns:
            int: number of pages

        Example:
            >>> calculate_nb_pages(100, 10)
            >>> 12
            >>> calculate_nb_pages(25, 20)
            >>> 2
            >>> calculate_nb_pages(0, 20)
            >>> 1
            >>> calculate_nb_pages(10, 25):
            >>> 1

    '''
    if nb_table_rows:
        base = int(nb_data_rows / (nb_table_rows - 1))
        if nb_data_rows % (nb_table_rows - 1) != 0:
            base += 1
        return max(base, 1)
    return 0


def calculate_start_row_index(curr_page, nb_table_rows):
    ''' Calculates row index of data that will be displayed given
        current page and number of rows in the table.

        Note:
            The first row of the table is reserved for displaying categories.

        Args:
            curr_page (int): current page number. Pages start from 1.
            nb_table_rows (int): number of rows in the table.

        Returns:
            int: data row index
    '''
    if (curr_page == 0):
        return 0
    return (curr_page - 1) * (nb_table_rows - 1)


def validate_category_name(name, category_index, current_categories):
    ''' Checks if given category name is valid. Name is valid if it is not
        a number, if it does not contain semicolon and if it is not duplicated.

        Args:
            name (str): category name.
            category_index (int): index of this category in the list of
                current categories.
            current_categories (list of str): list of current categories.

        Returns:
            str: given category name if this name is valid, empty
                string otherwise.

        Example:
            >>> validate_category_name('I1n', 0, ['I1n', 'I2', 'O2])
            >>> 'I1n'
            >>> validate_category_name('I1n;', 0, ['I1n;', 'I2', 'O2])
            >>> ''
            >>> validate_category_name('1.2', 0, ['1.2', 'I2', 'O2])
            >>> ''
            >>> validate_category_name('I1n', 0, ['I1n', 'I1n', 'O2])
            >>> ''
    '''
    try:
        float(name)
    except ValueError:
        if ';' in name:
            return ''
        for index, category in enumerate(current_categories):
            if index != category_index and category == name:
                return ''
        return name
    else:
        return ''


def on_canvas_resize(canvas):
    ''' This function updates scroll region of the canvas.
        It should be called on canvas resize.

        Args:
            canvas (Canvas): canvas
    '''
    canvas.update_idletasks()
    yscroll = 0
    xscroll = 0
    if canvas.bbox(ALL)[2] > canvas.winfo_width():
        yscroll = canvas.bbox(ALL)[2]
    if canvas.bbox(ALL)[3] > canvas.winfo_height():
        xscroll = canvas.bbox(ALL)[3]
    canvas['scrollregion'] = (0, 0, yscroll, xscroll)


def center_window(widget, width=None, height=None):
    ''' Centres widget in the middle of the screen.

        Args:
            widget (Tk object): widget that needs to be centred.
            width (int, optional): width of the widget that should be used.
                If not specified, widget width is used.
            height (int, optional): height of the widget that should be used.
                If not specified, widget width is used.
    '''
    widget.withdraw()
    widget.update_idletasks()
    if width is None:
        width = widget.winfo_reqwidth()

    if height is None:
        height = widget.winfo_reqheight()

    sw = widget.winfo_screenwidth()
    sh = widget.winfo_screenheight()

    x = (sw - width)/2
    y = (sh - height)/2
    widget.geometry('%dx%d+%d+%d' % (width, height, x, y))
    widget.deiconify()


# returns to scale, in the order in which models are built and written:
# constant, variable, non-increasing (sum of lambdas <= 1) and
# non-decreasing (sum of lambdas >= 1)
RTS_CRS = 'CRS'
RTS_VRS = 'VRS'
RTS_NIRS = 'NIRS'
RTS_NDRS = 'NDRS'
RETURNS_TO_SCALE = (RTS_CRS, RTS_VRS, RTS_NIRS, RTS_NDRS)
# value of RETURN_TO_SCALE in parameter files written before NIRS and NDRS
# existed; it means CRS and VRS
RTS_BOTH = 'both'


def parse_returns_to_scale(value):
    ''' Parses the value of parameter RETURN_TO_SCALE. The value is one
        returns to scale (CRS, VRS, NIRS or NDRS) or several of them
        separated by semicolons, such as CRS;VRS;NIRS. The old value
        both means CRS;VRS. Case is ignored.

        Args:
            value (str): value of parameter RETURN_TO_SCALE.

        Returns:
            list of str: the chosen returns to scale, without duplicates,
                in the order of RETURNS_TO_SCALE.

        Raises:
            ValueError: if the value is empty or names an unknown returns
                to scale.
    '''
    chosen = set()
    for elem in value.split(';'):
        elem = elem.strip()
        if not elem:
            continue
        if elem.lower() == RTS_BOTH:
            chosen.update((RTS_CRS, RTS_VRS))
            continue
        for rts in RETURNS_TO_SCALE:
            if elem.upper() == rts:
                chosen.add(rts)
                break
        else:
            raise ValueError(
                'Unexpected value <{0}> of parameter <RETURN_TO_SCALE>. '
                'Allowed values are {1}, separated by semicolons'.format(
                    elem, ', '.join(RETURNS_TO_SCALE)))
    if not chosen:
        raise ValueError('Parameter <RETURN_TO_SCALE> must name at least '
                         'one returns to scale: {0}'.format(
                             ', '.join(RETURNS_TO_SCALE)))
    return [rts for rts in RETURNS_TO_SCALE if rts in chosen]


def create_params_str(params):
    ''' Creates string from values of ORIENTATION and RETURN_TO_SCALE
        specified in parameters. SBM models are marked as such, so that
        they are never mistaken for radial models in the output.

        Args:
            params (Parameters): parameters.
    '''
    orientation = params.get_parameter_value('ORIENTATION')
    rts = params.get_parameter_value('RETURN_TO_SCALE')
    if params.get_parameter_value('MODEL_TYPE').strip() == 'SBM':
        if orientation == 'non':
            return 'SBM non-oriented, {0}'.format(rts)
        return 'SBM {0} orientation, {1}'.format(orientation, rts)
    return '{0} orientation, {1}'.format(orientation, rts)


def is_valid_coeff(coeff):
    ''' Checks if given coefficient is valid. Valid coefficient is positive
        floating point or integer number; infinity and NaN are not valid.

        Args:
            coeff (double): data coefficient.

        Returns:
            int: 1, if coefficient is valid, 0 if coefficient is zero,
                -1, if coefficient is invalid.
    '''
    try:
        coeff = float(coeff)
        if coeff < 0 or not math.isfinite(coeff):
            return NOT_VALID_COEFF
        elif coeff == 0:
            return WARNING_COEFF
        else:
            return VALID_COEFF
    except (TypeError, ValueError):
        return NOT_VALID_COEFF


def is_efficient(efficiency_score, lambda_variable):
    ''' Checks if dmu with given efficiency score and value of
        lambda variable is efficient.

        Args:
            efficiency_score (double): efficiency spyDEA.core.
            lambda_variable (double): value of lambda variable corresponding
                to DMU under consideration.

        Returns:
            bool: True if DMU is efficient, False otherwise.

        Example:
            >>> is_efficient(1, 1)
            True
            >>> is_efficient(0.5, 0)
            False
            >>> is_efficient(0.9999999, 1)
            True
            >>> is_efficient(1.0000001, 1)
            True

    '''
    if efficiency_score == 1:
        return True
    if lambda_variable > ZERO_TOLERANCE:
        return True
    # it seems that lambda_variable is not ultimate indication of efficiency
    if efficiency_score > 1:
        return True
    return False


def check_input_and_output_categories(input_data):
    ''' Raises ValueError if input or output categories are empty.

        Args:
            input_data (InputData): objects that stores all input data.

        Raises:
            ValueError: if input or output categories are empty.
    '''
    if (len(input_data.input_categories) == 0 or
            len(input_data.output_categories) == 0):
        raise ValueError('Both input and output categories must be specified')


# a value at or below this fraction of the largest absolute value of its
# category is taken as 0 when explaining results; HiGHS drops matrix
# entries of 1e-9 or less in absolute value
NEGLIGIBLE_VALUE_RATIO = 1e-9

# values of parameter MISSING_VALUES: what a run does with a DMU that has
# no value for a category the model uses (see parse_missing_values)
MISSING_LEAVE_OUT = 'leave out'
MISSING_DUMMY_VALUES = 'dummy values'
MISSING_VALUES_OPTIONS = (MISSING_LEAVE_OUT, MISSING_DUMMY_VALUES)


def parse_missing_values(value):
    ''' Parses parameter MISSING_VALUES.

        * 'leave out' (or empty, as in parameter files written before the
          parameter existed): the DMU is left out of the run (see
          read_data.leave_out_missing_values).
        * 'dummy values': the DMU stays; its missing output is coded as 0
          and its missing input as a very large number, so that the missing
          value does not count (Kuosmanen 2009, see
          read_data.code_missing_values and models.missing_inputs).

        Args:
            value (str): parameter value.

        Returns:
            str: MISSING_LEAVE_OUT or MISSING_DUMMY_VALUES.

        Raises:
            ValueError: for any other value.
    '''
    value = value.strip().lower()
    if not value:
        return MISSING_LEAVE_OUT
    if value in MISSING_VALUES_OPTIONS:
        return value
    raise ValueError('Parameter MISSING_VALUES must be {0}, not <{1}>'.format(
        ' or '.join(MISSING_VALUES_OPTIONS), value))


def is_negligible_value(input_data, dmu_code, category):
    ''' Checks if the value of a category for a given DMU is 0, or so
        close to 0 compared with the other values of the category (at most
        NEGLIGIBLE_VALUE_RATIO times the largest absolute value) that it
        acts as 0 in the LPs.

        Args:
            input_data (InputData): input data.
            dmu_code (str): DMU code.
            category (str): category name.

        Returns:
            bool: True if the value is 0 or negligible.
    '''
    coefficients = input_data.coefficients
    value = abs(coefficients[dmu_code, category])
    if value == 0:
        return True
    # dummy values of missing data (see InputData.is_missing) are not data;
    # the DMU itself is not in DMU_codes in a super efficiency model
    largest = max([value] + [abs(coefficients[dmu, category])
                             for dmu in input_data.DMU_codes
                             if not input_data.is_missing(dmu, category)])
    return value <= NEGLIGIBLE_VALUE_RATIO * largest


def add_virtual_restriction_warnings(input_data, bounds, dmu_code,
                                     model_solution):
    ''' Explains why a DMU has no optimal solution under virtual weight
        restrictions (nothing is added if it has one): a lower bound
        lower_bound <= x * w above 0 on the virtual weight of a category
        cannot be met if the DMU's value x of that category is 0 (or
        negligible, see is_negligible_value).

        The warning is recorded in the solution and logged.

        Args:
            input_data (InputData): input data.
            bounds (dict of str to tuple of double, double): parsed virtual
                weight restrictions: category to (lower, upper) bound.
            dmu_code (str): DMU code.
            model_solution (Solution): solution to add the warnings to.
    '''
    if model_solution.lp_status.get(dmu_code) == LP_STATUS_OPTIMAL:
        return
    for category, (lower_bound, _) in bounds.items():
        # the restriction of a missing value is relaxed (see
        # is_restriction_relaxed)
        if (lower_bound is not None and lower_bound > 0 and
                not input_data.is_missing(dmu_code, category) and
                is_negligible_value(input_data, dmu_code, category)):
            message = ('Virtual weight restriction {0} >= {1} cannot be '
                       'met: the value of {0} is 0 or close to 0 for this '
                       'DMU'.format(category, lower_bound))
            model_solution.add_numerical_warning(dmu_code, message)
            logging.getLogger().warning(
                'DMU %s: %s', input_data.get_dmu_user_name(dmu_code), message)


def is_restriction_relaxed(input_data, dmu_code, categories):
    ''' Checks if a weight restriction on given categories is relaxed for
        a given DMU: it is when the DMU has no value for one of them (a
        dummy value stands for it, see InputData.is_missing). Kuosmanen
        (2009) relaxes the restriction for such a DMU, so that the dummy
        value does not count, as without restrictions.

        Args:
            input_data (InputData): input data.
            dmu_code (str): DMU code.
            categories (list of str): categories of the restriction.

        Returns:
            bool: True if the restriction is relaxed for this DMU.
    '''
    return any(input_data.is_missing(dmu_code, category)
               for category in categories)


def check_categories(categories_to_ckeck, categories, message=''):
    ''' Raises ValueError if at least one of the given categories is not
        present in categories list.

        Args:
            categories_to_ckeck (list of str): list of categories that must
                be checked.
            categories (list of str): list of current categories.
            message (str, optional): message that must be shown if ValueError
                is raised.

        Raises:
            ValueError: if at least one of the categories is not present in
                the list of current categories.

        Example:
            >>> check_categories(['I1', 'I2'], ['I1', 'O1', 'O2'])
            >>> ValueError
            >>> check_categories(['I1', 'O2'], ['I1', 'O1', 'O2'])
            >>>
    '''
    for category in categories_to_ckeck:
        if category not in categories:
            if not message:
                message = ('Category <{0}> is not present in categories: {1}'.
                           format(category, categories))
            raise ValueError(message)


def check_some_categories_discretionary(non_discretionary_categories,
                                        categories, side):
    ''' Raises ValueError if every category of the oriented side is
        non-discretionary. The efficiency score (theta, phi or the SBM
        average) then measures nothing: in the envelopment form theta
        appears in no constraint, in the multiplier form the normalisation
        has no variable.

        Args:
            non_discretionary_categories (set of str): non-discretionary
                categories.
            categories (set of str): categories of the oriented side, e.g.
                the input categories of an input-oriented model.
            side (str): name of the oriented side used in the message,
                e.g. input, output or input or output.

        Raises:
            ValueError: if every category in categories is
                non-discretionary.
    '''
    if categories and set(categories) <= set(non_discretionary_categories):
        raise ValueError('Too many non-discretionary categories. At least'
                         ' one {0} must be discretionary'.format(side))


# HiGHS takes bounds and objective coefficients of 1e20 or more as
# infinite, so weight restrictions must stay below this
MAX_RESTRICTION_BOUND = 1e20


def parse_restriction_bound(value, constraint):
    ''' Converts the bound of a weight restriction to a number.

        Args:
            value (str): text of the bound.
            constraint (str): the whole restriction, for messages.

        Returns:
            double: the bound.

        Raises:
            ValueError: if the bound is not a number, not finite, or too
                large for the solver (MAX_RESTRICTION_BOUND or more).
    '''
    try:
        bound = float(value)
    except ValueError:
        raise ValueError('Weight restriction <{0}> needs a number as its '
                         'bound, not <{1}>'.format(constraint,
                                                   value.strip()))
    if not math.isfinite(bound):
        raise ValueError('Weight restriction <{0}> needs a finite number as '
                         'its bound'.format(constraint))
    if abs(bound) >= MAX_RESTRICTION_BOUND:
        raise ValueError('The bound of weight restriction <{0}> is too large '
                         'for the solver: it must be less than {1:g}'.format(
                             constraint, MAX_RESTRICTION_BOUND))
    return bound


def parse_multiplier_model_tolerance(value):
    ''' Converts the value of parameter MULTIPLIER_MODEL_TOLERANCE (the
        lower bound of the weights in the multiplier form) to a number.

        Args:
            value (str): value of the parameter.

        Returns:
            double: the tolerance.

        Raises:
            ValueError: if the value is empty, not a number, not finite or
                negative.
    '''
    name = 'MULTIPLIER_MODEL_TOLERANCE'
    text = (value or '').strip()
    if not text:
        raise ValueError('Parameter <{0}> must be set for the multiplier '
                         'form, for example to 0'.format(name))
    try:
        tolerance = float(text)
    except ValueError:
        raise ValueError('Parameter <{0}> must be a number, not <{1}>'.format(
            name, text))
    if not math.isfinite(tolerance):
        raise ValueError('Parameter <{0}> must be a finite number, not '
                         '<{1}>'.format(name, text))
    if tolerance < 0:
        raise ValueError('Parameter <{0}> must be 0 or more, not '
                         '<{1}>'.format(name, text))
    return tolerance


def describe_run_error(error):
    ''' Returns the message shown to the user for an error that stopped a
        run. HiGHS refuses an LP whose matrix has a coefficient of 1e15 or
        more (PuLP then raises "HiGHS: cannot add the constraints, check for
        very large coefficients"); the message says which inputs to check.

        Args:
            error (Exception): the error.

        Returns:
            str: message.
    '''
    text = str(error)
    if isinstance(error, pulp.PulpSolverError) and 'cannot add' in text:
        return ('The solver cannot accept the linear program: check the '
                'data and the weight restrictions for very large values '
                '(1e15 or more) or values very close to 0. ({0})'.format(
                    text))
    return text


def add_bound(bounds, key, bound, stricter):
    ''' Adds the bound of a weight restriction to bounds. If there is one
        for the same key already, the stricter of the two is kept.

        Args:
            bounds (dict of str or tuple of str, str to double): lower or
                upper bounds parsed so far.
            key (str or tuple of str, str): category, or the two categories
                of a price ratio.
            bound (double): the bound.
            stricter (function): max for lower bounds, min for upper bounds.

        Example:
            >>> bounds = {'I1': 5}
            >>> add_bound(bounds, 'I1', 7, min)
            >>> bounds
            >>> {'I1': 5}
    '''
    bounds[key] = stricter(bounds.get(key, bound), bound)


def parse_price_ratio(elem, value, constraint, categories, bounds,
                      stricter=max):
    ''' Parses price ratio constraints and writes result to bounds.
        This function is internal utility function that is used for parsing
        weight restrictions in parse_constraint().

        Args:
            elem (str): string that describes left hand side of price ratio
                constraint.
            value (str): string that describes right hand side of price
                ratio constraint.
            constraint (str): string that describes entire constraint.
            categories (set of str): set of current categories.
            bounds (dict of tuple of str, str to str or empty dictionary):
                dictionary where parsed constraint will be written.
            stricter (function, optional): max if bounds has lower bounds,
                min if it has upper bounds, see add_bound. Defaults to max.

        Raises:
            ValueError: if constraint cannot be parsed.

        Example:
            >>> bounds = dict()
            >>> s = set(['I1', 'I2', 'O1', 'O2'])
            >>> parse_price_ratio('I1/I2', '5', 'I1/I2 >= 5', s, bounds)
            >>> bounds
            >>> {('I1', 'I2'): 5}
    '''
    two_categories = elem.split('/')
    if len(two_categories) != 2:
        raise ValueError('Cannot parse constraint: {0}'.format(
                         constraint))
    two_categories[0] = two_categories[0].strip()
    two_categories[1] = two_categories[1].strip()
    if (two_categories[0] not in categories or
            two_categories[1] not in categories):
        raise ValueError('Incorrect constraint, category does not'
                         ' exist: {0}'.format(
                            constraint))
    key = two_categories[0], two_categories[1]
    add_bound(bounds, key, parse_restriction_bound(value, constraint),
              stricter)


def parse_constraint(constraint, split_str, new_bounds_lb, new_bounds_ub,
                     categories):
    ''' Parses weight restriction constraint. This is internal utility function
        that is used in create_bounds().

        Args:
            constraint (str): constraint that needs to be parsed.
            split_str (str): '>=' or '<='.
            new_bounds_lb (dict of tuple of str, str to str or empty
                dictionary): dictionary where parsed constraint will be written.
                This dictionary will be filled if split_str is '>='.
            new_bounds_ub (dict of tuple of str, str to str or empty
                dictionary): dictionary where parsed constraint will be written.
                This dictionary will be filled if  split_str is '<='.
            categories (set of str): set of current categories.

        Returns:
            bool: True if split_str was found in constraint, False otherwise.

        Raises:
            ValueError: if constraint cannot be parsed.

        Example:
            >>> new_bounds_lb = dict()
            >>> new_bounds_ub = dict()
            >>> s = set(['I1', 'I2', 'O1', 'O2'])
            >>> constr = 'I1 >= 5'
            >>> parse_constraint(constr, '>=', new_bounds_lb, new_bounds_ub, s)
            >>> True
            >>> new_bounds_lb
            >>> {'I1': 5}
            >>> new_bounds_ub
            >>> {}
    '''
    found = False
    if constraint.find('<=') != -1:
        first = 0
    elif constraint.find('>=') != -1:
        first = 1
    else:
        raise ValueError('Unexpected constraint type,'
                         ' supported types >= and <=')
    lq = constraint.find(split_str)
    if lq != -1:
        found = True
        elements = [elem.strip() for elem in constraint.split(split_str)]
        if len(elements) != 2:
            raise ValueError('Cannot parse constraint: {0}'.format(
                             constraint))

        if elements[first].find('/') != -1:
            parse_price_ratio(elements[first], elements[1 - first],
                              constraint, categories, new_bounds_ub, min)
        elif elements[1 - first].find('/') != -1:
            parse_price_ratio(elements[1 - first], elements[first],
                              constraint, categories, new_bounds_lb, max)
        else:
            if elements[first] in categories:
                add_bound(new_bounds_ub, elements[first],
                          parse_restriction_bound(elements[1 - first],
                                                  constraint), min)
            elif elements[1 - first] in categories:
                add_bound(new_bounds_lb, elements[1 - first],
                          parse_restriction_bound(elements[first],
                                                  constraint), max)
            else:
                raise ValueError('Incorrect constraint, category does not'
                                 ' exist: {0}'.format(
                                     constraint))
    return found


def create_bounds(constraints, categories):
    ''' Creates proper data structures after parsing all constraints. If
        there are several lower or several upper bounds on the same category
        or price ratio, the strictest is used: the largest lower bound and
        the smallest upper bound.

        Args:
            constraints (list of str): list of constraints to parse.
            categories (set of str): set of current categories.

        Returns:
            dict of str to tuple of double,
                double or dict of tuple of str,
                str to tuple of double, double:
                dictionary with parsed values of constraints.

        Raises:
            ValueError: if some of the constraints cannot be parsed.

        Example:
            >>> categories = set(['I1', 'I2', 'O1', 'O2'])
            >>> constraints = ['I1 <= 10', 'I1 >= 2', 'O1 >= 3', 'O2 <= 7']
            >>> create_bounds(constraints, categories)
            >>> {'I1': (2, 10), 'O1': (3, None), 'O2': (None, 7)}
            >>> ratio_bounds = ['I1/I2 <= 10', 'I1/I2 >= 1',
                                'O2/O1 >= 0.2', 'O1/O2 <= 0.5']
            >>> create_bounds(ratio_bounds, categories)
            >>> {('I1', 'I2'): (1, 10), ('O2', 'O1'): (0.2, None),
                 ('O1', 'O2'): (None, 0.5)}
    '''
    new_bounds_lb = dict()
    new_bounds_ub = dict()
    for constraint in constraints:
        lq = parse_constraint(constraint, '<=', new_bounds_lb, new_bounds_ub,
                              categories)
        gq = parse_constraint(constraint, '>=', new_bounds_lb, new_bounds_ub,
                              categories)
        if not (lq or gq):
            raise ValueError('Cannot parse constraint: {0}'.format(
                             constraint))

    new_bounds = dict()
    for lb_key, lb_value in new_bounds_lb.items():
        new_bounds[lb_key] = lb_value, new_bounds_ub.get(lb_key, None)

    for up_key, up_value in new_bounds_ub.items():
        new_bounds[up_key] = new_bounds_lb.get(up_key, None), up_value

    assert new_bounds
    return new_bounds


def contraint_is_price_ratio_type(bounds_key):
    ''' Checks if given parameter is a tuple with two elements. In the case of price
        ratio weight restrictions key of bounds dictionary will be a tuple with two
        elements.

        Args:
            tuple of str: tuple with elements.

        Returns:
            bool: true if given element is a tuple with two elements, false otherwise.
    '''
    return isinstance(bounds_key, tuple) and len(bounds_key) == 2


def get_price_ratio_categories(val):
    ''' Parses price ratio categories.

        Args:
            val (str): string with price ratio categories.

        Returns:
            tuple of str, str: tuple with categories in numerator and
                denominator respectively.

        Example:
            >>> get_price_ratio_categories('I1/ I2')
            >>> ('I1', 'I2')
            >>> get_price_ratio_categories('   I1   /  I2  ')
            >>> ('I1', 'I2')
            >>> get_price_ratio_categories('  name with spaces / I2')
            >>> ('name with spaces', 'I2')

        Warning:
            If val does not contain / or has more than one /, the
            function will fail with assert.
    '''
    elements = [elem.strip() for elem in val.split('/')]
    assert len(elements) == 2
    return elements[0], elements[1]


def find_category_name_in_restrictions(val):
    ''' Finds category name in the given constraint.

        Args:
            val (str): string that contains one category name.

        Returns:
            tuple of str, int: category name and index. Index is 0 if
                category name is on the left hand side of the constraint,
                non-zero if category name is on the right hand side.
                In the latter case, index correspond
                to the position of the category name in the constraint.

        Example:
            >>> find_category_name_in_restrictions('I1 <= 7')
            >>> ('I1', 0)
            >>> find_category_name_in_restrictions('  I1  <=  7.8 ')
            >>> ('I1', 0)
            >>> find_category_name_in_restrictions('  category name with spaces  <=  7.8 ')
            >>> ('category name with spaces', 0)
            >>> find_category_name_in_restrictions('7.8 >= I2')
            >>> ('I2', 7)
            >>> find_category_name_in_restrictions('7.8 >=       I2')
            >>> ('I2', 13)
            >>> find_category_name_in_restrictions('I1/O2 >= 0.5')
            >>> ('I1/O2', 0)

        Warning:
            It is assumed that given constraint is a valid constraint with
            category name. If invalid value is given, the function will fail or
            return incorrect value

    '''
    split_val = '<='
    if '>=' in val:
        split_val = '>='
    elements = [elem for elem in val.split(split_val)]
    assert len(elements) == 2
    category = elements[0].strip()
    index = 0
    try:
        float(elements[1])
    except ValueError:
        category = elements[1].strip()
        print('category [{0}], after split [{1}]'.format(category, elements[1]))
        print('index', elements[1].index(category))
        index += len(elements[0]) + 2 + elements[1].index(category)
    return category, index
