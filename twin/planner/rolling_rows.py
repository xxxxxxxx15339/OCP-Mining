"""The rows of the chain's plan (spec 6.3), one small function per family. Tonnes are kt.

Two planners use them. The daily one (rolling.py) plans days then weeks. The request desk (twin/desk.py) plans
whole weeks and adds the rows of the request itself. Both plan every client apart, as a linear program: the
sulfate class of a client's rock is chosen before, and held by a row on its MgO."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, vstack

from twin.chemistry import acid_coefficients, ceiling_on_formula
from twin.constants import ARCS, CORRIDORS, EXPORT, FAMILIES, MINES, PLANTS, ROUTES
from twin.params import Params
from twin.planner.network import Network
from twin.request import Terms

# S = 32 needs MgO strictly below 0.6 (S = 35 below 0.8), and Cs jumps by about 0.004 at the edge.
# 1e-4 keeps the plan clear of the jump, whatever the rounding of the solver.
MGO_UPPER = (0.6 - 1e-4, 0.8 - 1e-4)
# Soft stock rules: $ per t of rock below the level at the start of the run, if held all along.
STOCK_SHORTFALL = 60.0
EXPORT_MISSING = 600.0  # $ per t of export rock not delivered
JORF_OVER = 1000.0  # $ per t above a client's Jorf capacity (soft limit)
# $ per t of acid above the ceiling, in a week the tonnes already shipped have put out of reach:
# far above what washing costs, below an overflow at Jorf, so the plan gets as close as it can.
CS_OVER = 10_000.0
RECIPE_CHANGED = 30.0  # $ per t of a promised recipe replaced by another rock that keeps the same limits
# What a request can lack, beside good rock: a capacity of the chain, in t over the plan.
CAPACITIES = (*(f"mine.{m}" for m in MINES), *(f"plant.{pl}" for pl in PLANTS), "link.Daoui", "link.BeniAmir",
              "pipeline", "dryers")
SOLVED, IMPOSSIBLE = 0, 2  # scipy.optimize.linprog status codes
TIME_LIMIT = 60  # s
N_TREATED = len(PLANTS) * len(FAMILIES) * len(ROUTES)
KT = 1000.0  # the network is in t/day, the rows in kt
ROOM = 0.001  # kt kept free at Jorf, so that rounding never reads as an overflow


# How this week's rows treat what it has already shipped: counted in; or planned tonnes alone, with the whole
# week as close to its Cs limit as possible; or planned tonnes alone.
COUNTED, NEAREST, APART = "counted", "nearest", "apart"
Key = tuple[str, int]


@dataclass
class Horizon:
    """Everything the rows need: buckets, start, capacities per bucket. Plain numbers."""

    day: int  # the first one
    lengths: tuple[int, ...]
    weeks: list[int]  # calendar week of each bucket
    raw0: np.ndarray  # (mine, family) kt
    treated0: np.ndarray  # (54,) kt
    jorf0: dict[str, float]  # kt of P2O5 (acid clients) or of rock (export)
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
    need: dict[str, np.ndarray]  # kt used per bucket, in the unit of jorf0
    first_need: dict[str, np.ndarray]  # the same, on the first day of each bucket
    usual: dict[str, float]  # kt used a day without any delivery
    acid: tuple[str, ...]  # the acid clients; export comes last
    this_week: str = COUNTED  # how the rows of this week treat the tonnes it has already shipped
    mine_minimum: bool = True
    classes: dict[str, tuple[int, ...]] = field(default_factory=dict)  # sulfate classes with columns; the lowest if absent
    sulfate: dict[tuple[str, int], int] = field(default_factory=dict)  # (client, week) -> its class; the lowest if absent
    free: str | None = None  # the client whose class the caller chooses, in the weeks without a class of their own
    agreed: dict[tuple[str, int], Terms] = field(default_factory=dict)  # (client, week) -> accepted terms
    open_weeks: frozenset[tuple[str, int]] = frozenset()  # (client, week) whose rows the caller adds itself
    # A delivery is known by (client, its first week).
    deliveries: dict[Key, tuple[int, int]] = field(default_factory=dict)  # first and last week inside the plan
    recipes: dict[Key, dict[tuple, float]] = field(default_factory=dict)  # (class, corridor, week) -> kt promised
    due: dict[Key, float] = field(default_factory=dict)  # kt of P2O5 the recipe has still to ship
    # A delivery whose quantity is left open: the part of it used in each bucket, and on the first day of each.
    asked: dict[Key, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)
    extra: bool = False  # add columns of extra capacity, closed until the caller opens one

    @property
    def nb(self) -> int:
        return len(self.lengths)

    @property
    def clients(self) -> tuple[str, ...]:
        return (*self.acid, EXPORT)

    @property
    def targets(self) -> list[tuple[str, int]]:
        """Client and sulfate class of each shipment column; export has one class."""
        return [(j, g) for j in self.acid for g in self.classes.get(j, (0,))] + [(EXPORT, 0)]

    def of(self, client: str) -> list[int]:
        return [ti for ti, (j, _) in enumerate(self.targets) if j == client]

    def terms(self, client: str, week: int, net: Network) -> Terms:
        return self.agreed.get((client, week)) or Terms(self.ceilings.get(client), net.floor[client])

    def delivery_buckets(self, key: Key) -> list[int]:
        first, last = self.deliveries[key]
        return [b for b, w in enumerate(self.weeks) if first <= w <= last]

    def class_of(self, client: str, week: int) -> int | None:
        """Sulfate class of a client's rock in a week; None when the caller chooses it."""
        return self.sulfate.get((client, week), None if client == self.free else 0)

    def offsets(self) -> list[int]:
        return [int(sum(self.lengths[:b])) for b in range(self.nb)]


@dataclass
class Model:
    n: int = 0
    cost: list = field(default_factory=list)
    lower: list = field(default_factory=list)
    upper: list = field(default_factory=list)
    r: list = field(default_factory=list)
    c: list = field(default_factory=list)
    v: list = field(default_factory=list)
    lo: list = field(default_factory=list)
    hi: list = field(default_factory=list)
    names: list = field(default_factory=list)  # row family of each row

    def block(self, shape, cost=0.0, upper=np.inf) -> np.ndarray:
        size = int(np.prod(shape))
        index = np.arange(self.n, self.n + size).reshape(shape)
        self.n += size
        self.cost += list(np.broadcast_to(np.asarray(cost, float), shape).ravel())
        self.lower += [0.0] * size
        self.upper += list(np.broadcast_to(np.asarray(upper, float), shape).ravel())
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

    def program(self) -> Program:
        matrix = coo_matrix((self.v, (self.r, self.c)), shape=(len(self.lo), self.n)).tocsr()
        low, high = np.array(self.lo), np.array(self.hi)
        same = low == high
        under, over = ~same & np.isfinite(high), ~same & np.isfinite(low)
        return Program(
            np.array(self.cost), vstack([matrix[under], -matrix[over]]).tocsr(), np.append(high[under], -low[over]),
            matrix[same], low[same], np.array(self.lower), np.array(self.upper),
        )


@dataclass
class Program:
    """Lowest cost with A_ub x <= b_ub, A_eq x = b_eq, lower <= x <= upper."""

    cost: np.ndarray
    A_ub: csr_matrix
    b_ub: np.ndarray
    A_eq: csr_matrix
    b_eq: np.ndarray
    lower: np.ndarray
    upper: np.ndarray

    def solve(self, *, cost=None, lower=None, upper=None, rows=()):
        """rows: extra (columns, values, upper limit). The answer of scipy, with `x` None when there is no plan."""
        A_ub, b_ub = self.A_ub, self.b_ub
        if rows:
            r = np.repeat(np.arange(len(rows)), [len(on) for on, _, _ in rows])
            on, values = np.concatenate([on for on, _, _ in rows]), np.concatenate([v for _, v, _ in rows])
            A_ub = vstack([A_ub, csr_matrix((values, (r, on)), shape=(len(rows), len(self.cost)))])
            b_ub = np.append(b_ub, [high for _, _, high in rows])
        bounds = np.column_stack([self.lower if lower is None else lower, self.upper if upper is None else upper])
        for method in ("highs-ipm", "highs-ds"):  # the second one only when the first has numerical trouble
            found = linprog(self.cost if cost is None else cost, A_ub=A_ub, b_ub=b_ub, A_eq=self.A_eq,
                            b_eq=self.b_eq, bounds=bounds, method=method, options={"time_limit": TIME_LIMIT})
            if found.status in (SOLVED, IMPOSSIBLE):
                break
        found.x = np.where(found.x < 1e-9, 0.0, found.x) if found.status == SOLVED else None
        return found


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
    below: dict  # stock rule -> shortfall column per bucket
    amount: dict  # delivery with an open quantity -> its P2O5
    extra: dict  # capacity -> extra capacity per bucket
    late: dict  # delivery with a promised recipe -> its P2O5 not shipped in time
    changed: dict  # the same -> the parts of its recipe replaced by another rock


def acid_per_rock(net: Network, p: Params) -> np.ndarray:
    """t of acid per t of rock, per class and sulfate class, divided by 100 (spec 6.3). Without the usual gap of
    a client: its P2O5 is fixed, so it changes the bill and never the plan."""
    a, b, h = acid_coefficients(p)
    phi, eta = p["client.phi"], p["client.eta"]
    P, cao, so4 = net.chem[:, 0], net.chem[:, 1], net.chem[:, 3]
    level = eta * (p["client.level"] - phi * p["client.reference"]) * P
    return np.stack([phi * (a * cao - b * so4 + h[g] * P) + level for g in range(3)], axis=1) / 100


def unit(j: str, chem: np.ndarray) -> np.ndarray:
    """Unit of need per t of rock: P2O5 for acid clients, the rock itself for export."""
    return chem[..., 0] / 100 if j != EXPORT else np.ones(chem.shape[:-1])


def build(net: Network, p: Params, hz: Horizon) -> tuple[Model, Columns]:
    model = Model()
    cols = _columns(model, net, p, hz)
    _raw_rows(model, cols, net, hz)
    _treated_rows(model, cols, net, hz)
    _mine_rows(model, cols, net, hz)
    _plant_and_corridor_rows(model, cols, net, hz)
    _jorf_rows(model, cols, net, hz)
    _week_rows(model, cols, net, p, hz)
    _delivery_rows(model, cols, net, hz)
    _recipe_rows(model, cols, net, hz)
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
    targets, clients = hz.targets, hz.clients
    s = np.full((len(net.classes), 2, len(targets), nb), -1, int)
    for k, cls in enumerate(net.classes):
        for ci, c in enumerate(CORRIDORS):
            if cls[0] == "direct" and c != "rail":
                continue
            for ti, (j, g) in enumerate(targets):
                if c == "rail" and j != EXPORT and not net.rail_to_acid:
                    continue
                cost = net.corridor_cost[(c, j)] + (price * acid[k, g] if j != EXPORT else 0.0)
                open_ = [g == hz.class_of(j, w) or hz.class_of(j, w) is None for w in hz.weeks]
                s[k, ci, ti] = model.block((nb,), cost, np.where(open_, np.inf, 0.0))
    holding = p["raw_stock.holding"] * lengths
    raw = model.block((len(MINES), 6, nb), np.broadcast_to(holding, (len(MINES), 6, nb)))
    treated = model.block((N_TREATED, nb), np.broadcast_to(holding, (N_TREATED, nb)))
    n = len(clients)
    jorf = model.block((n, nb))
    missing = np.array([p["coordinator.missing_cost"]] * len(hz.acid) + [EXPORT_MISSING])
    short = model.block((n, nb), np.broadcast_to(missing[:, None], (n, nb)))
    over = model.block((n, nb), JORF_OVER)
    cs_over = model.block((len(hz.acid),), CS_OVER * p["client.phi"] / 100)  # row unit x phi / 100 = kt of acid
    # Every bucket: the $60 is spread over the days, so a shortfall held all along costs $60/t.
    # Jorf stock of acid clients is in P2O5, so its shortfall is priced per t of rock at the floor.
    weight = STOCK_SHORTFALL * lengths / lengths.sum()
    per_rock = {j: 1 / (net.floor[j] / 100) if j != EXPORT else 1.0 for j in clients}
    below = {f"raw.{m}": model.block((nb,), weight) for m in MINES}
    below |= {f"pile.{m}.{f}": model.block((nb,), weight) for m in MINES for f in FAMILIES}
    below["treated"] = model.block((nb,), weight)
    below |= {f"jorf.{j}": model.block((nb,), weight * per_rock[j]) for j in clients}
    amount = {key: int(model.block((1,))[0]) for key in hz.asked}
    extra = {k: model.block((nb,), upper=0.0) for k in CAPACITIES} if hz.extra else {}
    late = {key: int(model.block((1,), p["coordinator.missing_cost"])[0]) for key in hz.due}
    return Columns(x, u, s, raw, treated, jorf, short, over, cs_over, below, amount, extra, late, {key: [] for key in hz.due})


def _ship(cols: Columns, classes, corridors=(0, 1), targets=None, b=None) -> np.ndarray:
    """Shipment columns for the given class indices, corridors, targets and bucket."""
    targets = range(cols.s.shape[2]) if targets is None else targets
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
            _capacity(model, cols, f"mine.{m}", b, "mine", cols.x[mi, :, b], capacity, low)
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


def _capacity(model: Model, cols: Columns, what: str, b: int, name: str, used, capacity: float, low=-np.inf) -> None:
    """Sum of `used` within the capacity of the bucket, plus its extra capacity when the model has such columns."""
    if what in cols.extra:
        used = np.ravel(used)
        model.row(name, [*used, cols.extra[what][b]], [1.0] * len(used) + [-1.0], low, capacity)
    else:
        model.row(name, used, 1.0, low, capacity)


def _plant_and_corridor_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    for b, length in enumerate(hz.lengths):
        for plant in PLANTS:
            fed = [cols.u[ai, :, :, b] for ai, (_, pl) in enumerate(ARCS) if pl == plant]
            days_up = hz.avail[b].get(f"plant.{plant}", length)
            _capacity(model, cols, f"plant.{plant}", b, "plant", np.concatenate([f.ravel() for f in fed]),
                      net.plant_capacity[plant] / KT * days_up)
        for (m, plant), capacity in net.link_capacity.items():
            ai = ARCS.index((m, plant))
            _capacity(model, cols, f"link.{plant}", b, "link", cols.u[ai, :, :, b], capacity / KT * length)
        n = len(net.classes)
        _capacity(model, cols, "pipeline", b, "pipeline", _ship(cols, range(n), [0], b=b),
                  net.pipeline_capacity / KT * hz.avail[b].get("transport.pipeline", length))
        _capacity(model, cols, "dryers", b, "dryers", _ship(cols, range(n), [1], b=b),
                  net.dryer_capacity / KT * hz.avail[b].get("rail", length))
        export = len(hz.targets) - 1
        pipe, rail = _ship(cols, range(n), [0], [export], b), _ship(cols, range(n), [1], [export], b)
        rail_min = net.export_rail_min
        model.row(
            "export rail", np.concatenate([pipe, rail]),
            np.concatenate([np.full(len(pipe), rail_min), np.full(len(rail), rail_min - 1)]), hi=0.0,
        )


def _arrivals(cols: Columns, net: Network, hz: Horizon, j: str, b_to: int, before: int | None = None):
    """Columns and coefficients of the P2O5 (or rock) arriving at Jorf for j in bucket b_to,
    from shipments of every bucket, or only of the buckets before `before`."""
    targets = hz.of(j)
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
    for ji, j in enumerate(hz.clients):
        open_ = [(cols.amount[key], *hz.asked[key]) for key in cols.amount if key[0] == j]
        for b, length in enumerate(hz.lengths):
            cs, vs = _arrivals(cols, net, hz, j, b)
            before = [] if b == 0 else [cols.jorf[ji, b - 1]]
            rhs = hz.transit[j][b] - hz.need[j][b] + (hz.jorf0[j] if b == 0 else 0.0)
            model.row(
                "jorf balance",
                [cols.jorf[ji, b], cols.short[ji, b], *cs, *before, *(amount for amount, _, _ in open_)],
                [1.0, -1.0, *[-v for v in vs], *[-1.0] * len(before), *(part[b] for _, part, _ in open_)],
                rhs, rhs,
            )
            model.row("jorf room", [cols.jorf[ji, b], cols.over[ji, b]], [1.0, -1.0], hi=hz.jorf_capacity[j] - ROOM)
            if length > 1:
                # The first day of a long bucket only receives what earlier buckets sent: the stock
                # must cover that day and fit at Jorf (the bucket's end row cannot see it).
                cs1, vs1 = _arrivals(cols, net, hz, j, b, before=b)
                first_day = hz.transit[j][b] - hz.first_need[j][b] + (hz.jorf0[j] if b == 0 else 0.0)
                held = [*before, *cs1, *(amount for amount, _, _ in open_)]
                values = [1.0] * len(before) + list(vs1) + [-first[b] for _, _, first in open_]
                model.row("jorf balance", [*held, cols.short[ji, b]], [*values, 1.0], lo=-first_day)
                model.row("jorf room", [*held, cols.over[ji, b]], [*values, -1.0],
                          hi=hz.jorf_capacity[j] - ROOM - first_day)


def _delivery_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    """The P2O5 of a delivery with an open quantity leaves within its weeks. Its plant uses it evenly (see
    _jorf_rows), so it cannot leave much sooner or later than that."""
    for key, amount in cols.amount.items():
        block = cols.s[:, :, hz.of(key[0])][..., hz.delivery_buckets(key)]
        ok = block >= 0
        values = unit(key[0], net.chem)[np.nonzero(ok)[0]]
        model.row("delivery", [*block[ok], amount], [*values, -1.0], 0.0, 0.0)


def _recipe_rows(model: Model, cols: Columns, net: Network, hz: Horizon) -> None:
    """A promised delivery leaves in time, and with its promised recipe unless another rock has to replace a part
    of it: its limits hold anyway (see _week_rows)."""
    for key, due in hz.due.items():
        j, buckets = key[0], hz.delivery_buckets(key)
        ti = hz.targets.index((j, hz.class_of(j, hz.deliveries[key][1])))
        for (cls, corridor, week), kt in hz.recipes[key].items():
            on = [cols.s[net.classes.index(cls), CORRIDORS.index(corridor), ti, b] for b in buckets if hz.weeks[b] == week]
            other = int(model.block((1,), RECIPE_CHANGED)[0])
            cols.changed[key].append(other)
            model.row("recipe", [*on, other], 1.0, lo=kt)
        block = cols.s[:, :, ti][..., buckets]
        ok = block >= 0
        values = unit(j, net.chem)[np.nonzero(ok)[0]]
        model.row("delivery", [*block[ok], cols.late[key]], [*values, 1.0], due, due)


def conditions(terms: Terms, g: int, p: Params, margin: float, client: str) -> list[tuple[float, np.ndarray]]:
    """What a client's terms ask of its rock of one week, when it is of sulfate class g. Each condition (c0, c)
    reads: c0 x tonnes + c . (tonnes x chemistry) <= 0. The last one is the Cs limit, when there is one."""
    one = np.eye(7)
    out = [(terms.floor, -one[0])]
    for e, low, high in terms.limits:
        if low is not None:
            out.append((low, -one[e]))
        if high is not None:
            out.append((-high, one[e]))
    if client != EXPORT:
        if g < len(MGO_UPPER):
            out.append((-MGO_UPPER[g], one[2]))
        if terms.cs is not None:
            a, b, h = acid_coefficients(p)
            limit = ceiling_on_formula(terms.cs - p.gap(client), p, margin)
            out.append((0.0, a * one[1] - b * one[3] + (h[g] - p["client.eta"] * limit) * one[0]))
    return out


def term_rows(cols: Columns, net: Network, p: Params, hz: Horizon, j: str, g: int, w: int, terms: Terms, shipped=None):
    """(columns, values, upper limit) of the rows that hold one client to its terms over one week, when its
    rock is of sulfate class g. shipped: kt and kt x chemistry the week has already sent."""
    blk = cols.s[:, :, hz.targets.index((j, g))][..., [b for b, ww in enumerate(hz.weeks) if ww == w]]
    ok = blk >= 0
    on, chem = blk[ok], net.chem[np.nonzero(ok)[0]]
    t, chem_t = shipped or (0.0, np.zeros(7))
    return [(on, c0 + chem @ c, -(c0 * t + c @ chem_t)) for c0, c in conditions(terms, g, p, hz.margin, j)]


def _week_rows(model: Model, cols: Columns, net: Network, p: Params, hz: Horizon) -> None:
    for w in sorted(set(hz.weeks)):
        for j, g in hz.targets:
            if (j, w) in hz.open_weeks:
                continue
            terms, first = hz.terms(j, w, net), w == hz.weeks[0]
            counted = hz.shipped[j] if first and hz.this_week == COUNTED else None
            for on, values, high in term_rows(cols, net, p, hz, j, g, w, terms, counted):
                model.row("terms", on, values, hi=high)
            if first and hz.this_week == NEAREST and j != EXPORT and terms.cs is not None:
                on, values, high = term_rows(cols, net, p, hz, j, g, w, terms, hz.shipped[j])[-1]
                model.row("ceiling", [*on, cols.cs_over[hz.acid.index(j)]], [*values, -1.0], hi=high)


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
        for ji, j in enumerate(hz.clients):
            cs, vs = _in_flight(cols, net, hz, j, b)
            arriving_later = hz.transit[j][b + 1 :].sum() + hz.transit_end[j]
            model.row(
                "stock rule", [cols.jorf[ji, b], cols.below[f"jorf.{j}"][b], *cs], [1.0, 1.0, *vs],
                lo=hz.jorf_target[j] - arriving_later,
            )


def _in_flight(cols: Columns, net: Network, hz: Horizon, j: str, b: int) -> tuple[list, list]:
    """Columns and coefficients of what was shipped up to bucket b and arrives after it."""
    targets = hz.of(j)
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
