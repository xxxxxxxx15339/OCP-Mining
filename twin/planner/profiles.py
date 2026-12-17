"""Cs backward: from a demanded Cs to the rocks the chain can deliver to one client, and their cost.

For a fixed pair of sulfate classes the yearly plans form a convex set, so linear programs reach its
corners and mixtures of them fill the inside. Every profile is therefore a full plan that delivers
every tonne to every client.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from twin.constants import CS_MARGIN, ELEMENTS
from twin.params import Params
from twin.planner.network import Network, build_network, make_agents
from twin.planner.yearly import (
    Program,
    YearPlan,
    _evaluate,
    _sulfate_class,
    build_program,
    fixed_recipe_year,
    solve_net,
    sulfate_classes,
)

MODES = ("at most", "close to")
MGO_LOWER = (0.0, 0.6, 0.8 + 1e-6)  # so that each rock belongs to one sulfate class only
SLIGHTLY = 1e-6  # weight of the cost when it only separates plans that are equal otherwise
SAME = 1e-6


@dataclass(frozen=True)
class Profile:
    chem: np.ndarray  # rock delivered to the client, in ELEMENTS order
    cs: float  # its Cs, its usual gap included
    total: float  # $ per t of P2O5 in acid, whole chain, sulfuric acid included
    plan: YearPlan


@dataclass
class Backward:
    demand: float
    mode: str
    reachable: bool
    lowest: float | None  # lowest Cs the chain can give this client; None when nothing delivers
    profiles: list[Profile]  # cheapest first; only the nearest possible rock when not reachable
    today: Profile  # the fixed recipe
    best: Profile | None = None  # lowest total cost
    lowest_cs: Profile | None = None
    closest: Profile | None = None  # nearest to today's rock
    ranges: dict[str, tuple[float, float]] = field(default_factory=dict)  # element -> lowest, highest
    runnable: bool = False  # the demand still holds with the margin the daily run keeps under each limit
    blocked_by: str | None = None  # nothing delivers: "others" (their limits) or "chain" (its capacities)


def _profile(plan: YearPlan, client: str) -> Profile:
    return Profile(plan.profile[client], float(plan.cs[client]), float(plan.total), plan)


def _evaluated(program: Program, p: Params, ceilings: dict, x: np.ndarray, client: str) -> Profile:
    """The plan behind x, with the sulfate class its rocks really have: read from the rocks themselves,
    because a program may hold a rock exactly on the limit between two classes."""
    flows, ore = program.read(x)
    price = p["coordinator.acid_price"]
    rocks = _evaluate(program.net, p, flows, ore, dict.fromkeys(program.net.acid, 0), ceilings, price).profile
    g = {j: _sulfate_class(rocks[j][2]) for j in program.net.acid}
    return _profile(_evaluate(program.net, p, flows, ore, g, ceilings, price), client)


def _programs(net: Network, p: Params, low: float | None, ceilings: dict, client: str) -> list[Program]:
    """One program per pair of sulfate classes that can keep the client between low and its ceiling."""
    out = []
    for g in sulfate_classes(net, client):
        program = build_program(net, p, g, ceilings, None, p["coordinator.acid_price"], client)
        rows = [program.delivered(client, MGO_LOWER[g[client]] - net.chem[:, 2])]
        if low is not None:
            rows.append(program.delivered(client, low * p["client.eta"] * net.chem[:, 0] / 100) - program.acid_one)
        program = replace(program, A_ub=np.vstack([program.A_ub, *rows]), b_ub=np.append(program.b_ub, [0.0] * len(rows)))
        if program.solve(program.cost) is not None:
            out.append(program)
    return out


def _extreme(program: Program, client: str, element: int, sign: int, start: np.ndarray, scale: float) -> np.ndarray:
    """The plan with the highest (sign 1) or lowest (-1) content of one element in the client's rock.
    A content is a ratio, so the program is solved around a value v, moved until it stays still."""
    ones = np.ones(len(program.net.classes))
    content = lambda x: program.delivered(client, program.net.chem[:, element]) @ x / (program.delivered(client, ones) @ x)
    x = start
    for _ in range(12):
        v = content(x)
        gain = program.delivered(client, (program.net.chem[:, element] - v) / scale)
        found = program.solve(-sign * gain + SLIGHTLY * program.cost)
        if found is None:
            break
        x = found[1]
        if abs(content(x) - v) < SAME:
            break
    return x


def _points(programs: list[Program], client: str, today: np.ndarray, n: int, seed: int) -> list[tuple[Program, np.ndarray]]:
    rng = np.random.default_rng(seed)
    chem = programs[0].net.chem
    scale = chem.std(axis=0)
    corners: list[list[np.ndarray]] = []
    for program in programs:
        cheapest = program.solve(program.cost)[1]
        purest = program.solve(program.acid_one + 1e-7 * program.cost)
        corners.append([cheapest] + ([purest[1]] if purest else []) + [
            _extreme(program, client, i, sign, cheapest, scale[i]) for i in range(len(ELEMENTS)) for sign in (-1, 1)
        ])
    for k in range(n // 3):  # other corners: a random direction, followed more or less far against the cost
        program = programs[k % len(programs)]
        direction = rng.normal(size=len(ELEMENTS))
        pull = program.delivered(client, (chem - today) / scale @ direction)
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


def _nearest(net: Network, p: Params, client: str, others: dict, lowest: Profile, high: float) -> Profile:
    """The rock nearest to a demand the chain cannot meet: the lowest Cs, or the highest."""
    if lowest.cs > high:
        return lowest
    found = [(q, q.solve(1e-7 * q.cost - q.acid_one)) for q in _programs(net, p, None, others, client)]
    return max((_evaluated(q, p, others, f[1], client) for q, f in found if f is not None), key=lambda x: x.cs)


def backward(
    params: Params,
    client: str,
    demand: float,
    *,
    mode: str = "at most",
    tolerance: float = 0.005,
    others: dict[str, float] | None = None,
    n: int = 300,
    seed: int = 0,
    models: dict[str, str] | None = None,
) -> Backward:
    """The rocks the chain can deliver to this client at this Cs. `others`: the Cs limit of each other client,
    its usual one when not given."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    p = params.with_overrides({"coordinator.margin": 0.0})  # the demand itself, without the daily margin
    net = build_network(p, make_agents(p, models=models))
    others = {c.id: c.cs_limit for c in p.clients} | dict(others or {})
    others.pop(client)
    today = _profile(fixed_recipe_year(p), client)
    plan = solve_net(net, p, others, goal="cs", client=client)
    if plan is None:
        blocked_by = "chain" if solve_net(net, p, None, goal="cs", client=client) is None else "others"
        return Backward(demand, mode, False, None, [], today, blocked_by=blocked_by)
    lowest = _profile(plan, client)
    low, high = (None, demand) if mode == "at most" else (demand - tolerance, demand + tolerance)
    ceilings = others | {client: high}
    programs = _programs(net, p, low, ceilings, client)
    points = _points(programs, client, today.chem, n, seed) if programs else []
    found = [_evaluated(q, p, ceilings, x, client) for q, x in points]
    profiles = _distinct([x for x in found if (low is None or x.cs >= low - SAME) and x.cs <= high + SAME
                          and all(x.plan.cs[j] <= limit + SAME for j, limit in others.items())])
    if not profiles:
        return Backward(demand, mode, False, lowest.cs, [_nearest(net, p, client, others, lowest, high)], today)
    contents = np.array([x.chem for x in profiles])
    away = np.abs(contents - today.chem) @ (1 / today.chem)
    return Backward(
        demand, mode, True, lowest.cs, profiles, today,
        best=profiles[0],
        lowest_cs=min(profiles, key=lambda x: x.cs),
        closest=profiles[int(np.argmin(away))],
        ranges={e: (float(contents[:, i].min()), float(contents[:, i].max())) for i, e in enumerate(ELEMENTS)},
        runnable=solve_net(net, p, {j: limit - CS_MARGIN for j, limit in (others | {client: demand}).items()},
                           client=client) is not None,
    )
