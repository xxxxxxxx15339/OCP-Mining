"""The rolling coordinator: a 28-day plan of the whole chain, remade every 2 days (spec 6.3).

Every client is planned apart, with its own stock, its own Cs limit and its own accepted deliveries. The planner
reads the world's real stocks, their chemistry, what travels, the reach, the limits and the outages. Yields,
gains, costs, prices and demand come only from `params`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from twin.chemistry import client_cs
from twin.constants import ARCS, CORRIDORS, CS_MARGIN, EXPORT, FAMILIES, MINES, PLANTS, ROUTES, SITE_NAMES
from twin.params import Params
from twin.planner.network import Network, build_network
from twin.planner.rolling_rows import (
    COUNTED, IMPOSSIBLE, KT, N_TREATED, NEAREST, Columns, Horizon, acid_per_rock, build, conditions, unit,
)
from twin.request import LEAD, WEEK, Request
from twin.situation import Situation
from twin.world import DayOrders, World

BUCKETS = (1, 1, 1, 1, 1, 1, 1, 7, 7, 7)
HORIZON = 28
PLANNER_AGENTS = ("extraction", "washing", "drying", "transport", "client", "blending")
PLANT_NAMES = {"Daoui": "Daoui", "BeniAmir": "Beni Amir", "MEA": "MEA"}


@dataclass
class RollingResult:
    orders: list[DayOrders]  # one per day of the horizon; weekly buckets split evenly
    cs: dict[tuple[str, int], float]  # (client, calendar week) -> predicted Cs
    missing: dict[str, float]  # t of P2O5 (acid clients) or of rock (export) over the horizon
    objective: float  # $, penalties included
    seconds: float
    limits: list[str]
    raw: dict


def calendar_buckets(day: int) -> tuple[int, ...]:
    """7 single days, then a shorter bucket up to the end of that calendar week, then full
    weeks, about 28 days in all. A plan made on the first day of a week gets BUCKETS."""
    short = (-(day + WEEK)) % WEEK
    full = round((HORIZON - WEEK - short) / WEEK)
    return (1,) * WEEK + ((short,) if short else ()) + (WEEK,) * full


def solve_rolling(
    world: World, params: Params, ceilings: dict[str, float], *, buckets=BUCKETS, margin: float = 0.0
) -> RollingResult:
    """buckets=None fits the buckets to the calendar week of world.day."""
    started = time.perf_counter()
    lengths = tuple(buckets) if buckets is not None else calendar_buckets(world.day)
    now = Situation.of(world)
    net = network_of(now, params)
    hz = horizon_of(now, params, net, lengths, ceilings, margin)
    promise(hz, now.deliveries, now)
    for hz.this_week, hz.mine_minimum in ((COUNTED, True), (NEAREST, True), (NEAREST, False)):
        model, cols = build(net, params, hz)
        found = model.program().solve()
        if found.status != IMPOSSIBLE:
            break
    if found.x is None:
        raise RuntimeError(f"rolling plan on day {world.day}: no plan found ({found.message})")
    result = _read(world, params, net, hz, model, cols, found.x, lengths)
    result.objective = float(found.fun) * KT
    # The week's Cs always counts the tonnes already shipped. When they put a limit out of reach, the planned
    # tonnes alone keep it and the plan declares the week above it.
    above, notes = {}, []
    if hz.this_week == NEAREST:
        week = hz.weeks[0]
        above = {j: cs for j in hz.acid if (cs := result.cs.get((j, week), -np.inf)) > hz.terms(j, week, net).cs}
        notes = [
            f"{params.name(j)} above the Cs ceiling this week, by the tonnes already shipped" for j in above
        ] or ["this week's limits on the rock kept on the planned tonnes only"]
        notes += ["mine minimum rates dropped"] if not hz.mine_minimum else []
    result.limits = notes + result.limits
    result.raw |= {"notes": notes, "above_ceiling": above}
    result.seconds = time.perf_counter() - started
    return result


def _use(hz: Horizon, request: Request) -> tuple[np.ndarray, np.ndarray]:
    """kt of P2O5 the client's plant takes from a delivery in each bucket, and on the first day of each."""
    daily = [[request.use(hz.day + o + t) / KT for t in range(n)] for o, n in zip(hz.offsets(), hz.lengths)]
    return np.array([sum(x) for x in daily]), np.array([x[0] for x in daily])


def _replace_usual(hz: Horizon, request: Request) -> tuple[np.ndarray, np.ndarray]:
    """Takes the client's usual consumption away while it uses a delivery. Returns what it uses instead."""
    j, (whole, first) = request.client, _use(hz, request)
    a_day = request.use(request.days[1] + LEAD) / KT
    hz.need[j] = hz.need[j] - hz.usual[j] * whole / a_day
    hz.first_need[j] = np.where(first > 0, 0.0, hz.first_need[j])
    return whole, first


def promise(hz: Horizon, deliveries, now: Situation) -> None:
    """The accepted deliveries: their quantity replaces the client's usual need, their terms its usual limit, and
    their recipe is followed as long as it can be. They always keep CS_MARGIN under their Cs."""
    for d in deliveries:
        r, j = d.request, d.request.client
        if j not in hz.acid:
            continue
        whole, on_first_day = _replace_usual(hz, r)
        hz.need[j] += whole
        hz.first_need[j] += on_first_day
        weeks = (max(r.first_week, hz.weeks[0]), min(r.last_week, hz.weeks[-1]))
        if weeks[0] > weeks[1]:
            continue
        key, (first, last) = (j, r.first_week), r.days
        hz.deliveries[key] = weeks
        buckets = hz.delivery_buckets(key)
        planned, left = sum(hz.lengths[b] for b in buckets), last - max(first, now.day) + 1
        hz.due[key] = max(r.p2o5_t - now.delivered.get(key, 0.0), 0.0) / KT * planned / left
        part = {w: sum(hz.lengths[b] for b in buckets if hz.weeks[b] == w) / WEEK for w in range(weeks[0], weeks[1] + 1)}
        hz.recipes[key] = {(cls, c, w): kt * part[w] for cls, c, w, kt in d.flows if w in part}
        terms = r.terms(r.cs - max(CS_MARGIN - hz.margin, 0.0))
        for w in part:
            hz.agreed[(j, w)], hz.sulfate[(j, w)] = terms, d.sulfate
        hz.classes[j] = tuple(sorted({0, d.sulfate, *hz.classes.get(j, ())}))


def ask(hz: Horizon, request: Request) -> None:
    """A delivery that is only asked for: its quantity and its limits are left to the caller."""
    key = (request.client, request.first_week)
    whole, first = _replace_usual(hz, request)
    hz.deliveries[key] = (request.first_week, request.last_week)
    hz.asked[key] = (whole * KT / request.p2o5_t, first * KT / request.p2o5_t)


# ----- what the planner reads from the chain -----
def network_of(now: Situation, params: Params) -> Network:
    """Agents of the world's models with the planner's parameters; chemistry from real stocks."""
    agents = {k: now.models[k](params) for k in PLANNER_AGENTS}
    wash = agents["washing"]
    raw_chem, tonnes = {}, {}
    for (m, f), (t, chem) in now.raw.items():
        raw_chem[(m, f)] = chem if t > 0 else params.base_chem(f)
        tonnes[(m, f)] = t

    def mixed(mines, f):
        total = sum(tonnes[(m, f)] for m in mines)
        if total <= 0:
            return np.mean([raw_chem[(m, f)] for m in mines], axis=0)
        return sum(raw_chem[(m, f)] * tonnes[(m, f)] for m in mines) / total

    feeders = {pl: [m for m, p in ARCS if p == pl] for pl in PLANTS}
    for f in FAMILIES:
        raw_chem[f] = mixed(MINES, f)
    treated_chem = {}
    for k, (t, chem) in now.treated.items():
        plant, f, r = k
        if t > KT:
            treated_chem[k] = chem
        else:
            treated_chem[k] = wash.transform(mixed(feeders[plant], f), plant, f, r)[0]
    return build_network(params, agents, raw_chem, treated_chem, {})


def horizon_of(now: Situation, params, net, lengths, ceilings, margin) -> Horizon:
    clients = params.everyone
    d0, nb = now.day, len(lengths)
    days = int(sum(lengths))
    bucket_of = np.repeat(np.arange(nb), lengths)
    offsets = [int(sum(lengths[:b])) for b in range(nb)]
    daily = [now.available(d0 + t) for t in range(days)]
    avail = []
    for b, length in enumerate(lengths):
        span = daily[offsets[b] : offsets[b] + length]
        sums = {}
        for key in {k for a in span for k in a} | {"drying", "transport.rail"}:
            sums[key] = sum(a.get(key, 1.0) for a in span)
        sums["rail"] = sum(min(a.get("drying", 1.0), a.get("transport.rail", 1.0)) for a in span)
        avail.append(sums)
    pipe_down = [a.get("transport.pipeline", 1.0) <= 0 for a in daily]

    def pipeline_arrival(t: int) -> int:
        """The world holds pipeline batches while the pipeline is down."""
        while t < days and pipe_down[t]:
            t += 1
        return t

    arrive = {}
    for c in CORRIDORS:
        share = np.zeros((nb, nb + 1))
        for t in range(days):
            a = t + 1 if c == "rail" else pipeline_arrival(t + 1)
            share[bucket_of[t], bucket_of[a] if a < days else nb] += 1 / lengths[bucket_of[t]]
        arrive[c] = share

    transit = {j: np.zeros(nb) for j in clients}
    transit_end = dict.fromkeys(clients, 0.0)
    for j, c, arrival, tonnes, chem in now.transit:
        a = max(arrival, d0) - d0
        if c == "pipeline":
            a = pipeline_arrival(a)
        amount = float(unit(j, chem[None, :])[0]) * tonnes / KT
        if a < days:
            transit[j][bucket_of[a]] += amount
        else:
            transit_end[j] += amount
    jorf0, jorf_capacity = {}, {}
    for j in clients:
        t, chem = now.jorf[j]
        jorf0[j] = (t * chem[0] / 100 if j != EXPORT else t) / KT if t > 0 else 0.0
        # Rock capacity in P2O5 at the floor grade: richer rock only takes less room.
        jorf_capacity[j] = now.jorf_capacity[j] / KT * (net.floor[j] / 100 if j != EXPORT else 1.0)
    shipped = {j: (t / KT, chem_t / KT) for j, (t, chem_t) in now.shipped.items()}
    start = now.start  # the planner's own targets
    jorf_target = {j: float(unit(j, chem[None, :])[0]) * t / KT for j, (t, chem) in start.jorf.items()}
    raw0 = np.array([[now.raw[(m, f)][0] / KT for f in FAMILIES] for m in MINES])
    treated0 = np.array([now.treated[k][0] / KT for k in net.classes[:N_TREATED]])
    return Horizon(
        day=d0,
        lengths=lengths,
        weeks=[(d0 + o) // WEEK for o in offsets],
        raw0=raw0,
        treated0=treated0,
        jorf0=jorf0,
        raw_target=np.array([[start.raw[(m, f)] / KT for f in FAMILIES] for m in MINES]),
        treated_target=start.treated / KT,
        jorf_target=jorf_target,
        transit=transit,
        transit_end=transit_end,
        reach=np.array([[now.reach[(m, f)] / KT for f in FAMILIES] for m in MINES]),
        refill=np.array([
            [0.0 if (m, f) in now.no_refill else net.mine_capacity[m] * params.mixes[m][i] / KT for i, f in enumerate(FAMILIES)]
            for m in MINES
        ]),
        raw_capacity={m: params[f"raw_stock.capacity.{m}"] for m in MINES},
        treated_capacity=now.treated_capacity / KT,
        jorf_capacity=jorf_capacity,
        avail=avail,
        arrive=arrive,
        shipped=shipped,
        ceilings=dict(ceilings),
        margin=margin,
        loss=params["screening.loss"],
        need={j: net.need[j] / KT * np.array(lengths, float) for j in clients},
        first_need={j: np.full(nb, net.need[j] / KT) for j in clients},
        usual={j: net.need[j] / KT for j in clients},
        acid=params.acid,
    )


# ----- reading the answer -----
def _read(world, params, net, hz, model, cols: Columns, x, lengths) -> RollingResult:
    d0 = world.day
    orders = []
    s_total = np.zeros(cols.s.shape)  # kt per bucket, -1 columns stay 0
    ok = cols.s >= 0
    s_total[ok] = x[cols.s[ok]]
    share_evenly(s_total, net, params, hz)
    shipped = {j: s_total[:, :, hz.of(j)].sum(axis=2) for j in hz.clients}  # class, corridor, bucket
    for b, length in enumerate(lengths):
        day = DayOrders()
        per = KT / length
        for mi, m in enumerate(MINES):
            for fi, f in enumerate(FAMILIES):
                if x[cols.x[mi, fi, b]] > 0:
                    day.mine[(m, f)] = x[cols.x[mi, fi, b]] * per
        for ai, (m, plant) in enumerate(ARCS):
            for fi, f in enumerate(FAMILIES):
                for ri, r in enumerate(ROUTES):
                    if x[cols.u[ai, fi, ri, b]] > 0:
                        day.feed[(m, plant, f, r)] = x[cols.u[ai, fi, ri, b]] * per
        for j, amounts in shipped.items():
            for k, ci in zip(*np.nonzero(amounts[:, :, b] > 0)):
                cls, t = net.classes[k], float(amounts[k, ci, b]) * per
                day.ship[(cls, CORRIDORS[ci], j)] = t
                if cls[0] == "direct":
                    day.direct[(cls[1], cls[2])] = day.direct.get((cls[1], cls[2]), 0.0) + t
        orders += [day] + [_copy(day) for _ in range(length - 1)]
    weekly = _weekly_chemistry(net, hz, s_total)
    cs = {(j, w): client_cs(chem, params, j) for (j, w), (chem, t) in weekly.items() if j != EXPORT and t > 0}
    missing = {j: float(x[cols.short[ji]].sum() * KT) for ji, j in enumerate(hz.clients)}
    missing = {j: t if t > 1e-3 else 0.0 for j, t in missing.items()}
    single = [b for b, length in enumerate(lengths) if length == 1]
    missing_daily = {j: float(x[cols.short[ji, single]].sum() * KT) for ji, j in enumerate(hz.clients)}
    money = _money(net, params, model, cols, x, s_total, hz)
    raw = {
        "network": net, "buckets": tuple(lengths), "day": d0, "weeks": list(hz.weeks),
        "this_week": hz.this_week, "mine_minimum": hz.mine_minimum, "margin": hz.margin,
        "need": {j: float(hz.need[j].sum() * KT) for j in hz.clients}, "missing_daily": missing_daily, **money,
        "late": {key: t for key, c in cols.late.items() if (t := float(x[c]) * KT) > 1.0},  # deliveries, t of P2O5
        "weekly": weekly, "ceilings": dict(hz.ceilings), "stock_shortfall_t": {  # largest shortfall over the single days, the ones carried out
            k: float(x[c[single]].max()) * KT for k, c in cols.below.items() if x[c[single]].max() > 1e-6
        },
    }
    result = RollingResult(orders, cs, missing, 0.0, 0.0, [], raw)
    result.limits = _limits(net, params, hz, cols, x, s_total, missing, cs, raw)
    return result


def share_evenly(s_total: np.ndarray, net: Network, p: Params, hz: Horizon) -> None:
    """Clients without a delivery get the same rock whenever the limits of each allow it. The plan only counts
    totals for them, so many ways to share the same rock cost the same: this is the one without favour. The
    tonnes of each product, and the P2O5 each client gets in each corridor and bucket, do not change.
    s_total: (class, corridor, target, bucket) kt, changed in place."""
    grade = net.chem[:, 0] / 100
    for w in sorted(set(hz.weeks)):
        first = w == hz.weeks[0]
        if first and hz.this_week == NEAREST:
            continue
        buckets = [b for b, ww in enumerate(hz.weeks) if ww == w]
        together = [j for j in hz.acid if (j, w) not in hz.agreed]
        while len(together) > 1:
            on = [hz.targets.index((j, 0)) for j in together]
            mine = s_total[:, :, on][..., buckets]  # class, corridor, client, bucket
            p2o5 = np.einsum("kcjb,k->cjb", mine, grade)
            total = mine.sum(axis=2)
            whole = np.einsum("kcb,k->cb", total, grade)
            part = np.divide(p2o5, whole[:, None], out=np.zeros_like(p2o5), where=whole[:, None] > 0)
            shared = np.einsum("kcb,cjb->kcjb", total, part)
            excess = []
            for i, j in enumerate(together):
                t = shared[:, :, i].sum(axis=(1, 2))
                amount, chem_t = t.sum(), t @ net.chem
                if first:
                    amount, chem_t = amount + hz.shipped[j][0], chem_t + hz.shipped[j][1]
                rows = conditions(hz.terms(j, w, net), 0, p, hz.margin, j)
                excess.append(max(c0 * amount + c @ chem_t for c0, c in rows) / max(amount, 1e-9))
            worst = int(np.argmax(excess))
            if excess[worst] <= 1e-7:
                s_total[np.ix_(range(len(grade)), range(2), on, buckets)] = shared
                break
            together.pop(worst)  # this one needs a better rock than the others: it keeps its own


def _copy(day: DayOrders) -> DayOrders:
    return DayOrders(dict(day.mine), dict(day.feed), dict(day.direct), dict(day.ship))


def _weekly_chemistry(net, hz, s_total) -> dict:
    """(client, week) -> (chemistry, kt) of everything shipped that week, done and planned,
    whether or not the plan's rows could count the tonnes already shipped."""
    out = {}
    for w in sorted(set(hz.weeks)):
        buckets = [b for b, ww in enumerate(hz.weeks) if ww == w]
        for j in hz.clients:
            per_class = s_total[:, :, hz.of(j)][..., buckets].sum(axis=(1, 2, 3))
            t, chem_t = per_class.sum(), per_class @ net.chem
            if w == hz.weeks[0]:
                t, chem_t = t + hz.shipped[j][0], chem_t + hz.shipped[j][1]
            out[(j, w)] = (chem_t / t if t > 0 else np.zeros(7), float(t))
    return out


def _money(net, params, model, cols, x, s_total, hz) -> dict:
    """Real cost of the plan (no penalties) and P2O5 in acid, over the horizon."""
    eta, price = params["client.eta"], params["coordinator.acid_price"]
    acid = acid_per_rock(net, params)
    acid_by = dict.fromkeys(hz.acid, 0.0)
    p2o5_by = dict.fromkeys(hz.acid, 0.0)
    for ti, (j, g) in enumerate(hz.targets):
        if j != EXPORT:
            per_class = s_total[:, :, ti, :].sum(axis=(1, 2)) * KT
            p2o5 = float(per_class @ net.chem[:, 0]) / 100 * eta
            acid_by[j] += float(per_class @ acid[:, g]) + params.gap(j) * p2o5
            p2o5_by[j] += p2o5
    acid_t, acid_p2o5 = sum(acid_by.values()), sum(p2o5_by.values())
    rock = float(rock_cost(model.n, cols, net, params, hz) @ x) * KT
    return {
        "rock_usd": rock, "acid_usd": price * acid_t, "acid_t": acid_t, "acid_p2o5_t": acid_p2o5,
        "acid_t_by": acid_by, "acid_p2o5_t_by": p2o5_by,
    }


def rock_cost(n, cols, net, params, hz) -> np.ndarray:
    """$ per t of each column on the rock side: mining, washing, corridors, holding."""
    cost = np.zeros(n)
    for fi, f in enumerate(FAMILIES):
        cost[cols.x[:, fi, :].ravel()] = net.ore_cost[f]
    for ri, r in enumerate(ROUTES):
        cost[cols.u[:, :, ri, :].ravel()] = net.route_cost[r]
    for ci, c in enumerate(CORRIDORS):
        for ti, (j, _) in enumerate(hz.targets):
            blk = cols.s[:, ci, ti, :]
            cost[blk[blk >= 0]] = net.corridor_cost[(c, j)]
    holding = params["raw_stock.holding"] * np.array(hz.lengths, float)
    cost[cols.raw] = np.broadcast_to(holding, cols.raw.shape)
    cost[cols.treated] = np.broadcast_to(holding, cols.treated.shape)
    return cost


def _limits(net, params, hz, cols, x, s_total, missing, cs, raw) -> list[str]:
    """Plain names of the limits the executed days run into, one line per limit."""
    out = []
    daily = [b for b, length in enumerate(hz.lengths) if length == 1]

    def full(used, cap):
        return cap > 1e-9 and used >= cap * (1 - 1e-4) - 1e-6

    for mi, m in enumerate(MINES):
        mined = [x[cols.x[mi, :, b]].sum() for b in daily]
        caps = [net.mine_capacity[m] / KT * hz.avail[b].get(f"mine.{m}", 1) for b in daily]
        if any(full(u, c) for u, c in zip(mined, caps)):
            out.append(f"{SITE_NAMES[m]} mine at capacity")
        low = net.min_rate * net.mine_capacity[m] / KT
        if hz.mine_minimum and any(u <= min(low, c) * (1 + 1e-4) + 1e-6 and c > 0 for u, c in zip(mined, caps)):
            out.append(f"{SITE_NAMES[m]} mine at its minimum rate")
        if any(full(x[cols.raw[mi, :, b]].sum(), hz.raw_capacity[m]) for b in daily):
            out.append(f"{SITE_NAMES[m]} raw stock full")
        if any(x[cols.raw[mi, fi, b]] < 1e-4 for fi in range(6) for b in daily):
            out.append(f"{SITE_NAMES[m]} raw stock empty for some families")
    for plant in PLANTS:
        fed = [sum(x[cols.u[ai, :, :, b]].sum() for ai, (_, pl) in enumerate(ARCS) if pl == plant) for b in daily]
        caps = [net.plant_capacity[plant] / KT * hz.avail[b].get(f"plant.{plant}", 1) for b in daily]
        if any(full(u, c) for u, c in zip(fed, caps)):
            out.append(f"{PLANT_NAMES[plant]} washing plant at capacity")
    for (m, plant), cap in net.link_capacity.items():
        ai = ARCS.index((m, plant))
        if any(full(x[cols.u[ai, :, :, b]].sum(), cap / KT) for b in daily):
            out.append(f"{SITE_NAMES[m]} to {PLANT_NAMES[plant]} link at capacity")
    pipe = [s_total[:, 0, :, b].sum() for b in daily]
    if any(full(u, net.pipeline_capacity / KT * hz.avail[b].get("transport.pipeline", 1)) for u, b in zip(pipe, daily)):
        out.append("Pipeline at capacity")
    rail = [s_total[:, 1, :, b].sum() for b in daily]
    if any(full(u, net.dryer_capacity / KT * hz.avail[b]["rail"]) for u, b in zip(rail, daily)):
        out.append("Dryers at capacity")
    for ji, j in enumerate(hz.clients):
        if any(x[cols.over[ji, b]] > 1e-6 for b in range(hz.nb)):
            out.append(f"{params.name(j)} Jorf stock above capacity")
    for j in hz.clients:
        for w in sorted(set(hz.weeks))[:2]:
            chem, t = raw["weekly"][(j, w)]
            if t > 0 and chem[0] <= hz.terms(j, w, net).floor + 1e-4:
                out.append(f"{params.name(j)} P2O5 floor")
                break
    for j in hz.acid:
        executed = sorted(set(hz.weeks))[:2]  # the 7 executed days span at most two weeks
        if any(cs.get((j, w), -np.inf) >= hz.terms(j, w, net).cs - hz.margin - 1e-4 for w in executed):
            out.append(f"{params.name(j)} Cs ceiling")
    for j in hz.clients:
        if missing[j] > 0:
            out.append(f"Missing tonnes for {params.name(j)}")
    if raw["stock_shortfall_t"]:
        out.append("Stocks below their level at the start of the run")
    return out
