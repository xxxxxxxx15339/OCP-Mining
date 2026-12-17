"""The rolling coordinator: a 28-day mixed-integer plan, remade every 2 days (spec 6.3).

The planner reads the world's real stocks, their chemistry, what travels, the reach, the
ceilings and the outages. Yields, gains, costs, prices and demand come only from `params`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from twin.chemistry import predict_cs
from twin.constants import ARCS, CLIENTS, CORRIDORS, FAMILIES, MINES, PLANTS, ROUTES, SITE_NAMES
from twin.params import Params
from twin.planner.network import Network, build_network
from twin.planner.rolling_rows import ACID, KT, N_TREATED, TARGETS, Columns, Horizon, acid_per_rock, build, unit
from twin.world import DayOrders, World

BUCKETS = (1, 1, 1, 1, 1, 1, 1, 7, 7, 7)
HORIZON = 28
WEEK = 7
GAP, TIME_LIMIT, RETRY_LIMIT = 1e-3, 20, 60
INFEASIBLE, TIME_LIMIT_REACHED = 2, 1  # scipy.optimize.milp status codes
PLANNER_AGENTS = ("extraction", "washing", "drying", "transport", "client", "blending")
PLANT_NAMES = {"Daoui": "Daoui", "BeniAmir": "Beni Amir", "MEA": "MEA"}


@dataclass
class RollingResult:
    orders: list[DayOrders]  # one per day of the horizon; weekly buckets split evenly
    cs: dict[tuple[str, int], float]  # (client, calendar week) -> predicted Cs
    missing: dict[str, float]  # t of P2O5 (A, B) or of rock (EXPORT) over the horizon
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


def availability_on(world: World, day: int) -> dict[str, float]:
    """Availability on a future day: the lowest value of the outages still running then."""
    if day == world.day:
        return dict(world.availability)
    out = {}
    for target, running in world.outages.items():
        values = [v for v, last in running if last is None or day <= last]
        if values:
            out[target] = min(values)
    return out


def solve_rolling(
    world: World, params: Params, ceilings: dict[str, float], *, buckets=BUCKETS, margin: float = 0.0
) -> RollingResult:
    """buckets=None fits the buckets to the calendar week of world.day."""
    started = time.perf_counter()
    lengths = tuple(buckets) if buckets is not None else calendar_buckets(world.day)
    net = _network(world, params)
    hz = _horizon(world, params, net, lengths, ceilings, margin)
    for with_shipped, mine_minimum in ((True, True), (False, True), (False, False)):
        hz.with_shipped, hz.mine_minimum = with_shipped, mine_minimum
        model, cols = build(net, params, hz)
        found = _solve(model, world.day)
        if found.status != INFEASIBLE:
            break
    else:
        raise RuntimeError(f"rolling plan on day {world.day}: no feasible plan ({found.message})")
    x = np.where(found.x < 1e-9, 0.0, found.x)
    result = _read(world, params, net, hz, model, cols, x, lengths)
    result.objective = float(found.fun) * KT
    # The week's Cs always counts the tonnes already shipped. When they put the ceiling out of
    # reach, the planned tonnes alone keep it and the plan declares the week above it.
    above, notes = {}, []
    if not hz.with_shipped:
        week = hz.weeks[0]
        above = {j: cs for j in ACID if (cs := result.cs.get((j, week), -np.inf)) > ceilings[j]}
        notes = [
            f"{SITE_NAMES[j]} above the Cs ceiling this week, by the tonnes already shipped" for j in above
        ] or ["this week's P2O5 floor and MgO kept on the planned tonnes only"]
        notes += ["mine minimum rates dropped"] if not hz.mine_minimum else []
    timed_out = ["Solver time limit reached"] if found.status == TIME_LIMIT_REACHED else []
    result.limits = notes + timed_out + result.limits
    result.raw |= {"status": int(found.status), "notes": notes, "above_ceiling": above}
    result.seconds = time.perf_counter() - started
    return result


def _solve(model, day: int):
    """Fall back only on a proven infeasibility. A time limit without a plan gets one retry
    with more time, then an error; a time limit with a plan is accepted (and reported)."""
    found = model.solve(GAP, TIME_LIMIT)
    if found.status == TIME_LIMIT_REACHED and found.x is None:
        found = model.solve(GAP, RETRY_LIMIT)
    if found.x is None and found.status != INFEASIBLE:
        raise RuntimeError(f"rolling plan on day {day}: no plan within the {RETRY_LIMIT} s time limit ({found.message})")
    return found


# ----- what the planner reads from the world -----
def _network(world: World, params: Params) -> Network:
    """Agents of the world's models with the planner's parameters; chemistry from real stocks."""
    agents = {k: type(world.agents[k])(params) for k in PLANNER_AGENTS}
    wash = agents["washing"]
    piles = world.agents["raw_stock"].piles
    raw_chem, tonnes = {}, {}
    for (m, f), pile in piles.items():
        raw_chem[(m, f)] = pile.average() if pile.tonnes() > 0 else params.base_chem(f)
        tonnes[(m, f)] = pile.tonnes()

    def mixed(mines, f):
        total = sum(tonnes[(m, f)] for m in mines)
        if total <= 0:
            return np.mean([raw_chem[(m, f)] for m in mines], axis=0)
        return sum(raw_chem[(m, f)] * tonnes[(m, f)] for m in mines) / total

    feeders = {pl: [m for m, p in ARCS if p == pl] for pl in PLANTS}
    for f in FAMILIES:
        raw_chem[f] = mixed(MINES, f)
    treated_chem = {}
    for k, pile in world.treated.items():
        plant, f, r = k
        if pile.tonnes() > KT:
            treated_chem[k] = pile.average()
        else:
            treated_chem[k] = wash.transform(mixed(feeders[plant], f), plant, f, r)[0]
    return build_network(params, agents, raw_chem, treated_chem, {})


def _horizon(world, params, net, lengths, ceilings, margin) -> Horizon:
    d0, nb = world.day, len(lengths)
    days = int(sum(lengths))
    bucket_of = np.repeat(np.arange(nb), lengths)
    offsets = [int(sum(lengths[:b])) for b in range(nb)]
    daily = [availability_on(world, d0 + t) for t in range(days)]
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

    client = world.agents["client"]
    transit = {j: np.zeros(nb) for j in CLIENTS}
    transit_end = dict.fromkeys(CLIENTS, 0.0)
    for j, c, arrival, lot in world.agents["transport"].travelling():
        a = max(arrival, d0) - d0
        if c == "pipeline":
            a = pipeline_arrival(a)
        amount = float(unit(j, lot.chem[None, :])[0]) * lot.tonnes / KT
        if a < days:
            transit[j][bucket_of[a]] += amount
        else:
            transit_end[j] += amount
    jorf0, jorf_capacity = {}, {}
    for j in CLIENTS:
        pile = client.stock[j]
        t = pile.tonnes()
        jorf0[j] = (t * pile.average()[0] / 100 if j in ACID else t) / KT if t > 0 else 0.0
        # Rock capacity in P2O5 at the floor grade: richer rock only takes less room.
        jorf_capacity[j] = world.jorf_capacity[j] / KT * (net.floor[j] / 100 if j in ACID else 1.0)
    shipped = {}
    for j in CLIENTS:
        parts = world.shipped_week[j] if d0 % WEEK else []  # the world resets the week on its first day
        t = sum(tt for _, tt in parts)
        chem_t = sum((lot.chem * tt for lot, tt in parts), np.zeros(7))
        shipped[j] = (t / KT, chem_t / KT)
    start = world.start  # the planner's own targets
    jorf_target = {j: float(unit(j, chem[None, :])[0]) * t / KT for j, (t, chem) in start.jorf.items()}
    raw_piles = world.agents["raw_stock"].piles
    raw0 = np.array([[raw_piles[(m, f)].tonnes() / KT for f in FAMILIES] for m in MINES])
    treated0 = np.array([world.treated[k].tonnes() / KT for k in net.classes[:N_TREATED]])
    return Horizon(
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
        reach=np.array([[world.reach[(m, f)] / KT for f in FAMILIES] for m in MINES]),
        refill=np.array([
            [0.0 if (m, f) in world.no_refill else net.mine_capacity[m] * params.mixes[m][i] / KT for i, f in enumerate(FAMILIES)]
            for m in MINES
        ]),
        raw_capacity={m: params[f"raw_stock.capacity.{m}"] for m in MINES},
        treated_capacity=world.treated_capacity / KT,
        jorf_capacity=jorf_capacity,
        avail=avail,
        arrive=arrive,
        shipped=shipped,
        ceilings=dict(ceilings),
        margin=margin,
        loss=params["screening.loss"],
    )


# ----- reading the answer -----
def _read(world, params, net, hz, model, cols: Columns, x, lengths) -> RollingResult:
    d0 = world.day
    orders = []
    s_total = np.zeros(cols.s.shape)  # kt per bucket, -1 columns stay 0
    ok = cols.s >= 0
    s_total[ok] = x[cols.s[ok]]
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
        for k, cls in enumerate(net.classes):
            for ci, c in enumerate(CORRIDORS):
                for j in CLIENTS:
                    t = sum(s_total[k, ci, ti, b] for ti, (jj, _) in enumerate(TARGETS) if jj == j) * per
                    if t > 0:
                        day.ship[(cls, c, j)] = t
                        if cls[0] == "direct":
                            day.direct[(cls[1], cls[2])] = day.direct.get((cls[1], cls[2]), 0.0) + t
        orders += [day] + [_copy(day) for _ in range(length - 1)]
    weekly = _weekly_chemistry(net, hz, s_total)
    cs = {key: float(predict_cs(chem, params)) for key, (chem, t) in weekly.items() if key[0] in ACID and t > 0}
    missing = {j: float(x[cols.short[ji]].sum() * KT) for ji, j in enumerate(CLIENTS)}
    missing = {j: t if t > 1e-3 else 0.0 for j, t in missing.items()}
    single = [b for b, length in enumerate(lengths) if length == 1]
    missing_daily = {j: float(x[cols.short[ji, single]].sum() * KT) for ji, j in enumerate(CLIENTS)}
    money = _money(net, params, model, cols, x, s_total, hz)
    raw = {
        "network": net, "buckets": tuple(lengths), "day": d0, "weeks": list(hz.weeks),
        "with_shipped": hz.with_shipped, "mine_minimum": hz.mine_minimum, "margin": hz.margin,
        "need": {j: net.need[j] * sum(lengths) for j in CLIENTS}, "missing_daily": missing_daily, **money,
        "weekly": weekly, "ceilings": dict(hz.ceilings), "stock_shortfall_t": {  # largest shortfall over the single days, the ones carried out
            k: float(x[c[single]].max()) * KT for k, c in cols.below.items() if x[c[single]].max() > 1e-6
        },
    }
    result = RollingResult(orders, cs, missing, 0.0, 0.0, [], raw)
    result.limits = _limits(net, hz, cols, x, s_total, missing, cs, raw)
    return result


def _copy(day: DayOrders) -> DayOrders:
    return DayOrders(dict(day.mine), dict(day.feed), dict(day.direct), dict(day.ship))


def _weekly_chemistry(net, hz, s_total) -> dict:
    """(client, week) -> (chemistry, kt) of everything shipped that week, done and planned,
    whether or not the plan's rows could count the tonnes already shipped."""
    out = {}
    for w in sorted(set(hz.weeks)):
        buckets = [b for b, ww in enumerate(hz.weeks) if ww == w]
        for j in CLIENTS:
            targets = [ti for ti, (jj, _) in enumerate(TARGETS) if jj == j]
            per_class = s_total[:, :, targets][..., buckets].sum(axis=(1, 2, 3))
            t, chem_t = per_class.sum(), per_class @ net.chem
            if w == hz.weeks[0]:
                t, chem_t = t + hz.shipped[j][0], chem_t + hz.shipped[j][1]
            out[(j, w)] = (chem_t / t if t > 0 else np.zeros(7), float(t))
    return out


def _money(net, params, model, cols, x, s_total, hz) -> dict:
    """Real cost of the plan (no penalties) and P2O5 in acid, over the horizon."""
    eta, price = params["client.eta"], params["coordinator.acid_price"]
    acid = acid_per_rock(net, params)
    acid_by = dict.fromkeys(ACID, 0.0)
    p2o5_by = dict.fromkeys(ACID, 0.0)
    for ti, (j, g) in enumerate(TARGETS):
        if j in ACID:
            per_class = s_total[:, :, ti, :].sum(axis=(1, 2)) * KT
            acid_by[j] += float(per_class @ acid[:, g])
            p2o5_by[j] += float(per_class @ net.chem[:, 0]) / 100 * eta
    acid_t, acid_p2o5 = sum(acid_by.values()), sum(p2o5_by.values())
    rock = float(_rock_cost(model.n, cols, net, params, hz) @ x) * KT
    return {
        "rock_usd": rock, "acid_usd": price * acid_t, "acid_t": acid_t, "acid_p2o5_t": acid_p2o5,
        "acid_t_by": acid_by, "acid_p2o5_t_by": p2o5_by,
    }


def _rock_cost(n, cols, net, params, hz) -> np.ndarray:
    """$ per t of each column on the rock side: mining, washing, corridors, holding."""
    cost = np.zeros(n)
    for fi, f in enumerate(FAMILIES):
        cost[cols.x[:, fi, :].ravel()] = net.ore_cost[f]
    for ri, r in enumerate(ROUTES):
        cost[cols.u[:, :, ri, :].ravel()] = net.route_cost[r]
    for ci, c in enumerate(CORRIDORS):
        for ti, (j, _) in enumerate(TARGETS):
            blk = cols.s[:, ci, ti, :]
            cost[blk[blk >= 0]] = net.corridor_cost[(c, j)]
    holding = params["raw_stock.holding"] * np.array(hz.lengths, float)
    cost[cols.raw] = np.broadcast_to(holding, cols.raw.shape)
    cost[cols.treated] = np.broadcast_to(holding, cols.treated.shape)
    return cost


def _limits(net, hz, cols, x, s_total, missing, cs, raw) -> list[str]:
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
    for ji, j in enumerate(CLIENTS):
        if any(x[cols.over[ji, b]] > 1e-6 for b in range(hz.nb)):
            out.append(f"{SITE_NAMES[j]} Jorf stock above capacity")
    for j in CLIENTS:
        for w in sorted(set(hz.weeks))[:2]:
            chem, t = raw["weekly"][(j, w)]
            if t > 0 and chem[0] <= net.floor[j] + 1e-4:
                out.append(f"{SITE_NAMES[j]} P2O5 floor")
                break
    for j in ACID:
        executed = sorted(set(hz.weeks))[:2]  # the 7 executed days span at most two weeks
        if any(cs.get((j, w), -np.inf) >= hz.ceilings[j] - hz.margin - 1e-4 for w in executed):
            out.append(f"{SITE_NAMES[j]} Cs ceiling")
    for j in CLIENTS:
        if missing[j] > 0:
            out.append(f"Missing tonnes for {SITE_NAMES[j]}")
    if raw["stock_shortfall_t"]:
        out.append("Stocks below their level at the start of the run")
    return out
