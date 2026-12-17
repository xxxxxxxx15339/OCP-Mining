"""Blending tanks: perfectly mixed batches, one per client, corridor and day."""

from __future__ import annotations

from twin.agents.base import Agent, Offer, register
from twin.constants import EXPORT
from twin.ledger import BalanceError, Ledger
from twin.lot import Lot, blend


@register("blending", "mixed tank")
class Blending(Agent):
    title = "Blending tanks"
    role = "Mixes the lots chosen for one client into one batch."
    decides = "Nothing. The coordinator chooses the recipe; the tank mixes it."
    equations = (
        "Batch chemistry = tonnes-weighted average of the lots taken.\n"
        "Ratios such as CaO/P2O5 are recomputed after mixing, never averaged.\n"
        "Batch cost = cost of the parts taken.\n"
        "P2O5 floor: 30.2% for acid plants, 31.0% for export."
    )
    inputs = {
        "client": {"type": "choice", "options": ["Acid plant", "Export"]},
        "tonnes_high": {"type": "number", "default": 6000},
        "tonnes_low": {"type": "number", "default": 4000},
    }

    def floor(self, client: str) -> float:
        """Lowest P2O5 (% of dry mass) the batch may have."""
        return self.p["blending.floor.export" if client == EXPORT else "blending.floor.acid"]

    def step(
        self,
        day: int,
        client: str,
        corridor: str,
        parts: list[tuple[Lot, float]],
        ledger: Ledger,
    ) -> Lot | None:
        chem, tonnes, cost = blend(parts)
        if tonnes <= 0:
            return None
        batch = Lot(
            ledger.new_id(f"BLD-{client}-{corridor}", day),
            "blending",
            client,
            "mix",
            corridor,
            day,
            day,
            tonnes,
            chem,
            cost,
            tuple((lot.id, t) for lot, t in parts),
            tuple(sorted({h for lot, _ in parts for h in lot.history})) + ("blended",),
        )
        ledger.register(batch)
        ledger.check_transform(parts, [(batch, tonnes)], [], f"blending {client}")
        return batch

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        return []

    def try_once(
        self, client: str = "Acid plant", tonnes_high: float = 6000, tonnes_low: float = 4000
    ) -> dict:
        ledger = Ledger()
        high = self.p.base_chem("THT")
        low = self.p.base_chem("TBT")
        lots = [
            ledger.register(Lot("TEST-HIGH", "washing", "Daoui", "THT", "LS", 0, 0, float(tonnes_high), high, 0.0)),
            ledger.register(Lot("TEST-LOW", "washing", "Daoui", "TBT", "LS", 0, 0, float(tonnes_low), low, 0.0)),
        ]
        parts = [(lot, lot.tonnes) for lot in lots]
        try:
            batch = self.step(0, client, "pipeline", parts, ledger)
        except BalanceError as error:
            return {"summary": str(error), "table": [{"error": str(error)}], "balance_ok": False}
        if batch is None:
            return {
                "summary": "Nothing to blend.",
                "table": [{"batch t": 0.0}],
                "balance_ok": True,
            }
        table = [
            {"item": "high-grade lot", "tonnes": round(lots[0].tonnes, 1), "P2O5 %": round(float(high[0]), 2)},
            {"item": "low-grade lot", "tonnes": round(lots[1].tonnes, 1), "P2O5 %": round(float(low[0]), 2)},
            {"item": "batch", "tonnes": round(batch.tonnes, 1), "P2O5 %": round(float(batch.chem[0]), 2)},
        ]
        floor = self.floor(EXPORT if client == "Export" else client)
        verdict = "meets" if batch.chem[0] >= floor else "is below"
        summary = (
            f"Batch of {batch.tonnes:,.0f} t at {batch.chem[0]:.2f}% P2O5 {verdict} "
            f"the {floor:.1f}% floor for {'export' if client == 'Export' else 'acid plants'}."
        )
        return {"summary": summary, "table": table, "balance_ok": True}
