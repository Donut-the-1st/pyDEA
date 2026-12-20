''' This module contains peel the onion model.
'''

import copy
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL
from pyDEA.core.utils.lp_utils import LP_STATUS_INFEASIBLE
from pyDEA.core.utils.lp_utils import LP_STATUS_UNBOUNDED
from pyDEA.core.utils.lp_utils import LP_STATUS_INFEASIBLE_OR_UNBOUNDED
from pyDEA.core.utils.lp_utils import LP_STATUS_NEGATIVE_SCORE
from pyDEA.core.utils.lp_utils import lp_status_text

# within-tier super efficiency of a DMU whose super efficiency LP is
# infeasible (envelopment form) or unbounded (multiplier form), or that HiGHS
# proved to be one of the two without saying which: no
# combination of the other DMUs of its tier and below can produce it, which
# happens under VRS for DMUs at the extremes of the frontier
EXTREME_EFFICIENT = 'Extreme efficient (super efficiency infeasible)'

# ranks of the DMUs left without a tier when the peel stops only because
# DMUs have no valid score (a negative optimal value, see
# Solution.add_efficiency_score_if_valid): the DMUs without a valid score,
# and the other DMUs, whose LPs are optimal
NOT_RANKED_NO_VALID_SCORE = ('Not ranked: weight restrictions are '
                             'inconsistent with the data')
NOT_RANKED_PEEL_STOPPED = 'Not ranked: peel the onion stopped early'


class OnionRanks(dict):
    ''' Dictionary that maps DMU code to peel the onion rank (tier).

        Attributes:
            super_efficiency (dict of str to double or str, or None):
                if super efficiency is used, dictionary that maps DMU code
                to its super efficiency score within its tier, that is,
                against the DMUs of its tier and of lower tiers; a string
                if the LP has no optimal solution. None otherwise.
            stopped_on_invalid_scores_only (bool): True if the peel
                stopped early only because DMUs have no valid score
                (LP_STATUS_NEGATIVE_SCORE), not because an LP has no
                optimal solution.
    '''
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.super_efficiency = None
        self.stopped_on_invalid_scores_only = False


def _within_tier_value(solution, dmu_code):
    ''' Returns the super efficiency score of a given DMU, or a string
        that describes why it has none.
    '''
    status = solution.lp_status[dmu_code]
    if status == LP_STATUS_OPTIMAL:
        return solution.get_efficiency_score(dmu_code)
    if status in (LP_STATUS_INFEASIBLE, LP_STATUS_UNBOUNDED,
                  LP_STATUS_INFEASIBLE_OR_UNBOUNDED):
        return EXTREME_EFFICIENT
    return lp_status_text(status)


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


def peel_the_onion_method(model, tier_model=None,
                          super_efficiency_model=None,
                          tier_model_copies_model=False):
    ''' Runs the peel the onion model and returns solution that corresponds to
        the first run and ranking of all DMUs.

        The given model is solved once, on all DMUs; its solution (and
        second phase solution, if any) is returned. Tiers are found with
        tier_model: DMUs that are efficient in it form the current tier and
        are removed, and it is solved again on the remaining DMUs until no
        DMUs are left. tier_model should be the standard model (without
        super efficiency or two phase) with the same parameters as model;
        if it is not given, model itself is used.

        If super_efficiency_model is given, the super efficiency of the
        DMUs of each tier is computed against the DMUs still in play when
        that tier is peeled (the DMUs of that tier and of lower tiers), as
        in PIONEER, and stored in ranks.super_efficiency. For the first
        tier the scores of the first solution are used, so model must then
        be a super efficiency model too.

        Args:
            model (ModelBase): DEA model that must be called in the peel
                the onion.
            tier_model (ModelBase, optional): standard DEA model that
                decides tier membership. Defaults to None, in which case
                model is used. It must share input data with model.
            super_efficiency_model (ModelBase, optional): super efficiency
                model used to compute within-tier super efficiency of
                tiers 2 and higher. Defaults to None. It must share input
                data with model.
            tier_model_copies_model (bool, optional): True if tier_model is
                built from the same parameters as model, so that the first
                solution also decides the first tier and tier_model is
                solved only from the second tier on. Defaults to False.

        Returns:
            tuple of Solution, OnionRanks, bool: tuple with the first
                solution of the problem, dictionary that maps DMU code to peel
                the onion rank, boolean value which is true if all peel the
                onion runs were successful, false otherwise.
    '''
    copy_of_dmu_codes = copy.deepcopy(model.input_data.DMU_codes)
    current_rank = 1
    ranks = OnionRanks()
    for dmu_code in model.input_data.DMU_codes:
        ranks[dmu_code] = 'Infeasible/unbounded'
    if super_efficiency_model is not None:
        ranks.super_efficiency = dict()

    first_solution = model.run()
    max_slack_solution = getattr(model, 'second_solution', None)
    if tier_model is None or tier_model_copies_model:
        if tier_model is None:
            tier_model = model
        solution = first_solution
    else:
        solution = tier_model.run()
    super_efficiency_solution = first_solution
    while True:
        if super_efficiency_model is not None and current_rank > 1:
            super_efficiency_solution = super_efficiency_model.run()
        dmus_to_remove = []
        not_efficient_dmus = []

        failed_statuses = set()
        for dmu_code in tier_model.input_data.DMU_codes:
            if solution.lp_status[dmu_code] != LP_STATUS_OPTIMAL:
                failed_statuses.add(solution.lp_status[dmu_code])
            elif solution.is_efficient(dmu_code):
                ranks[dmu_code] = current_rank
                dmus_to_remove.append(dmu_code)
            else:
                not_efficient_dmus.append(dmu_code)

        if failed_statuses:
            if failed_statuses == {LP_STATUS_NEGATIVE_SCORE}:
                # every LP is optimal: the DMUs without a tier are not
                # infeasible or unbounded
                ranks.stopped_on_invalid_scores_only = True
                for dmu_code in not_efficient_dmus:
                    ranks[dmu_code] = NOT_RANKED_PEEL_STOPPED
                for dmu_code in tier_model.input_data.DMU_codes:
                    if solution.lp_status[dmu_code] != LP_STATUS_OPTIMAL:
                        ranks[dmu_code] = NOT_RANKED_NO_VALID_SCORE
                # the efficient DMUs of this tier keep it, so they get
                # their within-tier super efficiency too
                if ranks.super_efficiency is not None:
                    for dmu_code in dmus_to_remove:
                        ranks.super_efficiency[dmu_code] = (
                            _within_tier_value(super_efficiency_solution,
                                               dmu_code))
            restore_base(model, first_solution, copy_of_dmu_codes,
                         max_slack_solution)
            return first_solution, ranks, False
        if len(dmus_to_remove) == 0:
            # no DMU is efficient: all remaining DMUs form the last tier
            for dmu in not_efficient_dmus:
                ranks[dmu] = current_rank
            dmus_to_remove = not_efficient_dmus
        if ranks.super_efficiency is not None:
            for dmu_code in dmus_to_remove:
                ranks.super_efficiency[dmu_code] = _within_tier_value(
                    super_efficiency_solution, dmu_code)
        for dmu_code in dmus_to_remove:
            tier_model.input_data.DMU_codes.remove(dmu_code)
        if not tier_model.input_data.DMU_codes:
            break
        current_rank += 1
        solution = tier_model.run()

    restore_base(model, first_solution, copy_of_dmu_codes, max_slack_solution)
    return first_solution, ranks, True
