"""The request desk: one client asks for a quantity, a highest Cs and a partial composition; the desk answers
yes, no with what blocks, or with a counter-offer.

In order: (a) does a rock keep the Cs and the composition; (b) can the whole chain deliver it while the other
clients are served and the accepted requests keep what they were promised; (c) the lowest total cost, sulfuric
acid included. Every plan covers all clients, each apart, week by week, from the stocks of the day.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field, replace
from functools import cached_property

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, vstack

from twin.chemistry import acid_coefficients, ceiling_on_formula, predict_cs
from twin.constants import ARCS, CORRIDORS, CS_MARGIN, ELEMENTS, FAMILIES, MINES, ROUTES, SITE_NAMES
from twin.layout import CS_LIMIT, Layout
from twin.params import Params
from twin.planner.network import Network
from twin.planner.rolling import horizon_of, network_of, rock_cost
from twin.planner.rolling_rows import (
    CAPACITIES, KT, MGO_UPPER, N_TREATED, STOCK_SHORTFALL, Terms, acid_per_rock, build, term_rows,
)
from twin.planner.yearly import _class_cost
from twin.situation import Situation

WEEK = 7
MAX_WEEKS, MAX_AHEAD = 8, 12  # length of a delivery; weeks from today to its end
NOTICE = 2  # days between a request and its first delivery
GIVEN_UP = 0.1  # part of the saving the counter-offer gives up to ask the client for a lower Cs
DEARER = 25.0  # $/t: the other rocks shown cost at most this much more than the cheapest
SULFATE = (0, 1, 2)
EPS = 1e-6  # kt
SOLVED, IMPOSSIBLE = 0, 2  # scipy.optimize.linprog status codes
CS_STEP, STEPS = 0.001, {"MgO": 0.01, "Cd": 0.1}  # rounding of what we promise; 0.01 for the other elements
YES, NO, COUNTER = "yes", "no", "counter-offer"
CAPACITY_NAMES = {
    **{f"mine.{m}": f"{SITE_NAMES[m]} mine" for m in MINES}, "plant.Daoui": "Daoui washing plant",
    "plant.BeniAmir": "Beni Amir washing plant", "plant.MEA": "MEA washing plant",
    "link.Daoui": "Link from Sidi Chennane to Daoui", "link.BeniAmir": "Link from Sidi Chennane to Beni Amir",
    "pipeline": "Pipeline", "dryers": "Dryers and train",
}


# ----- what goes in and out: plain values, so that the history can keep them -----
@dataclass(frozen=True)
class Request:
    client: str  # identity
    p2o5_t: float  # t of P2O5 in the rock, over the whole delivery
    first_week: int
    weeks: int
    cs: float  # highest Cs accepted
    limits: dict[str, list] = field(default_factory=dict)  # element -> [min or None, max or None]

    @property
    def last_week(self) -> int:
        return self.first_week + self.weeks - 1

    @property
    def days(self) -> tuple[int, int]:
        return self.first_week * WEEK, (self.last_week + 1) * WEEK - 1

    def terms(self, cs: float | None = -1.0) -> Terms:
        """An empty field is no limit: without a lowest P2O5, even the usual 30.2 % floor is lifted."""
        low, high = self.limits.get("P2O5", [None, None])
        others = [(ELEMENTS.index(e), *pair) for e, pair in self.limits.items() if e != "P2O5"]
        return Terms(self.cs if cs == -1.0 else cs, low or 0.0, ((0, None, high), *others))


@dataclass(frozen=True)
class Delivery:
    """An accepted request: what is reserved for it."""

    request: Request
    sulfate: int
    flows: tuple  # (class, corridor, week, kt)


@dataclass(frozen=True)
class Offer:
    """One full plan of the chain, seen by the client who asks."""

    cs_limit: float  # what we promise
    cs: float  # what its plant should measure, its usual gap included
    weekly_cs: list[float]
    chem: dict[str, float]
    p2o5_t: float
    rock_t: float
    rock_usd: float  # its own rock, delivered
    acid_usd: float  # the sulfuric acid its plant uses
    acid_t: float
    chain_usd: float  # rock side of the whole chain, over the plan
    others_acid_usd: float  # acid of the other clients, over the plan
    others_cs: dict[str, float]  # identity -> Cs over the delivery
    stock_used_t: float  # rock the stocks end with less than without the request
    recipe: list[dict]  # mine, source, quality, plant, route, corridor, ore_t, rock_t
    flows: list[list]  # class, corridor, week, kt: what an acceptance reserves
    sulfate: int

    @property
    def acid_p2o5_t(self) -> float:
        return self.acid_t / self.cs

    @property
    def per_t(self) -> tuple[float, float]:
        """Rock and acid, $ per t of P2O5 in acid."""
        return self.rock_usd / self.acid_p2o5_t, self.acid_usd / self.acid_p2o5_t

    def costs(self, reference: Offer) -> tuple[float, float]:
        """The same, when the rock also bears what this plan changes for the other clients, their rock and their
        acid, against a reference plan: good rock kept for one client is missing for the others."""
        rest = [o.chain_usd + o.others_acid_usd - o.rock_usd for o in (self, reference)]
        return (self.rock_usd + rest[0] - rest[1]) / self.acid_p2o5_t, self.per_t[1]


@dataclass(frozen=True)
class Deal:
    """The counter-offer against the plan that was asked, over the whole delivery. All in $. The other clients'
    acid bill is kept where it was, so that the gain is between OCP and the client who asks."""

    rock_saved: float  # rock side of the whole chain
    client_acid: float  # extra acid this client pays
    net: float

    def price_cut(self, share: float) -> float:
        """What the client gets back: its extra acid, and its share of the net gain."""
        return self.client_acid + share * self.net


@dataclass(frozen=True)
class Change:
    """One change of the request that makes it possible, everything else as asked."""

    what: str  # "Cs", an element, or "quantity"
    side: str  # "min" or "max"
    asked: float
    possible: float
    size: float  # part of the range this value has among the chain's rocks; for a quantity, part of the quantity


@dataclass(frozen=True)
class Lack:
    """A capacity which, alone, would make the request possible if it were larger."""

    name: str
    missing_t: float


@dataclass(frozen=True)
class Answer:
    status: str
    rock_exists: bool
    request: Request
    gap: float
    plan: Offer | None = None  # the cheapest plan that keeps the request
    counter: Offer | None = None
    deal: Deal | None = None
    profiles: dict[str, Offer] = field(default_factory=dict)  # other possible rocks
    changes: list[Change] = field(default_factory=list)  # smallest first
    lacks: list[Lack] = field(default_factory=list)
    full: list[str] = field(default_factory=list)  # capacities used to the end at the largest possible quantity
    closest: Request | None = None
    closest_offer: Offer | None = None
    usual_cs: dict[str, float] = field(default_factory=dict)  # every client's Cs without this request
    moved: list[str] = field(default_factory=list)  # accepted deliveries whose recipe had to change with the ore
    seconds: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Answer:
        def offer(x):
            return None if x is None else Offer(**x)

        return cls(**{
            **d, "request": Request(**d["request"]), "plan": offer(d["plan"]), "counter": offer(d["counter"]),
            "deal": d["deal"] and Deal(**d["deal"]), "profiles": {k: offer(x) for k, x in d["profiles"].items()},
            "changes": [Change(**x) for x in d["changes"]], "lacks": [Lack(**x) for x in d["lacks"]],
            "closest": d["closest"] and Request(**d["closest"]), "closest_offer": offer(d["closest_offer"]),
        })


def agreement(request: Request, offer: Offer) -> dict:
    """What is written in the history when the client accepts this offer."""
    return {"request": asdict(replace(request, cs=offer.cs_limit)), "sulfate": offer.sulfate, "flows": offer.flows}


def delivery(terms: dict) -> Delivery:
    flows = tuple((tuple(cls), c, w, t) for cls, c, w, t in terms["flows"])
    return Delivery(Request(**terms["request"]), terms["sulfate"], flows)


def problems(request: Request, layout: Layout, today: int, accepted: list[Delivery]) -> list[str]:
    """What is wrong with the request itself, one plain sentence each."""
    out = []
    if request.client not in {c.id for c in layout.clients}:
        return ["This client is not in the chain."]
    if not (np.isfinite(request.p2o5_t) and request.p2o5_t > 0):
        out.append("The quantity must be above 0.")
    if not (np.isfinite(request.cs) and CS_LIMIT[0] <= request.cs <= CS_LIMIT[1]):
        out.append(f"The maximum Cs must be between {CS_LIMIT[0]} and {CS_LIMIT[1]}.")
    for element, (low, high) in request.limits.items():
        if any(x is not None and (not np.isfinite(x) or x < 0) for x in (low, high)):
            out.append(f"{element}: a limit cannot be negative.")
        elif low is not None and high is not None and low > high:
            out.append(f"{element}: the minimum {low:g} is above the maximum {high:g}.")
    if not 1 <= request.weeks <= MAX_WEEKS:
        out.append(f"A delivery lasts 1 to {MAX_WEEKS} weeks.")
    if request.days[0] < today + NOTICE:
        out.append(f"The delivery must start on day {today + NOTICE} or later.")
    if request.last_week - today // WEEK > MAX_AHEAD:
        out.append(f"The delivery must end within {MAX_AHEAD} weeks.")
    for other in accepted:
        r = other.request
        if r.client == request.client and r.first_week <= request.last_week and request.first_week <= r.last_week:
            out.append(f"This client already has an accepted delivery from day {r.days[0]} to day {r.days[1]}.")
    return out


# ----- the model of one question -----
class _Chain:
    """The plan of the whole chain around one request. Built once, solved many times."""

    def __init__(self, now: Situation, params: Params, layout: Layout, gaps: dict[str, float],
                 request: Request, accepted: list[Delivery], frozen: set[int]):
        self.p, self.layout, self.request, self.now = params, layout, request, now
        self.gap = gaps
        ids = tuple(c.id for c in layout.clients)
        self.net = _by_client(network_of(now, params), layout, params)
        first = now.day // WEEK
        last = max([request.last_week, *(d.request.last_week for d in accepted)])
        rest = WEEK - now.day % WEEK
        lengths = (rest, *[WEEK] * (last - first))
        hz = horizon_of(now, params, self.net, lengths, now.ceilings, CS_MARGIN, clients=(*ids, "EXPORT"))
        hz.acid, hz.choose_class, hz.extra = ids, False, True
        hz.gap = {i: gaps.get(i, 0.0) for i in ids}
        hz.classes = {i: (0,) for i in ids} | {d.request.client: (d.sulfate,) for d in accepted} | {request.client: SULFATE}
        hz.deliveries = {x.client: (max(x.first_week, first), x.last_week)
                         for x in (*(d.request for d in accepted), request)}
        hz.agreed = {(d.request.client, w): d.request.terms() for d in accepted
                     for w in range(d.request.first_week, d.request.last_week + 1)}
        weeks = range(request.first_week, request.last_week + 1)
        hz.open_weeks = frozenset((request.client, w) for w in weeks) | frozenset(
            (d.request.client, w) for n, d in enumerate(accepted) if n in frozen
            for w in range(d.request.first_week, d.request.last_week + 1))
        self.hz, self.weeks = hz, list(weeks)
        self.model, self.cols = build(self.net, params, hz)
        self.spare = int(self.model.block((1,))[0])  # used by the search of a limit
        self.drained = self.model.block((2, len(FAMILIES)), STOCK_SHORTFALL)  # stock of a quality, raw then washed
        m = self.model
        self.n = m.n
        matrix = coo_matrix((m.v, (m.r, m.c)), shape=(len(m.lo), m.n)).tocsr()
        low, high, self.cost = np.array(m.lo), np.array(m.hi), np.array(m.cost)
        same = low == high
        under, over = ~same & np.isfinite(high), ~same & np.isfinite(low)
        self.A_eq, self.b_eq = matrix[same], low[same]
        self.A_ub, self.b_ub = vstack([matrix[under], -matrix[over]]), np.append(high[under], -low[over])
        self.lower, self.upper = np.array(m.lower), np.array(m.upper)
        self.rock = rock_cost(m.n, self.cols, self.net, params, hz)
        self.acid = acid_per_rock(self.net, params)
        self.others_acid = np.zeros(m.n)  # $ of the other clients' acid per kt, over 1000
        for ti, (i, g) in enumerate(hz.targets):
            if i not in ("EXPORT", request.client):
                block = self.cols.s[:, :, ti]
                self.others_acid[block[block >= 0]] = self.acid[np.nonzero(block >= 0)[0], g] * params["coordinator.acid_price"]
        for n, d in enumerate(accepted):
            self._reserve(d, n in frozen)

    def _reserve(self, d: Delivery, frozen: bool) -> None:
        """What an accepted request keeps: its recipe, tonne by tonne, or at least its quantity and its limits."""
        j, buckets = d.request.client, self.hz.delivery_buckets(d.request.client)
        if not frozen:
            left = sum(self.hz.lengths[b] for b in buckets) / (d.request.weeks * WEEK)
            self.lower[self.cols.amount[j]] = self.upper[self.cols.amount[j]] = d.request.p2o5_t / KT * left
            return
        block = self.cols.s[:, :, self.hz.of(j)[0]][..., buckets]
        self.upper[block[block >= 0]] = 0.0
        for cls, corridor, week, kt in d.flows:
            if week in self.hz.weeks:
                b = self.hz.weeks.index(week)
                col = self.cols.s[self.net.classes.index(cls), CORRIDORS.index(corridor), self.hz.of(j)[0], b]
                self.lower[col] = self.upper[col] = kt * self.hz.lengths[b] / WEEK

    # ----- solving -----
    def solve(self, terms: Terms, g: int, kt: float | None, *, cost=None, opened=(), rows=(), within=None):
        """The tonnes of the best plan, or None. kt: P2O5 of the request, None for as much as wanted.
        opened: capacities without limit. rows: extra (columns, values, upper limit).
        within: the plan without the request: no client gets less than there, and the stocks end as good."""
        j, cols = self.request.client, self.cols
        lower, upper = self.lower.copy(), self.upper.copy()
        for other in SULFATE:
            if other != g:
                block = cols.s[:, :, self.hz.targets.index((j, other))]
                upper[block[block >= 0]] = 0.0
        if kt is not None:
            lower[cols.amount[j]] = upper[cols.amount[j]] = kt
        for what in opened:
            upper[cols.extra[what]] = np.inf
        if within is not None:
            for block in (cols.short, cols.over):
                upper[block.ravel()] = within[block.ravel()] + EPS
        extra = [r for w in self.weeks for r in term_rows(cols, self.net, self.p, self.hz, j, g, w, terms)]
        extra += rows
        extra += self._stock_rows(within) if within is not None else []
        r = np.repeat(np.arange(len(extra)), [len(on) for on, _, _ in extra])
        added = csr_matrix((np.concatenate([v for _, v, _ in extra]), (r, np.concatenate([on for on, _, _ in extra]))),
                           shape=(len(extra), self.n))
        for method in ("highs-ipm", "highs-ds"):  # the second one only when the first has numerical trouble
            found = linprog(
                self.cost if cost is None else cost, A_ub=vstack([self.A_ub, added]),
                b_ub=np.append(self.b_ub, [hi for _, _, hi in extra]), A_eq=self.A_eq, b_eq=self.b_eq,
                bounds=np.column_stack([lower, upper]), method=method,
            )
            if found.status in (SOLVED, IMPOSSIBLE):
                break
        return np.where(found.x < 1e-9, 0.0, found.x) if found.status == SOLVED else None

    def _ends(self):
        """Columns of each stock of one ore quality at the end of the plan: raw, then washed."""
        for fi, f in enumerate(FAMILIES):
            yield 0, fi, self.cols.raw[:, fi, -1]
            yield 1, fi, self.cols.treated[[k for k in range(N_TREATED) if self.net.classes[k][1] == f], -1]

    def _stock_rows(self, x: np.ndarray) -> list:
        """The stocks must end with as much of each ore quality as without the request: otherwise it would use up
        the good ore and its cost would not show. What cannot be put back is priced as any missing stock."""
        return [(np.append(on, self.drained[i, fi]), np.full(len(on) + 1, -1.0), -x[on].sum())
                for i, fi, on in self._ends()]

    @cached_property
    def usual_kt(self) -> float:
        """P2O5 the client would use over the delivery without any request."""
        return self.net.need[self.request.client] / KT * WEEK * len(self.weeks)

    @cached_property
    def usual(self) -> np.ndarray | None:
        """The plan without this request: the client keeps its usual consumption and its usual limit."""
        j = self.request.client
        return self.solve(Terms(self.hz.ceilings[j], self.net.floor[j]), 0, self.usual_kt)

    def ship(self, x: np.ndarray, j: str, buckets) -> np.ndarray:
        """(class, corridor, bucket) kt shipped to a client."""
        block = self.cols.s[:, :, self.hz.of(j)][..., buckets]
        return np.where(block >= 0, x[np.maximum(block, 0)], 0.0).sum(axis=2)

    def chem(self, x: np.ndarray, j: str, buckets) -> np.ndarray | None:
        t = self.ship(x, j, buckets).sum(axis=(1, 2))
        return t @ self.net.chem / t.sum() if t.sum() > EPS else None

    def cs(self, x: np.ndarray, j: str, buckets) -> float | None:
        chem = self.chem(x, j, buckets)
        return None if chem is None else float(predict_cs(chem, self.p)) + self.hz.gap[j]

    def full(self, x: np.ndarray) -> list[str]:
        """Capacities used to the end in every week of the delivery."""
        out, left = [], self.b_ub - self.A_ub @ x
        for what, columns in self.cols.extra.items():
            rows = [self.A_ub[:, columns[b]].tocoo() for b in self.buckets()]
            rows = [int(r.row[r.data < 0][0]) for r in rows]
            if all(left[i] <= 1e-3 * max(self.b_ub[i], 1.0) for i in rows):
                out.append(CAPACITY_NAMES[what])
        return out

    def acid_t(self, x: np.ndarray, j: str) -> float:
        """Acid a client's plant uses over the plan, its usual gap included."""
        total = 0.0
        for b in range(self.hz.nb):
            chem = self.chem(x, j, [b])
            if chem is not None:
                p2o5 = self.ship(x, j, [b]).sum() * KT * chem[0] / 100 * self.p["client.eta"]
                total += self.cs(x, j, [b]) * p2o5
        return total

    def buckets(self) -> list[int]:
        return self.hz.delivery_buckets(self.request.client)

    def client_cost(self, values: np.ndarray, g: int) -> np.ndarray:
        """Objective: a value per class, on what the client receives during the delivery."""
        out = np.zeros(self.n)
        block = self.cols.s[:, :, self.hz.targets.index((self.request.client, g))][..., self.buckets()]
        ok = block >= 0
        out[block[ok]] = values[np.nonzero(ok)[0]]
        return out

    # ----- reading a plan -----
    def offer(self, x: np.ndarray, g: int, cs_limit: float) -> Offer:
        j, buckets, p = self.request.client, self.buckets(), self.p
        shipped = self.ship(x, j, buckets)
        rock = shipped.sum() * KT
        chem = self.chem(x, j, buckets)
        weekly = [self.cs(x, j, [b]) for b in buckets]
        p2o5 = np.array([self.ship(x, j, [b]).sum(axis=(1, 2)) @ self.net.chem[:, 0] / 100 for b in buckets]) * KT
        acid = float(np.array(weekly) @ p2o5) * p["client.eta"]
        unit = np.array([[_class_cost(self.net, k) + self.net.corridor_cost[(c, j)] for c in CORRIDORS]
                         for k in range(len(self.net.classes))])
        others = [c.id for c in self.layout.clients if c.id != j]
        return Offer(
            cs_limit=cs_limit, cs=acid / (p["client.eta"] * p2o5.sum()), weekly_cs=[float(v) for v in weekly],
            chem={e: float(v) for e, v in zip(ELEMENTS, chem)}, p2o5_t=float(p2o5.sum()), rock_t=float(rock),
            rock_usd=float((shipped.sum(axis=2) * unit).sum() * KT), acid_t=acid,
            acid_usd=acid * p["coordinator.acid_price"], chain_usd=float(self.rock @ x) * KT,
            others_acid_usd=sum(self.acid_t(x, i) for i in others) * p["coordinator.acid_price"],
            others_cs=self.everyone(x, others), stock_used_t=float(x[self.drained].sum()) * KT, recipe=self._recipe(x, shipped),
            flows=[[list(self.net.classes[k]), CORRIDORS[c], self.hz.weeks[buckets[b]], float(shipped[k, c, b])]
                   for k, c, b in zip(*np.nonzero(shipped > EPS))],
            sulfate=g,
        )

    def everyone(self, x: np.ndarray, ids) -> dict[str, float]:
        found = {i: self.cs(x, i, self.buckets()) for i in ids}
        return {i: cs for i, cs in found.items() if cs is not None}

    def _origin(self, x: np.ndarray) -> np.ndarray:
        """(washed class, bucket, mine): where the rock shipped in a bucket was mined. A pile is well mixed."""
        out = np.zeros((N_TREATED, self.hz.nb, len(MINES)))
        for k in range(N_TREATED):
            plant, f, r = self.net.classes[k]
            arcs = [(ai, MINES.index(m)) for ai, (m, pl) in enumerate(ARCS) if pl == plant]
            made = np.zeros((self.hz.nb, len(MINES)))
            for ai, mi in arcs:
                made[:, mi] = x[self.cols.u[ai, FAMILIES.index(f), ROUTES.index(r)]] * self.net.yields[k]
            known = self.now.washed_from.get((plant, f, r)) or {}
            fed = made.sum(axis=0) if made.sum() > EPS else np.array([float(mi in [m for _, m in arcs]) for mi in range(len(MINES))])
            start = np.array([known.get(m, 0.0) for m in MINES]) if known else fed / fed.sum()
            held = self.hz.treated0[k] * start
            for b in range(self.hz.nb):
                held = held + made[b]
                total = held.sum()
                out[k, b] = held / total if total > EPS else start
                held = out[k, b] * x[self.cols.treated[k, b]]
        return out

    def _recipe(self, x: np.ndarray, shipped: np.ndarray) -> list[dict]:
        """Ore by loading point, quality and washing route. The plan chooses the mine, the quality and the route;
        the points of a mine share a quality by their weight and mix."""
        origin, rows = self._origin(x), []
        buckets = self.buckets()
        for k, cls in enumerate(self.net.classes):
            t = shipped[k].sum(axis=0) * KT  # per bucket
            if t.sum() <= EPS * KT:
                continue
            plant, quality, route = ("", cls[2], "dried") if cls[0] == "direct" else cls
            by_mine = np.eye(len(MINES))[MINES.index(cls[1])] * t.sum() if cls[0] == "direct" else t @ origin[k, buckets]
            rail = float(shipped[k, CORRIDORS.index("rail")].sum() * KT / t.sum())
            for m, rock in zip(MINES, by_mine):
                if rock <= EPS * KT:
                    continue
                points = self.layout.weights(m)[:, FAMILIES.index(quality)]
                points = points if points.sum() > 0 else self.layout.weights(m).sum(axis=1)
                for source, share in zip(self.layout.of_mine(m), points / points.sum()):
                    if share > 0:
                        rows.append({
                            "mine": m, "source": source.name, "quality": quality, "plant": plant, "route": route,
                            "rail": rail, "ore_t": float(rock * share / self.net.yields[k]), "rock_t": float(rock * share),
                        })
        return sorted(rows, key=lambda r: -r["rock_t"])


def _by_client(net: Network, layout: Layout, p: Params) -> Network:
    """The planner's two groups replaced by the clients themselves."""
    ids = [c.id for c in layout.clients]
    need = {c.id: c.demand_kt * KT / p["client.eta"] / 365 for c in layout.clients}
    scale = (net.need["A"] + net.need["B"]) / sum(need.values())  # 1, unless a scenario moved the demand
    return replace(
        net, need={**{i: t * scale for i, t in need.items()}, "EXPORT": net.need["EXPORT"]},
        floor={**dict.fromkeys(ids, net.floor["B"]), "EXPORT": net.floor["EXPORT"]},
        corridor_cost={(c, i): net.corridor_cost[(c, "EXPORT" if i == "EXPORT" else "B")]
                       for c in CORRIDORS for i in (*ids, "EXPORT")},
    )


def _rock_exists(net: Network, p: Params, terms: Terms, gap: float) -> bool:
    """Is there a mix of the chain's ores and washing routes that keeps the terms, whatever the capacities?"""
    a, b, h = acid_coefficients(p)
    chem = net.chem
    for g in SULFATE:
        rows = [terms.floor - chem[:, 0]]
        rows += [low - chem[:, e] for e, low, _ in terms.limits if low is not None]
        rows += [chem[:, e] - high for e, _, high in terms.limits if high is not None]
        if g < len(MGO_UPPER):
            rows.append(chem[:, 2] - MGO_UPPER[g])
        if terms.cs is not None:
            limit = ceiling_on_formula(terms.cs - gap, p, CS_MARGIN)
            rows.append(a * chem[:, 1] - b * chem[:, 3] + (h[g] - p["client.eta"] * limit) * chem[:, 0])
        n = len(chem)
        if linprog(np.zeros(n), A_ub=np.array(rows), b_ub=np.zeros(len(rows)), A_eq=np.ones((1, n)), b_eq=[1.0],
                   method="highs").status == 0:
            return True
    return False


# ----- the answer -----
class _Question:
    def __init__(self, chain: _Chain):
        self.chain, self.request = chain, chain.request
        self.kt = chain.request.p2o5_t / KT
        self.base = chain.usual

    def best(self, terms: Terms, kt: float | None, classes=SULFATE, **how):
        """(objective, tonnes, sulfate class) of the cheapest plan over the sulfate classes.
        The lowest class has the lowest Cs and only asks for little MgO: when its plan does not press on that
        limit, no other class can do better."""
        found, cost = [], how.get("cost", self.chain.cost)
        for g in classes:
            x = self.chain.solve(terms, g, kt, within=self.base, **how)
            if x is not None:
                found.append((float(cost @ x), x, g))
                if g == 0 and all(self.chain.chem(x, self.request.client, [b])[2] < MGO_UPPER[0] - 1e-5
                                  for b in self.chain.buckets()):
                    break
        return min(found, key=lambda f: f[0], default=None)

    def lowest_cost_cs(self, terms: Terms, asked: np.ndarray | None):
        """(tonnes, sulfate class, Cs limit) of the cheapest plan without a limit on Cs, at the lowest Cs that
        keeps nearly all of the saving: near its lowest point the cost hardly moves, and there is no reason to ask
        the client for more acid than needed. asked: the plan that keeps the request; the other clients' acid bill
        may not rise above it, and a lower one is not counted as a gain."""
        chain, loose = self.chain, replace(terms, cs=None)
        cost, rows = chain.cost, []
        if asked is not None:
            cost = chain.cost - chain.others_acid
            on = np.nonzero(chain.others_acid)[0]
            rows = [(on, chain.others_acid[on], float(chain.others_acid @ asked) + EPS)]
        free = self.best(loose, self.kt, cost=cost, rows=rows)
        if free is None:
            return None
        least, x, g = free
        room = chain.p["coordinator.min_saving"] * self.kt * chain.p["client.eta"]
        if asked is not None:
            room = max(room, GIVEN_UP * (float(cost @ asked) - least))
        on = np.nonzero(cost)[0]
        rows.append((on, cost[on], least + room))
        x = self._tighten(loose, "Cs", "max", g, x, rows)
        limit = _up(self._reached(x, "Cs", "max") + CS_MARGIN, CS_STEP)
        cheapest = chain.solve(replace(terms, cs=limit), g, self.kt, within=self.base, cost=cost, rows=rows)
        return x if cheapest is None else cheapest, g, limit

    def weekly(self, x) -> list[float]:
        return [self.chain.cs(x, self.request.client, [b]) for b in self.chain.buckets()]

    # ----- the smallest change of one limit -----
    def furthest(self, terms: Terms, what: str, side: str) -> float | None:
        """The tightest value of one limit that the chain can keep with all the others, or None."""
        loose = _without(terms, what, side)
        start = [(g, x) for g in SULFATE if (x := self.chain.solve(loose, g, self.kt, within=self.base)) is not None]
        if not start:
            return None
        g, x = min(start, key=lambda s: _sign(side) * self._reached(s[1], what, side))
        return self._reached(self._tighten(loose, what, side, g, x), what, side)

    def _reached(self, x: np.ndarray, what: str, side: str) -> float:
        """The value of the worst week."""
        values = self.weekly(x) if what == "Cs" else [
            self.chain.chem(x, self.request.client, [b])[ELEMENTS.index(what)] for b in self.chain.buckets()]
        return max(values) if side == "max" else min(values)

    def _tighten(self, loose: Terms, what: str, side: str, g: int, x: np.ndarray, others=()) -> np.ndarray:
        """The plan with the tightest worst week, from a first plan x. A content is a ratio: the plan is solved
        around the value reached, until it stays still. others: rows to keep all along."""
        chain, i = self.chain, self.request.client
        push = np.zeros(chain.n)
        push[chain.spare] = -1.0
        for _ in range(8):
            value = self._reached(x, what, side)
            at = replace(loose, cs=value + CS_MARGIN) if what == "Cs" else _with(loose, what, side, value)
            rows = list(others)
            for w in chain.weeks:
                tight = term_rows(chain.cols, chain.net, chain.p, chain.hz, i, g, w, at)
                free = term_rows(chain.cols, chain.net, chain.p, chain.hz, i, g, w, loose)
                rows += [(np.append(on, chain.spare), np.append(v, 1.0), hi) for on, v, hi in _added(tight, free)]
            better = chain.solve(loose, g, self.kt, within=self.base, cost=push + 1e-7 * chain.cost, rows=rows)
            if better is None or _sign(side) * (value - self._reached(better, what, side)) < 1e-5:
                break
            x = better
        return x

    def changes(self, terms: Terms) -> list[Change]:
        """Each limit relaxed alone, then the quantity."""
        out, gap, net = [], self.chain.hz.gap[self.request.client], self.chain.net
        ranges = {"Cs": np.ptp([predict_cs(c, self.chain.p) for c in net.chem]), **dict(zip(ELEMENTS, np.ptp(net.chem, axis=0)))}
        for what, side, asked in _limits(terms):
            if not _rock_exists(self.chain.net, self.chain.p, _without(terms, what, side), gap):
                continue
            value = self.furthest(terms, what, side)
            if value is None:
                continue
            step = CS_STEP if what == "Cs" else STEPS.get(what, 0.01)
            value = value + CS_MARGIN if what == "Cs" else value
            value = _up(value, step) if side == "max" else _down(value, step)
            out.append(Change(what, side, asked, value, float(abs(value - asked) / ranges[what])))
        if _rock_exists(self.chain.net, self.chain.p, terms, gap):
            most, _ = self.most(terms)
            if most > EPS:
                asked, value = self.request.p2o5_t, _down(most * KT, 100 if most > 1 else 1)
                out.append(Change("quantity", "max", asked, value, (asked - value) / asked))
        return sorted(out, key=lambda c: c.size)

    def most(self, terms: Terms) -> tuple[float, np.ndarray | None]:
        """The largest quantity (kt of P2O5) the chain can deliver within the terms, and its plan."""
        chain, want = self.chain, np.zeros(self.chain.n)
        amount = chain.cols.amount[self.request.client]
        want[amount] = -1.0
        found = [x for g in SULFATE if (x := chain.solve(terms, g, None, within=self.base, cost=want)) is not None]
        best = max(found, key=lambda x: x[amount], default=None)
        return (0.0, None) if best is None else (float(best[amount]), best)

    def lacks(self, terms: Terms) -> list[Lack]:
        """Each capacity opened alone: the one that makes the request possible, and how much it lacks."""
        out = []
        for what in CAPACITIES:
            want = np.zeros(self.chain.n)
            want[self.chain.cols.extra[what]] = 1.0
            found = [x[self.chain.cols.extra[what]].sum() for g in SULFATE
                     if (x := self.chain.solve(terms, g, self.kt, within=self.base, cost=want, opened=[what])) is not None]
            if found and min(found) > EPS:
                out.append(Lack(CAPACITY_NAMES[what], float(min(found) * KT)))
        return sorted(out, key=lambda x: x.missing_t)

    def together(self, terms: Terms) -> Request | None:
        """No single change is enough: every limit and the quantity move together towards what the chain gives
        when nothing is asked, by the same part of the way, as little as possible."""
        free_terms = Terms(None, 0.0)
        most, _ = self.most(free_terms)
        if most <= EPS:
            return None
        kt = min(self.kt, most)
        free = self.best(free_terms, kt * (1 - 1e-6))
        if free is None:
            return None
        worst = {(what, side): self._reached(free[1], what, side) + (CS_MARGIN if what == "Cs" else 0.0)
                 for what, side, _ in _limits(terms)}

        def at(part: float) -> Request:
            new = {e: list(pair) for e, pair in self.request.limits.items()}
            cs = self.request.cs
            for (what, side), value in worst.items():
                if what == "Cs":
                    cs = _up(cs + part * max(value - cs, 0.0), CS_STEP)
                    continue
                n, step = (0, _down) if side == "min" else (1, _up)
                asked = new[what][n]
                moved = asked + part * (min(value - asked, 0.0) if side == "min" else max(value - asked, 0.0))
                new[what][n] = step(moved, STEPS.get(what, 0.01))
            amount = _down((self.kt + part * (kt - self.kt)) * KT, 1)
            return replace(self.request, cs=cs, limits=new, p2o5_t=amount if kt < self.kt else self.request.p2o5_t)

        def possible(r: Request) -> bool:
            return any(self.chain.solve(r.terms(), g, r.p2o5_t / KT, within=self.base) is not None for g in SULFATE)

        low, high = 0.0, 1.0
        if not possible(at(high)):
            return None
        for _ in range(6):
            middle = (low + high) / 2
            low, high = (low, middle) if possible(at(middle)) else (middle, high)
        return at(high)

    # ----- other rocks that keep the request -----
    def profiles(self, terms: Terms, plan: tuple, received: np.ndarray | None) -> dict[str, np.ndarray]:
        """None costs more than DEARER above the cheapest plan."""
        chain, net, (least, cheapest, g) = self.chain, self.chain.net, plan
        on = np.nonzero(chain.cost)[0]
        rows = [(on, chain.cost[on], least + DEARER * self.kt * chain.p["client.eta"])]
        little = 1e-4 * chain.cost
        washed = np.array([0.0 if k[0] == "direct" or k[2] == "bypass" else 1.0 for k in net.classes])
        wants = {"Lowest Cs": chain.client_cost(chain.acid[:, g], g), "Least washing": chain.client_cost(washed, g)}
        out = {}
        for name, value in wants.items():
            x = chain.solve(terms, g, self.kt, within=self.base, cost=1e3 * value + little, rows=rows)
            if x is not None:
                out[name] = x
        if received is not None:
            out["Closest to today's rock"] = self._closest(terms, g, cheapest, (net.chem - received) / received, rows)
        return out

    def _closest(self, terms: Terms, g: int, x: np.ndarray, apart: np.ndarray, rows: list) -> np.ndarray:
        """Least sum of the relative gaps to a rock, element by element. The sign of each gap is kept from one
        plan to the next, and turned when the gap has closed."""
        chain, turned = self.chain, set()
        sign = np.sign(self._gaps(x, apart))
        for _ in range(4):
            held = [(np.nonzero(v)[0], -v[np.nonzero(v)[0]], 0.0) for v in
                    (chain.client_cost(s * apart[:, e], g) for e, s in enumerate(sign) if s)]
            better = chain.solve(terms, g, self.kt, within=self.base, rows=[*rows, *held],
                                 cost=1e3 * chain.client_cost(apart @ sign, g) + 1e-4 * chain.cost)
            if better is None or np.abs(self._gaps(better, apart)).sum() > np.abs(self._gaps(x, apart)).sum() - 1e-6 and turned:
                break
            x = better
            closed = [e for e, gap in enumerate(self._gaps(x, apart)) if abs(gap) < 1e-6 and e not in turned]
            if not closed:
                break
            sign[closed] *= -1
            turned |= set(closed)
        return x

    def _gaps(self, x: np.ndarray, apart: np.ndarray) -> np.ndarray:
        return self.chain.ship(x, self.request.client, self.chain.buckets()).sum(axis=(1, 2)) @ apart


def _sign(side: str) -> float:
    return 1.0 if side == "max" else -1.0


def _limits(terms: Terms) -> list[tuple[str, str, float]]:
    out = [] if terms.cs is None else [("Cs", "max", terms.cs)]
    if terms.floor > 0:
        out.append(("P2O5", "min", terms.floor))
    for e, low, high in terms.limits:
        out += [(ELEMENTS[e], side, v) for side, v in (("min", low), ("max", high)) if v is not None]
    return out


def _with(terms: Terms, what: str, side: str, value: float | None) -> Terms:
    """The same terms with one limit changed, or taken away (None)."""
    if what == "Cs":
        return replace(terms, cs=value)
    if (what, side) == ("P2O5", "min"):
        return replace(terms, floor=value or 0.0)
    e, out, done = ELEMENTS.index(what), [], False
    for x, low, high in terms.limits:
        if x == e:
            low, high, done = (value, high, True) if side == "min" else (low, value, True)
        out.append((x, low, high))
    if not done:
        out.append((e, value, None) if side == "min" else (e, None, value))
    return replace(terms, limits=tuple(out))


def _without(terms: Terms, what: str, side: str) -> Terms:
    return _with(terms, what, side, None)


def _added(tight: list, free: list) -> list:
    """The rows of `tight` that are not in `free`."""
    return [a for a in tight if not any(len(a[0]) == len(b[0]) and np.array_equal(a[1], b[1]) for b in free)]


def _up(value: float, step: float) -> float:
    return float(round(np.ceil(value / step - 1e-6) * step, 6))


def _down(value: float, step: float) -> float:
    return float(round(np.floor(value / step + 1e-6) * step, 6))


def _frozen(now: Situation, params: Params, layout: Layout, gaps: dict, accepted: list[Delivery]) -> set[int]:
    """Accepted requests whose recipe still keeps their limits with the rock of today."""
    net, out = network_of(now, params), set()
    for n, d in enumerate(accepted):
        t = np.zeros(len(net.classes))
        for cls, _, _, kt in d.flows:
            t[net.classes.index(cls)] += kt
        chem, terms = t @ net.chem / t.sum(), d.request.terms()
        kept = chem[0] >= terms.floor - 1e-6 and all(
            (low is None or chem[e] >= low - 1e-6) and (high is None or chem[e] <= high + 1e-6)
            for e, low, high in terms.limits)
        if kept and predict_cs(chem, params) + gaps.get(d.request.client, 0.0) <= terms.cs:
            out.add(n)
    return out


def _prepare(run, today: int, request: Request, gaps: dict[str, float], accepted=()) -> tuple[_Chain, list[str]]:
    """The model of a question, and the accepted deliveries whose recipe cannot stay as it was."""
    wrong = problems(request, run.layout, today, list(accepted))
    if wrong:
        raise ValueError(" ".join(wrong))
    params, layout = run.beliefs[today], run.layout
    now = run.situations[today].by_client(layout)
    running = [d for d in accepted if d.request.days[1] >= now.day and d.request.client in now.jorf]
    frozen = _frozen(now, params, layout, gaps, running)
    chain = _Chain(now, params, layout, gaps, request, running, frozen)
    if chain.usual is None and frozen:  # a stop took away what a recipe needs: its limits and quantity stay
        frozen = set()
        chain = _Chain(now, params, layout, gaps, request, running, frozen)
    if chain.usual is None:
        raise ValueError("The chain cannot keep the deliveries already accepted. Cancel one, or ask for a later period.")
    return chain, [d.request.client for n, d in enumerate(running) if n not in frozen]


def answer(run, today: int, request: Request, gaps: dict[str, float], accepted=(), received=None) -> Answer:
    """The answer to a request sent on day `today` of a run, with what is known that evening.
    gaps: usual Cs gap of each client. accepted: deliveries already promised. received: the client's rock of today."""
    started = time.perf_counter()
    chain, moved = _prepare(run, today, request, gaps, accepted)
    params, q, terms, gap = chain.p, _Question(chain), request.terms(), chain.hz.gap[request.client]
    found = dict(request=request, gap=gap, moved=moved,
                 usual_cs=chain.everyone(q.base, [c.id for c in run.layout.clients]))
    exists = _rock_exists(chain.net, params, terms, gap)
    plan = q.best(terms, q.kt) if exists else None
    cheapest = q.lowest_cost_cs(terms, plan and plan[1])
    counter = deal = None
    if plan is not None:
        offer = chain.offer(plan[1], plan[2], request.cs)
        if cheapest is not None:
            other = chain.offer(*cheapest)
            rock, acid = offer.chain_usd - other.chain_usd, other.acid_usd - offer.acid_usd
            worth = params["coordinator.min_saving"] * offer.acid_p2o5_t
            if other.cs_limit > request.cs + CS_STEP / 2 and rock - acid >= worth:
                counter, deal = other, Deal(rock, acid, rock - acid)
        others = {name: chain.offer(x, plan[2], request.cs) for name, x in q.profiles(terms, plan, received).items()}
        return Answer(COUNTER if counter else YES, True, plan=offer, counter=counter, deal=deal, profiles=others,
                      seconds=time.perf_counter() - started, **found)
    changes = q.changes(terms)
    lacks = q.lacks(terms) if exists else []
    most = q.most(terms)[1] if exists and not lacks and any(c.what == "quantity" for c in changes) else None
    closest = _changed(request, changes[0]) if changes else q.together(terms)
    near = q.best(closest.terms(), closest.p2o5_t / KT) if closest else None
    if cheapest is not None and cheapest[2] > request.cs + CS_STEP / 2:
        counter = chain.offer(*cheapest)
    return Answer(
        NO, exists, changes=changes, lacks=lacks, full=[] if most is None else chain.full(most),
        closest=closest if near else None,
        closest_offer=chain.offer(near[1], near[2], closest.cs) if near else None, counter=counter,
        seconds=time.perf_counter() - started, **found)


def _changed(request: Request, change: Change) -> Request:
    if change.what == "quantity":
        return replace(request, p2o5_t=change.possible)
    if change.what == "Cs":
        return replace(request, cs=change.possible)
    low, high = request.limits[change.what]
    pair = [change.possible, high] if change.side == "min" else [low, change.possible]
    return replace(request, limits={**request.limits, change.what: pair})
