import copy

import numpy as np
import pytest

from twin.params import load
from twin.planner.checker import check_plan
from twin.planner.rolling import solve_rolling
from twin.policies import Coordinator, CoordinatorWithMargin
from twin.run import simulate
from twin.scenarios import Change, Scenario
from twin.world import World, fixed_recipe_orders

CONSTANT = {"deposit": "constant ore"}
FAST = Coordinator(counter_offers=False)


def both(ceiling):
    return ((0, "A", ceiling), (0, "B", ceiling))


@pytest.fixture(scope="module")
def fresh_plan():
    params = load()
    world = World(params)
    ceilings = {"A": 3.08, "B": 3.08}
    result = solve_rolling(world, params, ceilings)
    return world, params, ceilings, result


def acid_missing(run, days):
    return sum(run.states[d]["jorf"][j]["missing_t"] for d in days for j in ("A", "B"))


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
        day.ship = {k: t for k, t in day.ship.items() if k[2] != "B"}
    problems = check_plan(bad, result.raw["network"], world, params, ceilings)
    assert any("other clients jorf stock runs short" in p.lower() for p in problems), problems


def test_coordinator_is_cheaper_than_the_fixed_recipe():
    kwargs = dict(days=42, models=CONSTANT, overrides={"washing.variation": 0}, ceiling_changes=both(3.12))
    fixed = simulate("normal", "Fixed recipe", **kwargs).summary()
    coordinator = simulate("normal", FAST, **kwargs).summary()
    assert coordinator["total_cost_t"] < fixed["total_cost_t"]
    assert coordinator["weeks_above"] == 0


def test_ceiling_is_respected_with_steady_ore():
    run = simulate("normal", FAST, days=42, models=CONSTANT, ceiling_changes=both(3.06))
    later = run.weeks[run.weeks.week > 0]
    assert (later.cs <= 3.062).all(), later[["week", "client", "cs"]]


def test_mea_stop_is_absorbed():
    run = simulate("mea_stop", FAST, days=35)
    assert acid_missing(run, range(35)) == 0
    beni_amir = [s["plants"]["BeniAmir"]["t"] for s in run.states]
    assert np.mean(beni_amir[14:21]) > np.mean(beni_amir[:14])


def test_expensive_acid_lowers_cs_by_itself():
    run = simulate("acid", FAST, days=56, models=CONSTANT)
    acid = run.weeks[run.weeks.client.isin(["A", "B"])]
    early = acid[acid.week <= 1].cs.mean()
    late = acid[acid.week.between(4, 7)].cs.mean()
    assert late <= early - 0.015, (early, late)


def test_unreachable_ceiling_is_reported():
    run = simulate("normal", "Coordinator", days=10, ceiling_changes=both(2.95))
    assert len(run.days) == 10
    plan = run.plans[0]
    assert plan.status == "cannot deliver"
    assert plan.counter is not None
    assert plan.counter["missing_after"] < plan.counter["missing_before"]
    assert plan.counter["missing_after"] == pytest.approx(0, abs=1)  # every tonne is delivered
    assert plan.counter["client"] == "A"
    assert plan.counter["ceiling"] >= 2.95 + load()["coordinator.counter_step"] - 1e-9  # at least one step up


def test_long_pipeline_stop():
    long_stop = Scenario(
        "pipe_20",
        "Pipeline stopped 20 days",
        "Stocks run out",
        changes=(Change(7, "outage", "transport.pipeline", 0.0, until=26),),
    )
    run = simulate(long_stop, FAST, days=42)
    assert len(run.days) == 42
    assert run.summary()["missing_t"] > 0


def test_correction_after_an_alert():
    run = simulate("water", FAST, days=90, overrides={"client.noise": 0.002})
    events = run.ledger.events
    alerts = [e["day"] for e in events if e["kind"] == "alert" and e["day"] > 28]
    assert alerts
    corrections = [e["day"] for e in events if e["kind"] == "correction" and e["day"] > alerts[0]]
    assert corrections
    weeks = run.weeks[run.weeks.client.isin(["A", "B"])]
    gap = weeks.predicted - weeks.cs  # the planner's level minus the world's
    before = gap[weeks.week * 7 + 6 <= corrections[0]].mean()
    after = gap[weeks.week * 7 > corrections[0]].mean()
    assert after > before + 0.01, (before, after)


def test_counter_offers_once_a_week_unless_something_changes(monkeypatch):
    coordinator = Coordinator()
    solved = []
    real = Coordinator._counter

    def counting(self, world, *args):
        solved.append(world.day)
        return real(self, world, *args)

    monkeypatch.setattr(Coordinator, "_counter", counting)
    run = simulate("tighter", coordinator, days=21)
    days = [plan.day for plan in run.plans]
    assert days == [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20]
    assert solved == [0, 8, 14]  # week 0, week 1, and the ceiling change of day 14 (also week 2's first)
    by_day = {plan.day: plan for plan in run.plans}
    assert by_day[2].counter == by_day[0].counter and by_day[10].counter == by_day[8].counter


def _fake_solves(monkeypatch, outcomes):
    """Replace Model.solve: each outcome is "real", "timeout with plan" or "timeout without plan"."""
    from types import SimpleNamespace

    from twin.planner.rolling_rows import Model

    real, calls = Model.solve, []

    def solve(self, gap, time_limit):
        calls.append(time_limit)
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if outcome == "timeout without plan":
            return SimpleNamespace(status=1, x=None, fun=None, message="time limit reached")
        found = real(self, gap, time_limit)
        if outcome == "timeout with plan":
            return SimpleNamespace(status=1, x=found.x, fun=found.fun, message="time limit reached")
        return found

    monkeypatch.setattr(Model, "solve", solve)
    return calls


def test_time_limit_with_a_plan_is_accepted_and_reported(monkeypatch):
    calls = _fake_solves(monkeypatch, ["timeout with plan"])
    params = load()
    result = solve_rolling(World(params), params, {"A": 3.08, "B": 3.08})
    assert len(calls) == 1
    assert "Solver time limit reached" in result.limits
    assert not result.raw["notes"]  # no fallback: the problem was not infeasible


def test_time_limit_without_a_plan_retries_once_with_more_time(monkeypatch):
    calls = _fake_solves(monkeypatch, ["timeout without plan", "real"])
    params = load()
    result = solve_rolling(World(params), params, {"A": 3.08, "B": 3.08})
    assert calls == [20, 60]
    assert not result.raw["notes"]
    assert result.orders


def test_time_limit_twice_without_a_plan_is_an_error(monkeypatch):
    calls = _fake_solves(monkeypatch, ["timeout without plan"])
    params = load()
    with pytest.raises(RuntimeError, match="time limit"):
        solve_rolling(World(params), params, {"A": 3.08, "B": 3.08})
    assert calls == [20, 60]


def test_counter_offer_memory_does_not_cross_runs(monkeypatch):
    coordinator = Coordinator()
    solved = []
    real = Coordinator._counter

    def counting(self, world, *args):
        solved.append(world.day)
        return real(self, world, *args)

    monkeypatch.setattr(Coordinator, "_counter", counting)
    simulate("normal", coordinator, days=3)
    simulate("normal", coordinator, days=3)
    assert solved == [0, 0]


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
            if client in ("A", "B"):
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
    result = solve_rolling(world, params, {"A": 3.08, "B": 3.08})
    network = result.raw["network"]
    for day in result.orders[:7]:
        for mine in ("SC", "BA", "MEA"):
            mined = sum(t for (m, _), t in day.mine.items() if m == mine)
            assert mined >= network.min_rate * network.mine_capacity[mine] * (1 - 1e-6), (mine, mined)
    assert result.missing["A"] == pytest.approx(0, abs=1.0)
    assert result.missing["B"] == pytest.approx(0, abs=1.0)


def test_client_stocks_recover_after_a_pipeline_stop():
    run = simulate("pipe_2", CoordinatorWithMargin(counter_offers=False), days=31)
    jorf = run.states[30]["jorf"]
    assert jorf["A"]["days"] > 1 and jorf["B"]["days"] > 1, (jorf["A"]["days"], jorf["B"]["days"])


@pytest.fixture(scope="module")
def week_already_above():
    """Five days of the fixed recipe (about 3.14) leave two days to bring the week under 3.08:
    out of reach."""
    params = load()
    world = World(params)
    for _ in range(5):
        world.run_day(fixed_recipe_orders(params))
    return world, params


def test_a_week_already_above_the_ceiling_is_declared(week_already_above):
    world, params = week_already_above
    plan = Coordinator(counter_offers=False).plan(world, params, "planning day")
    assert plan.status == "above ceiling this week"
    assert plan.predicted["A"] > 3.08 and plan.predicted["B"] > 3.08
    assert any("Client A above the Cs ceiling this week" in limit for limit in plan.limits), plan.limits


def test_the_checker_refuses_an_undeclared_overshoot(week_already_above):
    world, params = week_already_above
    ceilings = dict(world.ceilings)
    result = solve_rolling(world, params, ceilings, buckets=None)
    network = result.raw["network"]
    assert set(result.raw["above_ceiling"]) == {"A", "B"}
    assert check_plan(result, network, world, params, ceilings) == []
    hidden = copy.copy(result)
    hidden.raw = {**result.raw, "above_ceiling": {}}
    problems = check_plan(hidden, network, world, params, ceilings)
    assert any("cs ceiling broken in week 0" in p.lower() for p in problems), problems


def test_a_counter_offer_that_delivers_more_compares_totals():
    params = load()
    world = World(params, ceilings={"A": 2.95, "B": 2.95})
    coordinator = Coordinator()
    ceilings = dict(world.ceilings)
    before = coordinator._solve(world, params, ceilings)
    counter = coordinator._counter(world, params, ceilings, before)
    after = coordinator._solve(world, params, {**ceilings, "A": counter["ceiling"]})

    def total(result):
        return result.raw["rock_usd"] + result.raw["acid_usd"]

    more = counter["missing_before"] - counter["missing_after"]
    assert more > 1000
    assert counter["saving_usd"] == pytest.approx(total(before) - total(after), rel=1e-6)
    extra_acid = after.raw["acid_t_by"]["A"] - before.raw["acid_t_by"]["A"]
    assert counter["extra_acid_t"] == pytest.approx(extra_acid, rel=1e-6)
    assert counter["saving_usd"] < 0 and counter["extra_acid_t"] > 0
    assert f"would cost ${-counter['saving_usd']:,.0f} more in total over the next 28 days" in counter["text"]
    assert f"because it delivers {more:,.0f} t more P2O5" in counter["text"]
    assert f"use {counter['extra_acid_t']:,.0f} t more sulfuric acid" in counter["text"]


def test_the_ceiling_parameter_reaches_the_world():
    overrides = {"client.ceiling": 3.10}
    normal = simulate("normal", "Fixed recipe", days=7, overrides=overrides)
    assert (normal.weeks.ceiling == 3.10).all()
    tighter = simulate("tighter", "Fixed recipe", days=7, overrides=overrides)  # it has a ceiling of its own
    assert (tighter.weeks.ceiling == 3.12).all()
    accepted = simulate("normal", "Fixed recipe", days=7, overrides=overrides, ceiling_changes=both(3.05))
    assert (accepted.weeks.ceiling == 3.05).all()
