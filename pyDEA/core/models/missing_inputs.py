''' This module contains the treatment of missing inputs coded by dummy
    values (see read_data.code_missing_values).

    The LP of a DMU k leaves out every input that DMU k has no value for,
    and compares DMU k only with DMUs that have every input it has.
    MissingInputs builds this into the LP of each DMU k:

    - a DMU that has no value for an input that DMU k has cannot be a peer
      of DMU k (in the envelopment form its lambda variable is fixed at 0,
      in the multiplier form its constraint is relaxed);
    - the row of an input that DMU k has no value for is empty. In the
      multiplier form the column of its weight is empty, and the weight is
      fixed at 0, also if weights have a lower bound above 0. DMU k's own
      value is 0 there (see InputData.own_value).

    Kuosmanen ("Data envelopment analysis with missing data", JORS 60,
    2009) codes a missing input by a "sufficiently large" number M instead.
    When only one DMU has no value for an input, that gives the same score
    if M is large enough and weights have no lower bound above 0. When two
    DMUs have no value for the same input, both have M in its row, so the
    input still counts when one of them is scored, and the score depends on
    the other. That is why the scores differ from the article's Table 2
    (Example 2): DMU E gets 0.25 here, not 0.44.

    The dummy value never counts, so it is only a placeholder of a
    sensible size.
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
        # saved coefficients of a category, while they are 0
        self._saved = dict()
        # lower and upper bound of the weight of each category with missing
        # values, as they are when the LP is finished
        self._weight_bounds = dict()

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

    def update_coefficients(self, lp_model, dmu_code, category, entries):
        ''' Sets the coefficients of a given input category to 0 if a given
            DMU has no value for it, and back to their values otherwise.

            Args:
                lp_model (pulp.LpProblem): linear program.
                dmu_code (str): code of the DMU whose LP it is.
                category (str): input category with missing values.
                entries (list of tuple of str, pulp.LpVariable): constraint
                    name and variable of each coefficient that holds a value
                    of the category.
        '''
        to_zero = dmu_code in self.missing_by_category[category]
        if to_zero == (category in self._saved):
            return
        if to_zero:
            saved = []
            for name, variable in entries:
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
            self.update_coefficients(
                lp_model, dmu_code, category,
                [(name, lambda_variables[dmu]) for dmu in dmu_codes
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
            self._update_weight_bounds(dmu_code, category, variable)
            self.update_coefficients(
                lp_model, dmu_code, category,
                [(name, variable) for name in dmu_constraint_names])

    def _update_weight_bounds(self, dmu_code, category, variable):
        ''' Fixes the weight of a given input category at 0 if a given DMU
            has no value for it, and gives it back its bounds otherwise.
            Both bounds are set for every DMU, whether they change or not.

            Args:
                dmu_code (str): code of the DMU whose LP it is.
                category (str): input category with missing values.
                variable (pulp.LpVariable): weight of the category.
        '''
        # the first update comes after every decorator has changed the LP
        lower_bound, upper_bound = self._weight_bounds.setdefault(
            category, (variable.lowBound, variable.upBound))
        if dmu_code in self.missing_by_category[category]:
            lower_bound, upper_bound = 0, 0
        variable.lowBound = lower_bound
        variable.upBound = upper_bound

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
