"""Extraction: tonnes mined per mine and family, up to capacity."""

from __future__ import annotations

import numpy as np

from twin.agents.base import Agent, Offer, per_day, register
from twin.constants import FAMILIES, MINES
from twin.ledger import Ledger
from twin.lot import Lot


@register("extraction", "capacity and cost")
class Extraction(Agent):
    title = "Extraction"
    role = "Digs the ore out of each mine, family by family."
    decides = "How many tonnes of each family each mine digs per day."
    equations = (
        "Tonnes mined per mine = orders, scaled down so the total stays under\n"
        "capacity (Mt per year x 1,000,000 / 365) x availability of the mine.\n"
        "Cost of a lot = tonnes x ore cost of the family ($/t)."
    )
    inputs = {
        "mine": {"type": "choice", "options": list(MINES)},
        "family": {"type": "choice", "options": list(FAMILIES)},
        "tonnes": {"type": "number", "default": 10000},
    }

    def capacity(self, mine: str) -> float:
        return per_day(self.p[f"extraction.capacity.{mine}"])

    def unit_cost(self, family: str) -> float:
        return self.p[f"extraction.cost.{family}"]

    def step(
        self,
        day: int,
        orders: dict[tuple[str, str], float],
        chem: dict[tuple[str, str], np.ndarray],
        availability: dict[str, float],
        ledger: Ledger,
    ) -> list[Lot]:
        lots = []
        for mine in MINES:
            asked = {f: orders.get((mine, f), 0.0) for f in FAMILIES}
            total = sum(max(t, 0.0) for t in asked.values())
            limit = self.capacity(mine) * availability.get(f"mine.{mine}", 1.0)
            scale = min(1.0, limit / total) if total > 0 else 0.0
            for f, t in asked.items():
                tonnes = max(t, 0.0) * scale
                if tonnes <= 0:
                    continue
                lot = Lot(
                    ledger.new_id(f"EXT-{mine}-{f}", day),
                    "extraction",
                    mine,
                    f,
                    "ore",
                    day,
                    day,
                    tonnes,
                    chem[(mine, f)].copy(),
                    tonnes * self.unit_cost(f),
                )
                lots.append(ledger.register(lot))
            if total > 0 and scale < 1.0 - 1e-9:  # rounding is not a cut
                ledger.event(
                    day,
                    "extraction",
                    "limit",
                    f"{mine}: orders of {total:,.0f} t cut to {limit:,.0f} t",
                )
        return lots

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        tilt = self.p["extraction.tilt"]
        offers = []
        for mine in MINES:
            cap = self.capacity(mine) * availability.get(f"mine.{mine}", 1.0)
            for i, f in enumerate(FAMILIES):
                share = min(1.0, self.p.mixes[mine][i] * (1 + tilt))
                offers.append(
                    Offer(
                        "extraction",
                        f"{mine} {f}",
                        cap * share,
                        self.unit_cost(f),
                        self.p.base_chem(f),
                    )
                )
        return offers

    def try_once(self, mine: str = "SC", family: str = "BT", tonnes: float = 10000):
        ledger = Ledger()
        chem = {(mine, family): self.p.base_chem(family)}
        lots = self.step(0, {(mine, family): tonnes}, chem, {}, ledger)
        made = sum(lot.tonnes for lot in lots)
        cap = self.capacity(mine)
        table = [
            {
                "mine": mine,
                "family": family,
                "asked t": float(tonnes),
                "mined t": round(made, 1),
                "capacity t/day": round(cap, 1),
                "cost $": round(sum(lot.cost_usd for lot in lots), 1),
            }
        ]
        summary = f"{mine} mined {made:,.0f} t of {family} (asked {tonnes:,.0f}, capacity {cap:,.0f} t/day)."
        return {"summary": summary, "table": table, "balance_ok": made <= cap + 1e-6}
