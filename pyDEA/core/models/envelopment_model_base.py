''' This module contains a base class that implements envelopment model.
'''
import pulp

from pyDEA.core.models.missing_inputs import MissingInputs
from pyDEA.core.models.model_base import ModelBase
from pyDEA.core.utils.dea_utils import ZERO_TOLERANCE, get_lp_status
from pyDEA.core.utils.lp_utils import (LP_STATUS_OPTIMAL, get_constraint,
                                      in_name_order)


class EnvelopmentModelBase(ModelBase):
    ''' This class is a base class for different envelopment models.
        It implements general structure of all envelopment models.
        Concrete variations of envelopment models are passed in the
        class constructor.

        Attributes:
            _concrete_model: concrete implementation of the envelopment
                model.
            _constraint_creator: object that creates a proper
                constraint depending on presence of
                disposable variables.
            _variables (dict of str to pulp.LpVariable): dictionary of pulp
                variables than maps variable names to pulp variables.
            _constraints (dict of str to str): dictionary that maps name of
                the category to the name of the corresponding constraint.
            _should_add_efficiency (bool): if set to False, previously
                stored efficiency score is used. This variable is changed
                in two phase model.

        Args:
            input_data (InputData): object that stores all data of
                a DEA instance.
            concrete_model: concrete implementation of the envelopment
                model.
            constraint_creator: object that creates a proper
                constraint depending on presence of disposable variables.
    '''
    def __init__(self, input_data, concrete_model, constraint_creator):
        super(EnvelopmentModelBase, self).__init__(input_data)
        self._concrete_model = concrete_model
        self._constraint_creator = constraint_creator
        self._variables = dict()
        self._constraints = dict()
        self._should_add_efficiency = True
        self._missing_inputs = MissingInputs(input_data)

    def _create_lp(self):
        ''' Creates initial linear program.
        '''
        assert len(self.input_data.DMU_codes) != 0
        self._variables.clear()
        self._constraints.clear()
        self._missing_inputs = MissingInputs(self.input_data)
        # create LP for the first DMU - it is the easiest way to
        # adapt current code
        for elem in self.input_data.DMU_codes:
            dmu_code = elem
            break

        orientation = self._concrete_model.get_orientation()
        obj_type = self._concrete_model.get_objective_type()
        self.lp_model = pulp.LpProblem('Envelopment_model_{0}_'
                                       'oriented'.format(orientation),
                                       obj_type)
        ub_obj = self._concrete_model.get_upper_bound_for_objective_variable()
        obj_variable = self.lp_model.add_variable(
            'Variable_in_objective_function',
            self._concrete_model.get_lower_bound_for_objective_variable(),
            ub_obj, pulp.LpContinuous)
        self._variables['obj_var'] = obj_variable

        self.lp_model += (obj_variable,
                          'Efficiency_score_or_inverse_of_efficiency_score')

        # created in name order, see in_name_order
        lambda_variables = self.lp_model.add_variable_dicts(
            'lambda', in_name_order(self.input_data.DMU_codes), 0, None,
            pulp.LpContinuous)
        self._variables.update(lambda_variables)
        self._add_constraints_for_outputs(lambda_variables, dmu_code,
                                          obj_variable)
        self._add_constraints_for_inputs(lambda_variables, dmu_code,
                                         obj_variable)

    def _update_lp(self, dmu_code):
        ''' Updates existing linear program with coefficients corresponding
            to a given DMU.

            Args:
                dmu_code (str): DMU code.
        '''
        for output_category in self.input_data.output_categories:
            constraint_name = self._constraints[output_category]
            current_output = self.input_data.own_value(dmu_code,
                                                       output_category)
            constraint = get_constraint(self.lp_model, constraint_name)
            self._concrete_model.update_output_category_coefficient(
                current_output, constraint, self._variables['obj_var'],
                output_category)
        for input_category in self.input_data.input_categories:
            current_input = self.input_data.own_value(dmu_code,
                                                      input_category)
            constraint_name = self._constraints[input_category]
            constraint = get_constraint(self.lp_model, constraint_name)
            self._concrete_model.update_input_category_coefficient(
                current_input, constraint, self._variables['obj_var'],
                input_category)
        # missing inputs coded by dummy values (see MissingInputs)
        self._missing_inputs.update_envelopment(
            self.lp_model, dmu_code, self._variables, self._constraints)

    def _add_constraints_for_outputs(self, variables, dmu_code,
                                     obj_variable):
        ''' Adds constraints for outputs to linear program.

            Args:
                variables (dict of str to pulp.LpVariable): a dictionary
                    that maps DMU codes to pulp.LpVariable, created with
                    LpProblem.add_variable_dicts.
                dmu_code (str): DMU code for which LP is being created.
                obj_variable (pulp.LpVariable): LP variable that is optimised
                    (either efficiency score or inverse of efficiency score).
        '''
        for (count, output_category) in enumerate(
                self.input_data.output_categories):
            current_output = self.input_data.own_value(dmu_code,
                                                       output_category)
            output_coeff = self._concrete_model.get_output_variable_coefficient(
                obj_variable, output_category)
            sum_all_outputs = pulp.lpSum([variables[dmu] *
                                         self.input_data.model_value(
                                             dmu, output_category)
                                         for dmu in self.input_data.DMU_codes])
            name = 'constraint_output_{count}'.format(count=count)
            self.lp_model += (self._constraint_creator.create(
                              -output_coeff * current_output +
                              sum_all_outputs, 0, output_category), name)
            self._constraints[output_category] = name

    def _add_constraints_for_inputs(self, variables,
                                    dmu_code, obj_variable):
        ''' Adds constraints for inputs to LP.

            Args:
                variables (dict of {str: pulp.LpVariable}): a dictionary that
                    maps DMU codes to pulp.LpVariable, created with
                    LpProblem.add_variable_dicts.
                dmu_code (str): DMU code for which LP is being created.
                obj_variable (pulp.LpVariable): LP variable that is optimised
                    (either efficiency score or inverse of efficiency score).
        '''
        for (count, input_category) in enumerate(
                self.input_data.input_categories):
            current_input = self.input_data.own_value(dmu_code,
                                                      input_category)
            input_coeff = self._concrete_model.get_input_variable_coefficient(
                obj_variable, input_category)
            sum_all_inputs = pulp.lpSum([variables[dmu] *
                                        self.input_data.model_value(
                                            dmu, input_category)
                                        for dmu in
                                        self.input_data.DMU_codes])
            name = 'constraint_input_{count}'.format(count=count)
            self.lp_model += (self._constraint_creator.create(
                              input_coeff * current_input
                              - sum_all_inputs, 0, input_category), name)
            self._constraints[input_category] = name

    def _fill_solution(self, dmu_code, model_solution):
        ''' Fills given solution with data calculated for one DMU.

            Args:
                dmu_code (str): DMU code for which the LP was solved.
                model_solution (Solution): object where solution for one DMU
                    will be written.
        '''
        model_solution.orientation = self._concrete_model.get_orientation()
        lp_status = get_lp_status(self.lp_model)
        model_solution.add_lp_status(dmu_code, lp_status)

        if lp_status == LP_STATUS_OPTIMAL:
            # a negative score (VRS with inconsistent weight restrictions)
            # gives the DMU its own status; nothing else of it is stored
            if (self._should_add_efficiency and
                    not model_solution.add_efficiency_score_if_valid(
                        dmu_code, self._concrete_model.process_obj_var(
                            pulp.value(self.lp_model.objective)))):
                return
            lambda_variables = dict()
            for dmu in self.input_data.DMU_codes:
                var = self._variables.get(dmu, None)
                if (var is not None and var.varValue is not None and
                        abs(var.varValue) > ZERO_TOLERANCE):
                    lambda_variables[dmu] = var.varValue

            model_solution.add_lambda_variables(dmu_code, lambda_variables)
            self._process_duals(dmu_code, self.input_data.input_categories,
                                model_solution.add_input_dual)
            self._process_duals(dmu_code, self.input_data.output_categories,
                                model_solution.add_output_dual)

    def _process_duals(self, dmu_code, categories, func):
        ''' Helper function that adds duals to solution using given method func.
            Helps to avoid code duplication. The duals are weights of scaled
            data, so they are converted to the user's units (see
            data_scales).

            Args:
                dmu_code (str): DMU code under consideration.
                categories (list of str): list of either input or output
                    categories.
                func (function): a function that accepts DMU code, category and
                    dual variable value and adds it to solution.
        '''
        for category in categories:
            constraint_name = self._constraints[category]
            dual = self._concrete_model.process_dual_value(
                get_constraint(self.lp_model, constraint_name).pi)
            func(dmu_code, category,
                 dual / self.input_data.scales.of(category))
