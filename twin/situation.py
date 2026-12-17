"""What a planner may know of the chain on one morning: stocks and their chemistry, what travels, the ore in
reach, the stops and the limits in force. Plain numbers, so that any past day of a run can be planned again."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from twin.layout import Layout

WEEK = 7
Held = tuple[float, np.ndarray | None]  # t, chemistry


@dataclass(frozen=True, eq=False)
class Situation:
    day: int  # the day about to start
    raw: dict[tuple[str, str], Held]  # (mine, family)
    treated: dict[tuple, Held]  # (plant, family, route)
    washed_from: dict[tuple, dict[str, float]]  # (plant, family, route) -> mine -> share of the washed stock
    jorf: dict[str, Held]  # client
    transit: list[tuple[str, str, int, float, np.ndarray]]  # client, corridor, arrival day, t, chemistry
    shipped: dict[str, tuple[float, np.ndarray]]  # client -> this calendar week so far: t, chemistry x t
    reach: dict[tuple[str, str], float]
    no_refill: frozenset[tuple[str, str]]
    availability: dict[str, float]  # on `day`
    outages: dict[str, list[tuple[float, int | None]]]  # target -> (value, announced last day or None)
    start: object  # StartLevels: the stocks the planners refill to
    treated_capacity: float
    jorf_capacity: dict[str, float]
    ceilings: dict[str, float]
    models: dict[str, type]  # agent key -> its class

    @classmethod
    def of(cls, world, live: bool = True) -> Situation:
        """live: the stops of the day are already applied. Otherwise the day just ended, and only the stops
        that go on are known."""
        def held(pile) -> Held:
            t = pile.tonnes()
            return (t, pile.average()) if t > 0 else (0.0, None)

        lots, shipped = world.ledger.lots, {}
        for j, batches in world.shipped_week.items():
            parts = batches if world.day % WEEK else []  # the world resets the week on its first day
            shipped[j] = (sum(t for _, t in parts), sum((lot.chem * t for lot, t in parts), np.zeros(7)))
        new = cls(
            day=world.day,
            raw={k: held(pile) for k, pile in world.agents["raw_stock"].piles.items()},
            treated={k: held(pile) for k, pile in world.treated.items()},
            washed_from={k: _mines_of(pile, lots) for k, pile in world.treated.items()},
            jorf={j: held(pile) for j, pile in world.agents["client"].stock.items()},
            transit=[(j, c, arrival, lot.tonnes, lot.chem)
                     for j, c, arrival, lot in world.agents["transport"].travelling()],
            shipped=shipped, reach=dict(world.reach), no_refill=frozenset(world.no_refill),
            availability=dict(world.availability), outages=dict(world.outages), start=world.start,
            treated_capacity=world.treated_capacity, jorf_capacity=dict(world.jorf_capacity),
            ceilings=dict(world.ceilings), models={k: type(a) for k, a in world.agents.items()},
        )
        return new if live else replace(new, availability=_going_on(new.outages, new.day))

    def available(self, day: int) -> dict[str, float]:
        """Availability on a future day: the lowest value of the stops still running then."""
        return dict(self.availability) if day == self.day else _going_on(self.outages, day)

    def by_client(self, layout: Layout) -> Situation:
        """The two groups of the daily run, shared out between their clients by consumption."""
        share = {c.id: (layout.group(c.name), layout.share(c.name)) for c in layout.clients}

        def split(amounts: dict, part):
            return {**{id: part(amounts[j], s) for id, (j, s) in share.items()}, "EXPORT": amounts["EXPORT"]}

        def scaled(x, s):
            return x[0] * s, x[1]

        return replace(
            self,
            jorf=split(self.jorf, scaled),
            transit=[(id, c, a, t * s, chem) for j, c, a, t, chem in self.transit if j != "EXPORT"
                     for id, (group, s) in share.items() if group == j]
            + [x for x in self.transit if x[0] == "EXPORT"],
            shipped=split(self.shipped, lambda x, s: (x[0] * s, x[1] * s)),
            start=replace(self.start, jorf=split(self.start.jorf, scaled)),
            jorf_capacity=split(self.jorf_capacity, lambda x, s: x * s),
            ceilings={c.id: c.cs_limit for c in layout.clients},
        )


def _going_on(outages: dict, day: int) -> dict[str, float]:
    out = {}
    for target, running in outages.items():
        values = [v for v, last in running if last is None or day <= last]
        if values:
            out[target] = min(values)
    return out


def _mines_of(pile, lots: dict) -> dict[str, float]:
    """Share of each mine in a pile of washed rock. The opening stock has no recorded origin: left out."""
    out: dict[str, float] = {}
    for lot, left in pile.parts():
        fed = sum(t for _, t in lot.parents)
        for id, t in lot.parents:
            out[lots[id].site] = out.get(lots[id].site, 0.0) + left * t / fed
    total = sum(out.values())
    return {m: t / total for m, t in out.items()}
