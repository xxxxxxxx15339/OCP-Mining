"""Deposit: what is in the ground and how it varies from day to day."""

from __future__ import annotations

from abc import abstractmethod

import numpy as np

from twin.agents.base import Agent, Offer, per_day, register
from twin.constants import FAMILIES, MINES

# Appendix C: spreads in percent, and correlations, for P2O5 CaO MgO SO4 SiO2.
SLOW_SD = np.array([2.4, 0.7, 9.4, 8.0, 5.9])
FAST_SD = np.array([1.2, 0.6, 10.8, 4.9, 3.5])
SLOW_R = np.array(
    [
        [1, 0.93, -0.77, -0.35, -0.73],
        [0.93, 1, -0.58, -0.38, -0.77],
        [-0.77, -0.58, 1, -0.17, 0.38],
        [-0.35, -0.38, -0.17, 1, 0.71],
        [-0.73, -0.77, 0.38, 0.71, 1],
    ]
)
FAST_R = np.array(
    [
        [1, 0.65, -0.51, 0.12, -0.36],
        [0.65, 1, -0.35, 0.08, -0.27],
        [-0.51, -0.35, 1, -0.05, 0.18],
        [0.12, 0.08, -0.05, 1, -0.04],
        [-0.36, -0.27, 0.18, -0.04, 1],
    ]
)


def _chol(sd: np.ndarray, r: np.ndarray) -> np.ndarray:
    d = np.diag(sd)
    return np.linalg.cholesky(d @ r @ d)


class _DepositBase(Agent):
    title = "Deposit"
    role = "What is in the ground. It decides nothing."
    decides = "Nothing. It only says what each mine's rock looks like today."
    inputs = {
        "mine": {"type": "choice", "options": list(MINES)},
        "days": {"type": "number", "default": 365},
    }

    @abstractmethod
    def day_chem(self, day: int) -> dict[tuple[str, str], np.ndarray]: ...

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        offers = []
        for mine in MINES:
            cap = per_day(self.p[f"extraction.capacity.{mine}"])
            avail = availability.get(f"mine.{mine}", 1.0)
            for i, f in enumerate(FAMILIES):
                share = self.p.mixes[mine][i]
                offers.append(
                    Offer(
                        "deposit",
                        f"{mine} {f}",
                        cap * share * avail,
                        0.0,
                        self.p.base_chem(f),
                    )
                )
        return offers

    def try_once(self, mine: str = "SC", days: int = 365) -> dict:
        fresh = type(self)(self.p, np.random.default_rng(0))
        days = max(int(days), 0)
        series = [fresh.day_chem(d) for d in range(days)]
        table = []
        for f in FAMILIES:
            row = {"family": f, "base P2O5 %": round(float(self.p.base_chem(f)[0]), 2)}
            if series:
                p2o5 = np.array([s[(mine, f)][0] for s in series])
                mgo = np.array([s[(mine, f)][2] for s in series])
                row |= {
                    "P2O5 min": round(float(p2o5.min()), 2),
                    "P2O5 max": round(float(p2o5.max()), 2),
                    "MgO min": round(float(mgo.min()), 3),
                    "MgO max": round(float(mgo.max()), 3),
                }
            table.append(row)
        return {
            "summary": f"{mine}: ore chemistry over {days} days ({self.model_name}).",
            "table": table,
            "balance_ok": True,
        }


@register("deposit", "two-layer variation")
class Deposit(_DepositBase):
    equations = (
        "Each day, a mine's rock is its base chemistry times exp(change).\n"
        "change = size x (slow drift + fast multiplier x fast noise) / 100, for P2O5, CaO, MgO, SO4 and SiO2.\n"
        "The slow drift is one random walk shared by all mines (day-to-day persistence 0.985).\n"
        "The fast noise is new for each mine and each day. Elements move together as measured on real slurry.\n"
        "CO2 and Cd stay at base chemistry."
    )

    def __init__(self, params, rng=None):
        super().__init__(params, rng)
        self._slow_l = _chol(SLOW_SD, SLOW_R)
        self._fast_l = _chol(FAST_SD, FAST_R)
        # Start the shared drift from its stationary law.
        self._slow = self._slow_l @ self.rng.standard_normal(5)
        self.path: np.ndarray | None = None  # a drift already drawn, one row per day: used as it is

    def day_chem(self, day: int) -> dict[tuple[str, str], np.ndarray]:
        rho = self.p["deposit.slow_persistence"]
        self._slow = rho * self._slow + np.sqrt(1 - rho**2) * (
            self._slow_l @ self.rng.standard_normal(5)
        )
        if self.path is not None:
            self._slow = self.path[day]
        size, fast_mult = self.p["deposit.variation"], self.p["deposit.fast_multiplier"]
        out = {}
        for mine in MINES:
            fast = self._fast_l @ self.rng.standard_normal(5)
            mult = np.exp(size * (self._slow + fast_mult * fast) / 100)
            for f in FAMILIES:
                chem = self.p.base_chem(f).copy()
                chem[:5] *= mult
                out[(mine, f)] = chem
        return out


@register("deposit", "constant ore")
class ConstantDeposit(_DepositBase):
    equations = (
        "Each family has a range per element. Its base chemistry is the middle of the range.\n"
        "Constant model: the ore is always at base chemistry."
    )

    def day_chem(self, day: int) -> dict[tuple[str, str], np.ndarray]:
        return {
            (m, f): self.p.base_chem(f).copy() for m in MINES for f in FAMILIES
        }
