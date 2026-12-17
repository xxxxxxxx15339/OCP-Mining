"""Drying: removes water. Dry chemistry does not change."""

from __future__ import annotations

from twin.agents.base import Agent, Offer, per_day, register


@register("drying", "dryer")
class Drying(Agent):
    title = "Drying"
    role = "Dries washed rock before the rail trip."
    decides = "Nothing. The coordinator chooses the corridor."
    equations = (
        "Dry tonnes and dry chemistry stay the same.\n"
        "Capacity = Mt per year x 1,000,000 / 365.\n"
        "Cost = tonnes x drying cost ($/t)."
    )
    inputs = {"tonnes": {"type": "number", "default": 10000}}

    def capacity(self) -> float:
        return per_day(self.p["drying.capacity"])

    def unit_cost(self) -> float:
        return self.p["drying.cost"]

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        return [Offer("drying", "dry", self.capacity(), self.unit_cost())]

    def try_once(self, tonnes: float = 10000) -> dict:
        cap = self.capacity()
        done = min(max(tonnes, 0.0), cap)
        table = [
            {
                "asked t": float(tonnes),
                "dried t": round(done, 1),
                "capacity t/day": round(cap, 1),
                "cost $": round(done * self.unit_cost(), 1),
            }
        ]
        return {
            "summary": f"Dried {done:,.0f} t, chemistry unchanged.",
            "table": table,
            "balance_ok": True,
        }
