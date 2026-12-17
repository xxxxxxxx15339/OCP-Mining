"""Pipeline and rail: tonnes in transit, with their delays."""

from __future__ import annotations

from dataclasses import replace

from twin.agents.base import Agent, Offer, per_day, register
from twin.constants import CLIENTS, CORRIDORS
from twin.lot import Lot

CO2_PER_KWH = 0.82  # kg, Published (Lee et al. 2020)
CO2_PER_LITRE = 2.96  # kg, Published (Lee et al. 2020)


@register("transport", "pipeline and rail")
class Transport(Agent):
    title = "Pipeline and rail"
    role = "Carries batches from the plants to the clients."
    decides = "Nothing. The coordinator chooses the corridor."
    equations = (
        "Pipeline: a batch shipped on day d arrives on day d + 1. Chemistry does not change.\n"
        "If the pipeline is down, everything inside it is delayed one day for each day down.\n"
        "Rail: arrival after 1, 2 or 3 days, drawn from the measured delays. Rail keeps running.\n"
        "Pipeline hours = volume / flow.\n"
        "Dry t per m3 of slurry = solids x slurry density; slurry density = 1 / (solids / grain + (1 - solids)).\n"
        "Cost per tonne = corridor cost, plus drying cost for rail and for export.\n"
        "CO2 = 0.82 kg per kWh + 2.96 kg per litre of fuel."
    )
    inputs = {
        "corridor": {"type": "choice", "options": list(CORRIDORS)},
        "tonnes": {"type": "number", "default": 10000},
    }

    def __init__(self, params, rng=None):
        super().__init__(params, rng)
        self._queue: list[dict] = []

    def capacity(self, corridor: str) -> float:
        """Tonnes per day."""
        if corridor == "pipeline":
            return per_day(self.p["transport.pipeline_capacity"])
        return per_day(self.p["drying.capacity"])

    def unit_cost(self, corridor: str, client: str) -> float:
        cost = self.p[f"transport.cost.{corridor}"]
        if corridor == "rail" or client == "EXPORT":
            cost += self.p["drying.cost"]
        return cost

    def pipeline_hours(self) -> float:
        return self.p["transport.pipeline_volume"] / self.p["transport.pipeline_flow"]

    def dry_density(self) -> float:
        """Tonnes of dry rock per m3 of slurry."""
        solids, grain = self.p["transport.solids"], self.p["transport.grain_density"]
        slurry_density = 1 / (solids / grain + (1 - solids))  # water is 1 t/m3
        return solids * slurry_density

    def ship(self, day: int, lot: Lot, corridor: str, client: str) -> None:
        if lot.tonnes <= 0:
            return
        if corridor == "pipeline":
            delay = 1
        else:
            same, nxt = self.p["transport.rail_same_day"], self.p["transport.rail_next_day"]
            u = self.rng.random()
            delay = 1 if u < same else 2 if u < same + nxt else 3
        self._queue.append(
            {"arrival": day + delay, "corridor": corridor, "client": client, "lot": lot}
        )

    def arrivals(self, day: int, pipeline_up: bool) -> list[tuple[str, Lot]]:
        if not pipeline_up:
            for item in self._queue:
                if item["corridor"] == "pipeline" and item["arrival"] >= day:
                    item["arrival"] += 1
        due = [x for x in self._queue if x["arrival"] <= day]
        self._queue = [x for x in self._queue if x["arrival"] > day]
        return [(x["client"], replace(x["lot"], day_available=day)) for x in due]

    def in_transit(self, client: str | None = None) -> float:
        return float(
            sum(x["lot"].tonnes for x in self._queue if client in (None, x["client"]))
        )

    def travelling(self) -> list[tuple[str, str, int, Lot]]:
        """(client, corridor, planned arrival day, lot) of every batch on its way."""
        return [(x["client"], x["corridor"], x["arrival"], x["lot"]) for x in self._queue]

    def footprint(self, corridor: str, tonnes: float) -> dict[str, float]:
        power = self.p[f"transport.power.{corridor}"] * tonnes
        fuel = self.p[f"transport.fuel.{corridor}"] * tonnes
        return {
            "water_m3": self.p[f"transport.water.{corridor}"] * tonnes,
            "power_kwh": power,
            "fuel_l": fuel,
            "co2_kg": CO2_PER_KWH * power + CO2_PER_LITRE * fuel,
        }

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        return [
            Offer(
                f"transport.{c}",
                c,
                self.capacity(c) * availability.get(f"transport.{c}", 1.0),
                self.unit_cost(c, "A"),
                None,
                1,
            )
            for c in CORRIDORS
        ]

    def try_once(self, corridor: str = "pipeline", tonnes: float = 10000) -> dict:
        alone = Transport(self.p, self.rng)
        tonnes = max(float(tonnes), 0.0)
        shipped = Lot("TEST-SHIP", "blending", "tank", "mix", corridor, 0, 0, tonnes, self.p.base_chem("BT"), 0.0)
        alone.ship(0, shipped, corridor, "A")
        arrived, day = 0.0, 0
        while alone.in_transit() > 0 and day < 10:
            day += 1
            arrived += sum(lot.tonnes for _, lot in alone.arrivals(day, True))
        foot = self.footprint(corridor, tonnes)
        table = [
            {
                "shipped t": round(tonnes, 1),
                "arrived t": round(arrived, 1),
                "days": day,
                "cost $": round(tonnes * self.unit_cost(corridor, "A"), 1),
                "water m3": round(foot["water_m3"], 1),
                "CO2 kg": round(foot["co2_kg"], 1),
            }
        ]
        return {
            "summary": f"{tonnes:,.0f} t by {corridor}: {arrived:,.0f} t arrived"
            + (f" after {day} day(s)." if tonnes > 0 else "."),
            "table": table,
            "balance_ok": abs(arrived - tonnes) < 1e-6,
        }
