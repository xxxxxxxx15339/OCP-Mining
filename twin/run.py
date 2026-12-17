"""One run: the daily loop, scenario changes, plans, weekly Cs and alerts."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from twin.agents.client import Alert
from twin.chemistry import predict_cs
from twin.constants import FAMILIES, MINES
from twin.layout import Layout, default_layout
from twin.ledger import Ledger
from twin.lot import blend
from twin.params import Params, load
from twin.policies import POLICIES, Plan, Policy
from twin.scenarios import SCENARIOS, Change, Scenario
from twin.situation import Situation
from twin.world import ACID, World

WEEK = 7
ABOVE_TOLERANCE = 0.0005
RECENT_WEEKS = 4
NAMES = {
    "plant.Daoui": "Daoui washing plant",
    "plant.BeniAmir": "Beni Amir washing plant",
    "plant.MEA": "MEA washing plant",
    "mine.SC": "Sidi Chennane mine",
    "mine.BA": "Beni Amir mine",
    "mine.MEA": "MEA mine",
    "mine.DA": "Daoui mine",
    "transport.pipeline": "Pipeline",
    "transport.rail": "Rail",
    "drying": "Dryers",
}


@dataclass
class Run:
    scenario: str
    policy: str
    seed: int
    days: pd.DataFrame
    weeks: pd.DataFrame
    flows: pd.DataFrame
    states: list[dict] = field(repr=False)
    plans: list[Plan] = field(repr=False)
    ledger: Ledger = field(repr=False)
    params: Params = field(repr=False)  # defaults, the layout and the run's overrides
    layout: Layout = field(repr=False)
    opening: dict = field(repr=False)  # what the opening batches at Jorf and in transit are made of
    overrides: dict = field(repr=False)
    models: dict | None = field(repr=False)
    situations: list[Situation] = field(repr=False)  # the chain at the end of each day, for the next day's planner
    beliefs: list[Params] = field(repr=False)  # the planner's parameters at the end of each day

    def summary(self) -> dict:
        fed = sum(pl["t"] for s in self.states for pl in s["plants"].values())
        washed = sum(
            pl["routes"]["LS"] + pl["routes"]["LF"] for s in self.states for pl in s["plants"].values()
        )
        acid_p2o5 = self.days.acid_p2o5_t.sum()
        return {
            "total_cost_t": float(self.days.cost_usd.sum() / acid_p2o5) if acid_p2o5 > 0 else float("nan"),
            "cs_mean": float(self.weeks.cs.mean()) if len(self.weeks) else float("nan"),
            "weeks_above": int(self.weeks.above.sum()) if len(self.weeks) else 0,
            "missing_t": float(self.days.missing_p2o5_t.sum()),
            "washed_share": float(washed / fed) if fed > 0 else 0.0,
            "acid_t": float(self.days.acid_t.sum()),
        }


class _Loop:
    """State of one run that is not the world: the planner's parameters, alerts, pending work."""

    def __init__(self, scenario: Scenario, world: World, planner: Params, ceiling_changes):
        self.scenario, self.world, self.planner = scenario, world, planner
        self.ceiling_changes = [c for c in ceiling_changes if c[0] > 0]
        self.alerts = {
            j: Alert(planner["client.noise"], planner["client.noise_persistence"]) for j in ACID
        }
        self.corrections: dict[int, list[str]] = {}  # day -> clients whose alarm is due
        self.corrected = False  # a correction was made at the end of yesterday
        self.week_rows: list[dict] = []

    def apply_changes(self, day: int) -> list[str]:
        """Apply what changes today; return the reasons the planner is told about."""
        world, reasons = self.world, []
        outages = [c for c in self.scenario.changes if c.kind == "outage"]
        touched = set()
        for change in self.scenario.changes:
            if change.day == day:
                reasons += self._start(change)
                touched.add(change.target)
            if change.kind == "outage" and change.until is not None and change.until + 1 == day:
                touched.add(change.target)
                reasons.append("outage")
        for target in touched & {c.target for c in outages}:
            # Overlapping outages: the most severe one still running sets the availability.
            running = [(c.value, c.until) for c in outages if c.target == target and c.day <= day
                       and (c.until is None or day <= c.until)]
            if running:
                world.availability[target] = min(value for value, _ in running)
                world.outages[target] = running
            elif world.availability.pop(target, None) is not None:
                world.outages.pop(target, None)
                world.ledger.event(day, "coordinator", "outage", f"{NAMES.get(target, target)} back in service")
        for when, client, ceiling in self.ceiling_changes:
            if when == day:
                world.ceilings[client] = ceiling
                reasons.append("ceiling")
        if self.corrected:
            self.corrected = False
            reasons.append("correction")
        return reasons

    def _start(self, change: Change) -> list[str]:
        world, day = self.world, change.day
        if change.until is not None and change.kind != "outage":
            raise ValueError(f"'until' is only used for outages, not {change.kind}")
        if change.kind == "outage":
            world.availability[change.target] = change.value
            end = f" until day {change.until}" if change.until is not None else ""
            name = NAMES.get(change.target, change.target)
            world.ledger.event(day, "coordinator", "outage", f"{name} at {change.value:.0%} of capacity{end}")
            return ["outage"]
        if change.kind == "price":
            self._both({"coordinator.acid_price": change.value})
            return ["price"]
        if change.kind == "demand":
            for key in ("client.demand", "client.export"):
                world.set_params(world.params.with_overrides({key: world.params[key] * change.value}))
                self.planner = self.planner.with_overrides({key: self.planner[key] * change.value})
            return ["demand"]
        if change.kind == "ceiling":
            for j in ACID if change.target == "" else (change.target,):
                world.ceilings[j] = change.value
            return ["ceiling"]
        if change.kind == "hidden":  # the world only: the planner is never told
            world.set_params(world.params.with_overrides({change.target: world.params[change.target] + change.value}))
            return []
        if change.kind == "reach":
            ext = world.agents["extraction"]
            if change.target.startswith("mine."):
                pairs = [(change.target.removeprefix("mine."), f) for f in FAMILIES]
            else:
                pairs = [(m, change.target) for m in MINES]
            for m, f in pairs:
                world.reach[(m, f)] = change.value * ext.capacity(m) * world.params.mixes[m][FAMILIES.index(f)]
                world.no_refill.add((m, f))
            return []
        raise ValueError(f"unknown change kind {change.kind}")

    def _both(self, values: dict[str, float]) -> None:
        self.world.set_params(self.world.params.with_overrides(values))
        self.planner = self.planner.with_overrides(values)

    def _correct(self, day: int, clients: list[str]) -> None:
        # One level is shared by A and B: alarms due the same day move it once, by their mean.
        delta = float(np.mean([self.alerts[j].correction() for j in clients]))
        table = self.planner.table
        old = self.planner["client.level"]
        new = float(np.clip(old + delta, table.at["client.level", "min"], table.at["client.level", "max"]))
        self.planner = self.planner.with_overrides({"client.level": new})
        for alert in self.alerts.values():  # their misses were measured against the old level
            alert.rebase(new - old)
        self.corrected = True
        self.world.ledger.event(
            day, "client", "correction",
            f"Planner's Cs level moved from {old:.3f} to {new:.3f} after the alert for {', '.join(clients)}",
        )

    def close_week(self, day: int) -> None:
        world, week = self.world, day // WEEK
        for j in ACID:
            chem, tonnes, _ = blend(world.shipped_week[j])
            row = {"week": week, "client": j}
            if tonnes > 0:
                cs = predict_cs(chem, world.params)
                predicted = predict_cs(chem, self.planner)
                measured = world.agents["client"].measure(week, j, cs)
                ratio = chem[1] / chem[0]
            else:
                cs = predicted = measured = ratio = float("nan")
                chem = np.full(7, np.nan)
            ceiling = world.ceilings[j]
            alarm = self.alerts[j].update(measured, predicted)
            row |= {
                "cs": float(cs), "ceiling": float(ceiling),
                "above": bool(tonnes > 0 and cs > ceiling + ABOVE_TOLERANCE),
                "predicted": float(predicted), "measured": float(measured), "alarm": bool(alarm),
                "P2O5": float(chem[0]), "CaO": float(chem[1]), "MgO": float(chem[2]), "SO4": float(chem[3]),
                "ratio": float(ratio),
            }
            self.week_rows.append(row)
            if alarm:
                recent = [
                    r for r in self.week_rows if r["client"] == j and not np.isnan(r["measured"])
                ][-RECENT_WEEKS:]
                text = world.agents["investigator"].report(day, j, world.ledger, recent)
                world.ledger.event(day, "client", "alert", text, client=j)
                self.corrections.setdefault(day + WEEK, []).append(j)
        # Due corrections come after this week's results, so they include the week after the alarm.
        if day in self.corrections:
            self._correct(day, self.corrections.pop(day))


def simulate(
    scenario: str | Scenario = "normal",
    policy: str | Policy = "Fixed recipe",
    days: int = 90,
    seed: int = 0,
    overrides: dict | None = None,
    ceiling_changes=(),
    models: dict | None = None,
    on_day=None,
    layout: Layout | None = None,
    drift=None,
) -> Run:
    """policy: a name from POLICIES or a Policy object.
    ceiling_changes: ((day, client, ceiling), ...); day 0 entries replace the starting ceiling.
    layout: sources, lines, tanks and clients; None is the starting one, which changes no parameter.
    drift: the ore's slow drift day by day, instead of a random one (twin/history.py)."""
    sc = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    layout = layout or default_layout()
    base = layout.apply(load()).with_overrides(overrides or {})
    ceilings = {j: sc.start_ceiling(base) for j in ACID}
    for day, client, ceiling in ceiling_changes:
        if day == 0:
            ceilings[client] = ceiling
    world = World(base.with_overrides(sc.world), seed, models, ceilings)
    if drift is not None:
        world.agents["deposit"].path = drift
    loop = _Loop(sc, world, base.with_overrides(sc.planner), ceiling_changes)
    chosen: Policy = policy if isinstance(policy, Policy) else POLICIES[policy]()
    replan = round(loop.planner["coordinator.replan_days"])
    plans: list[Plan] = []
    states: list[dict] = []
    situations, beliefs = [], []
    for day in range(days):
        reasons = loop.apply_changes(day)
        if day == 0 or reasons or chosen.daily or day - plans[-1].day >= replan:
            reason = reasons[0] if reasons else "planning day"
            plans.append(chosen.plan(world, loop.planner, reason))
            if not (chosen.daily and reason == "planning day"):
                world.ledger.event(day, "coordinator", "plan", f"{chosen.name}: new plan ({reason}), {plans[-1].status}")
            replan = round(loop.planner["coordinator.replan_days"])
        plan = plans[-1]
        orders = plan.orders[min(day - plan.day, len(plan.orders) - 1)]
        states.append(world.run_day(orders))
        if (day + 1) % WEEK == 0:
            loop.close_week(day)
        situations.append(Situation.of(world, live=False))
        beliefs.append(loop.planner)
        if on_day is not None:
            on_day(day, days)
    flows = [
        {"day": s["day"], "src": src, "dst": dst, "tonnes": v["t"], "P2O5": v["P2O5"], "ratio": v["ratio"]}
        for s in states
        for (src, dst), v in s["links"].items()
    ]
    week_columns = ["week", "client", "cs", "ceiling", "above", "predicted", "measured", "alarm",
                    "P2O5", "CaO", "MgO", "SO4", "ratio"]
    return Run(
        scenario=sc.key,
        policy=chosen.name,
        seed=seed,
        days=pd.DataFrame([{"day": s["day"], **s["totals"]} for s in states]),
        weeks=pd.DataFrame(loop.week_rows, columns=week_columns),
        flows=pd.DataFrame(flows, columns=["day", "src", "dst", "tonnes", "P2O5", "ratio"]),
        states=states,
        plans=plans,
        ledger=world.ledger,
        params=base,
        layout=layout,
        opening=world.opening,
        overrides=dict(overrides or {}),
        models=models,
        situations=situations,
        beliefs=beliefs,
    )
