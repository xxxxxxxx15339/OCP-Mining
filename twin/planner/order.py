"""A client's order: the plan that meets its ceiling, or a counter-offer."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from twin.chemistry import cs_formula, max_ratio
from twin.constants import CS_MARGIN
from twin.params import Params
from twin.planner.network import Network, build_network, make_agents
from twin.planner.yearly import YearPlan, fixed_recipe_year, solve_net

PHIS = (0.25, 0.42, 1.0)
RELAXATIONS = (  # what the "blocking" test relaxes, one group at a time
    ("Rock P2O5 floors", lambda n: replace(n, floor={j: 0.0 for j in n.floor})),
    (
        "Washing plant capacities",
        lambda n: replace(n, plant_capacity={k: v * 1e3 for k, v in n.plant_capacity.items()}),
    ),
    ("Limits on each mine's family mix", lambda n: replace(n, tilt=1e3)),
    ("Dryer capacity", lambda n: replace(n, dryer_capacity=n.dryer_capacity * 1e3)),
)


@dataclass
class OrderAnswer:
    status: str  # "meets ceiling" | "cannot deliver"
    ceiling: float
    needs_ratio: float  # highest CaO/P2O5 that stays under the ceiling
    plan: YearPlan | None
    counter: YearPlan | None
    counter_ceiling: float | None  # one step up, or the lowest Cs that delivers every tonne
    proposed_ceiling: float | None  # the ceiling to propose: room for the coordinator's margin above the lowest
    saving_t: float  # $ per t of P2O5, counter-offer against plan; 0 when there is no plan
    saving_year: float  # $ per year
    extra_acid_t: float  # extra acid the client uses, t per year
    blocking: list[str]
    alternatives: list[dict]  # {"name", "cs", "total", "note"}
    other_response: dict[float, float]  # phi -> Cs of client A under the same plan


def _blocking(net: Network, p: Params, ceilings: dict[str, float]) -> list[str]:
    names = [
        name
        for name, relax in RELAXATIONS
        if solve_net(relax(net), p, ceilings) is not None
    ]
    return names or ["washing cannot go further with the current table"]


def _alternative(name: str, plan: YearPlan | None, ceiling: float, none_note: str) -> dict:
    if plan is None:
        return {"name": name, "cs": None, "total": None, "note": none_note}
    cs = float(plan.cs["A"])
    note = "Meets the ceiling" if cs <= ceiling + 1e-6 else f"Client A would be at {cs:.3f}, above the ceiling"
    return {"name": name, "cs": cs, "total": float(plan.total), "note": note}


def _alternatives(net, p, ceilings, others, ceiling, fixed) -> list[dict]:
    def with_fallback(**kwargs) -> YearPlan | None:
        return solve_net(net, p, ceilings, **kwargs) or solve_net(net, p, {"B": others}, **kwargs)

    no_wash = lambda k: k[0] == "direct" or k[2] == "bypass"
    lowest = solve_net(net, p, {"B": others}, goal="cs_A")
    return [
        _alternative("No washing", with_fallback(allow=no_wash), ceiling, "The P2O5 floors cannot be met without washing"),
        _alternative("Lowest possible Cs", lowest, ceiling, "Nothing delivers every tonne"),
        _alternative("Fixed recipe", fixed, ceiling, ""),
        _alternative(
            "Cheapest rock, ignoring acid",
            with_fallback(acid_price=0.0, report_price=p["coordinator.acid_price"]),
            ceiling,
            "Nothing delivers every tonne",
        ),
    ]


def other_response(plan: YearPlan | None, p: Params) -> dict[float, float]:
    if plan is None:
        return {}
    formula = cs_formula(plan.profile["A"], p)
    return {phi: p["client.level"] + phi * (formula - p["client.reference"]) for phi in PHIS}


def answer(
    params: Params, ceiling: float, others: float = 3.12, models: dict[str, str] | None = None
) -> OrderAnswer:
    """models: agent models chosen on the Components page, as in simulate()."""
    net = build_network(params, make_agents(params, models=models))
    ceilings = {"A": ceiling, "B": others}
    step, min_saving = params["coordinator.counter_step"], params["coordinator.min_saving"]
    plan = solve_net(net, params, ceilings)
    counter = counter_ceiling = proposed_ceiling = None
    saving_t = saving_year = extra_acid = 0.0
    blocking: list[str] = []
    relaxed = solve_net(net, params, {"A": ceiling + step, "B": others})
    if plan is not None:
        if relaxed is not None and plan.total - relaxed.total >= min_saving:
            counter, counter_ceiling = relaxed, ceiling + step
            saving_t = plan.total - relaxed.total
            saving_year = saving_t * params["client.demand"] * 1e6
            acid_p2o5_a = params["client.demand"] * 1e6 * params["client.share_A"]
            extra_acid = max(relaxed.cs["A"] - plan.cs["A"], 0.0) * acid_p2o5_a
    else:
        if relaxed is not None:
            counter, counter_ceiling = relaxed, ceiling + step
        else:
            counter = solve_net(net, params, {"B": others}, goal="cs_A")
            counter_ceiling = float(counter.cs["A"]) if counter else None
            if counter_ceiling is not None:
                # The lowest Cs leaves no room: the coordinator plans CS_MARGIN below the ceiling.
                proposed_ceiling = math.ceil(round((counter_ceiling + CS_MARGIN) * 100, 6)) / 100
        blocking = _blocking(net, params, ceilings)
    shown = plan or counter
    return OrderAnswer(
        status="meets ceiling" if plan is not None else "cannot deliver",
        ceiling=ceiling,
        needs_ratio=max_ratio(ceiling, params),
        plan=plan,
        counter=counter,
        counter_ceiling=counter_ceiling,
        proposed_ceiling=proposed_ceiling if proposed_ceiling is not None else counter_ceiling,
        saving_t=saving_t,
        saving_year=saving_year,
        extra_acid_t=extra_acid,
        blocking=blocking,
        alternatives=_alternatives(net, params, ceilings, others, ceiling, fixed_recipe_year(params)),
        other_response=other_response(shown, params),
    )
