"""Raw stock: one pile per mine and family, held as dated layers."""

from __future__ import annotations

from twin.agents.base import Agent, Offer, register
from twin.constants import FAMILIES, MINES
from twin.lot import Lot, Pile

START_DAYS = 18  # the starting stock is 18 equal daily lots


@register("raw_stock", "oldest first")
class RawStock(Agent):
    title = "Raw stock"
    role = "Holds ore in piles between the mines and the washing plants."
    decides = "Which pile is reclaimed, and how much. Oldest rock leaves first."
    equations = (
        "Capacity is per mine, across its family piles (kt).\n"
        "Start: starting level x capacity x natural share of the family, as 18 equal daily lots.\n"
        "Reclaim: oldest rock first, from lots that are available."
    )
    inputs = {
        "mine": {"type": "choice", "options": list(MINES)},
        "family": {"type": "choice", "options": list(FAMILIES)},
        "tonnes": {"type": "number", "default": 10000},
    }

    def __init__(self, params, rng=None):
        super().__init__(params, rng)
        self.piles = {(m, f): Pile() for m in MINES for f in FAMILIES}
        self.initial_lots: list[Lot] = []  # to register in the ledger
        for m in MINES:
            for i, f in enumerate(FAMILIES):
                total = (
                    self.p["raw_stock.start"] * self.capacity(m) * self.p.mixes[m][i]
                )
                daily = total / START_DAYS
                for k in range(START_DAYS):
                    day = k - START_DAYS
                    lot = Lot(
                        f"RAW0-{m}-{f}-{k:02d}",
                        "raw_stock",
                        m,
                        f,
                        "ore",
                        day,
                        day,
                        daily,
                        self.p.base_chem(f),
                        daily * self.p[f"extraction.cost.{f}"],
                    )
                    self.piles[(m, f)].add(lot)
                    self.initial_lots.append(lot)

    def capacity(self, mine: str) -> float:
        """Tonnes the mine's piles can hold."""
        return self.p[f"raw_stock.capacity.{mine}"] * 1000

    def add(self, lots: list[Lot]) -> None:
        for lot in lots:
            self.piles[(lot.site, lot.family)].add(lot)

    def reclaim(
        self, mine: str, family: str, tonnes: float, day: int
    ) -> list[tuple[Lot, float]]:
        return self.piles[(mine, family)].withdraw(tonnes, day, "oldest")

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        holding = self.p["raw_stock.holding"] * START_DAYS
        return [
            Offer(
                "raw_stock",
                f"{m} {f}",
                pile.tonnes(day),
                holding,
                pile.average(),
            )
            for (m, f), pile in self.piles.items()
        ]

    def try_once(self, mine: str = "SC", family: str = "BT", tonnes: float = 10000):
        fresh = RawStock(self.p, self.rng)
        before = fresh.piles[(mine, family)].tonnes()
        taken = fresh.reclaim(mine, family, tonnes, 0)
        got = sum(t for _, t in taken)
        after = fresh.piles[(mine, family)].tonnes()
        table = [
            {"lot": lot.id, "day made": lot.day_made, "tonnes": round(float(t), 1)}
            for lot, t in taken
        ]
        if not table:
            table = [{"lot": "none", "day made": None, "tonnes": 0.0}]
        summary = f"Took {got:,.0f} t of {mine} {family} from a pile of {before:,.0f} t, oldest first."
        return {
            "summary": summary,
            "table": table,
            "balance_ok": bool(abs(before - got - after) < 1e-6 and got <= tonnes + 1e-9),
        }
