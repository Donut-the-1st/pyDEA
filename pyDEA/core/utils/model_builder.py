''' This module contains function responsible for creating several models and
    parameters in the case when several returns to scale are chosen or
    ORIENTATION is set to both.
'''

import pyDEA.core.utils.model_factory as model_factory
from pyDEA.core.data_processing.parameters import Parameters
from pyDEA.core.utils.dea_utils import parse_returns_to_scale


def build_models(params, model_input):
    ''' Creates one model for each combination of the chosen returns to
        scale (RETURN_TO_SCALE holds one or more of CRS, VRS, NIRS and
        NDRS separated by semicolons; both means CRS and VRS) and
        orientation (both means input and output). Each created parameter
        object holds one returns to scale and one orientation. Models are
        ordered by returns to scale (CRS, VRS, NIRS, NDRS) and, for each
        returns to scale, input before output orientation.

        Args:
            params (Parameters): parameters.
            model_input (InputData): data instance.

        Returns:
            tuple of list of ModelBase, list of Parameters: tuple with two
                lists. The first list contains all created models, the
                second list contains corresponding parameters.

        Raises:
            ValueError: if RETURN_TO_SCALE is empty or invalid.
    '''
    model_factory.add_input_and_output_categories(params, model_input)
    rts_values = parse_returns_to_scale(
        params.get_parameter_value('RETURN_TO_SCALE'))
    orientation_type = params.get_parameter_value('ORIENTATION')
    if orientation_type == 'both':
        orientations = ['input', 'output']
    else:
        orientations = [orientation_type]

    list_of_param_objects = []
    for rts in rts_values:
        for orientation in orientations:
            param_obj = Parameters()
            param_obj.copy_all_params(params)
            param_obj.update_parameter('RETURN_TO_SCALE', rts)
            param_obj.update_parameter('ORIENTATION', orientation)
            list_of_param_objects.append(param_obj)

    models = []
    for param_object in list_of_param_objects:
        models.append(model_factory.create_model(param_object, model_input))
    return models, list_of_param_objects
