import time
from dataclasses import replace

import numpy as np
import pytest

from twin.chemistry import cs_formula, predict_cs
from twin.constants import ELEMENTS
from twin.cs_model import CsModel
from twin.params import load
from twin.planner.profiles import backward
from twin.planner.yearly import solve_year

ROCK = [30.2, 50.0, 0.5, 2.0, 5.0, 6.0, 10.0]
CLIENT = "JFC 1"
USUAL = {c.id: c.cs_limit for c in load().clients}  # 3.12 each
OTHERS = [id for id in USUAL if id != CLIENT]


@pytest.fixture(scope="module")
def p():
    return load()


@pytest.fixture(scope="module")
def b306(p):
    return backward(p, CLIENT, 3.06)


# ----- forward: from the elements to Cs -----
def test_forward_matches_the_planner_and_its_parts_add_up(p):
    rng = np.random.default_rng(0)
    for _ in range(200):
        chem = p.base_chem("BT") * rng.uniform(0.9, 1.1, 7)
        f = CsModel(p).forward(chem)
        assert f.mean == pytest.approx(predict_cs(chem, p), abs=1e-12)
        assert f.formula == pytest.approx(cs_formula(chem, p), abs=1e-12)
        assert sum(f.parts.values()) == pytest.approx(f.mean, abs=1e-12)
        assert f.low < f.mean < f.high


def test_uncertainty_grows_away_from_the_reference(p):
    model, at = CsModel(p), np.array(ROCK)
    cao = lambda target: at[1] + (target - cs_formula(at, p)) * (cs_formula(at + [0, 1, 0, 0, 0, 0, 0], p) - cs_formula(at, p)) ** -1
    near, far = at.copy(), at.copy()
    near[1], far[1] = cao(p["client.reference"]), cao(p["client.reference"] + 0.2)
    assert model.forward(near).formula == pytest.approx(p["client.reference"], abs=1e-9)
    assert model.forward(far).sd > model.forward(near).sd > p["client.noise"]


def test_only_four_elements_count(p):
    s = CsModel(p).sensitivity(ROCK)
    assert s["SiO2"] == s["CO2"] == s["Cd"] == 0
    assert s["CaO"] > 0 > s["P2O5"]
    assert s["SO4"] < 0


def test_nine_out_of_ten(p):
    """The range holds 90 % of a normal law with the forecast's own spread."""
    f = CsModel(p).forward(ROCK)
    inside = np.abs(np.random.default_rng(0).normal(f.mean, f.sd, 200_000) - f.mean) <= f.high - f.mean
    assert inside.mean() == pytest.approx(0.90, abs=0.005)
    assert f.high - f.mean == pytest.approx(f.mean - f.low)


def test_no_p2o5_is_refused(p):
    with pytest.raises(ValueError):
        CsModel(p).forward([0.0, *ROCK[1:]])


def test_cao_for_a_cs(p):
    model = CsModel(p)
    for p2o5, cao in zip((30.0, 34.0), model.cao_for(3.06, np.array([30.0, 34.0]), ROCK)):
        assert model.forward([p2o5, cao, *ROCK[2:]]).mean == pytest.approx(3.06, abs=1e-9)


def test_around_is_reproducible_and_centred(p):
    model, spread = CsModel(p), dict.fromkeys(("P2O5", "CaO", "SO4"), 1.0)
    rocks, cs = model.around(ROCK, spread, 2000, seed=3)
    again, _ = model.around(ROCK, spread, 2000, seed=3)
    assert rocks.shape == (2000, 7) and cs.shape == (2000,)
    assert np.array_equal(rocks, again)
    assert cs.mean() == pytest.approx(model.forward(ROCK).mean, abs=0.005)
    assert np.allclose(rocks[:, 4], ROCK[4])  # no spread asked for SiO2
    assert np.abs(rocks[:, 1] / ROCK[1] - 1).max() <= 0.03 + 1e-12


# ----- backward: from a demanded Cs to the rocks -----
@pytest.mark.parametrize("ceilings, total", [
    (USUAL | {CLIENT: 3.06}, 479.93605709389124),
    (dict.fromkeys(USUAL, 3.10), 481.8504884141391),
    (USUAL, 479.5307402445658),
    (None, 479.2955303427117),
])
def test_yearly_plans_are_unchanged(p, ceilings, total):
    assert solve_year(p, ceilings).total == pytest.approx(total, abs=1e-9)


def test_backward_at_most(p, b306):
    assert b306.reachable and len(b306.profiles) >= 150
    model = CsModel(p)
    for x in b306.profiles:
        assert x.cs <= 3.06 + 1e-6
        assert x.chem[0] >= 30.2 - 1e-6
        assert model.forward(x.chem).mean == pytest.approx(x.cs, abs=1e-6)
    assert [x.total for x in b306.profiles] == sorted(x.total for x in b306.profiles)
    assert b306.best is b306.profiles[0]
    assert b306.best.total == pytest.approx(solve_year(p, USUAL | {CLIENT: 3.06}).total, rel=1e-6)
    assert b306.lowest == pytest.approx(3.004, abs=0.002)
    assert b306.lowest_cs.cs == pytest.approx(b306.lowest, abs=1e-4)  # both searches stop at 0.0001
    for i, e in enumerate(ELEMENTS):
        low, high = b306.ranges[e]
        assert low < high
        assert all(low - 1e-6 <= x.chem[i] <= high + 1e-6 for x in b306.profiles)


def test_every_profile_delivers_every_tonne_to_every_client(p, b306):
    for x in b306.profiles[::10]:
        for client in p.acid:
            p2o5 = sum(t for (_, _, j), t in x.plan.flows.items() if j == client) * x.plan.profile[client][0] / 100
            assert p2o5 * p["client.eta"] == pytest.approx(p["client.demand"] * p.share(client), rel=1e-6)
        assert all(x.plan.cs[j] <= 3.12 + 1e-6 for j in OTHERS)


def test_the_usual_gap_is_counted(p):
    """A plant that measures 0.02 more than predicted needs the rock of a Cs 0.02 lower."""
    gap = backward(replace(p, gaps={CLIENT: 0.02}), CLIENT, 3.06, n=60)
    plain = backward(p, CLIENT, 3.04, n=60)
    assert gap.best.cs == pytest.approx(3.06, abs=1e-6)
    assert gap.best.chem == pytest.approx(plain.best.chem, abs=1e-6)
    assert gap.lowest == pytest.approx(plain.lowest + 0.02, abs=1e-6)


@pytest.mark.parametrize("change, demand, others", [
    ({}, 3.06, 3.06),
    ({"extraction.cost.TBT": 10.0}, 3.12, 3.16),
    ({"extraction.cost.BT": 10.0}, 3.04, 3.12),
    ({"washing.gain_scale": 0.975}, 3.04, 3.12),
])
def test_a_rock_on_the_upper_mgo_step_keeps_its_class(p, change, demand, others):
    """MgO of 0.8 exactly: rounding must not move a rock to the next sulfate class."""
    q, limits = p.with_overrides(change), dict.fromkeys(OTHERS, others)
    b = backward(q, CLIENT, demand, others=limits)
    assert b.reachable
    assert max(x.plan.cs[j] for x in b.profiles for j in OTHERS) <= others + 1e-6
    assert b.best.total == pytest.approx(solve_year(q, limits | {CLIENT: demand}, client=CLIENT).total, rel=1e-6)


def test_the_extremes_and_the_closest_rock(p, b306):
    wide = {"P2O5": (31.49, 34.86), "CaO": (48.74, 51.86), "MgO": (0.24, 1.13), "SO4": (1.68, 2.15),
            "SiO2": (1.52, 4.64), "CO2": (4.50, 7.11), "Cd": (7.3, 21.9)}
    for e, (low, high) in wide.items():
        assert b306.ranges[e] == pytest.approx((low, high), abs=0.06 if e == "Cd" else 0.006)
    away = lambda x: float(np.sum(np.abs(x.chem - b306.today.chem) / b306.today.chem))
    assert away(b306.closest) == min(away(x) for x in b306.profiles) < away(b306.best)


def test_room_for_the_margin_of_the_daily_run(p, b306):
    assert b306.runnable
    assert not backward(p, CLIENT, 3.008, n=20).runnable  # this client too close to the lowest Cs
    tight = backward(p, CLIENT, 3.06, others=dict.fromkeys(OTHERS, 3.02), n=20)  # or the others
    assert tight.reachable and not tight.runnable


def test_backward_close_to(p):
    b = backward(p, CLIENT, 3.10, mode="close to")
    assert b.reachable and len(b.profiles) >= 100
    assert all(3.095 - 1e-6 <= x.cs <= 3.105 + 1e-6 for x in b.profiles)


def test_backward_unreachable(p):
    b = backward(p, CLIENT, 2.95)
    assert not b.reachable and b.best is None
    assert b.lowest == pytest.approx(3.004, abs=0.002)
    assert [x.cs for x in b.profiles] == pytest.approx([b.lowest])


def test_close_to_a_cs_higher_than_any_rock_gives_the_nearest(p):
    b = backward(p, CLIENT, 3.30, mode="close to")
    assert not b.reachable and b.best is None
    (nearest,) = b.profiles
    assert b.lowest < nearest.cs < 3.295


def test_nothing_delivers_when_the_other_clients_ask_too_much(p):
    b = backward(p, CLIENT, 3.06, others=dict.fromkeys(OTHERS, 2.95))
    assert not b.reachable and b.lowest is None and b.profiles == []
    assert b.blocked_by == "others"


@pytest.mark.parametrize("change", [{"drying.capacity": 0.0}, {"transport.pipeline_capacity": 2.0}])
def test_nothing_delivers_when_the_chain_is_too_small(p, change):
    b = backward(p.with_overrides(change), CLIENT, 3.06)
    assert not b.reachable and b.profiles == [] and b.blocked_by == "chain"


def test_a_loose_demand_gives_the_cheapest_plan(p):
    cheapest = solve_year(p, {j: 3.12 for j in OTHERS}).total
    assert backward(p, CLIENT, 3.30).best.total == pytest.approx(cheapest, rel=1e-6)


def test_unknown_mode_is_refused(p):
    with pytest.raises(ValueError):
        backward(p, CLIENT, 3.06, mode="about")


def test_backward_is_reproducible_and_quick(p, b306):
    start = time.perf_counter()
    again = backward(p, CLIENT, 3.06)
    assert time.perf_counter() - start < 30
    assert np.array_equal([x.chem for x in again.profiles], [x.chem for x in b306.profiles])
