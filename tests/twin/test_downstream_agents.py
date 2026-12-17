import numpy as np
import pytest

from twin.agents.base import create
from twin.agents.client import Alert
from twin.chemistry import predict_cs
from twin.ledger import Ledger
from twin.lot import Lot
from twin.params import load


@pytest.fixture
def p():
    return load()


def rng(seed=1):
    return np.random.default_rng(seed)


def lot(p, id="L-1", family="BT", tonnes=1000.0, day_available=0, cost=0.0):
    return Lot(id, "washing", "Daoui", family, "LS", 0, day_available, tonnes, p.base_chem(family), cost)


def test_pipeline_facts(p):
    t = create("transport", p, rng())
    assert t.pipeline_hours() == pytest.approx(26.5)
    assert t.dry_density() == pytest.approx(0.951, abs=0.001)


def test_costs_and_capacity(p):
    t = create("transport", p, rng())
    assert t.unit_cost("pipeline", "AB") == 1
    assert t.unit_cost("pipeline", "EXPORT") == 1 + p["drying.cost"]
    assert t.unit_cost("rail", "AB") == 8 + p["drying.cost"]
    assert t.capacity("pipeline") == pytest.approx(31e6 / 365)


def test_pipeline_lead_is_one_day(p):
    t = create("transport", p, rng())
    t.ship(3, lot(p), "pipeline", "AB")
    assert t.arrivals(3, True) == []
    assert t.in_transit("AB") == 1000 and t.in_transit("CD") == 0
    got = t.arrivals(4, True)
    assert [c for c, _ in got] == ["AB"] and got[0][1].tonnes == 1000
    assert t.in_transit() == 0


def test_stopped_pipeline_holds_its_content(p):
    t = create("transport", p, rng())
    t.ship(3, lot(p), "pipeline", "AB")
    assert t.arrivals(4, False) == []
    assert t.in_transit() == 1000
    assert len(t.arrivals(5, True)) == 1


def test_rail_keeps_running_when_pipeline_is_down(p):
    t = create("transport", p, rng())
    t.ship(3, lot(p), "rail", "AB")
    days = [d for d in range(4, 7) if t.arrivals(d, False)]
    assert len(days) == 1


def test_rail_delays(p):
    t = create("transport", p, rng(7))
    for i in range(5000):
        t.ship(0, lot(p, f"R-{i}", tonnes=1.0), "rail", "AB")
    counts = [len(t.arrivals(d, True)) for d in (1, 2, 3)]
    assert sum(counts) == 5000
    shares = [100 * c / 5000 for c in counts]
    assert shares[0] == pytest.approx(75, abs=2)
    assert shares[1] == pytest.approx(24, abs=2)


def test_footprint(p):
    t = create("transport", p, rng())
    f = t.footprint("rail", 100)
    assert f["water_m3"] == pytest.approx(25) and f["power_kwh"] == pytest.approx(1670)
    assert f["fuel_l"] == pytest.approx(1600)
    assert f["co2_kg"] == pytest.approx(0.82 * 1670 + 2.96 * 1600)


def test_blending_batch(p):
    b = create("blending", p, rng())
    ledger = Ledger()
    a = ledger.register(lot(p, "L-A", "THT", 3000.0, cost=3000.0))
    c = ledger.register(lot(p, "L-B", "TBT", 1000.0, cost=1000.0))
    batch = b.step(5, "AB", "pipeline", [(a, 3000.0), (c, 500.0)], ledger)
    assert batch.tonnes == 3500
    expected = (a.chem * 3000 + c.chem * 500) / 3500
    assert np.allclose(batch.chem, expected)
    assert batch.parents == (("L-A", 3000.0), ("L-B", 500.0))
    assert batch.cost_usd == pytest.approx(3000 + 500)
    assert ledger.lots[batch.id] is batch
    assert b.step(5, "AB", "pipeline", [], ledger) is None
    assert b.floor("AB") == 30.2 and b.floor("CD") == 30.2 and b.floor("EXPORT") == 31.0


def test_need(p):
    c = create("client", p, rng())
    assert c.need("JFC 1") == pytest.approx(5.098e6 * 0.08 / 0.925 / 365, rel=1e-3)
    assert sum(c.need(x) for x in p.acid) == pytest.approx(5.098e6 / 0.925 / 365, rel=1e-9)
    assert c.need("EXPORT") == pytest.approx(4.2e6 / 365, rel=1e-9)


def p2o5_in(pile):
    return sum(layer[0].chem[0] * layer[1] for layer in pile._layers) / 100


def test_consume_reports_missing(p):
    c = create("client", p, rng())
    assert c.consume(0, "AB") == (0.0, c.need("AB"))
    c.receive("AB", lot(p, tonnes=500000.0))
    before = p2o5_in(c.stock["AB"])
    used, missing = c.consume(0, "AB")
    assert used == pytest.approx(c.need("AB"), rel=1e-9) and missing == pytest.approx(0, abs=1e-6)
    assert before - p2o5_in(c.stock["AB"]) == pytest.approx(used, rel=1e-9)
    c.receive("EXPORT", lot(p, id="L-E", tonnes=1000.0))
    used, missing = c.consume(0, "EXPORT")
    assert used == 1000.0 and missing == pytest.approx(c.need("EXPORT") - 1000.0)


def test_weekly_cs_and_noise(p):
    c = create("client", p, rng())
    chem = p.base_chem("BT")
    assert c.weekly_cs("AB", chem) == predict_cs(chem, p)
    q = p.with_overrides({"client.noise": 0.001, "client.hidden": 0.03})  # the lowest noise allowed
    assert create("client", q, rng()).measure(1, "JFC 3", 3.1) == pytest.approx(3.13, abs=0.004)  # no gap of its own
    assert create("client", q, rng()).measure(1, "E", 3.1) == pytest.approx(3.145, abs=0.004)  # its plant: +0.015
    values = [c.measure(w, "JFC 3", 3.1) - 3.1 for w in range(4000)]
    assert np.std(values) == pytest.approx(0.013, rel=0.10)
    assert np.corrcoef(values[:-1], values[1:])[0, 1] == pytest.approx(0.85, abs=0.05)


PARAMS = load()


def simulate_year(seed, shift_from=None, shift=0.0):
    c = create("client", PARAMS, np.random.default_rng(seed))
    alert = Alert()
    alarms = []
    for week in range(52):
        cs = 3.1 + (shift if shift_from is not None and week >= shift_from else 0.0)
        if alert.update(c.measure(week, "JFC 3", cs), 3.1):
            alarms.append((week, alert.direction))
    return alarms


def test_alert_false_alarm_rate():
    years = sum(any(d == "up" for _, d in simulate_year(s)) for s in range(1000))
    assert 0.02 <= years / 1000 <= 0.08  # one client: the chain has twelve


def test_alert_catches_a_shift():
    caught = sum(
        any(8 <= w <= 11 and d == "up" for w, d in simulate_year(10_000 + s, 8, 0.03))
        for s in range(1000)
    )
    assert caught / 1000 >= 0.5


def test_alert_resets_skips_nan_and_corrects():
    a = Alert()
    assert a.correction() == 0.0
    assert a.update(float("nan"), 3.1) is False
    fired = [a.update(3.1 + 0.05, 3.1) for _ in range(4)]
    assert fired[-1] and not any(fired[:-1])
    assert a.up == 0 and a.down == 0
    assert a.correction() == pytest.approx(0.05)


def test_investigator_mentions_the_facts(p):
    ledger = Ledger()
    ledger.event(10, "extraction", "outage", "SC: mine stopped")
    ledger.event(12, "washing", "washed", "routine")
    inv = create("investigator", p, rng())
    weeks = [{"week": w, "predicted": 3.1, "measured": 3.1 + 0.03} for w in (1, 2)]
    text = inv.report(14, "AB", ledger, weeks)
    assert "extraction" in text and "day 10" in text and "+0.030" in text
    assert "routine" not in text
    assert "-0.0" in inv.report(14, "AB", ledger, [{"week": 1, "predicted": 3.1, "measured": 3.07}])


@pytest.mark.parametrize("key", ["blending", "transport", "client", "investigator"])
def test_every_agent_can_be_tried_alone(p, key):
    a = create(key, p, rng())
    if key != "investigator":  # it has no parameters of its own
        assert a.parameter_ids() and all(i.startswith(key + ".") for i in a.parameter_ids())
    defaults = {k: v["default"] for k, v in a.inputs.items() if "default" in v}
    result = a.try_once(**defaults)
    assert result["summary"] and result["table"] and result["balance_ok"] is True
    result = a.try_once(**{k: 0 for k in defaults})
    assert result["summary"] and result["table"] and result["balance_ok"] is True
    assert "nan" not in str(result).lower()
    assert a.offer(0, {}) is not None


def step_change(alert, before=6, after=8, shift=0.03):
    """Clean step: no noise, the miss jumps from 0 to shift."""
    fired = [alert.update(3.1, 3.1) for _ in range(before)]
    fired += [alert.update(3.1 + shift, 3.1) for _ in range(after)]
    return fired


def test_correction_starts_at_the_change():
    a = Alert()
    fired = step_change(a, after=0)
    while not any(fired):
        fired.append(a.update(3.13, 3.1))
    a.update(3.13, 3.1)  # the week after the alarm, when the correction is applied
    assert a.correction() == pytest.approx(0.03)


def test_rebase_moves_the_stored_misses():
    a = Alert()
    fired = step_change(a, after=0)
    while not any(fired):
        fired.append(a.update(3.13, 3.1))
    a.rebase(0.03)
    later = [a.update(3.13, 3.1 + 0.03) for _ in range(6)]
    assert not any(later)
    assert a.up == 0 and a.down == 0
    assert a.correction() == pytest.approx(0.0, abs=1e-12)
