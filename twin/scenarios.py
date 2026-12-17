"""The test scenarios: data only. Outages start on day 14."""

from __future__ import annotations

from dataclasses import dataclass, field

KINDS = ("outage", "price", "ceiling", "demand", "hidden", "reach")


@dataclass(frozen=True)
class Change:
    day: int
    kind: str  # one of KINDS
    target: str  # availability key, parameter id, client ("" = A and B) or family
    value: float
    until: int | None = None  # last day of an outage


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    shows: str
    ceiling: float | None = None  # None: the parameter client.ceiling
    changes: tuple[Change, ...] = ()
    world: dict = field(default_factory=dict)  # parameters only the world gets
    planner: dict = field(default_factory=dict)  # parameters only the planner gets

    def start_ceiling(self, params) -> float:
        """The scenario's own ceiling, else the parameter client.ceiling."""
        return self.ceiling if self.ceiling is not None else params["client.ceiling"]


SCENARIOS: dict[str, Scenario] = {
    s.key: s
    for s in (
        Scenario("normal", "Normal operation", "Reference"),
        Scenario(
            "mea_stop",
            "MEA plant stopped 7 days",
            "Sidi Chennane and the Beni Amir plant take over",
            changes=(Change(14, "outage", "plant.MEA", 0.0, until=20),),
        ),
        Scenario(
            "pipe_2",
            "Pipeline stopped 2 days",
            "Jorf stocks absorb the stop, a few tonnes missing at most, then refill within days",
            changes=(Change(14, "outage", "transport.pipeline", 0.0, until=15),),
        ),
        Scenario(
            "pipe_5",
            "Pipeline stopped 5 days",
            "Rail takes what it can; a few thousand tonnes of P2O5 go missing",
            changes=(Change(14, "outage", "transport.pipeline", 0.0, until=18),),
        ),
        Scenario(
            "tighter",
            "Ceiling drops from 3.12 to 3.06",
            "Washing rises sharply, then a counter-offer",
            ceiling=3.12,
            changes=(Change(14, "ceiling", "", 3.06),),
        ),
        Scenario(
            "acid",
            "Sulfuric acid jumps to $360",
            "Cs falls by itself, from 3.120 to 3.085",
            ceiling=3.12,
            changes=(Change(14, "price", "coordinator.acid_price", 360.0),),
        ),
        Scenario(
            "demand",
            "Demand +15%",
            "Still feasible at almost the same cost per tonne",
            changes=(Change(14, "demand", "", 1.15),),
        ),
        Scenario(
            "rich_ore",
            "Rich ore running out",
            "Washing rises as the rich families run out; every tonne is still delivered. "
            "Protecting future orders is not built",
            changes=(
                Change(0, "reach", "THT", 20.0),
                Change(0, "reach", "HTN-HTM", 20.0),
            ),
        ),
        Scenario(
            "daoui_ends",
            "The Daoui mine runs out of ore",
            "The ore of the Daoui mine is gone after about 25 days; the other mines and the Daoui plant take over, the coordinators still deliver every tonne at about the same cost, while the fixed recipe keeps asking for ore that is gone and leaves about 8,000 t missing",
            changes=(Change(0, "reach", "mine.DA", 20.0),),
        ),
        Scenario(
            "weak_plants",
            "Plants respond less than believed",
            "Cs runs above the ceiling until the alert corrects the planner. Needs 90 days: the alert comes "
            "between day 6 and day 76 (seeds 0 to 2); after the correction tonnes can go missing",
            world={"client.phi": 0.25},
            planner={"client.phi": 0.42},
        ),
        Scenario(
            "weak_washing",
            "Washing works 30% less well",
            "The planner overrates washing: a few weeks go above the ceiling and the cost rises",
            world={"washing.gain_scale": 0.7},
            planner={"washing.gain_scale": 1.0},
        ),
        Scenario(
            "water",
            "Hidden water change adds 0.03 to Cs",
            "Needs 90 days: the alert fires on day 34, the planner corrects a week later (made-up effect)",
            changes=(Change(28, "hidden", "client.hidden", 0.03),),
        ),
    )
}
