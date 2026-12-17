"""The yearly coordinator: one steady-state year, no stocks, no delays."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog

from twin.chemistry import acid_coefficients, ceiling_on_formula
from twin.constants import ARCS, CORRIDORS, EXPORT, FAMILIES, MINES, PLANTS, SITE_NAMES
from twin.params import Params
from twin.planner.network import Network, build_network, plant_split

MT_Y = 365 / 1e6  # t/day to Mt/y
# OCP's formula uses S = 32 for MgO strictly below 0.6 and S = 35 up to 0.8. The solver's upper limits
# stay a little under both: an LP has no strict "<", and rounding can carry a rock held at 0.8 just past it.
MGO_UPPER = (0.6 - 1e-6, 0.8 - 1e-6, np.inf)
TOL = 1e-6
PLANT_NAMES = {"Daoui": "Daoui", "BeniAmir": "Beni Amir", "MEA": "MEA"}


@dataclass
class YearPlan:
    cs: dict[str, float]
    cs_all: float  # all acid clients, weighted by their P2O5
    rock_cost: float  # $ per t of P2O5 in acid (divide by client.demand)
    acid_cost: float
    total: float
    ore_mt: float
    product_mt: float
    rail_mt: float
    washed: dict[str, float]  # share of ore on "bypass", "LS", "LF", "direct"
    mines: dict[str, float]  # Mt/y
    plants: dict[str, float]
    profile: dict[str, np.ndarray]  # delivered chemistry per client
    flows: dict[tuple, float]  # (class, corridor, client) -> Mt/y
    limits: list[str]  # readable names of the limits reached
    ore: dict[tuple, float] = field(default_factory=dict)  # (mine, plant, family, route) -> Mt/y


def _coefs(net: Network, p: Params, g: dict[str, int], client: str) -> np.ndarray:
    """Acid in t per t of rock of each class, over 100: the price multiplies this."""
    a, b, h = acid_coefficients(p)
    phi, eta = p["client.phi"], p["client.eta"]
    cao, so4, p2o5 = net.chem[:, 1], net.chem[:, 3], net.chem[:, 0]
    return (
        phi * (a * cao - b * so4 + h[g[client]] * p2o5)
        + eta * (p["client.level"] + p.gap(client) - phi * p["client.reference"]) * p2o5
    ) / 100


def _sulfate_class(mgo: float) -> int:
    return 0 if mgo < 0.6 else 1 if mgo <= 0.8 else 2  # OCP's own rule


def _evaluate(
    net: Network,
    p: Params,
    flows: dict[tuple, float],
    ore: dict[tuple, float],
    g: dict[str, int],
    ceilings: dict[str, float] | None,
    price: float,
) -> YearPlan:
    index = {k: i for i, k in enumerate(net.classes)}
    tonnes = {j: np.zeros(len(net.classes)) for j in net.need}
    rail = 0.0
    for (cls, corridor, j), t in flows.items():
        tonnes[j][index[cls]] += t
        rail += t if corridor == "rail" else 0.0
    profile, p2o5, cs, acid = {}, {}, {}, 0.0
    for j in net.need:
        total = tonnes[j].sum()
        profile[j] = tonnes[j] @ net.chem / total if total > 0 else np.zeros(net.chem.shape[1])
        p2o5[j] = tonnes[j] @ net.chem[:, 0] / 100
    for j in net.acid:
        acid_j = tonnes[j] @ _coefs(net, p, g, j)
        acid += acid_j
        cs[j] = acid_j / (p["client.eta"] * p2o5[j]) if p2o5[j] > 0 else 0.0
    weight = {j: net.need[j] for j in net.acid}
    cs_all = sum(cs[j] * weight[j] for j in net.acid) / sum(weight.values())

    rock = sum(t * net.corridor_cost[(c, j)] for (_, c, j), t in flows.items())
    mines, plants, washed = {m: 0.0 for m in MINES}, {k: 0.0 for k in PLANTS}, {}
    for (mine, plant, family, route), t in ore.items():
        mines[mine] += t
        if plant != "direct":
            plants[plant] += t
            rock += t * (net.ore_cost[family] + net.route_cost[route])
        else:
            rock += t * net.ore_cost[family]
        washed[route] = washed.get(route, 0.0) + t
    ore_mt = sum(ore.values())
    demand = p["client.demand"]
    plan = YearPlan(
        cs=cs,
        cs_all=float(cs_all),
        rock_cost=rock / demand,
        acid_cost=price * acid / demand,
        total=(rock + price * acid) / demand,
        ore_mt=ore_mt,
        product_mt=sum(flows.values()),
        rail_mt=rail,
        washed={r: washed.get(r, 0.0) / ore_mt if ore_mt else 0.0 for r in ("bypass", "LS", "LF", "direct")},
        mines=mines,
        plants=plants,
        profile=profile,
        flows=dict(flows),
        limits=[],
        ore=dict(ore),
    )
    plan.limits = _limits(net, p, plan, ceilings)
    return plan


def _limits(net: Network, p: Params, plan: YearPlan, ceilings: dict[str, float] | None) -> list[str]:
    """Readable names of the limits the plan runs into."""
    out = []

    def at(value: float, limit: float) -> bool:
        return value >= limit - 1e-5 * max(limit, 1e-3) - TOL

    for m in MINES:
        cap = net.mine_capacity[m] * MT_Y
        if at(plan.mines[m], cap) and cap > 0:
            out.append(f"{SITE_NAMES[m]} mine at capacity")
        low = net.mine_min[m] * MT_Y
        if low > 0 and plan.mines[m] <= low + 1e-5 * low + TOL:
            out.append(f"{SITE_NAMES[m]} mine at its minimum rate")
        total = plan.mines[m]
        for i, f in enumerate(FAMILIES):
            share = sum(t for (mm, _, ff, _), t in plan.ore.items() if (mm, ff) == (m, f))
            for bound in (1 + net.tilt, 1 - net.tilt):
                if total > 0 and abs(share - bound * net.mixes[m][i] * total) < 1e-5 * total:
                    out.append(f"{SITE_NAMES[m]} mine at its limit on the family mix")
                    break
            else:
                continue
            break
    for plant in PLANTS:
        cap = net.plant_capacity[plant] * MT_Y
        if cap > 0 and at(plan.plants[plant], cap):
            out.append(f"{PLANT_NAMES[plant]} washing plant at capacity")
    for (m, plant), cap in net.link_capacity.items():
        used = sum(t for (mm, pp, _, _), t in plan.ore.items() if (mm, pp) == (m, plant))
        if cap > 0 and at(used, cap * MT_Y):
            out.append(f"{SITE_NAMES[m]} to {PLANT_NAMES[plant]} link at capacity")
    if net.dryer_capacity > 0 and at(plan.rail_mt, net.dryer_capacity * MT_Y):
        out.append("Dryers at capacity")
    pipe = sum(t for (_, c, _), t in plan.flows.items() if c == "pipeline")
    if net.pipeline_capacity > 0 and at(pipe, net.pipeline_capacity * MT_Y):
        out.append("Pipeline at capacity")
    export = sum(t for (_, _, j), t in plan.flows.items() if j == EXPORT)
    export_rail = sum(
        t for (_, c, j), t in plan.flows.items() if j == EXPORT and c == "rail"
    )
    if export > 0 and export_rail <= net.export_rail_min * export + 1e-5 * export:
        out.append("Export rail minimum")
    for j in net.need:
        if plan.profile[j][0] > 0 and plan.profile[j][0] <= net.floor[j] + 1e-5:
            out.append(f"{p.name(j)} P2O5 floor")
    for j in net.acid:
        if ceilings and ceilings.get(j) is not None and plan.cs[j] >= ceilings[j] - 5e-5:
            out.append(f"{p.name(j)} Cs ceiling")
    return out


@dataclass
class Program:
    """One year as a linear program, for a fixed sulfate class per acid client. Its variables are the
    Mt/y shipped (class index, corridor, client), then the Mt/y of ore fed (mine, plant, family, route)."""

    net: Network
    shipped: list[tuple]
    fed: list[tuple]
    cost: np.ndarray  # rock side and sulfuric acid, M$/y
    acid_one: np.ndarray  # acid of the client studied, proportional to its Cs: its P2O5 is fixed
    A_ub: np.ndarray
    b_ub: np.ndarray
    A_eq: np.ndarray
    b_eq: np.ndarray

    def delivered(self, client: str, values: np.ndarray) -> np.ndarray:
        """The row: sum over what this client receives of tonnes x the value of the class."""
        row = np.zeros(len(self.shipped) + len(self.fed))
        for col, (i, _, j) in enumerate(self.shipped):
            row[col] = values[i] if j == client else 0.0
        return row

    def solve(self, objective: np.ndarray, rows=()) -> tuple[float, np.ndarray] | None:
        """Lowest value of the objective and the tonnes that give it; `rows` are extra (row, upper limit)."""
        result = linprog(
            objective,
            A_ub=np.vstack([self.A_ub, *(r for r, _ in rows)]), b_ub=np.append(self.b_ub, [u for _, u in rows]),
            A_eq=self.A_eq, b_eq=self.b_eq,
            bounds=(0, None),
            method="highs",
            options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9},
        )
        if result.status != 0:
            return None
        return result.fun, np.where(result.x < 1e-9, 0.0, result.x)

    def read(self, x: np.ndarray) -> tuple[dict[tuple, float], dict[tuple, float]]:
        """The tonnes as flows (class, corridor, client) and ore (mine, plant, family, route)."""
        n = len(self.shipped)
        flows = {(self.net.classes[i], c, j): float(t) for (i, c, j), t in zip(self.shipped, x[:n]) if t > 0}
        return flows, {v: float(t) for v, t in zip(self.fed, x[n:]) if t > 0}


def build_program(
    net: Network,
    p: Params,
    g: dict[str, int],
    ceilings: dict[str, float] | None,
    allow,
    price: float,
    client: str,
) -> Program:
    """client: the one studied (see Program.acid_one)."""
    classes = net.classes
    allowed = [allow is None or bool(allow(k)) for k in classes]
    svars = []  # (class index, corridor, client)
    for i, k in enumerate(classes):
        if not allowed[i]:
            continue
        for c in CORRIDORS:
            if k[0] == "direct" and c != "rail":
                continue
            for j in net.need:
                if c == "rail" and j != EXPORT and not net.rail_to_acid:
                    continue
                svars.append((i, c, j))
    uvars = [  # (mine, plant, family, route); direct ore has plant and route "direct"
        (m, plant, f, r)
        for (m, plant) in ARCS
        for f in FAMILIES
        for r in ("bypass", "LS", "LF")
        if allowed[classes.index((plant, f, r))]
    ] + [
        (m, "direct", f, "direct")
        for m in MINES
        for f in FAMILIES
        if allowed[classes.index(("direct", m, f))]
    ]
    n_s, n = len(svars), len(svars) + len(uvars)
    col_u = {v: n_s + i for i, v in enumerate(uvars)}

    def row() -> np.ndarray:
        return np.zeros(n)

    def s_where(fn) -> np.ndarray:
        r = row()
        for col, (i, c, j) in enumerate(svars):
            r[col] = fn(i, c, j)
        return r

    def u_where(fn) -> np.ndarray:
        r = row()
        for v, col in col_u.items():
            r[col] = fn(v)
        return r

    a, b, h = acid_coefficients(p)
    eta = p["client.eta"]
    chem, ylds = net.chem, net.yields
    A_eq, b_eq, A_ub, b_ub = [], [], [], []

    # class balance: product shipped = yield x ore fed
    for i, k in enumerate(classes):
        if not allowed[i]:
            continue
        if k[0] == "direct":
            fed = lambda v, k=k: 1.0 if v[1] == "direct" and (v[0], v[2]) == (k[1], k[2]) else 0.0
        else:
            fed = lambda v, k=k: 1.0 if (v[1], v[2], v[3]) == k else 0.0
        r = s_where(lambda ii, c, j, i=i: 1.0 if ii == i else 0.0) - ylds[i] * u_where(fed)
        A_eq.append(r)
        b_eq.append(0.0)
    # demand
    for j in net.acid:
        A_eq.append(s_where(lambda i, c, jj, j=j: chem[i, 0] / 100 if jj == j else 0.0))
        b_eq.append(net.need[j] * MT_Y)
    A_eq.append(s_where(lambda i, c, j: 1.0 if j == EXPORT else 0.0))
    b_eq.append(net.need[EXPORT] * MT_Y)

    def mine_ore(m, f=None):
        return u_where(lambda v: 1.0 if v[0] == m and (f is None or v[2] == f) else 0.0)

    for m in MINES:
        A_ub.append(mine_ore(m)); b_ub.append(net.mine_capacity[m] * MT_Y)
        A_ub.append(-mine_ore(m)); b_ub.append(-net.mine_min[m] * MT_Y)
        for i, f in enumerate(FAMILIES):
            share = net.mixes[m][i]
            A_ub.append(mine_ore(m, f) - (1 + net.tilt) * share * mine_ore(m)); b_ub.append(0.0)
            A_ub.append((1 - net.tilt) * share * mine_ore(m) - mine_ore(m, f)); b_ub.append(0.0)
    for plant in PLANTS:
        A_ub.append(u_where(lambda v, plant=plant: 1.0 if v[1] == plant else 0.0))
        b_ub.append(net.plant_capacity[plant] * MT_Y)
    for (m, plant), cap in net.link_capacity.items():
        A_ub.append(u_where(lambda v, m=m, plant=plant: 1.0 if (v[0], v[1]) == (m, plant) else 0.0))
        b_ub.append(cap * MT_Y)
    A_ub.append(s_where(lambda i, c, j: 1.0 if c == "rail" else 0.0)); b_ub.append(net.dryer_capacity * MT_Y)
    A_ub.append(s_where(lambda i, c, j: 1.0 if c == "pipeline" else 0.0)); b_ub.append(net.pipeline_capacity * MT_Y)
    m_rail = net.export_rail_min
    A_ub.append(
        s_where(
            lambda i, c, j: (m_rail if c == "pipeline" else m_rail - 1.0) if j == EXPORT else 0.0
        )
    )
    b_ub.append(0.0)
    for j in net.need:
        A_ub.append(s_where(lambda i, c, jj, j=j: net.floor[j] - chem[i, 0] if jj == j else 0.0))
        b_ub.append(0.0)
    for j in net.acid:
        upper = MGO_UPPER[g[j]]
        if np.isfinite(upper):
            A_ub.append(s_where(lambda i, c, jj, j=j, u=upper: chem[i, 2] - u if jj == j else 0.0))
            b_ub.append(0.0)
        if ceilings and ceilings.get(j) is not None:
            target = ceiling_on_formula(ceilings[j] - p.gap(j), p, p["coordinator.margin"])
            A_ub.append(
                s_where(
                    lambda i, c, jj, j=j, t=target: (
                        a * chem[i, 1] - b * chem[i, 3] + (h[g[j]] - eta * t) * chem[i, 0]
                        if jj == j
                        else 0.0
                    )
                )
            )
            b_ub.append(0.0)

    cost = s_where(
        lambda i, c, j: _class_cost(net, i) + net.corridor_cost[(c, j)]
    )
    acid = {j: _coefs(net, p, g, j) for j in net.acid}
    acid_obj = s_where(lambda i, c, j: acid[j][i] if j != EXPORT else 0.0)
    return Program(
        net, svars, uvars, cost + price * acid_obj, s_where(lambda i, c, j: acid[client][i] if j == client else 0.0),
        np.array(A_ub), np.array(b_ub), np.array(A_eq), np.array(b_eq),
    )


def _class_cost(net: Network, i: int) -> float:
    """Ore and washing cost per tonne of product of class i."""
    k = net.classes[i]
    if k[0] == "direct":
        return net.ore_cost[k[2]]
    return (net.ore_cost[k[1]] + net.route_cost[k[2]]) / net.yields[i]


def sulfate_classes(net: Network, client: str):
    """Sulfate class of every acid client: the one studied, then the others together."""
    for one, others in itertools.product(range(3), repeat=2):
        yield dict.fromkeys(net.acid, others) | {client: one}


def solve_net(
    net: Network,
    p: Params,
    ceilings: dict[str, float] | None,
    *,
    goal: str = "cost",
    client: str | None = None,
    allow=None,
    acid_price: float | None = None,
    report_price: float | None = None,
) -> YearPlan | None:
    """client: the one studied, whose sulfate class is tried apart from the class of all the others."""
    client = client or net.acid[0]
    price = p["coordinator.acid_price"] if acid_price is None else acid_price
    best = None
    for g in sulfate_classes(net, client):
        program = build_program(net, p, g, ceilings, allow, price, client)
        found = program.solve(program.acid_one + 1e-7 * program.cost if goal == "cs" else program.cost)
        if found and (best is None or found[0] < best[0] - 1e-12):
            best = (*found, program, g)
    if best is None:
        return None
    _, x, program, g = best
    return _evaluate(net, p, *program.read(x), g, ceilings, price if report_price is None else report_price)


def solve_year(
    params: Params,
    ceilings: dict[str, float] | None,
    *,
    goal: str = "cost",
    client: str | None = None,
    allow=None,
    availability: dict[str, float] | None = None,
    acid_price: float | None = None,
) -> YearPlan | None:
    """goal "cost" or "cs" (lowest Cs for `client`). None when infeasible."""
    net = build_network(params, availability=availability)
    return solve_net(net, params, ceilings, goal=goal, client=client, allow=allow, acid_price=acid_price)


def fixed_recipe_year(params: Params) -> YearPlan:
    """The fixed recipe by arithmetic: no optimiser."""
    net = build_network(params)
    index = {k: i for i, k in enumerate(net.classes)}
    capacity = {m: net.mine_capacity[m] for m in MINES}
    total_cap = sum(capacity.values())
    plant_of = plant_split(net.plant_capacity, to_daoui=capacity["DA"], to_beni_amir=capacity["BA"])

    def recipe(washed: dict[str, float]):
        """Per tonne of ore: (class, mine, plant, family, route, ore weight) parts."""
        parts = []
        for m in MINES:
            for i, f in enumerate(FAMILIES):
                weight = capacity[m] / total_cap * net.mixes[m][i]
                for plant, share in plant_of[m].items():
                    for route, w in (("LS", washed.get(f, 0.0)), ("bypass", 1 - washed.get(f, 0.0))):
                        if w > 0:
                            parts.append(((plant, f, route), m, weight * share * w))
        return parts

    def product(parts):
        mass = sum(w * net.yields[index[k]] for k, _, w in parts)
        chem = sum(w * net.yields[index[k]] * net.chem[index[k]] for k, _, w in parts) / mass
        return chem, mass

    def solve_share(key: str, base: dict[str, float], target: float) -> dict[str, float]:
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            chem, _ = product(recipe({**base, key: mid}))
            lo, hi = (lo, mid) if chem[0] >= target else (mid, hi)
        return {**base, key: hi}

    acid_washed = solve_share("BT", {"TBT": 1.0}, net.floor[net.acid[0]])
    export_washed = solve_share("BTR", {"TBT": 1.0, "BT": 1.0}, net.floor[EXPORT])
    flows, ore = {}, {}
    for clients, washed in ((net.acid, acid_washed), ((EXPORT,), export_washed)):
        parts = recipe(washed)
        chem, per_ore = product(parts)
        if clients == (EXPORT,):
            rock = net.need[EXPORT] * MT_Y
        else:
            rock = sum(net.need[j] for j in clients) * MT_Y / (chem[0] / 100)
        fed = rock / per_ore
        for k, m, w in parts:
            key = (m, k[0], k[1], k[2])
            ore[key] = ore.get(key, 0.0) + fed * w
            share_out = fed * w * net.yields[index[k]]
            for j in clients:
                part = net.need[j] / sum(net.need[x] for x in clients)
                if j == EXPORT:
                    r = net.export_rail_min
                    flows[(k, "rail", j)] = flows.get((k, "rail", j), 0.0) + share_out * r
                    flows[(k, "pipeline", j)] = flows.get((k, "pipeline", j), 0.0) + share_out * (1 - r)
                else:
                    flows[(k, "pipeline", j)] = flows.get((k, "pipeline", j), 0.0) + share_out * part
    acid_chem, _ = product(recipe(acid_washed))
    g = dict.fromkeys(net.acid, _sulfate_class(acid_chem[2]))
    return _evaluate(net, params, flows, ore, g, None, params["coordinator.acid_price"])
