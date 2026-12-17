"""The rows of the rolling plan (spec 6.3), one small function per family. Tonnes are kt."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from twin.chemistry import acid_coefficients, ceiling_on_formula
from twin.constants import ARCS, CLIENTS, CORRIDORS, FAMILIES, MINES, PLANTS, ROUTES
from twin.params import Params
from twin.planner.network import Network

ACID = ("A", "B")
# Client and sulfate class of each shipment column: A and B in three classes, export in one.
TARGETS = [("A", 0), ("A", 1), ("A", 2), ("B", 0), ("B", 1), ("B", 2), ("EXPORT", 0)]
# S = 32 needs MgO strictly below 0.6 (S = 35 below 0.8), and Cs jumps by about 0.004 at the edge.
# The solver accepts a class variable 1e-6 away from 0, which lets about 1 t through in another class
# and moves the week's MgO by more than 1e-6: 1e-4 keeps the plan clear of the jump.
MGO_UPPER = (0.6 - 1e-4, 0.8 - 1e-4)
# Soft stock rules: $ per t of rock below the level at the start of the run, if held all along.
STOCK_SHORTFALL = 60.0
EXPORT_MISSING = 600.0  # $ per t of export rock not delivered
JORF_OVER = 1000.0  # $ per t above a client's Jorf capacity (soft limit)
# $ per t of acid above the ceiling, in a week the tonnes already shipped have put out of reach:
# far above what washing costs, below an overflow at Jorf, so the plan gets as close as it can.
CS_OVER = 10_000.0
N_TREATED = len(PLANTS) * len(FAMILIES) * len(ROUTES)
KT = 1000.0  # the network is in t/day, the rows in kt
ROOM = 0.001  # kt kept free at Jorf, so that rounding never reads as an overflow


@dataclass
class Horizon:
    """Everything the rows need: buckets, start, capacities per bucket. Plain numbers."""

    lengths: tuple[int, ...]
    weeks: list[int]  # calendar week of each bucket
    raw0: np.ndarray  # (mine, family) kt
    treated0: np.ndarray  # (54,) kt
    jorf0: dict[str, float]  # kt of P2O5 (A, B) or of rock (EXPORT)
    raw_target: np.ndarray  # (mine, family) kt at the start of the run
    treated_target: float  # kt at the start of the run
    jorf_target: dict[str, float]  # Jorf stock and travelling at the start of the run, in the unit of jorf0
    transit: dict[str, np.ndarray]  # arrivals of what already travels, per bucket
    transit_end: dict[str, float]  # still travelling at the end
    reach: np.ndarray  # (mine, family) kt in reach now
    refill: np.ndarray  # (mine, family) kt opened per day
    raw_capacity: dict[str, float]
    treated_capacity: float
    jorf_capacity: dict[str, float]  # in the unit of jorf0
    avail: list[dict[str, float]]  # per bucket: sum over its days of each availability
    arrive: dict[str, np.ndarray]  # corridor -> (bucket shipped, bucket arrived + 1 for "after the end")
    shipped: dict[str, tuple[float, np.ndarray]]  # this week so far: kt, and chemistry x kt
    ceilings: dict[str, float]
    margin: float
    loss: float  # screening loss
    with_shipped: bool = True  # False: this week's shipped tonnes only in a soft ceiling row
    mine_minimum: bool = True

    @property
    def nb(self) -> int:
        return len(self.lengths)

    def offsets(self) -> list[int]:
        return [int(sum(self.lengths[:b])) for b in range(self.nb)]


@dataclass
class Model:
    n: int = 0
    cost: list = field(default_factory=list)
    upper: list = field(default_factory=list)
    integer: list = field(default_factory=list)
    r: list = field(default_factory=list)
    c: list = field(default_factory=list)
    v: list = field(default_factory=list)
    lo: list = field(default_factory=list)
    hi: list = field(default_factory=list)
    names: list = field(default_factory=list)  # row family of each row

    def block(self, shape, cost=0.0, upper=np.inf, integer=False) -> np.ndarray:
        size = int(np.prod(shape))
        index = np.arange(self.n, self.n + size).reshape(shape)
        self.n += size
        self.cost += list(np.broadcast_to(np.asarray(cost, float), shape).ravel())
        self.upper += [upper] * size
        self.integer += [int(integer)] * size
        return index

    def row(self, name, cols, vals, lo=-np.inf, hi=np.inf) -> None:
        cols = np.asarray(cols, int).ravel()
        vals = np.broadcast_to(np.asarray(vals, float), cols.shape).ravel()
        i = len(self.lo)
        self.r += [i] * len(cols)
        self.c += list(cols)
        self.v += list(vals)
        self.lo.append(lo)
        self.hi.append(hi)
        self.names.append(name)

    def solve(self, gap: float, time_limit: float):
        matrix = coo_matrix((self.v, (self.r, self.c)), shape=(len(self.lo), self.n)).tocsr()
        return milp(
            np.array(self.cost),
            constraints=LinearConstraint(matrix, np.array(self.lo), np.array(self.hi)),
            integrality=np.array(self.integer),
            bounds=Bounds(0, np.array(self.upper)),
            options={"mip_rel_gap": gap, "time_limit": time_limit},
        )


@dataclass
class Columns:
    x: np.ndarray  # (mine, family, bucket)
    u: np.ndarray  # (arc, family, route, bucket)
    s: np.ndarray  # (class, corridor, target, bucket); -1 where not allowed
    raw: np.ndarray  # (mine, family, bucket), end of bucket
    treated: np.ndarray  # (54, bucket)
    jorf: np.ndarray  # (client, bucket)
    short: np.ndarray  # (client, bucket)
    over: np.ndarray  # (client, bucket)
    cs_over: np.ndarray  # (acid client,) overshoot of this week's soft ceiling row
    y: dict  # (client, class, week) -> column
    below: dict  # stock rule -> shortfall column per bucket


def acid_per_rock(net: Network, p: Params) -> np.ndarray:
    """t of acid per t of rock, per class and sulfate class, divided by 100 (spec 6.3)."""
    a, b, h = acid_coefficients(p)
    phi, eta = p["client.phi"], p["client.eta"]
    P, cao, so4 = net.chem[:, 0], net.chem[:, 1], net.chem[:, 3]
    level = eta * (p["client.level"] - phi * p["client.reference"]) * P
    return np.stack([phi * (a * cao - b * so4 + h[g] * P) + level for g in range(3)], axis=1) / 100


def unit(j: str, chem: np.ndarray) -> np.ndarray:
    """Unit of need per t of rock: P2O5 for acid clients, the rock itself for export."""
    return chem[..., 0] / 100 if j in ACID else np.ones(chem.shape[:-1])


def build(net: Network, p: Params, hz: Horizon) -> tuple[Model, Columns]:
    model = Model()
    cols = _columns(model, net, p, hz)
    _raw_rows(model, cols, net, hz)
    _treated_rows(model, cols, net, hz)
    _mine_rows(model, cols, net, hz)
    _plant_and_corridor_rows(model, cols, net, hz)
    _jorf_rows(model, cols, net, hz)
    _week_rows(model, cols, net, p, hz)
    _stock_rows(model, cols, net, hz)
    return model, cols


def _columns(model: Model, net: Network, p: Params, hz: Horizon) -> Columns:
    nb, lengths = hz.nb, np.array(hz.lengths, float)
    ore_cost = np.array([net.ore_cost[f] for f in FAMILIES])
    x = model.block((len(MINES), 6, nb), np.broadcast_to(ore_cost[None, :, None], (len(MINES), 6, nb)))
    route_cost = np.array([net.route_cost[r] for r in ROUTES])
    u = model.block((len(ARCS), 6, 3, nb), np.broadcast_to(route_cost[None, None, :, None], (len(ARCS), 6, 3, nb)))
    acid = acid_per_rock(net, p)
    price = p["coordinator.acid_price"]
    s = np.full((len(net.classes), 2, len(TARGETS), nb), -1, int)
    for k, cls in enumerate(net.classes):
        for ci, c in enumerate(CORRIDORS):
            if cls[0] == "direct" and c != "rail":
                continue
            for ti, (j, g) in enumerate(TARGETS):
                if c == "rail" and j in ACID and not net.rail_to_acid:
                    continue
                cost = net.corridor_cost[(c, j)] + (price * acid[k, g] if j in ACID else 0.0)
                s[k, ci, ti] = model.block((nb,), cost)
    holding = p["raw_stock.holding"] * lengths
    raw = model.block((len(MINES), 6, nb), np.broadcast_to(holding, (len(MINES), 6, nb)))
    treated = model.block((N_TREATED, nb), np.broadcast_to(holding, (N_TREATED, nb)))
    jorf = model.block((3, nb))
    missing = np.array([p["coordinator.missing_cost"]] * 2 + [EXPORT_MISSING])
    short = model.block((3, nb), np.broadcast_to(missing[:, None], (3, nb)))
    over = model.block((3, nb), JORF_OVER)
    cs_over = model.block((len(ACID),), CS_OVER * p["client.phi"] / 100)  # row unit x phi / 100 = kt of acid
    y = {
        (j, g, w): int(model.block((1,), 0.0, 1.0, True)[0])
        for w in sorted(set(hz.weeks)) for j in ACID for g in range(3)
    }
    # Every bucket: the $60 is spread over the days, so a shortfall held all along costs $60/t.
    # Jorf stock of acid clients is in P2O5, so its shortfall is priced per t of rock at the floor.
    weight = STOCK_SHORTFALL * lengths / lengths.sum()
    per_rock = {j: 1 / (net.floor[j] / 100) if j in ACID else 1.0 for j in CLIENTS}
    below = {f"raw.{m}": model.block((nb,), weight) for m in MINES}
    below |= {f"pile.{m}.{f}": model.block((nb,), weight) for m in MINES for f in FAMILIES}
    below["treated"] = model.block((nb,), weight)
    below |= {f"jorf.{j}": model.block((nb,), weight * per_rock[j]) for j in CLIENTS}
    return Columns(x, u, s, raw, treated, jorf, short, over, cs_over, y, below)


def _ship(cols: Columns, classes, corridors=(0, 1), targets=None, b=None) -> np.ndarray:
    """Shipment columns for the given class indices, corridors, targets and bucket."""
    targets = range(len(TARGETS)) if targets is None else targets
    block = cols.s[np.ix_(list(classes), list(corridors), list(targets))]
    block = block[..., b] if b is not None else block
    return block[block >= 0]


def _direct(net: Network, m: str, f: str) -> int:
    return net.classes.index(("direct", m, f))


def _raw_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    for mi, m in enumerate(MINES):
        arcs = [ai for ai, (mm, _) in enumerate(ARCS) if mm == m]
        for b, length in enumerate(hz.lengths):
            out_all, before_all = [], []
            for fi, f in enumerate(FAMILIES):
                out = list(cols.u[arcs, fi, :, b].ravel()) + list(_ship(cols, [_direct(net, m, f)], b=b))
                start = hz.raw0[mi, fi] if b == 0 else 0.0
                before = [] if b == 0 else [cols.raw[mi, fi, b - 1]]
                model.row(
                    "raw balance",
                    [cols.raw[mi, fi, b], cols.x[mi, fi, b], *out, *before],
                    [1.0, -(1 - hz.loss), *[1.0] * len(out), *[-1.0] * len(before)],
                    start, start,
                )
                if length == 1:  # no same-day use: ore leaves from yesterday's pile
                    model.row("raw stock", [*out, *before], [1.0] * len(out) + [-1.0] * len(before), hi=start)
                out_all += out
                before_all += before
            if length == 1:  # mined ore must fit in the room left after today's reclaim
                start = hz.raw0[mi].sum() if b == 0 else 0.0
                model.row(
                    "raw room",
                    [*cols.x[mi, :, b], *before_all, *out_all],
                    [1.0] * 6 + [1.0] * len(before_all) + [-1.0] * len(out_all),
                    hi=hz.raw_capacity[m] - start,
                )
            else:
                model.row("raw room", cols.raw[mi, :, b], 1.0, hi=hz.raw_capacity[m])


def _feed(cols: Columns, plant: str, fi: int, ri: int, b: int) -> list[int]:
    return [cols.u[ai, fi, ri, b] for ai, (_, pl) in enumerate(ARCS) if pl == plant]


def _treated_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    for b, length in enumerate(hz.lengths):
        for k in range(N_TREATED):
            plant, f, r = net.classes[k]
            fed = _feed(cols, plant, FAMILIES.index(f), ROUTES.index(r), b)
            out = list(_ship(cols, [k], b=b))
            start = hz.treated0[k] if b == 0 else 0.0
            before = [] if b == 0 else [cols.treated[k, b - 1]]
            model.row(
                "treated balance",
                [cols.treated[k, b], *fed, *out, *before],
                [1.0, *[-net.yields[k]] * len(fed), *[1.0] * len(out), *[-1.0] * len(before)],
                start, start,
            )
            if length == 1:  # shipped from yesterday's stock: today's product is not ready
                model.row("treated stock", [*out, *before], [1.0] * len(out) + [-1.0] * len(before), hi=start)
        if length == 1:  # the world feeds the plants only within the room left after shipping
            start = hz.treated0.sum() if b == 0 else 0.0
            before = [] if b == 0 else list(cols.treated[:, b - 1])
            fed = list(cols.u[..., b].ravel())
            out = list(_ship(cols, range(N_TREATED), b=b))
            model.row(
                "treated room",
                [*fed, *before, *out],
                [1.0] * len(fed) + [1.0] * len(before) + [-1.0] * len(out),
                hi=hz.treated_capacity - start,
            )
        else:
            model.row("treated room", cols.treated[:, b], 1.0, hi=hz.treated_capacity)


def _mine_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    offsets = hz.offsets()
    horizon = sum(hz.lengths)
    for mi, m in enumerate(MINES):
        # A mine whose ore in reach plus refill cannot cover its minimum rate over the horizon is
        # running out: it has no minimum rate, it mines what is left.
        in_reach = hz.reach[mi].sum() + hz.refill[mi].sum() * horizon
        running_out = in_reach < net.min_rate * net.mine_capacity[m] / KT * horizon
        for b, length in enumerate(hz.lengths):
            days_up = hz.avail[b].get(f"mine.{m}", length)
            capacity = net.mine_capacity[m] / KT * days_up
            minimum = hz.mine_minimum and not running_out
            low = min(net.min_rate * net.mine_capacity[m] / KT * length, capacity) if minimum else 0.0
            model.row("mine", cols.x[mi, :, b], 1.0, low, capacity)
            for fi in range(6):
                share = net.mixes[m][fi]
                for bound, sign in ((1 + net.tilt, 1.0), (1 - net.tilt, -1.0)):
                    if sign < 0 and hz.refill[mi, fi] <= 0:
                        continue  # an exhausted family cannot hold the mine back; the world has no such rule
                    vals = -sign * bound * share * np.ones(6)
                    vals[fi] += sign
                    model.row("mix", cols.x[mi, :, b], vals, hi=0.0)
        for fi in range(6):
            for b, length in enumerate(hz.lengths):
                last_day = offsets[b] + length - 1
                model.row(
                    "reach", cols.x[mi, fi, : b + 1], 1.0,
                    hi=hz.reach[mi, fi] + hz.refill[mi, fi] * last_day,
                )


def _plant_and_corridor_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    for b, length in enumerate(hz.lengths):
        for plant in PLANTS:
            fed = [cols.u[ai, :, :, b] for ai, (_, pl) in enumerate(ARCS) if pl == plant]
            days_up = hz.avail[b].get(f"plant.{plant}", length)
            model.row("plant", np.concatenate([f.ravel() for f in fed]), 1.0, hi=net.plant_capacity[plant] / KT * days_up)
        for (m, plant), capacity in net.link_capacity.items():
            ai = ARCS.index((m, plant))
            model.row("link", cols.u[ai, :, :, b], 1.0, hi=capacity / KT * length)
        n = len(net.classes)
        model.row(
            "pipeline", _ship(cols, range(n), [0], b=b), 1.0,
            hi=net.pipeline_capacity / KT * hz.avail[b].get("transport.pipeline", length),
        )
        model.row("dryers", _ship(cols, range(n), [1], b=b), 1.0, hi=net.dryer_capacity / KT * hz.avail[b].get("rail", length))
        export = len(TARGETS) - 1
        pipe, rail = _ship(cols, range(n), [0], [export], b), _ship(cols, range(n), [1], [export], b)
        rail_min = net.export_rail_min
        model.row(
            "export rail", np.concatenate([pipe, rail]),
            np.concatenate([np.full(len(pipe), rail_min), np.full(len(rail), rail_min - 1)]), hi=0.0,
        )


def _arrivals(cols: Columns, net: Network, hz: Horizon, j: str, b_to: int, before: int | None = None):
    """Columns and coefficients of the P2O5 (or rock) arriving at Jorf for j in bucket b_to,
    from shipments of every bucket, or only of the buckets before `before`."""
    targets = [ti for ti, (jj, _) in enumerate(TARGETS) if jj == j]
    amount = unit(j, net.chem)
    cs, vs = [], []
    for ci, c in enumerate(CORRIDORS):
        share = hz.arrive[c][:, b_to]
        for b_from in np.nonzero(share > 0)[0]:
            if before is not None and b_from >= before:
                continue
            blk = cols.s[:, ci, targets, b_from]
            ok = blk >= 0
            cs += list(blk[ok])
            vs += list(share[b_from] * amount[np.nonzero(ok)[0]])
    return cs, vs


def _jorf_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    for ji, j in enumerate(CLIENTS):
        for b, length in enumerate(hz.lengths):
            cs, vs = _arrivals(cols, net, hz, j, b)
            before = [] if b == 0 else [cols.jorf[ji, b - 1]]
            rhs = hz.transit[j][b] - net.need[j] / KT * length + (hz.jorf0[j] if b == 0 else 0.0)
            model.row(
                "jorf balance",
                [cols.jorf[ji, b], cols.short[ji, b], *cs, *before],
                [1.0, -1.0, *[-v for v in vs], *[-1.0] * len(before)],
                rhs, rhs,
            )
            model.row("jorf room", [cols.jorf[ji, b], cols.over[ji, b]], [1.0, -1.0], hi=hz.jorf_capacity[j] - ROOM)
            if length > 1:
                # The first day of a long bucket only receives what earlier buckets sent: the stock
                # must cover that day and fit at Jorf (the bucket's end row cannot see it).
                cs1, vs1 = _arrivals(cols, net, hz, j, b, before=b)
                first_day = hz.transit[j][b] - net.need[j] / KT + (hz.jorf0[j] if b == 0 else 0.0)
                model.row(
                    "jorf balance", [*before, *cs1, cols.short[ji, b]], [1.0] * len(before) + list(vs1) + [1.0],
                    lo=-first_day,
                )
                model.row(
                    "jorf room", [*before, *cs1, cols.over[ji, b]], [1.0] * len(before) + list(vs1) + [-1.0],
                    hi=hz.jorf_capacity[j] - ROOM - first_day,
                )


def _week_rows(model: Model, cols: Columns, net: Network, p: Params, hz: Horizon) -> None:
    a, b_, h = acid_coefficients(p)
    eta = p["client.eta"]
    P, cao, mgo, so4 = net.chem[:, 0], net.chem[:, 1], net.chem[:, 2], net.chem[:, 3]
    days = {w: sum(L for L, ww in zip(hz.lengths, hz.weeks) if ww == w) for w in set(hz.weeks)}
    big = (net.pipeline_capacity / KT + net.dryer_capacity / KT) * max(days.values()) * 1.01
    for w in sorted(set(hz.weeks)):
        buckets = [b for b, ww in enumerate(hz.weeks) if ww == w]
        first = w == hz.weeks[0]
        for ji, j in enumerate(CLIENTS):
            tonnes, elements = hz.shipped[j] if first and hz.with_shipped else (0.0, np.zeros(7))
            floor = net.floor[j]
            targets = [ti for ti, (jj, _) in enumerate(TARGETS) if jj == j]
            blk = cols.s[:, :, targets][..., buckets]
            ok = blk >= 0
            model.row("floor", blk[ok], floor - P[np.nonzero(ok)[0]], hi=elements[0] - floor * tonnes)
            if j not in ACID:
                continue
            limit = ceiling_on_formula(hz.ceilings[j], p, hz.margin)

            def shipped_term(g, elements=elements):
                return a * elements[1] - b_ * elements[3] + (h[g] - eta * limit) * elements[0]

            ceiling_cols, ceiling_vals = [], []
            for g in range(3):
                ti = TARGETS.index((j, g))
                blk = cols.s[:, :, ti][..., buckets]
                ok = blk >= 0
                cg, kg = blk[ok], np.nonzero(ok)[0]
                ceiling_cols += list(cg)
                ceiling_vals += list(a * cao[kg] - b_ * so4[kg] + (h[g] - eta * limit) * P[kg])
                yg = cols.y[(j, g, w)]
                ceiling_cols.append(yg)
                ceiling_vals.append(shipped_term(g))
                model.row("sulfate class", [*cg, yg], [1.0] * len(cg) + [-big], hi=0.0)
                if g < 2:
                    upper = MGO_UPPER[g]
                    model.row(
                        "sulfate class", [*cg, yg],
                        list(mgo[kg] - upper) + [elements[2] - upper * tonnes], hi=0.0,
                    )
            model.row("ceiling", ceiling_cols, ceiling_vals, hi=0.0)
            model.row("sulfate class", [cols.y[(j, g, w)] for g in range(3)], 1.0, 1.0, 1.0)
            if first and not hz.with_shipped:
                # The whole week, shipped tonnes included: as close to the ceiling as possible.
                whole = list(ceiling_vals)
                for g in range(3):
                    whole[ceiling_cols.index(cols.y[(j, g, w)])] = shipped_term(g, hz.shipped[j][1])
                model.row("ceiling", [*ceiling_cols, cols.cs_over[ji]], [*whole, -1.0], hi=0.0)


def _stock_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    """Spec 6.3 "End": raw stock per mine, treated stock, and Jorf stock + tonnes travelling no
    lower than at the start of the run, each raw pile at least half of its level then. Soft, and
    applied at the end of every bucket, not only the last: a plan remade every 2 days would
    otherwise let stocks fall in the days it carries out and refill them in days it never reaches.
    The start of the run, not of the plan: a stock drained by a stop would become the new target.
    A family whose ore is no longer opened cannot refill its piles: it is left out."""
    for b in range(hz.nb):
        for mi, m in enumerate(MINES):
            opened = np.nonzero(hz.refill[mi] > 0)[0]
            model.row(
                "stock rule", [*cols.raw[mi, opened, b], cols.below[f"raw.{m}"][b]], 1.0,
                lo=hz.raw_target[mi, opened].sum(),
            )
            for fi in opened:
                pile = cols.below[f"pile.{m}.{FAMILIES[fi]}"][b]
                model.row("stock rule", [cols.raw[mi, fi, b], pile], 1.0, lo=0.5 * hz.raw_target[mi, fi])
        model.row("stock rule", [*cols.treated[:, b], cols.below["treated"][b]], 1.0, lo=hz.treated_target)
        for ji, j in enumerate(CLIENTS):
            cs, vs = _in_flight(cols, net, hz, j, b)
            arriving_later = hz.transit[j][b + 1 :].sum() + hz.transit_end[j]
            model.row(
                "stock rule", [cols.jorf[ji, b], cols.below[f"jorf.{j}"][b], *cs], [1.0, 1.0, *vs],
                lo=hz.jorf_target[j] - arriving_later,
            )


def _in_flight(cols: Columns, net: Network, hz: Horizon, j: str, b: int) -> tuple[list, list]:
    """Columns and coefficients of what was shipped up to bucket b and arrives after it."""
    targets = [ti for ti, (jj, _) in enumerate(TARGETS) if jj == j]
    amount = unit(j, net.chem)
    cs, vs = [], []
    for ci, c in enumerate(CORRIDORS):
        for b_from in range(b + 1):
            share = hz.arrive[c][b_from, b + 1 :].sum()
            if share <= 0:
                continue
            blk = cols.s[:, ci, targets, b_from]
            ok = blk >= 0
            cs += list(blk[ok])
            vs += list(share * amount[np.nonzero(ok)[0]])
    return cs, vs
