''' Issue 13: on data whose values range from about 10 to 5e6, HiGHS's
    default simplex returned envelopment solutions that were feasible but
    not optimal, for example a score of 0.9705466433 instead of
    0.9699946870 for D1484 (input orientation, CRS). solve_lp now checks
    every optimal solution and solves again with stricter options when the
    check fails.

    The data is the issue's deterministic synthetic set (three inputs, two
    outputs, Cobb-Douglas frontier with random inefficiency, values rounded
    to 6 significant digits). The expected scores were confirmed in the
    issue with exact rational arithmetic, and agree with the multiplier
    form, interior point, and the envelopment LP on data scaled by each
    category's maximum.
'''
import math

import pulp
import pytest

from pyDEA.core.utils import dea_utils
from pyDEA.core.utils.lp_utils import LP_STATUS_OPTIMAL


def _generator(seed):
    state = seed & 0xffffffff

    def imul(x, y):
        return (x * y) & 0xffffffff

    def random():
        nonlocal state
        state = (state + 0x6d2b79f5) & 0xffffffff
        t = state
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & 0xffffffff
        return ((t ^ (t >> 14)) & 0xffffffff) / 4294967296
    return random


def _round(value):
    return float('%.6g' % value)


def make_data(nb_dmus):
    ''' Returns {DMU name: (inputs, outputs)} as in the issue's script. '''
    random = _generator(nb_dmus)

    def between(low, high):
        return low * math.exp(random() * math.log(high / low))
    data = {}
    for dmu in range(nb_dmus):
        labour = between(10, 5000)
        capital = between(1e3, 5e6)
        energy = between(100, 2e5)
        frontier = 3 * labour ** 0.4 * capital ** 0.3 * energy ** 0.2
        if random() < 0.02:
            inefficiency = 1
        else:
            inefficiency = 0.3 + 0.7 * random() ** 0.5
        output = frontier * inefficiency
        quality = between(0.5, 1.5) * output ** 0.5 * inefficiency
        name = 'D%0*d' % (len(str(nb_dmus)), dmu + 1)
        data[name] = ([_round(v) for v in (labour, capital, energy)],
                      [_round(v) for v in (output, quality)])
    return data


def _input_oriented_score(data, dmu, vrs):
    ''' min theta s.t. sum(l x) <= theta x_o, sum(l y) >= y_o, as built by
        pyDEA's envelopment model, solved with solve_lp. '''
    lp_model = pulp.LpProblem('wide_range', pulp.LpMinimize)
    theta = lp_model.add_variable('theta', 0, None)
    names = sorted(data)
    lambdas = {name: lp_model.add_variable('l_' + name, 0, None)
               for name in names}
    lp_model += theta
    inputs, outputs = data[dmu]
    for i in range(3):
        lp_model += (theta * inputs[i] - pulp.lpSum(
            lambdas[name] * data[name][0][i] for name in names) >= 0,
            'input_{0}'.format(i))
    for r in range(2):
        lp_model += (pulp.lpSum(
            lambdas[name] * data[name][1][r] for name in names) >=
            outputs[r], 'output_{0}'.format(r))
    if vrs:
        lp_model += (pulp.lpSum(lambdas.values()) == 1, 'VRS')
    assert dea_utils.solve_lp(lp_model) == LP_STATUS_OPTIMAL
    assert lp_model.pydea_certified
    return theta.varValue


@pytest.fixture(scope='module')
def data():
    return make_data(1500)


def test_generated_data_matches_the_issue(data):
    assert data['D0001'] == ([1346.27, 1857, 36151.4], [2006.41, 13.0724])
    assert data['D0002'] == ([1151.51, 469981, 6105.82], [14023.1, 156.709])


@pytest.mark.parametrize('dmu, vrs, expected', [
    ('D1484', False, 0.9699946870),
    ('D0384', True, 0.9990630329),
    ('D1237', True, 0.8007516047),
])
def test_envelopment_score_is_optimal(data, dmu, vrs, expected):
    assert _input_oriented_score(data, dmu, vrs) == pytest.approx(
        expected, abs=1e-9)
