''' This module contains peel the onion model.
'''

import copy
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL


def restore_base(model, first_solution, copy_of_dmu_codes, max_slack_solution):
    ''' Helper function used for restoring DMU codes and first solution.

        Args:
            model (ModelBase): model used in the peel the onion.
            first_solution (Solution): first solution of the peel the
                onion.
            copy_of_dmu_codes (list of str): list of original DMU codes.
            max_slack_solution (Solution): solution obtained by two phase
                model if any.
    '''
    model.input_data.DMU_codes = copy_of_dmu_codes
    if max_slack_solution:
        model.second_solution = max_slack_solution
    assert(first_solution)


def peel_the_onion_method(model, tier_model=None):
    ''' Runs the peel the onion model and returns solution that corresponds to
        the first run and ranking of all DMUs.

        The given model is solved once, on all DMUs; its solution (and
        second phase solution, if any) is returned. Tiers are found with
        tier_model: DMUs that are efficient in it form the current tier and
        are removed, and it is solved again on the remaining DMUs until no
        DMUs are left. tier_model should be the standard model (without
        super efficiency or two phase) with the same parameters as model;
        if it is not given, model itself is used.

        Args:
            model (ModelBase): DEA model that must be called in the peel
                the onion.
            tier_model (ModelBase, optional): standard DEA model that
                decides tier membership. Defaults to None, in which case
                model is used. It must share input data with model.

        Returns:
            tuple of Solution, dict of str to int, bool: tuple with the first
                solution of the problem, dictionary that maps DMU code to peel
                the onion rank, boolean value which is true if all peel the
                onion runs were successful, false otherwise.
    '''
    copy_of_dmu_codes = copy.deepcopy(model.input_data.DMU_codes)
    current_rank = 1
    ranks = dict()
    for dmu_code in model.input_data.DMU_codes:
        ranks[dmu_code] = 'Infeasible/unbounded'

    first_solution = model.run()
    max_slack_solution = getattr(model, 'second_solution', None)
    if tier_model is None:
        tier_model = model
        solution = first_solution
    else:
        solution = tier_model.run()
    while True:
        dmus_to_remove = []
        not_efficient_dmus = []

        one_is_infeasible = False
        for dmu_code in tier_model.input_data.DMU_codes:
            if solution.lp_status[dmu_code] != LP_STATUS_OPTIMAL:
                one_is_infeasible = True
            elif solution.is_efficient(dmu_code):
                ranks[dmu_code] = current_rank
                dmus_to_remove.append(dmu_code)
            else:
                not_efficient_dmus.append(dmu_code)

        if one_is_infeasible:
            restore_base(model, first_solution, copy_of_dmu_codes,
                         max_slack_solution)
            return first_solution, ranks, False
        if len(dmus_to_remove) == 0:
            # no DMU is efficient: all remaining DMUs form the last tier
            for dmu in not_efficient_dmus:
                ranks[dmu] = current_rank
            dmus_to_remove = not_efficient_dmus
        for dmu_code in dmus_to_remove:
            tier_model.input_data.DMU_codes.remove(dmu_code)
        if not tier_model.input_data.DMU_codes:
            break
        current_rank += 1
        solution = tier_model.run()

    restore_base(model, first_solution, copy_of_dmu_codes, max_slack_solution)
    return first_solution, ranks, True
