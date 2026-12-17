"""Clients: what they need, what they hold, and what their plants report back."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from twin.agents.base import Agent, Offer, register
from twin.chemistry import cs_formula, predict_cs, to_sulfur
from twin.constants import EXPORT
from twin.lot import Lot, Pile
from twin.request import Delivery

ALERT_THRESHOLD = 5.0  # with 12 clients, about one false alert a year in the whole chain
GAP_WEEKS, GAP_MIN_WEEKS, GAP_PRIOR_WEEKS = 26, 8, 4  # usual Cs gap: weeks read, weeks needed, pull towards 0


@dataclass(frozen=True)
class Gap:
    """What a client's plant usually measures above (+) or below (-) the prediction."""

    value: float  # t/t, used to choose its rock; 0 when its history is too short
    weeks: int  # weekly results behind it
    mean: float  # their plain average


def usual_gap(misses) -> Gap:
    """misses: measured minus predicted Cs, week by week, oldest first."""
    last = np.asarray(misses, float)[-GAP_WEEKS:]
    n, mean = len(last), float(np.mean(last)) if len(last) else 0.0
    return Gap(mean * n / (n + GAP_PRIOR_WEEKS) if n >= GAP_MIN_WEEKS else 0.0, n, mean)


@register("client", "stock and plant")
class Client(Agent):
    title = "Clients"
    role = "Hold rock in stock, use it every day, and report the Cs their plants really get."
    decides = "Nothing. Demand is a fixed daily need."
    equations = (
        "Need of a client = its yearly P2O5 / eta / 365 (t of P2O5 in rock per day). During an accepted delivery, "
        "from the day after it starts to leave: the quantity of the request / its days.\n"
        "Need, export = yearly rock demand / 365 (t of rock per day).\n"
        "Rock is taken from stock as a mix of everything held.\n"
        "Missing = need - what the stock could give.\n"
        "Expected Cs = level + phi x (formula Cs - reference).\n"
        "Measured Cs = expected Cs + the plant's own gap + hidden effect + plant noise (persistent from week to week)."
    )
    inputs = {
        "P2O5": {"type": "number", "default": 30.2},
        "CaO": {"type": "number", "default": 50.0},
        "MgO": {"type": "number", "default": 0.5},
        "SO4": {"type": "number", "default": 2.0},
    }

    def __init__(self, params, rng=None):
        super().__init__(params, rng)
        self.stock: dict[str, Pile] = {c: Pile() for c in params.everyone}
        self.deliveries: list[Delivery] = []  # accepted requests: each replaces the client's usual need
        self._noise: dict[str, float] = {}
        self.withdrawn: list[tuple[Lot, float]] = []  # parts taken by consume(); the world clears it daily

    def need(self, client: str, day: int | None = None) -> float:
        """Rock a day (t of P2O5, or of rock for export). day: None for the usual need."""
        if client == EXPORT:
            return self.p["client.export"] * 1e6 / 365
        for d in self.deliveries if day is not None else ():
            if d.request.client == client and d.request.use(day) > 0:
                return d.request.use(day)
        return self.p["client.demand"] * 1e6 * self.p.share(client) / self.p["client.eta"] / 365

    def delivery(self, client: str, day: int) -> Delivery | None:
        """The accepted request being delivered to this client on this day."""
        for d in self.deliveries:
            first, last = d.request.days
            if d.request.client == client and first <= day <= last:
                return d
        return None

    def receive(self, client: str, lot: Lot) -> None:
        self.stock[client].add(lot)

    def consume(self, day: int, client: str) -> tuple[float, float]:
        """(used, missing) in the units of need()."""
        need, pile = self.need(client, day), self.stock[client]
        average = pile.average()
        if average is None:
            return 0.0, need
        # Acid clients count P2O5; the mixed withdrawal has the pile's average chemistry.
        rock = need if client == EXPORT else need / (average[0] / 100)
        taken = pile.withdraw(rock, day, "mixed")
        self.withdrawn.extend(taken)
        used = sum(t for _, t in taken)
        if client != EXPORT:
            used = sum(lot.chem[0] * t for lot, t in taken) / 100
        return float(used), float(max(need - used, 0.0))

    def weekly_cs(self, client: str, chem) -> float:
        return predict_cs(chem, self.p)

    def measure(self, week: int, client: str, cs_from_rock: float) -> float:
        sd, rho = self.p["client.noise"], self.p["client.noise_persistence"]
        if client in self._noise:
            noise = rho * self._noise[client] + sd * np.sqrt(1 - rho**2) * self.rng.normal()
        else:
            noise = sd * self.rng.normal()
        self._noise[client] = noise
        return cs_from_rock + self.p.client(client).cs_gap + self.p["client.hidden"] + noise

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        return []

    def try_once(
        self, P2O5: float = 30.2, CaO: float = 50.0, MgO: float = 0.5, SO4: float = 2.0
    ) -> dict:
        if P2O5 <= 0:
            return {
                "summary": "Enter a P2O5 above zero to compute Cs.",
                "table": [{"formula Cs": 0.0}],
                "balance_ok": True,
            }
        chem = np.array([P2O5, CaO, MgO, SO4, 0.0, 0.0, 0.0])
        formula = cs_formula(chem, self.p)
        row = {"formula Cs": round(formula, 3)}
        for phi in (0.25, 0.42, 1.0):
            row[f"predicted Cs, phi {phi}"] = round(
                self.p["client.level"] + phi * (formula - self.p["client.reference"]), 3
            )
        row["sulfur view"] = round(to_sulfur(formula), 3)
        return {
            "summary": (
                f"OCP's formula gives {formula:.3f} t acid per t P2O5; "
                f"the scaled prediction (phi {self.p['client.phi']}) is {predict_cs(chem, self.p):.3f}."
            ),
            "table": [row],
            "balance_ok": True,
        }


class Alert:
    """Watches the miss between measured and predicted Cs, one per client."""

    def __init__(self, sd=0.013, persistence=0.85, allowance=0.5, threshold=ALERT_THRESHOLD):
        self.sd, self.rho = sd, persistence
        self.allowance, self.threshold = allowance, threshold
        self.up = self.down = 0.0
        self.direction: str | None = None  # side of the last alarm
        self._last: float | None = None
        self._misses: list[float] = []
        self._left_zero = {"up": 0, "down": 0}  # week index where each running sum last left zero
        self._change = 0  # week index where the change behind the last alarm began

    def update(self, measured: float, predicted: float) -> bool:
        if np.isnan(measured) or np.isnan(predicted):
            return False
        miss = measured - predicted
        if self._last is None:
            surprise = miss / self.sd
        else:
            surprise = (miss - self.rho * self._last) / (self.sd * np.sqrt(1 - self.rho**2))
        self._last = miss
        self._misses.append(miss)
        week = len(self._misses) - 1
        for side, value in (("up", surprise), ("down", -surprise)):
            before = getattr(self, side)
            after = max(0.0, before + value - self.allowance)
            if before == 0.0 and after > 0.0:
                self._left_zero[side] = week
            setattr(self, side, after)
        if self.up > self.threshold or self.down > self.threshold:
            self.direction = "up" if self.up > self.threshold else "down"
            self._change = self._left_zero[self.direction]
            self.up = self.down = 0.0
            return True
        return False

    def correction(self) -> float:
        """Mean miss since the change behind the last alarm began (the week its running sum
        left zero), up to now, at most the last 4 weeks."""
        recent = self._misses[-min(self.since_change, 4):] if self._misses else []
        return float(np.mean(recent)) if recent else 0.0

    @property
    def since_change(self) -> int:
        """Weeks since the change behind the last alarm began."""
        return len(self._misses) - self._change

    def rebase(self, delta: float) -> None:
        """The prediction moved by delta: stored misses now refer to the new level."""
        self._misses = [m - delta for m in self._misses]
        if self._last is not None:
            self._last -= delta
