''' This module contains classes responsible for creating a
    proper DEA model.
'''


from pyDEA.core.models.envelopment_model_base import EnvelopmentModelBase
from pyDEA.core.models.envelopment_model import EnvelopmentModelInputOriented
from pyDEA.core.models.envelopment_model import EnvelopmentModelOutputOriented
from pyDEA.core.models.envelopment_model import EnvelopmentModelInputOrientedWithNonDiscVars
from pyDEA.core.models.envelopment_model import EnvelopmentModelOutputOrientedWithNonDiscVars
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelVRSDecorator
from pyDEA.core.models.envelopment_model_decorators import DefaultConstraintCreator
from pyDEA.core.models.envelopment_model_decorators import DisposableVarsConstraintCreator
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithAbsoluteWeightRestrictions
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithVirtualWeightRestrictions
from pyDEA.core.models.envelopment_model_decorators import EnvelopmentModelWithPriceRatioConstraints
from pyDEA.core.models.multiplier_model import MultiplierInputOrientedModel
from pyDEA.core.models.multiplier_model import MultiplierOutputOrientedModel
from pyDEA.core.models.multiplier_model_base import MultiplierModelBase
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelVRSDecorator
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithDisposableCategories
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithAbsoluteWeightRestrictions
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithVirtualWeightRestrictions
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelWithPriceRatioConstraints
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelInputOrientedWithNonDiscVars
from pyDEA.core.models.multiplier_model_decorators import MultiplierModelOutputOrientedWithNonDiscVars
from pyDEA.core.models.bound_generators import generate_supper_efficiency_upper_bound
from pyDEA.core.models.bound_generators import generate_upper_bound_for_efficiency_score
from pyDEA.core.models.bound_generators import generate_supper_efficiency_lower_bound
from pyDEA.core.models.bound_generators import generate_lower_bound_for_efficiency_score
from pyDEA.core.models.super_efficiency_model import SupperEfficiencyModel
from pyDEA.core.models.maximize_slacks import MaximizeSlacksModel
from pyDEA.core.models.categorical_dmus import ModelWithCategoricalDMUs
from pyDEA.core.models.sbm_model import SBMModel, SBM_INPUT, SBM_OUTPUT, SBM_NON_ORIENTED
import pyDEA.core.utils.dea_utils as dea_utils
from pyDEA.core.utils.weight_restrictions import (
    bounds_of, describe_restriction_problems, further_ratio_bounds,
    read_restriction)


# values of parameter MODEL_TYPE; an empty value means radial
MODEL_TYPE_RADIAL = 'radial'
MODEL_TYPE_SBM = 'SBM'
# value of parameter ORIENTATION for non-oriented models (SBM only)
ORIENTATION_NON = 'non'


def get_model_type(params):
    ''' Returns the kind of efficiency measure given by parameter
        MODEL_TYPE. Parameter files written before MODEL_TYPE existed
        leave it empty, which means radial.

        Args:
            params (Parameters): model parameters.

        Returns:
            str: MODEL_TYPE_RADIAL or MODEL_TYPE_SBM.

        Raises:
            ValueError: if MODEL_TYPE has any other value.
    '''
    model_type = params.get_parameter_value('MODEL_TYPE').strip()
    if model_type in ('', MODEL_TYPE_RADIAL):
        return MODEL_TYPE_RADIAL
    if model_type == MODEL_TYPE_SBM:
        return MODEL_TYPE_SBM
    raise ValueError('Invalid value of parameter <MODEL_TYPE>: <{0}>. '
                     'Allowed values are {1} and {2}'.format(
                         model_type, MODEL_TYPE_RADIAL, MODEL_TYPE_SBM))


def get_returns_to_scale(params):
    ''' Returns the returns to scale of one model.

        Args:
            params (Parameters): model parameters. RETURN_TO_SCALE must
                hold exactly one returns to scale (model_builder.build_models
                splits several into one parameter object each).

        Raises:
            ValueError: if RETURN_TO_SCALE is empty, invalid or holds more
                than one returns to scale.

        Returns:
            str: CRS, VRS, NIRS or NDRS.
    '''
    rts_values = dea_utils.parse_returns_to_scale(
        params.get_parameter_value('RETURN_TO_SCALE'))
    if len(rts_values) != 1:
        raise ValueError('One model has one returns to scale, but '
                         '<RETURN_TO_SCALE> is {0}; use '
                         'model_builder.build_models to create one model '
                         'for each'.format(';'.join(rts_values)))
    return rts_values[0]


def check_sbm_options(params):
    ''' Checks that SBM is not combined with an option it does not
        support: the multiplier form, two phase, super efficiency and
        weight restrictions.

        Args:
            params (Parameters): model parameters.

        Raises:
            ValueError: naming every unsupported option that is set.
    '''
    problems = []
    if params.get_parameter_value('DEA_FORM') == 'multi':
        problems.append('the multiplier form (SBM is solved in the '
                        'envelopment form; its weights are reported '
                        'from the duals)')
    if params.get_parameter_value('MAXIMIZE_SLACKS'):
        problems.append('two phase (SBM already maximises the slacks)')
    if params.get_parameter_value('USE_SUPER_EFFICIENCY'):
        problems.append('super efficiency')
    for restriction in ('ABS_WEIGHT_RESTRICTIONS',
                        'VIRTUAL_WEIGHT_RESTRICTIONS',
                        'PRICE_RATIO_RESTRICTIONS'):
        if params.get_set_of_parameters(restriction):
            problems.append('weight restrictions')
            break
    if problems:
        raise ValueError('SBM cannot be combined with ' +
                         ', '.join(problems))


def check_two_phase_options(params):
    ''' Checks that two phase is not combined with absolute or virtual
        weight restrictions: the second phase does not take them into
        account, so its peers and targets would be wrong.

        Args:
            params (Parameters): model parameters with two phase set.

        Raises:
            ValueError: if there are absolute or virtual weight
                restrictions.
    '''
    if (params.get_set_of_parameters('ABS_WEIGHT_RESTRICTIONS') or
            params.get_set_of_parameters('VIRTUAL_WEIGHT_RESTRICTIONS')):
        raise ValueError(
            "Two phase can't be used with absolute or virtual weight "
            'restrictions, because its peers and targets would be wrong. '
            'Turn off two phase, or remove the restrictions.')


def add_input_and_output_categories(params, model_input):
    ''' Adds input and output categories specified in parameters
        to a given InputData object.

        Args:
            params (Parameters): model parameters.
            model_input (InputData): object that stores input data.

        Raises:
            ValueError: if input or output (or both) categories
                are missing.
    '''
    input_categories = params.get_set_of_parameters('INPUT_CATEGORIES')
    for category in input_categories:
        model_input.add_input_category(category)
    output_categories = params.get_set_of_parameters('OUTPUT_CATEGORIES')
    for category in output_categories:
        model_input.add_output_category(category)
    if (len(model_input.input_categories) == 0 or
            len(model_input.output_categories) == 0):
        raise ValueError('Both input and output categories must be specified')


def get_restriction_bounds(params, kind, model_input):
    ''' Returns the bounds set by the weight restrictions of one kind.

        Args:
            params (Parameters): model parameters. The weight restrictions
                must be usable, see describe_restriction_problems.
            kind (str): parameter with the weight restrictions, e.g.
                ABS_WEIGHT_RESTRICTIONS.
            model_input (InputData): object that stores input data.

        Returns:
            dict of str to tuple of double, double or dict of tuple of str,
                str to tuple of double, double: see bounds_of; empty if there
                are no weight restrictions of this kind.
    '''
    return bounds_of(read_restriction(text, kind, model_input.categories)
                     for text in params.get_set_of_parameters(kind))


def get_further_ratio_bounds(params, bounds, model_input):
    ''' Returns the bounds of the price ratio restrictions that must be used
        as well as those of get_restriction_bounds.

        Args:
            params (Parameters): model parameters.
            bounds (dict of tuple of str, str to tuple of double, double):
                what get_restriction_bounds returns for the price ratios.
            model_input (InputData): object that stores input data.

        Returns:
            list of tuple of tuple of str, str and tuple of double, double:
                see further_ratio_bounds. They are in the order in which the
                restrictions are written.
    '''
    kind = 'PRICE_RATIO_RESTRICTIONS'
    return further_ratio_bounds(
        [read_restriction(text, kind, model_input.categories)
         for text in params.get_list_of_parameters(kind)],
        bounds, params.get_set_of_parameters('WEAKLY_DISPOSAL_CATEGORIES'))


def get_ratio_texts(params, model_input):
    ''' Returns the price ratio restrictions as the user wrote them, for
        messages.

        Args:
            params (Parameters): model parameters. The weight restrictions
                must be usable, see describe_restriction_problems.
            model_input (InputData): object that stores input data.

        Returns:
            dict of tuple of tuple of str, str, bool, double to str: text of
                each restriction by its price ratio, True for a lower bound,
                and its bound. The first one, if several say the same.
    '''
    kind = 'PRICE_RATIO_RESTRICTIONS'
    texts = dict()
    for text in params.get_list_of_parameters(kind):
        restriction = read_restriction(text, kind, model_input.categories)
        texts.setdefault((restriction.categories, restriction.is_lower,
                          restriction.bound), text)
    return texts


class ModelFactoryBase(object):
    ''' Abstract base class for factory classes responsible for creating
        a DEA model.
    '''
    @classmethod
    def create_model(cls, params, model_input):
        ''' Allocated a proper DEA model given parameters and input data.

            Args:
                params (Parameters): model parameters.
                model_input (InputData): object that stores input data.

            Returns:
                ModelBase: allocated DEA model.
        '''
        orientation = params.get_parameter_value('ORIENTATION')
        non_discr_categories = params.get_set_of_parameters(
            'NON_DISCRETIONARY_CATEGORIES')
        weakly_disposal_categories = params.get_set_of_parameters(
            'WEAKLY_DISPOSAL_CATEGORIES')
        if weakly_disposal_categories:
            dea_utils.check_categories(weakly_disposal_categories,
                                       model_input.categories)
        use_super_efficiency = params.get_parameter_value(
            'USE_SUPER_EFFICIENCY')

        if orientation == 'input':
            if non_discr_categories:
                dea_utils.check_categories(non_discr_categories,
                                           model_input.input_categories,
                                           'For input-oriented model only'
                                           ' input categories can be'
                                           ' non-discretionary')
                dea_utils.check_some_categories_discretionary(
                    non_discr_categories, model_input.input_categories,
                    'input')
            concrete_model = cls.get_input_oriented_model(
                use_super_efficiency, non_discr_categories)
        elif orientation == 'output':
            if non_discr_categories:
                dea_utils.check_categories(non_discr_categories,
                                           model_input.output_categories,
                                           'For output-oriented model only'
                                           ' output categories can be'
                                           ' non-discretionary')
                dea_utils.check_some_categories_discretionary(
                    non_discr_categories, model_input.output_categories,
                    'output')
            concrete_model = cls.get_output_oriented_model(
                use_super_efficiency, non_discr_categories)
        else:
            raise ValueError('Unexpected value of parameter <ORIENTATION>')

        model = cls.get_basic_model(model_input, concrete_model,
                                    weakly_disposal_categories, params)
        model = cls.add_extra(model, weakly_disposal_categories,
                              non_discr_categories, orientation)

        # add decorators if needed
        return_to_scale = get_returns_to_scale(params)
        if return_to_scale != dea_utils.RTS_CRS:
            model = cls.get_VRS_model(model, return_to_scale)

        problem = describe_restriction_problems(params, model_input.categories)
        if problem is not None:
            raise ValueError(problem)

        bounds = get_restriction_bounds(params, 'ABS_WEIGHT_RESTRICTIONS',
                                        model_input)
        if bounds:
            model = cls.get_abs_restriction_model(model, bounds)

        bounds = get_restriction_bounds(params, 'VIRTUAL_WEIGHT_RESTRICTIONS',
                                        model_input)
        if bounds:
            model = cls.get_virtual_restriction_model(model, bounds)

        ratio_bounds = get_restriction_bounds(
            params, 'PRICE_RATIO_RESTRICTIONS', model_input)
        if ratio_bounds:
            model = cls.get_price_ratio_model(
                model, ratio_bounds,
                get_further_ratio_bounds(params, ratio_bounds, model_input),
                get_ratio_texts(params, model_input))

        if use_super_efficiency:
            model = SupperEfficiencyModel(model)

        # It is important to create max slack model after super efficiency,
        # otherwise wrong type of solution is created
        maximize_slacks = params.get_parameter_value('MAXIMIZE_SLACKS')
        if maximize_slacks:
            if params.get_parameter_value('DEA_FORM') == 'multi':
                raise ValueError(
                    "Two phase model doesn't work with multiplier model")
            check_two_phase_options(params)
            model = MaximizeSlacksModel(model, weakly_disposal_categories,
                                        non_discr_categories,
                                        has_price_ratios=bool(ratio_bounds))

        categorical_category = params.get_parameter_value(
            'CATEGORICAL_CATEGORY')
        if categorical_category:
            model = ModelWithCategoricalDMUs(model, categorical_category)

        return model

    @classmethod
    def get_input_oriented_model(cls, use_super_efficiency,
                                 non_discr_categories):
        ''' Returns input-oriented model used in ModelBase.

            Args:
                use_super_efficiency (bool): true if super efficiency model
                    should be created, false otherwise.
                non_discr_categories (list of str): list of non-discretionary
                    categories. If empty, all categories are considered
                    discretionary.

            Returns:
                InputOrientedModel: allocated input-oriented model.
        '''
        raise NotImplementedError()

    @classmethod
    def get_output_oriented_model(cls, use_super_efficiency,
                                  non_discr_categories):
        ''' Returns output-oriented model used in ModelBase.

            Args:
                use_super_efficiency (bool): true if super efficiency model
                    should be created, false otherwise.
                non_discr_categories (list of str): list of non-discretionary
                    categories. If empty, all categories are considered
                    discretionary.

            Returns:
                OutputOrientedModel: allocated output-oriented model.
        '''
        raise NotImplementedError()

    @classmethod
    def get_basic_model(cls, model_input, concrete_model,
                        weakly_disposal_categories, params):
        ''' Returns allocated basic CRS DEA model.

            Args:
                model_input (InputData): object that stores input data.
                concrete_model (InputOrientedModel or OutputOrientedModel):
                    input- or output-oriented model used in ModelBase.
                weakly_disposal_categories (list of str): list of weakly
                    disposal categories. If empty, all categories are considered
                    strongly disposal.
                params (Parameters): model parameters.

            Returns:
                ModelBase: allocated DEA model.
        '''
        raise NotImplementedError()

    @classmethod
    def get_VRS_model(cls, model, rts):
        ''' Decorates a given model with VRS constraints or variables.

            Args:
                model (ModelBase): model to decorate.
                rts (str): VRS, NIRS or NDRS.

            Returns:
                ModelBase: decorated VRS, NIRS or NDRS DEA model.
        '''
        raise NotImplementedError()

    @classmethod
    def get_abs_restriction_model(cls, model, bounds):
        ''' Decorates a given model with absolute weight restrictions.

            Args:
                model (ModelBase): model to decorate.
                bounds (dict of str to tuple of double, double or dict of tuple of str, str to tuple of double, double): dictionary with
                        parsed values of constraints.

            Returns:
                ModelBase: decorated DEA model with absolute weight
                    restrictions.
        '''
        raise NotImplementedError()

    @classmethod
    def get_virtual_restriction_model(cls, model, bounds):
        ''' Decorates a given model with virtual weight restrictions.

            Args:
                model (ModelBase): model to decorate.
                bounds (dict of str to tuple of double, double or dict of tuple of str, str to tuple of double, double): dictionary with
                    parsed values of constraints.

            Returns:
                ModelBase: decorated DEA model with virtual weight
                    restrictions.
        '''
        raise NotImplementedError()

    @classmethod
    def get_price_ratio_model(cls, model, bounds, further_bounds=(),
                              restriction_texts=None):
        ''' Decorates a given model with price ratio weight restrictions.

            Args:
                model (ModelBase): model to decorate.
                bounds (dict of str to tuple of double, double or dict of tuple of str, str to tuple of double, double): dictionary with
                    parsed values of constraints.
                further_bounds (list, optional): bounds to use as well, see
                    further_ratio_bounds.
                restriction_texts (dict, optional): the restrictions as the
                    user wrote them, see get_ratio_texts.

            Returns:
                ModelBase: decorated DEA model with price ratio weight
                    restrictions.
        '''
        raise NotImplementedError()

    @classmethod
    def add_extra(cls, model, weakly_disposal_categories,
                  non_discr_categories, orientation):
        ''' Helper method that is called after get_basic_model.

            Args:
                model (ModelBase): model to decorate.
                weakly_disposal_categories (list of str): list of weakly
                    disposal categories. If empty, all categories are considered
                    strongly disposal.
                non_discr_categories (list of str): list of non-discretionary
                    categories. If empty, all categories are considered
                    discretionary.
                orientation (str): string that describes orientation of the
                    model. Possible values: "input" or "output".

            Returns:
                ModelBased: decorated DEA model.
        '''
        raise NotImplementedError()


class EnvelopmentModelFactory(ModelFactoryBase):

    ''' A factory class responsible for creating envelopment model.
    '''
    @staticmethod
    def get_upper_bound_generator_for_env_model(use_super_efficiency):
        ''' Returns a function for upper bound generation for
            envelopment model.

            Args:
                use_super_efficiency (bool): true if super efficiency model
                    should be created, false otherwise.

            Returns:
                func: function for upper bound generation.
        '''
        if use_super_efficiency:
            return generate_supper_efficiency_upper_bound
        else:
            return generate_upper_bound_for_efficiency_score

    @staticmethod
    def get_lower_bound_generator(use_super_efficiency):
        ''' Returns a function for lower bound generation for
            envelopment model.

            Args:
                use_super_efficiency (bool): true if super efficiency model
                    should be created, false otherwise.

            Returns:
                func: function for lower bound generation.
        '''
        if use_super_efficiency:
            return generate_supper_efficiency_lower_bound
        else:
            return generate_lower_bound_for_efficiency_score

    @classmethod
    def get_input_oriented_model(cls, use_super_efficiency,
                                 non_discr_categories):
        ''' See base class.
        '''
        upper_bound_generator = cls.get_upper_bound_generator_for_env_model(
            use_super_efficiency)
        if non_discr_categories:
            return EnvelopmentModelInputOrientedWithNonDiscVars(
                non_discr_categories, upper_bound_generator)
        return EnvelopmentModelInputOriented(upper_bound_generator)

    @classmethod
    def get_output_oriented_model(cls, use_super_efficiency,
                                  non_discr_categories):
        ''' See base class.
        '''
        lower_bound_generator = cls.get_lower_bound_generator(
            use_super_efficiency)
        if non_discr_categories:
            return EnvelopmentModelOutputOrientedWithNonDiscVars(
                non_discr_categories, lower_bound_generator)
        return EnvelopmentModelOutputOriented(lower_bound_generator)

    @classmethod
    def get_basic_model(cls, model_input, concrete_model,
                        weakly_disposal_categories, params):
        ''' See base class.
        '''
        if weakly_disposal_categories:
            constraint_creator = DisposableVarsConstraintCreator(
                weakly_disposal_categories)
        else:
            constraint_creator = DefaultConstraintCreator()
        return EnvelopmentModelBase(model_input, concrete_model,
                                    constraint_creator)

    @classmethod
    def get_VRS_model(cls, model, rts):
        ''' See base class.
        '''
        return EnvelopmentModelVRSDecorator(model, rts)

    @classmethod
    def get_abs_restriction_model(cls, model, bounds):
        ''' See base class.
        '''
        return EnvelopmentModelWithAbsoluteWeightRestrictions(model, bounds)

    @classmethod
    def get_virtual_restriction_model(cls, model, bounds):
        ''' See base class.
        '''
        return EnvelopmentModelWithVirtualWeightRestrictions(model, bounds)

    @classmethod
    def get_price_ratio_model(cls, model, bounds, further_bounds=(),
                              restriction_texts=None):
        ''' See base class.
        '''
        return EnvelopmentModelWithPriceRatioConstraints(
            model, bounds, further_bounds, restriction_texts)

    @classmethod
    def add_extra(cls, model, weakly_disposal_categories,
                  non_discr_categories, orientation):
        ''' See base class.
        '''
        return model


class MultiplierModelFactory(ModelFactoryBase):
    ''' A factory class responsible for creating multiplier model.
    '''
    @classmethod
    def get_input_oriented_model(cls, use_super_efficiency,
                                 non_discr_categories):
        ''' See base class.
        '''
        return MultiplierInputOrientedModel()

    @classmethod
    def get_output_oriented_model(cls, use_super_efficiency,
                                  non_discr_categories):
        ''' See base class.
        '''
        return MultiplierOutputOrientedModel()

    @classmethod
    def get_basic_model(cls, model_input, concrete_model,
                        weakly_disposal_categories, params):
        ''' See base class.
        '''
        tolerance = dea_utils.parse_multiplier_model_tolerance(
            params.get_parameter_value('MULTIPLIER_MODEL_TOLERANCE'))
        return MultiplierModelBase(model_input, tolerance, concrete_model)

    @classmethod
    def get_VRS_model(cls, model, rts):
        ''' See base class.
        '''
        return MultiplierModelVRSDecorator(model, rts)

    @classmethod
    def get_abs_restriction_model(cls, model, bounds):
        ''' See base class.
        '''
        return MultiplierModelWithAbsoluteWeightRestrictions(model, bounds)

    @classmethod
    def get_virtual_restriction_model(cls, model, bounds):
        ''' See base class.
        '''
        return MultiplierModelWithVirtualWeightRestrictions(model, bounds)

    @classmethod
    def get_price_ratio_model(cls, model, bounds, further_bounds=(),
                              restriction_texts=None):
        ''' See base class.
        '''
        return MultiplierModelWithPriceRatioConstraints(
            model, bounds, further_bounds, restriction_texts)

    @classmethod
    def add_extra(cls, model, weakly_disposal_categories,
                  non_discr_categories, orientation):
        ''' See base class.
        '''
        new_model = model
        if weakly_disposal_categories:
            new_model = MultiplierModelWithDisposableCategories(
                model, weakly_disposal_categories)

        if non_discr_categories:
            if orientation == 'input':
                new_model = MultiplierModelInputOrientedWithNonDiscVars(
                    new_model, non_discr_categories,
                    weakly_disposal_categories)
            else:
                new_model = MultiplierModelOutputOrientedWithNonDiscVars(
                    new_model, non_discr_categories,
                    weakly_disposal_categories)
        return new_model


def create_model(params, model_input):
        ''' Allocates a proper DEA model based on given parameters and
            input data. This function must be used for creating DEA model.
            It calls appropriate factory class.

            Args:
                params (Parameters): model parameters.
                model_input (InputData): object that stores input data.

            Raises:
                ValueError: if DEA form parameter has invalid value.
                    Allowed values are env and multi. Also if MODEL_TYPE
                    has an invalid value, if orientation non is used with
                    a radial model, or if SBM is combined with an option
                    it does not support (see check_sbm_options).

            Returns:
                ModelBase: allocated DEA model.
        '''
        if get_model_type(params) == MODEL_TYPE_SBM:
            return create_sbm_model(params, model_input)
        if params.get_parameter_value('ORIENTATION') == ORIENTATION_NON:
            raise ValueError('Orientation <non> (non-oriented) is only '
                             'available with <MODEL_TYPE> SBM')
        dea_form = params.get_parameter_value('DEA_FORM')
        if dea_form == 'env':
            return EnvelopmentModelFactory.create_model(params, model_input)
        elif dea_form == 'multi':
            return MultiplierModelFactory.create_model(params, model_input)
        else:
            raise ValueError('Invalid value of parameter <DEA_FORM>')


def create_sbm_model(params, model_input):
    ''' Allocates a slacks-based measure (SBM) model based on given
        parameters and input data.

        Args:
            params (Parameters): model parameters.
            model_input (InputData): object that stores input data.

        Raises:
            ValueError: if SBM is combined with an option it does not
                support, or if orientation, returns to scale or categories
                have invalid values.

        Returns:
            ModelBase: allocated SBM model.
    '''
    check_sbm_options(params)
    orientation = params.get_parameter_value('ORIENTATION')
    if orientation not in (SBM_INPUT, SBM_OUTPUT, SBM_NON_ORIENTED):
        raise ValueError('Unexpected value of parameter <ORIENTATION>')
    return_to_scale = get_returns_to_scale(params)
    weakly_disposal_categories = params.get_set_of_parameters(
        'WEAKLY_DISPOSAL_CATEGORIES')
    if weakly_disposal_categories:
        dea_utils.check_categories(weakly_disposal_categories,
                                   model_input.categories)
    non_discr_categories = params.get_set_of_parameters(
        'NON_DISCRETIONARY_CATEGORIES')
    if non_discr_categories:
        # the averages of SBM need at least one discretionary category,
        # otherwise every score is 1
        if orientation == SBM_INPUT:
            dea_utils.check_categories(non_discr_categories,
                                       model_input.input_categories,
                                       'For input-oriented model only'
                                       ' input categories can be'
                                       ' non-discretionary')
            dea_utils.check_some_categories_discretionary(
                non_discr_categories, model_input.input_categories, 'input')
        elif orientation == SBM_OUTPUT:
            dea_utils.check_categories(non_discr_categories,
                                       model_input.output_categories,
                                       'For output-oriented model only'
                                       ' output categories can be'
                                       ' non-discretionary')
            dea_utils.check_some_categories_discretionary(
                non_discr_categories, model_input.output_categories,
                'output')
        else:
            dea_utils.check_categories(non_discr_categories,
                                       model_input.categories)
            dea_utils.check_some_categories_discretionary(
                non_discr_categories,
                model_input.input_categories |
                model_input.output_categories, 'input or output')
    model = SBMModel(model_input, orientation, return_to_scale,
                     weakly_disposal_categories, non_discr_categories)
    categorical_category = params.get_parameter_value(
        'CATEGORICAL_CATEGORY')
    if categorical_category:
        model = ModelWithCategoricalDMUs(model, categorical_category)
    return model
