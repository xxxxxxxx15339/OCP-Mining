"""The request desk: one client, one request, one answer. Every plan is replayed by its own arithmetic."""

import json
from dataclasses import replace

import numpy as np
import pytest

from twin import desk
from twin.chemistry import predict_cs
from twin.constants import ARCS, CORRIDORS, ELEMENTS, FAMILIES, MINES, PLANTS, ROUTES
from twin.history import past_misses, past_run
from twin.request import Request, delivery
from twin.run import simulate

TODAY = 15
FLOOR = {"P2O5": [30.2, None]}


@pytest.fixture(scope="module")
def past():
    return past_misses(past_run())


@pytest.fixture(scope="module")
def run(past):
    return simulate("normal", "Fixed recipe", 30, past=past)


@pytest.fixture(scope="module")
def gaps(run):
    return run.beliefs[TODAY].gaps


def usual_t(run, client, weeks):
    return run.layout.client(client).demand_kt * 1000 / run.params["client.eta"] / 365 * 7 * weeks


@pytest.fixture(scope="module")
def ask(run):
    def ask(client, cs, limits=FLOOR, times=1.0, first=3, weeks=4, accepted=(), today=TODAY, received=None, run=run):
        request = Request(client, usual_t(run, client, weeks) * times, first, weeks, cs, limits)
        return desk.answer(run, today, request, accepted, received)

    return ask


@pytest.fixture(scope="module")
def yes(ask):
    return ask("JFC 1", 3.08)


@pytest.fixture(scope="module")
def counter(ask):
    return ask("JFC 1", 3.02)


@pytest.fixture(scope="module")
def refused(ask):
    return ask("E", 2.99)


def keeps(offer, request, p, gap):
    """The offer's rock, from the tonnes reserved for it, keeps the request every week."""
    by_week = {}
    for cls, corridor, week, kt in offer.flows:
        by_week.setdefault(week, []).append((tuple(cls), corridor, kt))
    assert sorted(by_week) == list(range(request.first_week, request.last_week + 1))
    assert max(offer.weekly_cs) <= request.cs - 0.010 + 1e-4  # the margin kept below the limit
    for element, (low, high) in request.limits.items():
        assert low is None or offer.chem[element] >= low - 1e-3
        assert high is None or offer.chem[element] <= high + 1e-3
    assert offer.p2o5_t == pytest.approx(request.p2o5_t, rel=1e-4)
    chem = np.array([offer.chem[e] for e in ELEMENTS])
    assert offer.cs == pytest.approx(predict_cs(chem, p) + gap, abs=2e-3)  # mean of the weeks against the mean rock


# ----- the three answers of the vision -----
def test_a_clear_yes(yes, run, gaps):
    assert yes.status == desk.YES and yes.rock_exists
    assert yes.counter is None and yes.deal is None and yes.changes == [] and yes.closest is None
    keeps(yes.plan, yes.request, run.params, gaps["JFC 1"])
    assert yes.plan.rock_usd > 0 and yes.plan.acid_usd > 0


def test_a_counter_offer_justified_by_cost(counter, run, gaps):
    a = counter
    assert a.status == desk.COUNTER
    keeps(a.plan, a.request, run.params, gaps["JFC 1"])  # the request is possible as well
    assert a.counter.cs_limit > a.request.cs and a.counter.cs > a.plan.cs
    keeps(a.counter, replace(a.request, cs=a.counter.cs_limit), run.params, gaps["JFC 1"])
    d = a.deal
    assert d.rock_saved == pytest.approx(a.plan.chain_usd - a.counter.chain_usd)
    assert d.client_acid == pytest.approx(a.counter.acid_usd - a.plan.acid_usd) and d.client_acid > 0
    assert d.net == pytest.approx(d.rock_saved - d.client_acid)
    assert d.net >= run.params["coordinator.min_saving"] * a.plan.acid_p2o5_t
    # the saving is not made on the other clients, nor by emptying the stocks
    assert a.counter.others_acid_usd == pytest.approx(a.plan.others_acid_usd, rel=1e-4)
    # shared half and half, both sides gain
    cut = d.price_cut(0.5)
    assert cut - d.client_acid == pytest.approx(d.net / 2) == pytest.approx(d.rock_saved - cut)


def test_the_counter_offer_is_the_cheapest_limit_not_a_fixed_step(counter, ask, run):
    """Asking for the Cs we proposed gives a yes, at the cost we said."""
    again = ask("JFC 1", counter.counter.cs_limit)
    total = lambda o: o.chain_usd + o.acid_usd + o.others_acid_usd
    assert again.status == desk.YES
    assert total(again.plan) <= total(counter.counter) + 1


def test_a_rock_bears_what_it_changes_for_the_other_clients(counter):
    """So that the costs shown side by side differ by the net gain of the counter-offer."""
    a, b = (sum(o.costs(counter.plan)) * o.acid_p2o5_t for o in (counter.plan, counter.counter))
    assert a == pytest.approx(sum(counter.plan.per_t) * counter.plan.acid_p2o5_t)
    assert a - b == pytest.approx(counter.deal.net, rel=0.02)


def test_a_no_for_the_cs_with_the_closest_request(refused, ask, run, gaps):
    a = refused
    assert a.status == desk.NO and a.plan is None
    assert [c.what for c in a.changes][:1] == ["Cs"] and a.changes[0].possible > 2.99
    assert a.closest == replace(a.request, cs=a.changes[0].possible)
    keeps(a.closest_offer, a.closest, run.params, gaps["E"])
    assert ask("E", a.changes[0].possible - 0.003).status == desk.NO  # and it is the closest one


def test_a_no_for_one_element(ask, run, gaps):
    a = ask("AB", 3.10, {**FLOOR, "Cd": [None, 4]})
    assert a.status == desk.NO
    assert [(c.what, c.side) for c in a.changes] == [("Cd", "max")]
    assert a.changes[0].possible > 4
    assert a.closest.limits == {"P2O5": [30.2, None], "Cd": [None, a.changes[0].possible]}
    keeps(a.closest_offer, a.closest, run.params, gaps["AB"])


def test_a_no_for_the_quantity_names_the_full_capacities(ask):
    a = ask("AB", 3.08, times=30)
    assert a.status == desk.NO and a.rock_exists
    change = next(c for c in a.changes if c.what == "quantity")
    assert 0 < change.possible < a.request.p2o5_t
    assert a.lacks or a.full
    b = ask("AB", 3.10, times=40, first=3, weeks=1)  # one week only: the way to Jorf Lasfar is too small
    assert b.status == desk.NO and (b.lacks or b.full)


def test_several_limits_that_block_together_move_together(ask, run, gaps):
    a = ask("AB", 3.00, {"P2O5": [34, None], "Cd": [None, 5], "SiO2": [None, 1.5]})
    assert a.status == desk.NO and a.changes == []
    c = a.closest
    assert c.cs >= 3.00 and c.limits["Cd"][1] > 5 and c.limits["SiO2"][1] > 1.5 and c.limits["P2O5"][0] <= 34
    assert c.p2o5_t == a.request.p2o5_t
    keeps(a.closest_offer, c, run.params, gaps["AB"])


# ----- the request itself -----
def test_an_empty_composition_has_no_limit_at_all(ask):
    a = ask("AB", 3.40, {})
    assert a.status == desk.YES
    assert a.plan.cs < 3.39  # the cheapest, not the highest allowed


def test_a_minimum_of_an_element_is_kept(ask, run, gaps):
    a = ask("AB", 3.10, {"MgO": [0.70, None]})  # above the first sulfate class
    assert a.plan is not None and a.plan.sulfate >= 1
    keeps(a.plan, a.request, run.params, gaps["AB"])


@pytest.mark.parametrize("changes, text", [
    ({"p2o5_t": 0.0}, "above 0"), ({"p2o5_t": float("nan")}, "above 0"), ({"cs": 9.0}, "maximum Cs"),
    ({"limits": {"Cd": [8, 5]}}, "above the maximum"), ({"limits": {"Cd": [None, -1]}}, "negative"),
    ({"weeks": 9}, "1 to 8 weeks"), ({"first_week": 2}, "must start"), ({"first_week": 12, "weeks": 6}, "within 12 weeks"),
    ({"client": "nobody"}, "not in the chain"),
])
def test_a_wrong_request_is_explained_and_not_answered(run, changes, text):
    good = Request("AB", 30_000, 3, 4, 3.08, FLOOR)
    assert desk.problems(good, run.layout, TODAY, []) == []
    with pytest.raises(ValueError, match=text):
        desk.answer(run, TODAY, replace(good, **changes))


def test_the_answer_goes_through_the_history_unchanged(yes, counter, refused):
    for a in (yes, counter, refused):
        assert desk.Answer.from_dict(json.loads(json.dumps(a.to_dict()))) == a


# ----- the usual gap of a plant -----
def test_the_usual_gap_changes_the_rock(run):
    request = Request("ZU", usual_t(run, "ZU", 4), 3, 4, 3.04, FLOOR)
    def with_gap(g):
        belief = run.beliefs[TODAY]
        beliefs = [*run.beliefs[:TODAY], replace(belief, gaps={**belief.gaps, "ZU": g}), *run.beliefs[TODAY + 1:]]
        return desk.answer(replace(run, beliefs=beliefs), TODAY, request)

    same, higher = with_gap(0.0), with_gap(0.02)
    assert max(higher.plan.weekly_cs) <= 3.03 + 1e-4
    formula = lambda a: predict_cs(np.array([a.plan.chem[e] for e in ELEMENTS]), run.params)
    assert formula(higher) == pytest.approx(formula(same) - 0.02, abs=3e-3)
    assert higher.plan.chain_usd > same.plan.chain_usd


# ----- the other rocks shown -----
def test_other_profiles_keep_the_request_and_are_not_absurd(ask, run, gaps):
    received = np.array([32.5, 51.2, 0.45, 1.8, 2.8, 5.9, 14.0])
    a = ask("JFC 1", 3.08, received=received)
    assert set(a.profiles) == {"Lowest Cs", "Least washing", "Closest to today's rock"}
    for offer in a.profiles.values():
        keeps(offer, a.request, run.params, gaps["JFC 1"])
        more = offer.chain_usd + offer.acid_usd - a.plan.chain_usd - a.plan.acid_usd
        assert more <= (desk.DEARER + 1) * a.plan.acid_p2o5_t
    washed = lambda o: sum(r["rock_t"] for r in o.recipe if r["route"] in ("LS", "LF")) / o.rock_t
    assert a.profiles["Lowest Cs"].cs <= min(a.plan.cs, a.profiles["Least washing"].cs) + 1e-4
    assert washed(a.profiles["Least washing"]) <= washed(a.plan) + 1e-4
    apart = lambda o: sum(abs(o.chem[e] / received[i] - 1) for i, e in enumerate(ELEMENTS))
    assert apart(a.profiles["Closest to today's rock"]) <= apart(a.plan) + 1e-4


# ----- the recipe -----
def test_the_recipe_adds_up_and_comes_from_the_client_s_own_tonnes(yes, run):
    offer = yes.plan
    assert sum(r["rock_t"] for r in offer.recipe) == pytest.approx(offer.rock_t, rel=1e-6)
    assert sum(kt for *_, kt in offer.flows) * 1000 == pytest.approx(offer.rock_t, rel=1e-6)
    points = {(s.mine, s.name) for s in run.layout.sources}
    for r in offer.recipe:
        assert (r["mine"], r["source"]) in points and r["quality"] in FAMILIES
        assert r["ore_t"] >= r["rock_t"] - 1e-6 > 0
        assert r["plant"] == "" or (r["mine"], r["plant"]) in ARCS


# ----- the whole chain: a separate check of every tonne -----
def replay(chain, x, terms, accepted=()):
    """Broken limits of a plan, recomputed from its tonnes only."""
    net, hz, p, cols, out = chain.net, chain.hz, chain.p, chain.cols, []
    ids = [c.id for c in chain.layout.clients]
    ship = np.where(cols.s >= 0, x[np.maximum(cols.s, 0)], 0.0)
    clients = [j for j, _ in hz.targets]
    raw, washed = hz.raw0.copy(), hz.treated0.copy()
    up = lambda b, what: hz.avail[b].get(what, hz.lengths[b])
    for b in range(hz.nb):
        mined, fed = x[cols.x[:, :, b]], x[cols.u[:, :, :, b]]
        for mi, m in enumerate(MINES):
            if mined[mi].sum() * 1000 > net.mine_capacity[m] * up(b, f"mine.{m}") + 1:
                out.append(f"{m} mine")
        for plant in PLANTS:
            used = sum(fed[ai].sum() for ai, (_, pl) in enumerate(ARCS) if pl == plant)
            if used * 1000 > net.plant_capacity[plant] * up(b, f"plant.{plant}") + 1:
                out.append(f"{plant} plant")
        by_corridor = ship[..., b].sum(axis=(0, 2)) * 1000
        if by_corridor[0] > net.pipeline_capacity * up(b, "transport.pipeline") + 1:
            out.append("pipeline")
        if by_corridor[1] > net.dryer_capacity * up(b, "rail") + 1:
            out.append("dryers")
        raw += mined * (1 - p["screening.loss"])
        for ai, (m, _) in enumerate(ARCS):
            raw[MINES.index(m)] -= fed[ai].sum(axis=1)
        for k, cls in enumerate(net.classes):
            t = ship[k, :, :, b].sum()
            if cls[0] == "direct":
                raw[MINES.index(cls[1]), FAMILIES.index(cls[2])] -= t
            else:
                arcs = [ai for ai, (_, pl) in enumerate(ARCS) if pl == cls[0]]
                washed[k] += fed[arcs, FAMILIES.index(cls[1]), ROUTES.index(cls[2])].sum() * net.yields[k] - t
        if min(raw.min(), washed.min()) < -1e-3:
            out.append(f"stock below zero in week {hz.weeks[b]}")
    promised = {(d.request.client, w): d.request for d in accepted for w in range(d.request.first_week, d.request.last_week + 1)}
    for j in ids:
        mine = [ti for ti, i in enumerate(clients) if i == j]
        for b, week in enumerate(hz.weeks):
            t = ship[:, :, mine, b].sum(axis=(1, 2))
            if t.sum() < 1e-6:
                continue
            chem = t @ net.chem / t.sum()
            asked = promised.get((j, week)) or (chain.request if j == chain.request.client and week in chain.weeks else None)
            limit = asked.cs if asked else chain.layout.client(j).cs_limit
            if asked is chain.request and terms.cs is None:
                limit = 9.9
            if predict_cs(chem, p) + p.gap(j) > limit - 0.010 + 1e-4:
                out.append(f"Cs of {j} in week {week}")
            lows = asked.limits if asked else FLOOR
            for e, (low, high) in lows.items():
                value = chem[ELEMENTS.index(e)]
                if (low is not None and value < low - 1e-3) or (high is not None and value > high + 1e-3):
                    out.append(f"{e} of {j} in week {week}")
        # nobody goes short: what reaches Jorf Lasfar covers its use
        if j == chain.request.client or any(d.request.client == j for d in accepted):
            continue
        p2o5 = net.chem[:, 0] / 100
        held = hz.jorf0[j]
        for b in range(hz.nb):
            arrived = sum(hz.arrive[c][f, b] * (ship[:, ci, mine, f].sum(axis=1) @ p2o5)
                          for ci, c in enumerate(CORRIDORS) for f in range(b + 1))
            held += hz.transit[j][b] + arrived - net.need[j] / 1000 * hz.lengths[b]
        if held < -1e-3 - x[cols.short].sum():
            out.append(f"{j} goes short")
    return out


def best_plan(run, request, accepted=()):
    chain = desk._prepare(run, TODAY, request, accepted)
    plan = desk._Question(chain).best(request.terms(), request.p2o5_t / 1000)
    return chain, plan[1]


@pytest.mark.parametrize("client, cs, times", [("JFC 1", 3.04, 1), ("AB", 3.09, 8), ("IMACID", 3.06, 3)])
def test_every_tonne_of_a_plan_is_possible(run, client, cs, times):
    request = Request(client, usual_t(run, client, 4) * times, 3, 4, cs, FLOOR)
    chain, x = best_plan(run, request)
    assert replay(chain, x, request.terms()) == []
    assert x[chain.cols.short].sum() <= chain.usual[chain.cols.short].sum() + 1e-3  # the others are served as before


def test_the_replay_sees_a_wrong_plan(run):
    """The checker itself: more tonnes than the pipeline takes, and a client with poor rock."""
    request = Request("JFC 1", usual_t(run, "JFC 1", 4), 3, 4, 3.04, FLOOR)
    chain, x = best_plan(run, request)
    broken = x.copy()
    poor = int(np.argmin(chain.net.chem[:54, 0]))
    broken[chain.cols.s[poor, 0, chain.hz.of("AB")[0], 1]] += 900
    found = replay(chain, broken, request.terms())
    assert "pipeline" in found and any("below zero" in f for f in found) and any(f.startswith("P2O5 of AB") for f in found)


# ----- what was accepted is reserved -----
def accept(answer, offer):
    return delivery(json.loads(json.dumps(desk.agreement(answer.request, offer))))


def test_an_accepted_request_keeps_its_recipe_when_the_next_one_asks(counter, ask, run):
    first = accept(counter, counter.plan)
    request = Request("JFC 2", usual_t(run, "JFC 2", 4), 3, 4, 3.02, FLOOR)
    chain, x = best_plan(run, request, [first])
    reserved = {(tuple(cls), c, w): kt for cls, c, w, kt in counter.plan.flows}
    ship = chain.ship(x, "JFC 1", chain.hz.delivery_buckets(("JFC 1", 3)))
    found = {(chain.net.classes[k], CORRIDORS[c], 3 + b): t for (k, c, b), t in np.ndenumerate(ship) if t > 1e-6}
    assert found == pytest.approx(reserved, abs=1e-5)
    assert replay(chain, x, request.terms(), [first]) == []
    # the good rock already promised is gone for the second one: the same request costs more than alone
    alone, after = ask("JFC 2", 3.02), ask("JFC 2", 3.02, accepted=[first])
    assert after.plan.rock_usd > alone.plan.rock_usd
    assert after.moved == []


def test_reserved_capacity_is_gone(ask, run):
    big = ask("AB", 3.10, times=12)
    assert big.plan is not None
    request = Request("CD", usual_t(run, "CD", 4), 3, 4, 3.10, FLOOR)

    def most(accepted):
        chain = desk._prepare(run, TODAY, request, accepted)
        return desk._Question(chain).most(request.terms())[0] * 1000

    assert most([accept(big, big.plan)]) < most([]) - 0.5 * big.request.p2o5_t


def test_the_same_client_cannot_have_two_deliveries_at_once(yes, run):
    kept = accept(yes, yes.plan)
    again = Request("JFC 1", 30_000, 6, 2, 3.08, FLOOR)
    assert any("already has an accepted delivery" in t for t in desk.problems(again, run.layout, TODAY, [kept]))
    assert desk.problems(replace(again, first_week=7), run.layout, TODAY, [kept]) == []


# ----- stops -----
def test_two_deliveries_of_one_client_after_each_other_are_both_kept(run):
    """Each has its own quantity, its own weeks and its own Cs limit."""
    kept = []
    for first, cs in ((3, 3.08), (5, 3.11)):
        a = desk.answer(run, TODAY, Request("AB", usual_t(run, "AB", 2), first, 2, cs, FLOOR), kept)
        kept.append(accept(a, a.plan))
    chain, x = best_plan(run, Request("ZU", usual_t(run, "ZU", 2), 4, 2, 3.11, FLOOR), kept)
    assert chain.moved() == []
    for d in kept:
        buckets = chain.hz.delivery_buckets(("AB", d.request.first_week))
        ship = chain.ship(x, "AB", buckets)
        grade = chain.net.chem[:, 0][:, None, None] / 100
        assert (ship * grade).sum() * 1000 == pytest.approx(d.request.p2o5_t, rel=1e-4)
        assert max(chain.cs(x, "AB", [b]) for b in buckets) <= d.request.cs + 1e-6


def test_a_known_stop_is_counted(past):
    """The MEA plant is down: a large request that was possible is refused, or takes another way."""
    stopped = simulate("mea_stop", "Fixed recipe", 30, past=past)
    day = next(d for d in range(30) if "plant.MEA" in stopped.situations[d].outages)
    request = Request("AB", usual_t(stopped, "AB", 2), (day + 2) // 7 + 1, 2, 3.09, FLOOR)
    chain = desk._prepare(stopped, day, request)
    plan = desk._Question(chain).best(request.terms(), request.p2o5_t / 1000)
    down = [b for b in range(chain.hz.nb) if chain.hz.avail[b].get("plant.MEA", 7) == 0]
    fed = [chain.cols.u[ai, :, :, b].ravel() for ai, (_, pl) in enumerate(ARCS) if pl == "MEA" for b in down]
    assert chain.hz.avail[0].get("plant.MEA", 7) < chain.hz.lengths[0]
    assert all(plan[1][f].sum() < 1e-6 for f in fed)
    assert replay(chain, plan[1], request.terms()) == []
