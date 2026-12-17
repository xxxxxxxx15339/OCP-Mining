"""Washing plants: the team's LS / LF table, which covers the whole plant."""

from __future__ import annotations

import numpy as np

from twin.agents.base import Agent, Offer, per_day, register
from twin.constants import ELEMENTS, FAMILIES, PLANTS, ROUTES
from twin.ledger import BalanceError, Ledger
from twin.lot import Lot, blend

ROUTING = {
    "THT": "bypass",
    "HTN-HTM": "bypass",
    "MT": "bypass",
    "BTR": "LS",
    "BT": "LS",
    "TBT": "LF",
}


@register("washing", "LS/LF table")
class Washing(Agent):
    title = "Washing plants"
    role = "Washes ore to raise its P2O5 grade, or lets it pass untouched."
    decides = "For each family, bypass, light wash (LS) or full wash (LF), and how much."
    equations = (
        "P2O5 out = P2O5 in + gain (gain in points).\n"
        "Other element out = in x (1 + change), change from the table.\n"
        "Mass yield = P2O5 recovery x P2O5 in / P2O5 out.\n"
        "Rejects = feed - product, for mass and for every element. They are never negative.\n"
        "Published routing: THT, HTN-HTM, MT bypass; BTR, BT light wash; TBT full wash."
    )
    inputs = {
        "plant": {"type": "choice", "options": list(PLANTS)},
        "family": {"type": "choice", "options": list(FAMILIES)},
        "route": {"type": "choice", "options": list(ROUTES)},
        "tonnes": {"type": "number", "default": 10000},
    }

    def capacity(self, plant: str) -> float:
        """Tonnes of ore fed per day."""
        return per_day(self.p[f"washing.capacity.{plant}"])

    def unit_cost(self, route: str) -> float:
        return self.p[f"washing.cost.{route}"]

    def recovery(self, route: str) -> float:
        return self.p[f"washing.recovery.{route}"]

    def routing(self, family: str) -> str:
        return ROUTING[family]

    def transform(
        self,
        chem: np.ndarray,
        plant: str,
        family: str,
        route: str,
        factor: float = 1.0,
    ) -> tuple[np.ndarray, float]:
        """Product chemistry and mass yield for a feed of this chemistry."""
        if route == "bypass":
            return np.array(chem, float), 1.0
        change = (
            self.p.washing[(plant, family, route)]
            * self.p["washing.gain_scale"]
            * factor
        )
        out = chem * (1 + change)
        out[0] = chem[0] + change[0]
        yield_ = self.recovery(route) * chem[0] / out[0]
        if yield_ < 1 - 1e-12:
            reject = (chem - yield_ * out) / (1 - yield_)
            for element, value in zip(ELEMENTS, reject):
                if value < -1e-9:
                    raise ValueError(f"reject would contain negative {element}")
        return out, float(yield_)

    def step(
        self,
        day: int,
        plant: str,
        family: str,
        route: str,
        parts: list[tuple[Lot, float]],
        ledger: Ledger,
    ) -> Lot | None:
        chem, feed, cost = blend(parts)
        if feed <= 0:
            return None
        factor = 1.0
        if route != "bypass":
            factor = float(
                np.clip(self.rng.normal(1.0, self.p["washing.variation"]), 0.7, 1.3)
            )
        product_chem, yield_ = self.transform(chem, plant, family, route, factor)
        made = feed * yield_
        product = Lot(
            ledger.new_id(f"WSH-{plant}-{family}-{route}", day),
            "washing",
            plant,
            family,
            route,
            day,
            day + 1,
            made,
            product_chem,
            cost + self.unit_cost(route) * feed,
            tuple((lot.id, t) for lot, t in parts),
            tuple(sorted({h for lot, _ in parts for h in lot.history}))
            + (f"washed {route}",),
        )
        rejects = []
        if yield_ < 1 - 1e-12:
            reject_chem = (chem * feed - product_chem * made) / (feed - made)
            reject = Lot(
                ledger.new_id(f"REJ-{plant}-{family}", day),
                "washing_reject",
                plant,
                family,
                "reject",
                day,
                day + 1,
                feed - made,
                reject_chem,
                0.0,
                product.parents,
            )
            ledger.register(reject)
            rejects.append((reject, reject.tonnes))
        ledger.register(product)
        ledger.check_transform(parts, [(product, made)], rejects, f"washing {plant}")
        ledger.event(
            day,
            "washing",
            "washed",
            f"{plant}: {feed:,.0f} t of {family} by {route} gave {made:,.0f} t",
            plant=plant,
            family=family,
            route=route,
        )
        return product

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        offers = []
        for plant in PLANTS:
            cap = self.capacity(plant) * availability.get(f"plant.{plant}", 1.0)
            for family in FAMILIES:
                for route in ROUTES:
                    chem, _ = self.transform(
                        self.p.base_chem(family), plant, family, route
                    )
                    offers.append(
                        Offer(
                            f"washing.{plant}",
                            f"{family} {route}",
                            cap,
                            self.unit_cost(route),
                            chem,
                            1,
                        )
                    )
        return offers

    def try_once(
        self,
        plant: str = "Daoui",
        family: str = "BT",
        route: str = "LS",
        tonnes: float = 10000,
    ) -> dict:
        ledger = Ledger()
        feed = ledger.register(
            Lot(
                "TEST-IN",
                "raw_stock",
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
            product = self.step(0, plant, family, route, [(feed, tonnes)], ledger)
        except (BalanceError, ValueError) as error:
            return {"summary": str(error), "table": [{"error": str(error)}], "balance_ok": False}
        if product is None:
            return {
                "summary": "Nothing to wash.",
                "table": [{"feed t": 0.0, "product t": 0.0}],
                "balance_ok": True,
            }
        reject = [l for l in ledger.lots.values() if l.stage == "washing_reject"]
        table = [
            {"item": "feed", "tonnes": round(float(tonnes), 1), "P2O5 %": round(float(feed.chem[0]), 2)},
            {"item": "product", "tonnes": round(product.tonnes, 1), "P2O5 %": round(float(product.chem[0]), 2)},
        ]
        if reject:
            table.append(
                {"item": "reject", "tonnes": round(reject[0].tonnes, 1), "P2O5 %": round(float(reject[0].chem[0]), 2)}
            )
        summary = (
            f"{plant}, {family}, {route}: {tonnes:,.0f} t in, {product.tonnes:,.0f} t of "
            f"{product.chem[0]:.2f}% P2O5 out."
        )
        return {"summary": summary, "table": table, "balance_ok": True}


@register("washing", "table with lower recovery")
class LowerRecoveryWashing(Washing):
    equations = Washing.equations + "\nThis model multiplies both recoveries by 0.95."

    def recovery(self, route: str) -> float:
        return 0.95 * super().recovery(route)
