"""Crushing and screening: removes a share of the mass."""

from __future__ import annotations

from twin.agents.base import Agent, Offer, per_day, register
from twin.constants import FAMILIES, MINES
from twin.ledger import BalanceError, Ledger
from twin.lot import Lot


@register("screening", "mass loss")
class Screening(Agent):
    title = "Crushing and screening"
    role = "Removes stones and oversize rock before the ore goes to the stock."
    decides = "Nothing. It applies a fixed share of mass loss."
    equations = (
        "Tonnes out = tonnes in x (1 - loss).\n"
        "The removed stone has the same chemistry as the ore, so the chemistry does not change.\n"
        "Cost already paid stays with the remaining tonnes."
    )
    inputs = {
        "family": {"type": "choice", "options": list(FAMILIES)},
        "tonnes": {"type": "number", "default": 10000},
    }

    def step(self, day: int, lots: list[Lot], ledger: Ledger) -> list[Lot]:
        loss = self.p["screening.loss"]
        out = []
        for lot in lots:
            kept = lot.tonnes * (1 - loss)
            product = Lot(
                ledger.new_id(f"SCR-{lot.site}-{lot.family}", day),
                "screening",
                lot.site,
                lot.family,
                lot.route,
                day,
                max(day, lot.day_available),
                kept,
                lot.chem.copy(),
                lot.cost_usd,
                ((lot.id, lot.tonnes),),
                lot.history + ("screened",),
            )
            rejects = []
            if loss > 0:
                rejects.append(
                    (
                        Lot(
                            ledger.new_id(f"STN-{lot.site}-{lot.family}", day),
                            "screening_reject",
                            lot.site,
                            lot.family,
                            "reject",
                            day,
                            day,
                            lot.tonnes - kept,
                            lot.chem.copy(),
                            0.0,
                            ((lot.id, lot.tonnes - kept),),
                        ),
                        lot.tonnes - kept,
                    )
                )
                ledger.register(rejects[0][0])
            ledger.check_transform(
                [(lot, lot.tonnes)], [(product, kept)], rejects, "screening"
            )
            out.append(ledger.register(product))
        return out

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        total = sum(
            per_day(self.p[f"extraction.capacity.{m}"])
            * availability.get(f"mine.{m}", 1.0)
            for m in MINES
        )
        return [Offer("screening", "screen", total, 0.0)]

    def try_once(self, family: str = "BT", tonnes: float = 10000) -> dict:
        ledger = Ledger()
        lot = ledger.register(
            Lot(
                "TEST-IN",
                "extraction",
                "SC",
                family,
                "ore",
                0,
                0,
                float(tonnes),
                self.p.base_chem(family),
                0.0,
            )
        )
        try:
            (out,) = self.step(0, [lot], ledger)
            ok = True
        except BalanceError:
            return {"summary": "Balance failed.", "table": [{"error": "balance"}], "balance_ok": False}
        table = [
            {
                "in t": float(tonnes),
                "out t": round(out.tonnes, 1),
                "removed t": round(tonnes - out.tonnes, 1),
                "P2O5 %": round(float(out.chem[0]), 2),
            }
        ]
        summary = f"{tonnes:,.0f} t in, {out.tonnes:,.0f} t out, same chemistry."
        return {"summary": summary, "table": table, "balance_ok": ok}
