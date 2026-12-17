from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from twin.agents.client import Client
from twin.agents.screening import Screening
from twin.agents.washing import Washing
from twin.layout import default_layout
from twin.ledger import BalanceError
from twin.request import Delivery, Request
from twin.run import simulate
from twin.scenarios import SCENARIOS, Change, Scenario

CONSTANT = {"deposit": "constant ore"}
CLIENTS = default_layout().clients


def washed_share(states):
    fed = washed = 0.0
    for state in states:
        for plant in state["plants"].values():
            fed += plant["t"]
            washed += plant["routes"]["LS"] + plant["routes"]["LF"]
    return washed / fed


def test_thirty_days_close_every_balance():
    run = simulate("normal", days=30)
    assert len(run.days) == 30
    assert not run.days.isna().any().any()


def test_fixed_recipe_matches_the_yearly_arithmetic():
    run = simulate(
        "normal", days=60, models=CONSTANT, overrides={"washing.variation": 0}
    )
    assert run.days.ore_t.mean() * 365 / 1e6 == pytest.approx(23.30, rel=0.03)
    assert len(run.weeks) == len(CLIENTS) * 8
    formula = run.weeks.cs - run.weeks.gap
    assert formula.to_numpy() == pytest.approx(np.full(len(formula), 3.139), abs=0.004)
    assert run.summary()["missing_t"] == 0


def test_same_seed_same_run():
    first, again = simulate(days=28, seed=1), simulate(days=28, seed=1)
    other = simulate(days=28, seed=2)
    assert first.summary() == again.summary()
    pd.testing.assert_frame_equal(first.weeks, again.weeks)
    assert first.summary() != other.summary()


def test_no_lot_used_before_it_is_available_or_twice():
    run = simulate("normal", days=21)
    lots = run.ledger.lots
    taken = dict.fromkeys(lots, 0.0)
    for child in lots.values():
        # A washing reject lists the same feed as its product: it is not a second use.
        if child.stage.endswith("_reject"):
            continue
        for parent_id, tonnes in child.parents:
            taken[parent_id] += tonnes
            assert child.day_made >= lots[parent_id].day_available
    for lot_id, tonnes in taken.items():
        assert tonnes <= lots[lot_id].tonnes + 1e-6


def test_outage_hurts_the_fixed_recipe():
    run = simulate("mea_stop", days=30)
    for day in range(14, 21):
        assert run.states[day]["plants"]["MEA"]["t"] == 0
    assert run.states[13]["plants"]["MEA"]["t"] > 0
    assert run.states[21]["plants"]["MEA"]["t"] > 0
    gaps = [e for e in run.ledger.events if e["kind"] == "gap"]
    assert any(14 <= e["day"] <= 20 for e in gaps)


def test_pipeline_stop_longer_than_stocks_finishes():
    long_stop = Scenario(
        "pipe_20",
        "Pipeline stopped 20 days",
        "Stocks run out",
        changes=(Change(7, "outage", "transport.pipeline", 0.0, until=26),),
    )
    run = simulate(long_stop, days=42)
    assert run.days.missing_p2o5_t.sum() > 0
    empty = run.weeks[run.weeks.cs.isna()]
    assert len(empty) > 0
    assert not empty.above.any()
    assert not np.isnan(run.summary()["cs_mean"])


def test_local_rules_adapt():
    run = simulate("tighter", policy="Local rules", days=60, models=CONSTANT)
    assert washed_share(run.states[21:]) > washed_share(run.states[:14])


def test_hidden_change_reaches_only_the_measurement():
    normal = simulate("normal", days=56)
    water = simulate("water", days=56)
    formula = lambda run: (run.weeks.cs - run.weeks.gap).to_numpy()
    assert formula(water) == pytest.approx(formula(normal))
    shift = (water.weeks.measured - normal.weeks.measured).to_numpy()
    before = (water.weeks.week < 4).to_numpy()
    assert shift[before] == pytest.approx(np.zeros(before.sum()), abs=1e-12)
    assert shift[~before] == pytest.approx(np.full((~before).sum(), 0.03))


def test_each_client_has_its_own_limit():
    layout = default_layout().change_client("JFC 1", cs_limit=3.05)
    one = Scenario("one", "One client", "", changes=(Change(14, "ceiling", "AB", 3.08),))
    run = simulate(one, days=28, layout=layout)
    weeks = run.weeks.set_index(["client", "week"]).ceiling
    assert [weeks["AB", w] for w in range(4)] == [3.12, 3.12, 3.08, 3.08]
    assert [weeks["JFC 1", w] for w in range(4)] == [3.05] * 4
    assert (weeks.drop(["AB", "JFC 1"], level="client") == 3.12).all()
    assert run.states[14]["jorf"]["AB"]["ceiling"] == 3.08 and run.states[13]["jorf"]["AB"]["ceiling"] == 3.12


def test_everyone_is_served_followed_and_named_apart():
    run = simulate("normal", days=14)
    assert list(dict.fromkeys(run.weeks.client)) == [c.id for c in CLIENTS]
    assert set(run.states[5]["jorf"]) == {c.id for c in CLIENTS} | {"EXPORT"}
    used = {c.id: run.states[5]["jorf"][c.id]["used_t"] for c in CLIENTS}
    assert used["IMACID"] / used["JFC 1"] == pytest.approx(
        run.params.share("IMACID") / run.params.share("JFC 1"), rel=0.01)


# ----- what each client's plant usually measures -----
def test_the_usual_gap_is_learned_from_the_measured_cs():
    """E measures 0.015 above the prediction and IMACID 0.012 below: only their results say it."""
    run = simulate("normal", days=90, past={c.id: np.zeros(0) for c in CLIENTS}, overrides={"client.noise": 0.002})
    assert all(run.beliefs[55].gap(c.id) == 0 for c in CLIENTS)  # under 8 weeks: not enough to tell
    for c in CLIENTS:  # 12 weeks known, pulled a little towards 0
        assert run.beliefs[89].gap(c.id) == pytest.approx(c.cs_gap * 12 / 16, abs=0.006)
    assert run.beliefs[89].gap("E") > 0.009 and run.beliefs[89].gap("IMACID") < -0.007
    late = run.weeks[run.weeks.week == 11].set_index("client")
    assert late.predicted["E"] - late.predicted["IMACID"] > 0.015


def test_a_result_is_known_the_day_after():
    past = {c.id: np.full(26, 0.02) for c in CLIENTS}
    run = simulate("normal", days=9, past=past)
    start = 0.02 * 26 / 30
    assert all(run.beliefs[d].gap("AB") == pytest.approx(start) for d in range(7))
    assert run.beliefs[7].gap("AB") != pytest.approx(start, abs=1e-6)


def test_the_past_changes_the_rock_a_client_gets():
    past = {c.id: np.zeros(26) for c in CLIENTS} | {"ZU": np.full(26, 0.03)}
    run = simulate("normal", "Coordinator with margin", days=7, past=past)
    weeks = run.weeks.set_index("client")
    assert weeks.cs.max() <= 3.12
    assert (weeks.cs - weeks.gap)["ZU"] < (weeks.cs - weeks.gap)["AB"] - 0.015


# ----- accepted requests -----
FLOOR = {"P2O5": [30.2, None]}


def promise(client, t, first, weeks, cs, limits=FLOOR, agreed=3):
    """A delivery without a recipe of its own: the planner finds one."""
    return Delivery(Request(client, t, first, weeks, cs, limits), 0, (), agreed)


def sent_p2o5(run, client, request):
    first, last = request.days
    return sum(lot.tonnes * lot.chem[0] / 100 for lot in run.ledger.lots.values()
               if lot.stage == "blending" and lot.site == client and first <= lot.day_made <= last)


def test_an_accepted_request_is_delivered():
    d = promise("JFC 1", 20_000, 1, 2, 3.06, {"P2O5": [32.0, None], "Cd": [None, 14.0]})
    plain, run = (simulate("normal", "Coordinator with margin", 28, deliveries=x) for x in ((), (d,)))
    assert run.days.iloc[:4].equals(plain.days.iloc[:4])  # nobody knew it before the day after it was accepted
    assert not run.days.iloc[4:].equals(plain.days.iloc[4:])
    assert sent_p2o5(run, "JFC 1", d.request) == pytest.approx(20_000, rel=0.01)
    weeks = run.weeks[run.weeks.client == "JFC 1"].set_index("week")
    assert list(weeks.ceiling) == [3.12, 3.06, 3.06, 3.12]
    assert (weeks.cs[[1, 2]] <= 3.0505).all() and (weeks.P2O5[[1, 2]] >= 31.99).all() and (weeks.Cd[[1, 2]] <= 14.01).all()
    assert run.summary()["missing_t"] < 50
    assert [e["text"] for e in run.ledger.events if e["kind"] == "request"] == [
        "JFC 1: accepted delivery of 20,000 t of P2O5 from day 7 to day 20, Cs up to 3.060"]
    assert run.plans[[p.day for p in run.plans].index(4)].reason.startswith("request")


def test_two_deliveries_of_one_client_and_one_of_another():
    all_ = (promise("AB", 15_000, 1, 1, 3.07), promise("AB", 24_000, 2, 1, 3.10), promise("CD", 12_000, 1, 2, 3.05))
    run = simulate("normal", "Coordinator with margin", 21, deliveries=all_)
    for d in all_:
        r = d.request
        assert sent_p2o5(run, r.client, r) == pytest.approx(r.p2o5_t, rel=0.02)
        weeks = run.weeks[(run.weeks.client == r.client) & run.weeks.week.between(r.first_week, r.last_week)]
        assert (weeks.cs <= r.cs).all() and (weeks.ceiling == r.cs).all()


def test_a_stop_during_a_delivery_delivers_less_and_never_above_its_cs():
    """The way to Jorf Lasfar is cut for most of the week: the chain asks, it does not send poorer rock."""
    stop = Scenario("cut", "Cut", "", changes=(Change(7, "outage", "transport.pipeline", 0.0, until=12),
                                              Change(7, "outage", "transport.rail", 0.0, until=12)))
    d = promise("AB", 60_000, 1, 1, 3.06)
    run = simulate(stop, "Coordinator with margin", 14, deliveries=(d,))
    assert sent_p2o5(run, "AB", d.request) < 0.7 * 60_000
    weeks = run.weeks[(run.weeks.client == "AB") & (run.weeks.week == 1)]
    assert (weeks.cs <= 3.06).all()
    late = [e["text"] for e in run.ledger.events if e["kind"] == "late"]
    assert late and all("Ask the client" in text and text.startswith("AB:") for text in late)
    assert any(plan.late for plan in run.plans)


@pytest.mark.parametrize("policy", ["Fixed recipe", "Local rules"])
def test_a_policy_that_cannot_keep_a_promise_says_so(policy):
    with pytest.raises(ValueError, match="does not plan accepted requests"):
        simulate("normal", policy, 7, deliveries=(promise("AB", 10_000, 1, 1, 3.10),))


@pytest.mark.parametrize("key", list(SCENARIOS))
def test_every_scenario_runs(key):
    run = simulate(key, days=21)
    assert len(run.days) == 21
    assert len(run.states) == 21
    assert not run.days.isna().any().any()


def test_local_rules_meet_the_ceiling_with_steady_ore():
    run = simulate(
        "normal", policy="Local rules", days=90, models=CONSTANT,
        overrides={"washing.variation": 0},
    )
    later = run.weeks[run.weeks.week > 1]
    assert not later.above.any(), later[later.above][["week", "client", "cs"]]


def test_balance_catches_a_heavier_wash(monkeypatch):
    real = Washing.step

    def heavier(self, *args, **kwargs):
        product = real(self, *args, **kwargs)  # check_transform passes on the true product
        return None if product is None else replace(product, tonnes=product.tonnes * 1.01)

    monkeypatch.setattr(Washing, "step", heavier)
    with pytest.raises(BalanceError):
        simulate("normal", days=3)


def test_balance_catches_a_screening_loss_without_reject(monkeypatch):
    real = Screening.step

    def leaky(self, day, lots, ledger):
        return [replace(lot, tonnes=lot.tonnes * 0.99) for lot in real(self, day, lots, ledger)]

    monkeypatch.setattr(Screening, "step", leaky)
    with pytest.raises(BalanceError):
        simulate("normal", days=3)


def test_balance_catches_an_unrecorded_withdrawal(monkeypatch):
    real = Client.consume

    def hidden(self, day, client):
        result = real(self, day, client)
        self.stock[client].withdraw(100.0, day, "mixed")  # taken, never recorded
        return result

    monkeypatch.setattr(Client, "consume", hidden)
    with pytest.raises(BalanceError):
        simulate("normal", days=3)


def test_overlapping_outages_keep_the_longer_one():
    overlap = Scenario(
        "overlap",
        "Two outages on one plant",
        "The first end does not restore the plant",
        changes=(
            Change(2, "outage", "plant.MEA", 0.0, until=4),
            Change(3, "outage", "plant.MEA", 0.5, until=8),
        ),
    )
    run = simulate(overlap, days=11)
    available = [s["plants"]["MEA"]["available"] for s in run.states]
    assert available == [1.0, 1.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 1.0, 1.0]
