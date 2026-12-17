import copy

import numpy as np
import pytest

from twin.constants import EXPORT
from twin.layout import default_layout
from twin.params import load
from twin.planner.checker import check_plan
from twin.planner.rolling import solve_rolling
from twin.policies import Coordinator
from twin.request import Delivery, Request
from twin.run import simulate
from twin.scenarios import Change, Scenario
from twin.world import World, fixed_recipe_orders

CONSTANT = {"deposit": "constant ore"}
CLIENTS = load().acid


def same(ceiling):
    return dict.fromkeys(CLIENTS, ceiling)


def everyone_at(ceiling):
    """The starting chain, with another usual Cs limit for every client."""
    layout = default_layout()
    for client in CLIENTS:
        layout = layout.change_client(client, cs_limit=ceiling)
    return layout


@pytest.fixture(scope="module")
def fresh_plan():
    params = load()
    world = World(params)
    ceilings = same(3.08)
    result = solve_rolling(world, params, ceilings)
    return world, params, ceilings, result


def acid_missing(run, days):
    return sum(run.states[d]["jorf"][j]["missing_t"] for d in days for j in CLIENTS)


def test_plan_is_fast_and_passes_the_checker(fresh_plan):
    world, params, ceilings, result = fresh_plan
    assert result.seconds < 5
    assert check_plan(result, result.raw["network"], world, params, ceilings) == []
    assert all(t == 0 for t in result.missing.values()), result.missing
    assert result.cs
    assert all(cs <= 3.0805 for cs in result.cs.values()), result.cs


def _planted(result, change):
    bad = copy.copy(result)
    bad.orders = copy.deepcopy(result.orders)
    change(bad.orders[0])
    return bad


def test_checker_catches_planted_violations(fresh_plan):
    world, params, ceilings, result = fresh_plan
    network = result.raw["network"]

    def double_the_pipeline(day):
        pipe = {k: t for k, t in day.ship.items() if k[1] == "pipeline"}
        scale = 2 * network.pipeline_capacity / sum(pipe.values())
        for k, t in pipe.items():
            day.ship[k] = t * scale

    def empty_a_pile(day):
        pile = world.agents["raw_stock"].piles[("SC", "BT")].tonnes()
        day.feed[("SC", "Daoui", "BT", "LS")] = pile + 10_000

    def bypass_tbt_for_ls(day):
        for key in [k for k in day.feed if k[3] == "LS"]:
            m, plant, _, _ = key
            day.feed[(m, plant, "TBT", "bypass")] = day.feed.get((m, plant, "TBT", "bypass"), 0.0) + day.feed.pop(key)
        for key in [k for k in day.ship if k[0][0] != "direct" and k[0][2] == "LS"]:
            (plant, _, _), c, j = key
            new = ((plant, "TBT", "bypass"), c, j)
            day.ship[new] = day.ship.get(new, 0.0) + day.ship.pop(key)

    for change, words in (
        (double_the_pipeline, "pipeline"),
        (empty_a_pile, "raw stock"),
        (bypass_tbt_for_ls, "cs ceiling"),
    ):
        problems = check_plan(_planted(result, change), network, world, params, ceilings)
        assert any(words in p.lower() for p in problems), (words, problems)


def test_checker_replays_the_jorf_stocks(fresh_plan):
    world, params, ceilings, result = fresh_plan
    bad = copy.copy(result)
    bad.orders = copy.deepcopy(result.orders)
    for day in bad.orders[:5]:
        day.ship = {k: t for k, t in day.ship.items() if k[2] != "JFC 1"}
    problems = check_plan(bad, result.raw["network"], world, params, ceilings)
    assert any("jfc 1 jorf stock runs short" in p.lower() for p in problems), problems


def test_coordinator_is_cheaper_than_the_fixed_recipe():
    kwargs = dict(days=42, models=CONSTANT, overrides={"washing.variation": 0})
    fixed = simulate("normal", "Fixed recipe", **kwargs).summary()
    coordinator = simulate("normal", "Coordinator", **kwargs).summary()
    assert coordinator["total_cost_t"] < fixed["total_cost_t"]
    assert coordinator["weeks_above"] == 0


def test_ceiling_is_respected_with_steady_ore():
    run = simulate("normal", "Coordinator", days=42, models=CONSTANT, layout=everyone_at(3.06))
    later = run.weeks[run.weeks.week > 0]
    assert (later.cs <= 3.062).all(), later[["week", "client", "cs"]]


def test_mea_stop_is_absorbed():
    run = simulate("mea_stop", "Coordinator", days=35)
    assert acid_missing(run, range(35)) == 0
    beni_amir = [s["plants"]["BeniAmir"]["t"] for s in run.states]
    assert np.mean(beni_amir[14:21]) > np.mean(beni_amir[:14])


def test_expensive_acid_lowers_cs_by_itself():
    run = simulate("acid", "Coordinator", days=56, models=CONSTANT)
    early = run.weeks[run.weeks.week <= 1].cs.mean()
    late = run.weeks[run.weeks.week.between(4, 7)].cs.mean()
    assert late <= early - 0.015, (early, late)


def test_unreachable_ceiling_is_reported():
    run = simulate("normal", "Coordinator", days=10, layout=everyone_at(2.95))
    assert len(run.days) == 10
    assert run.plans[0].status == "cannot deliver"


def test_long_pipeline_stop():
    long_stop = Scenario(
        "pipe_20",
        "Pipeline stopped 20 days",
        "Stocks run out",
        changes=(Change(7, "outage", "transport.pipeline", 0.0, until=26),),
    )
    run = simulate(long_stop, "Coordinator", days=42)
    assert len(run.days) == 42
    assert run.summary()["missing_t"] > 0


def test_correction_after_an_alert():
    """The hidden +0.03 of day 28 ends in the usual gaps, at once after an alert."""
    run = simulate("water", "Coordinator", days=63, overrides={"client.noise": 0.002})
    events = run.ledger.events
    alerts = [(e["day"], e["client"]) for e in events if e["kind"] == "alert" and e["day"] > 28]
    assert alerts
    day, client = alerts[0]
    corrections = [e["day"] for e in events if e["kind"] == "correction" and e["client"] == client and e["day"] > day]
    assert corrections and corrections[0] == day + 7
    before, after = (run.beliefs[d].gap(client) for d in (day, corrections[0] + 1))
    assert after > before + 0.01, (before, after)


# ----- clients without a favour -----
def test_clients_with_the_same_limit_get_the_same_rock(fresh_plan):
    """The plan only fixes totals: without this rule the best rock would go to anyone. This week, planned day
    by day, the days each one is served still make a small difference."""
    *_, result = fresh_plan
    for week in (1, 2, 3):
        rocks = np.array([result.raw["weekly"][(j, week)][0] for j in CLIENTS])
        assert np.ptp(rocks, axis=0) == pytest.approx(np.zeros(7), abs=1e-3)


def test_a_client_with_a_lower_limit_keeps_its_better_rock():
    params = load()
    result = solve_rolling(World(params), params, {**same(3.12), "JFC 1": 3.04})
    assert check_plan(result, result.raw["network"], World(params), params, {**same(3.12), "JFC 1": 3.04}) == []
    assert all(result.cs[("JFC 1", w)] <= 3.0401 for w in range(4))
    others = [result.cs[(j, 2)] for j in CLIENTS if j != "JFC 1"]
    assert min(others) > 3.08


def test_sharing_the_rock_moves_no_tonne(monkeypatch, fresh_plan):
    """Same products, same corridors, same P2O5 for everyone."""
    world, params, ceilings, after = fresh_plan
    monkeypatch.setattr("twin.planner.rolling.share_evenly", lambda *_: None)
    before = solve_rolling(world, params, ceilings)
    grade = dict(zip(after.raw["network"].classes, after.raw["network"].chem[:, 0] / 100))
    for a, b in zip(before.orders, after.orders):
        products, p2o5 = [{}, {}], [{}, {}]
        for n, orders in enumerate((a, b)):
            for (cls, c, j), t in orders.ship.items():
                products[n][(cls, c)] = products[n].get((cls, c), 0.0) + t
                p2o5[n][(c, j)] = p2o5[n].get((c, j), 0.0) + t * (grade[cls] if j != EXPORT else 1.0)
        for x, y in (products, p2o5):
            assert x == pytest.approx(y, abs=1.0)


# ----- accepted requests -----
def test_the_checker_accepts_a_plan_with_a_delivery_and_sees_a_broken_one():
    params = load()
    world = World(params)
    request = Request("AB", 40_000, 1, 2, 3.06, {"P2O5": [32.0, None], "SiO2": [None, 2.6]})
    world.agents["client"].deliveries.append(Delivery(request, 0, ()))
    result = solve_rolling(world, params, same(3.12))
    assert result.raw["late"] == {}
    assert check_plan(result, result.raw["network"], world, params, same(3.12)) == []
    for week in (1, 2):
        chem, _ = result.raw["weekly"][("AB", week)]
        assert chem[0] >= 32.0 - 1e-6 and chem[4] <= 2.6 + 1e-6 and result.cs[("AB", week)] <= 3.0501
    assert result.cs[("AB", 3)] > 3.06  # afterwards its usual limit is back
    world.agents["client"].deliveries[0] = Delivery(Request("AB", 40_000, 1, 2, 3.02, request.limits), 0, ())
    problems = check_plan(result, result.raw["network"], world, params, same(3.12))
    assert any("AB" in x and "Cs" in x for x in problems), problems


# ----- the solver -----
def _fake_solver(monkeypatch, statuses):
    """Replace scipy's solver: None lets it work, a number is the status it gives back without a plan."""
    from types import SimpleNamespace

    from twin.planner import rolling_rows

    real, calls = rolling_rows.linprog, []

    def solve(*args, method, **kwargs):
        calls.append(method)
        status = statuses[min(len(calls), len(statuses)) - 1]
        if status is None:
            return real(*args, method=method, **kwargs)
        return SimpleNamespace(status=status, x=None, fun=None, message="numerical trouble")

    monkeypatch.setattr(rolling_rows, "linprog", solve)
    return calls


def test_numerical_trouble_gets_a_second_method(monkeypatch):
    calls = _fake_solver(monkeypatch, [4, None])
    params = load()
    assert solve_rolling(World(params), params, same(3.12)).orders
    assert calls == ["highs-ipm", "highs-ds"]


def test_trouble_with_both_methods_is_an_error(monkeypatch):
    _fake_solver(monkeypatch, [4])
    params = load()
    with pytest.raises(RuntimeError, match="numerical trouble"):
        solve_rolling(World(params), params, same(3.12))


def test_checker_catches_a_missing_export_rail_share(fresh_plan):
    world, params, ceilings, result = fresh_plan

    def no_export_by_rail(day):
        day.ship = {(cls, c, j): t for (cls, c, j), t in day.ship.items() if not (j == "EXPORT" and c == "rail")}

    problems = check_plan(_planted(result, no_export_by_rail), result.raw["network"], world, params, ceilings)
    assert any("export rail" in p.lower() for p in problems), problems


def _weekly_mgo(result):
    """MgO of the rock each acid client gets per calendar week of the plan, from the orders."""
    net = result.raw["network"]
    index = {k: i for i, k in enumerate(net.classes)}
    weeks = {}
    for day, orders in enumerate(result.orders):
        for (cls, _, client), tonnes in orders.ship.items():
            if client in CLIENTS:
                entry = weeks.setdefault((client, day // 7), [0.0, 0.0])
                entry[0] += tonnes
                entry[1] += net.chem[index[cls]][2] * tonnes
    return {k: mgo / t for k, (t, mgo) in weeks.items() if t > 1.0}


def test_mgo_stays_clear_of_the_next_sulfate_class(fresh_plan):
    # Cs jumps when MgO reaches 0.6. The plan must stay clear of it by more than the solver's
    # tolerance, or a tonne let through by a nearly-zero class variable pushes it past.
    *_, result = fresh_plan
    mgo = _weekly_mgo(result)
    assert max(mgo.values()) > 0.599  # the limit is binding in this plan
    assert all(value < 0.6 - 5e-5 for value in mgo.values()), mgo


def test_exhausted_families_do_not_stop_the_mines():
    params = load()
    world = World(params)
    for family in ("THT", "HTN-HTM"):
        for mine in ("SC", "BA", "MEA"):
            world.reach[(mine, family)] = 0.0
            world.no_refill.add((mine, family))
    result = solve_rolling(world, params, same(3.08))
    network = result.raw["network"]
    for day in result.orders[:7]:
        for mine in ("SC", "BA", "MEA"):
            mined = sum(t for (m, _), t in day.mine.items() if m == mine)
            assert mined >= network.min_rate * network.mine_capacity[mine] * (1 - 1e-6), (mine, mined)
    assert all(result.missing[j] == pytest.approx(0, abs=1.0) for j in CLIENTS)


def test_client_stocks_recover_after_a_pipeline_stop():
    run = simulate("pipe_2", "Coordinator with margin", days=31)
    days = {j: run.states[30]["jorf"][j]["days"] for j in CLIENTS}
    assert min(days.values()) > 1, days


@pytest.fixture(scope="module")
def week_already_above():
    """Five days of the fixed recipe (about 3.14) leave two days to bring the week under 3.08:
    out of reach."""
    params = load()
    world = World(params, ceilings=same(3.08))
    for _ in range(5):
        world.run_day(fixed_recipe_orders(params))
    return world, params


def test_a_week_already_above_the_ceiling_is_declared(week_already_above):
    world, params = week_already_above
    plan = Coordinator().plan(world, params, "planning day")
    assert plan.status == "above ceiling this week"
    assert min(plan.predicted.values()) > 3.08
    assert any("JFC 1 above the Cs ceiling this week" in limit for limit in plan.limits), plan.limits


def test_the_checker_refuses_an_undeclared_overshoot(week_already_above):
    world, params = week_already_above
    ceilings = dict(world.ceilings)
    result = solve_rolling(world, params, ceilings, buckets=None)
    network = result.raw["network"]
    assert set(result.raw["above_ceiling"]) == set(CLIENTS)
    assert check_plan(result, network, world, params, ceilings) == []
    hidden = copy.copy(result)
    hidden.raw = {**result.raw, "above_ceiling": {}}
    problems = check_plan(hidden, network, world, params, ceilings)
    assert any("cs ceiling broken in week 0" in p.lower() for p in problems), problems
