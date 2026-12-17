import dataclasses

import numpy as np
import pytest

from twin.agents import base
from twin.agents.base import MODELS, create
from twin.chemistry import cs_formula
from twin.constants import FAMILIES, MINES, PLANTS
from twin.ledger import Ledger
from twin.lot import Lot
from twin.params import load

# Appendix A, "Expected results for test 2": P2O5, formula, mass yield.
EXPECTED = {
    "THT": {"LS": (34.36, 2.806, 0.889), "LF": (34.86, 2.782, 0.777)},
    "HTN-HTM": {"LS": (33.49, 2.866, 0.875), "LF": (34.49, 2.815, 0.754)},
    "MT": {"LS": (32.62, 2.926, 0.861), "LF": (34.12, 2.831, 0.730)},
    "BTR": {"LS": (31.97, 2.944, 0.846), "LF": (33.47, 2.861, 0.716)},
    "BT": {"LS": (30.88, 3.045, 0.829), "LF": (32.88, 2.902, 0.690)},
    "TBT": {"LS": (29.09, 3.108, 0.809), "LF": (31.59, 2.918, 0.661)},
}


@pytest.fixture
def p():
    return load()


def rng(seed=1):
    return np.random.default_rng(seed)


def lot(p, family="BT", tonnes=10000.0, id="IN-1"):
    return Lot(id, "raw_stock", "MEA", family, "ore", 0, 0, tonnes, p.base_chem(family), 0.0)


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("route", ["LS", "LF"])
def test_washing_matches_appendix_a(p, family, route):
    w = create("washing", p, rng())
    chem, yield_ = w.transform(p.base_chem(family), "Daoui", family, route)
    p2o5, cs, mass = EXPECTED[family][route]
    assert chem[0] == pytest.approx(p2o5, abs=0.01)
    assert cs_formula(chem, p) == pytest.approx(cs, abs=0.001)
    assert yield_ == pytest.approx(mass, abs=0.001)


def test_bypass_changes_nothing(p):
    w = create("washing", p, rng())
    chem, yield_ = w.transform(p.base_chem("MT"), "Daoui", "MT", "bypass")
    assert np.array_equal(chem, p.base_chem("MT"))
    assert yield_ == 1.0


def test_washing_step_closes_the_balance(p):
    q = p.with_overrides({"washing.variation": 0})
    w = create("washing", q, rng())
    ledger = Ledger()
    feed = ledger.register(lot(q))
    product = w.step(3, "MEA", "BT", "LS", [(feed, 10000.0)], ledger)
    assert product.tonnes == pytest.approx(8223, abs=1)
    assert product.chem[0] == pytest.approx(31.125, abs=0.01)
    assert product.day_available == 4
    assert product.parents == ((feed.id, 10000.0),)
    stages = {x.stage for x in ledger.lots.values()}
    assert {"washing", "washing_reject"} <= stages
    reject = next(x for x in ledger.lots.values() if x.stage == "washing_reject")
    assert reject.tonnes == pytest.approx(10000 - product.tonnes)


def test_negative_reject_is_refused(p):
    table = p.table.copy()
    table.at["washing.recovery.LS", "value"] = 0.99
    washing = dict(p.washing)
    change = np.zeros(7)
    change[1] = 0.05  # +5 % CaO, no P2O5 gain
    washing[("Daoui", "BT", "LS")] = change
    odd = dataclasses.replace(p, table=table, washing=washing)
    w = create("washing", odd, rng())
    with pytest.raises(ValueError, match="CaO"):
        w.transform(odd.base_chem("BT"), "Daoui", "BT", "LS")


def test_routing_by_grade(p):
    w = create("washing", p, rng())
    assert [w.routing(f) for f in FAMILIES] == ["bypass", "bypass", "bypass", "LS", "LS", "LF"]


def test_lower_recovery_model_is_swappable(p):
    a = create("washing", p, rng())
    b = create("washing", p, rng(), model="table with lower recovery")
    _, ya = a.transform(p.base_chem("BT"), "Daoui", "BT", "LS")
    _, yb = b.transform(p.base_chem("BT"), "Daoui", "BT", "LS")
    assert yb == pytest.approx(0.95 * ya)


def run_days(p, seed, days):
    d = create("deposit", p, rng(seed))
    return [d.day_chem(i) for i in range(days)]


def test_variation_size(p):
    series = run_days(p, 7, 4000)
    base = p.base_chem("BT")
    log_p = np.log([s[("SC", "BT")][0] / base[0] for s in series])
    log_m = np.log([s[("SC", "BT")][2] / base[2] for s in series])
    assert np.std(log_p) == pytest.approx(0.0339, rel=0.15)
    assert np.std(log_m) == pytest.approx(0.2355, rel=0.15)


def test_two_seeds_differ_and_one_seed_repeats(p):
    a, b, c = run_days(p, 1, 5), run_days(p, 1, 5), run_days(p, 2, 5)
    key = ("SC", "BT")
    assert all(np.array_equal(x[key], y[key]) for x, y in zip(a, b))
    assert not np.array_equal(a[-1][key], c[-1][key])


def test_constant_model_has_no_variation(p):
    d = create("deposit", p, rng(), model="constant ore")
    for day in (0, 50):
        chem = d.day_chem(day)
        assert all(np.array_equal(chem[(m, f)], p.base_chem(f)) for m in MINES for f in FAMILIES)


def test_extraction_respects_capacity_and_outage(p):
    e = create("extraction", p, rng())
    chem = {(m, f): p.base_chem(f) for m in MINES for f in FAMILIES}
    ledger = Ledger()
    lots = e.step(0, {("SC", "BT"): 2 * e.capacity("SC")}, chem, {}, ledger)
    assert sum(x.tonnes for x in lots) == pytest.approx(e.capacity("SC"))
    assert lots[0].cost_usd == pytest.approx(lots[0].tonnes * 22)
    none = e.step(1, {("SC", "BT"): 1000.0}, chem, {"mine.SC": 0}, ledger)
    assert none == []


def test_extraction_logs_a_limit_only_for_orders_it_cut(p):
    e = create("extraction", p, rng())
    chem = {(m, f): p.base_chem(f) for m in MINES for f in FAMILIES}
    ledger = Ledger()
    e.step(0, {("SC", "BT"): 2 * e.capacity("SC")}, chem, {}, ledger)
    assert [x["text"].split(":")[0] for x in ledger.events] == ["SC"]
    shares = [0.1, 0.2, 0.7]  # exactly capacity, split so the sum rounds
    exact = {("BA", f): s * e.capacity("BA") for f, s in zip(FAMILIES, shares)}
    e.step(1, exact, chem, {}, ledger)
    assert len(ledger.events) == 1


def test_screening_loss(p):
    q = p.with_overrides({"screening.loss": 0.05})
    s = create("screening", q, rng())
    ledger = Ledger()
    raw = ledger.register(lot(q))
    (out,) = s.step(0, [raw], ledger)
    assert out.tonnes == pytest.approx(9500)
    assert np.array_equal(out.chem, raw.chem)
    assert sum(x.tonnes for x in ledger.lots.values() if x.stage == "screening_reject") == pytest.approx(500)


def test_raw_stock_start_and_oldest_first(p):
    r = create("raw_stock", p, rng())
    pile = r.piles[("SC", "BT")]
    assert pile.tonnes() == pytest.approx(0.5 * 725_000 * 0.28)
    assert len(r.initial_lots) == 3 * 6 * 18
    taken = r.reclaim("SC", "BT", 100, 0)
    assert taken[0][0].day_made == -18


def test_unknown_model_is_refused(p):
    with pytest.raises(ValueError, match="constant ore"):
        create("deposit", p, rng(), model="nonsense")
    with pytest.raises(ValueError, match="deposit"):
        create("nonsense", p, rng())


def test_default_models_are_the_first_registered(p):
    assert next(iter(MODELS["deposit"])) == "two-layer variation"
    assert next(iter(MODELS["washing"])) == "LS/LF table"


@pytest.mark.parametrize("key", ["deposit", "extraction", "screening", "raw_stock", "washing", "drying"])
def test_every_agent_can_be_tried_alone(p, key):
    a = create(key, p, rng())
    assert a.parameter_ids() and all(i.startswith(key + ".") for i in a.parameter_ids())
    defaults = {k: v["default"] for k, v in a.inputs.items() if "default" in v}
    result = a.try_once(**defaults)
    assert result["summary"] and result["table"] and result["balance_ok"] is True
    zero = {k: 0 for k in defaults}
    result = a.try_once(**zero)
    assert result["balance_ok"] is True
    text = str(result)
    assert "nan" not in text.lower()


def test_offers(p):
    w = create("washing", p, rng())
    offers = w.offer(0, {})
    assert len(offers) >= 18
    assert all(o.max_t_day <= w.capacity(o.stage.split(".")[1]) + 1e-9 for o in offers)
    out = w.offer(0, {"plant.MEA": 0})
    assert all(o.max_t_day == 0 for o in out if o.stage == "washing.MEA")
    assert any(o.max_t_day > 0 for o in out if o.stage != "washing.MEA")


@pytest.mark.parametrize("key", ["deposit", "extraction", "screening", "raw_stock", "drying"])
def test_offers_exist_on_a_fresh_agent(p, key):
    assert create(key, p, rng()).offer(0, {})
