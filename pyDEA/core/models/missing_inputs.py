''' This module contains the exact treatment of missing inputs coded by
    dummy values (see read_data.code_missing_values).

    Kuosmanen ("Data envelopment analysis with missing data", JORS 60,
    2009) codes a missing input by a "sufficiently large" number M. What a
    model gives as M grows without bound does not depend on M, and it is
    what MissingInputs builds into the LP of each DMU k:

    - a DMU that has no value for an input that DMU k has cannot be a peer
      of DMU k (in the envelopment form its lambda variable is fixed at 0,
      in the multiplier form its constraint is relaxed);
    - in the row of an input that DMU k has no value for (in the
      multiplier form: in the column of its weight), every observed value
      is negligible next to M and becomes 0, and every dummy value,
      including DMU k's own, is the same, so its size does not matter.

    No finite M is large enough on data whose values differ by many
    orders of magnitude, and a very large one makes the solver unreliable,
    so the dummy value is only a placeholder of a sensible size.
'''
from pyDEA.core.utils.lp_utils import (add_to_constraint, get_constraint,
                                      get_constraint_coefficient,
                                      set_constraint_coefficient)


class MissingInputs(object):
    ''' Changes an LP for each DMU as the module docstring describes. A
        new instance must be created with each new LP.

        Attributes:
            input_data (InputData): input data.
            missing_by_category (dict of str to set of str): maps each input
                category with missing values to the codes of the DMUs that
                have no value for it.
            dmus_with_missing_inputs (set of str): codes of the DMUs with
                at least one missing input.

        Args:
            input_data (InputData): input data.
    '''
    def __init__(self, input_data):
        self.input_data = input_data
        self.missing_by_category = dict()
        for dmu_code, category in input_data.missing_values:
            if category in input_data.input_categories:
                self.missing_by_category.setdefault(category, set()).add(
                    dmu_code)
        self.dmus_with_missing_inputs = set().union(
            *self.missing_by_category.values())
        # saved coefficients of the observed values of a category, while
        # they are 0
        self._saved = dict()

    def __bool__(self):
        return bool(self.missing_by_category)

    def excluded_dmus(self, dmu_code):
        ''' Returns the DMUs that cannot be peers of a given DMU: those
            with no value for an input that the DMU has.

            Args:
                dmu_code (str): DMU code.

            Returns:
                set of str: DMU codes.
        '''
        excluded = set()
        for dmus in self.missing_by_category.values():
            if dmu_code not in dmus:
                excluded |= dmus
        return excluded

    def update_observed_coefficients(self, lp_model, dmu_code, category,
                                     entries):
        ''' Sets the coefficients of the observed values of a given input
            category to 0 if a given DMU has no value for it, and back to
            their values otherwise.

            Args:
                lp_model (pulp.LpProblem): linear program.
                dmu_code (str): code of the DMU whose LP it is.
                category (str): input category with missing values.
                entries (list of tuple of str, pulp.LpVariable, str):
                    constraint name, variable and DMU code of each
                    coefficient that holds a value of the category.
        '''
        missing = self.missing_by_category[category]
        to_zero = dmu_code in missing
        if to_zero == (category in self._saved):
            return
        if to_zero:
            saved = []
            for name, variable, dmu in entries:
                if dmu in missing:
                    continue
                constraint = get_constraint(lp_model, name)
                saved.append((constraint, variable,
                              get_constraint_coefficient(constraint,
                                                         variable)))
                set_constraint_coefficient(constraint, variable, 0)
            self._saved[category] = saved
        else:
            for constraint, variable, value in self._saved.pop(category):
                set_constraint_coefficient(constraint, variable, value)

    def update_envelopment(self, lp_model, dmu_code, lambda_variables,
                           constraint_names):
        ''' Changes an envelopment LP (or an SBM LP) for a given DMU.

            Args:
                lp_model (pulp.LpProblem): linear program.
                dmu_code (str): DMU code.
                lambda_variables (dict of str to pulp.LpVariable): maps DMU
                    codes to lambda variables (other keys are ignored).
                constraint_names (dict of str to str): maps each category
                    to the name of its constraint.
        '''
        if not self:
            return
        excluded = self.excluded_dmus(dmu_code)
        for dmu in self.dmus_with_missing_inputs:
            variable = lambda_variables.get(dmu)
            if variable is not None:
                variable.upBound = 0 if dmu in excluded else None
        dmu_codes = self.input_data.DMU_codes
        for category in self.missing_by_category:
            name = constraint_names[category]
            self.update_observed_coefficients(
                lp_model, dmu_code, category,
                [(name, lambda_variables[dmu], dmu) for dmu in dmu_codes
                 if dmu in lambda_variables])

    def update_multiplier(self, lp_model, dmu_code, input_variables,
                          dmu_constraint_names, relaxation_variables):
        ''' Changes a multiplier LP for a given DMU.

            Args:
                lp_model (pulp.LpProblem): linear program.
                dmu_code (str): DMU code.
                input_variables (dict of str to pulp.LpVariable): maps
                    input categories to their weights.
                dmu_constraint_names (dict of str to str): maps the name of
                    each DMU's constraint to the DMU code.
                relaxation_variables (dict of str to pulp.LpVariable): maps
                    each DMU with a missing input to a variable that relaxes
                    its constraint while its upper bound is not 0 (see
                    add_relaxation_variables).
        '''
        if not self:
            return
        excluded = self.excluded_dmus(dmu_code)
        for dmu, variable in relaxation_variables.items():
            variable.upBound = None if dmu in excluded else 0
        for category in self.missing_by_category:
            variable = input_variables[category]
            self.update_observed_coefficients(
                lp_model, dmu_code, category,
                [(name, variable, dmu) for name, dmu in
                 dmu_constraint_names.items()])

    def add_relaxation_variables(self, lp_model, dmu_constraint_names):
        ''' Adds to the constraint (output sum - input sum <= 0) of each
            DMU with a missing input a variable that relaxes it, fixed at 0
            until update_multiplier frees it.

            Args:
                lp_model (pulp.LpProblem): linear program.
                dmu_constraint_names (dict of str to str): maps the name of
                    each DMU's constraint to the DMU code.

            Returns:
                dict of str to pulp.LpVariable: maps DMU codes to the
                    variables.
        '''
        variables = dict()
        for name, dmu in sorted(dmu_constraint_names.items()):
            if dmu not in self.dmus_with_missing_inputs:
                continue
            variable = lp_model.add_variable(
                'Missing_input_relaxation_{0}'.format(dmu), 0, 0)
            add_to_constraint(get_constraint(lp_model, name), -variable)
            variables[dmu] = variable
        return variables
