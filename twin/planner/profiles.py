"""Cs backward: from a demanded Cs to the rocks the chain can deliver to client A, and their cost.

For a fixed pair of sulfate classes the yearly plans form a convex set, so linear programs reach its
corners and mixtures of them fill the inside. Every profile is therefore a full plan that delivers
every tonne to every client.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace

import numpy as np

from twin.constants import CS_MARGIN, ELEMENTS
from twin.params import Params
from twin.planner.network import Network, build_network, make_agents
from twin.planner.yearly import (
    ACID_CLIENTS,
    Program,
    YearPlan,
    _evaluate,
    _sulfate_class,
    build_program,
    fixed_recipe_year,
    solve_net,
)

MODES = ("at most", "close to")
MGO_LOWER = (0.0, 0.6, 0.8 + 1e-6)  # so that each rock belongs to one sulfate class only
SLIGHTLY = 1e-6  # weight of the cost when it only separates plans that are equal otherwise
SAME = 1e-6


@dataclass(frozen=True)
class Profile:
    chem: np.ndarray  # rock delivered to client A, in ELEMENTS order
    cs: float  # predicted Cs of client A
    total: float  # $ per t of P2O5 in acid, whole chain, sulfuric acid included
    plan: YearPlan


@dataclass
class Backward:
    demand: float
    mode: str
    reachable: bool
    lowest: float | None  # lowest Cs the chain can give client A; None when nothing delivers
    profiles: list[Profile]  # cheapest first; only the nearest possible rock when not reachable
    today: Profile  # the fixed recipe
    best: Profile | None = None  # lowest total cost
    lowest_cs: Profile | None = None
    closest: Profile | None = None  # nearest to today's rock
    ranges: dict[str, tuple[float, float]] = field(default_factory=dict)  # element -> lowest, highest
    runnable: bool = False  # the demand still holds with the margin the daily run keeps under each limit
    blocked_by: str | None = None  # nothing delivers: "others" (their limit) or "chain" (its capacities)


def _profile(plan: YearPlan) -> Profile:
    return Profile(plan.profile["A"], float(plan.cs["A"]), float(plan.total), plan)


def _evaluated(program: Program, p: Params, ceilings: dict, x: np.ndarray) -> Profile:
    """The plan behind x, with the sulfate class its rocks really have: read from the rocks themselves,
    because a program may hold a rock exactly on the limit between two classes."""
    flows, ore = program.read(x)
    price = p["coordinator.acid_price"]
    rocks = _evaluate(program.net, p, flows, ore, dict.fromkeys(ACID_CLIENTS, 0), ceilings, price).profile
    g = {j: _sulfate_class(rocks[j][2]) for j in ACID_CLIENTS}
    return _profile(_evaluate(program.net, p, flows, ore, g, ceilings, price))


def _programs(net: Network, p: Params, low: float | None, ceilings: dict) -> list[Program]:
    """One program per pair of sulfate classes that can keep client A between low and its ceiling."""
    out = []
    for combo in itertools.product(range(3), repeat=2):
        g = dict(zip(ACID_CLIENTS, combo))
        program = build_program(net, p, g, ceilings, None, p["coordinator.acid_price"])
        rows = [program.delivered("A", MGO_LOWER[g["A"]] - net.chem[:, 2])]
        if low is not None:
            rows.append(program.delivered("A", low * p["client.eta"] * net.chem[:, 0] / 100) - program.acid_a)
        program = replace(program, A_ub=np.vstack([program.A_ub, *rows]), b_ub=np.append(program.b_ub, [0.0] * len(rows)))
        if program.solve(program.cost) is not None:
            out.append(program)
    return out


def _extreme(program: Program, element: int, sign: int, start: np.ndarray, scale: float) -> np.ndarray:
    """The plan with the highest (sign 1) or lowest (-1) content of one element in client A's rock.
    A content is a ratio, so the program is solved around a value v, moved until it stays still."""
    ones = np.ones(len(program.net.classes))
    content = lambda x: program.delivered("A", program.net.chem[:, element]) @ x / (program.delivered("A", ones) @ x)
    x = start
    for _ in range(12):
        v = content(x)
        gain = program.delivered("A", (program.net.chem[:, element] - v) / scale)
        found = program.solve(-sign * gain + SLIGHTLY * program.cost)
        if found is None:
            break
        x = found[1]
        if abs(content(x) - v) < SAME:
            break
    return x


def _points(programs: list[Program], today: np.ndarray, n: int, seed: int) -> list[tuple[Program, np.ndarray]]:
    rng = np.random.default_rng(seed)
    chem = programs[0].net.chem
    scale = chem.std(axis=0)
    corners: list[list[np.ndarray]] = []
    for program in programs:
        cheapest = program.solve(program.cost)[1]
        purest = program.solve(program.acid_a + 1e-7 * program.cost)
        corners.append([cheapest] + ([purest[1]] if purest else []) + [
            _extreme(program, i, sign, cheapest, scale[i]) for i in range(len(ELEMENTS)) for sign in (-1, 1)
        ])
    for k in range(n // 3):  # other corners: a random direction, followed more or less far against the cost
        program = programs[k % len(programs)]
        direction = rng.normal(size=len(ELEMENTS))
        pull = program.delivered("A", (chem - today) / scale @ direction)
        found = program.solve(program.cost - 10 ** rng.uniform(0, 3) * pull)
        if found is not None:
            corners[k % len(programs)].append(found[1])
    points = [(program, x) for program, xs in zip(programs, corners) for x in xs]
    while len(points) < n:  # the inside: mixtures of plans of the same program
        k = int(rng.integers(len(programs)))
        picked = rng.choice(len(corners[k]), size=int(rng.integers(2, 5)), replace=False)
        points.append((programs[k], rng.dirichlet(np.ones(len(picked))) @ np.array(corners[k])[picked]))
    return points


def _distinct(profiles: list[Profile]) -> list[Profile]:
    """Cheapest first, one per chemistry."""
    kept: dict[tuple, Profile] = {}
    for profile in sorted(profiles, key=lambda x: x.total):
        kept.setdefault(tuple(np.round(profile.chem, 6)), profile)
    return list(kept.values())


def _nearest(net: Network, p: Params, others: float, lowest: Profile, high: float) -> Profile:
    """The rock nearest to a demand the chain cannot meet: the lowest Cs, or the highest."""
    if lowest.cs > high:
        return lowest
    ceilings = {"B": others}
    found = [(q, q.solve(1e-7 * q.cost - q.acid_a)) for q in _programs(net, p, None, ceilings)]
    return max((_evaluated(q, p, ceilings, f[1]) for q, f in found if f is not None), key=lambda x: x.cs)


def backward(
    params: Params,
    demand: float,
    *,
    mode: str = "at most",
    tolerance: float = 0.005,
    others: float = 3.12,
    n: int = 300,
    seed: int = 0,
    models: dict[str, str] | None = None,
) -> Backward:
    """The rocks the chain can deliver to client A at this Cs. `others`: the other clients' ceiling."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    p = params.with_overrides({"coordinator.margin": 0.0})  # the demand itself, without the daily margin
    net = build_network(p, make_agents(p, models=models))
    today = _profile(fixed_recipe_year(p))
    plan = solve_net(net, p, {"B": others}, goal="cs_A")
    if plan is None:
        blocked_by = "chain" if solve_net(net, p, None, goal="cs_A") is None else "others"
        return Backward(demand, mode, False, None, [], today, blocked_by=blocked_by)
    lowest = _profile(plan)
    low, high = (None, demand) if mode == "at most" else (demand - tolerance, demand + tolerance)
    ceilings = {"A": high, "B": others}
    programs = _programs(net, p, low, ceilings)
    found = [_evaluated(q, p, ceilings, x) for q, x in _points(programs, today.chem, n, seed)] if programs else []
    profiles = _distinct([x for x in found if (low is None or x.cs >= low - SAME) and x.cs <= high + SAME
                          and x.plan.cs["B"] <= others + SAME])
    if not profiles:
        return Backward(demand, mode, False, lowest.cs, [_nearest(net, p, others, lowest, high)], today)
    contents = np.array([x.chem for x in profiles])
    away = np.abs(contents - today.chem) @ (1 / today.chem)
    return Backward(
        demand, mode, True, lowest.cs, profiles, today,
        best=profiles[0],
        lowest_cs=min(profiles, key=lambda x: x.cs),
        closest=profiles[int(np.argmin(away))],
        ranges={e: (float(contents[:, i].min()), float(contents[:, i].max())) for i, e in enumerate(ELEMENTS)},
        runnable=solve_net(net, p, {"A": demand - CS_MARGIN, "B": others - CS_MARGIN}) is not None,
    )
