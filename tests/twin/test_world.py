from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from twin.agents.client import Client
from twin.agents.screening import Screening
from twin.agents.washing import Washing
from twin.ledger import BalanceError
from twin.run import simulate
from twin.scenarios import SCENARIOS, Change, Scenario

CONSTANT = {"deposit": "constant ore"}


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
    acid = run.weeks[run.weeks.client.isin(["A", "B"])]
    assert len(acid) == 2 * 8
    assert acid.cs.to_numpy() == pytest.approx(np.full(len(acid), 3.139), abs=0.004)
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
    acid = run.weeks[run.weeks.client.isin(["A", "B"])]
    empty = acid[acid.cs.isna()]
    assert len(empty) > 0
    assert not empty.above.any()
    assert not np.isnan(run.summary()["cs_mean"])


def test_local_rules_adapt():
    run = simulate("tighter", policy="Local rules", days=60, models=CONSTANT)
    assert washed_share(run.states[21:]) > washed_share(run.states[:14])


def test_hidden_change_reaches_only_the_measurement():
    normal = simulate("normal", days=56)
    water = simulate("water", days=56)
    assert water.weeks.cs.to_numpy() == pytest.approx(normal.weeks.cs.to_numpy())
    shift = (water.weeks.measured - normal.weeks.measured).to_numpy()
    before = (water.weeks.week < 4).to_numpy()
    assert shift[before] == pytest.approx(np.zeros(before.sum()), abs=1e-12)
    assert shift[~before] == pytest.approx(np.full((~before).sum(), 0.03))


def test_accepted_counter_offer_changes_the_ceiling():
    run = simulate("normal", days=35, ceiling_changes=((14, "A", 3.11),))
    weeks = run.weeks.set_index(["client", "week"]).ceiling
    assert [weeks["A", w] for w in range(5)] == [3.08, 3.08, 3.11, 3.11, 3.11]
    assert [weeks["B", w] for w in range(5)] == [3.08] * 5
    assert run.states[14]["jorf"]["A"]["ceiling"] == 3.11
    assert run.states[13]["jorf"]["A"]["ceiling"] == 3.08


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
