"""Lots of rock and the piles that hold them."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from twin.constants import ELEMENTS


@dataclass(frozen=True)
class Lot:
    id: str
    stage: str
    site: str
    family: str
    route: str
    day_made: int
    day_available: int
    tonnes: float
    chem: np.ndarray
    cost_usd: float
    parents: tuple[tuple[str, float], ...] = ()
    history: tuple[str, ...] = ()


def blend(parts: list[tuple[Lot, float]]) -> tuple[np.ndarray, float, float]:
    """Mass-weighted chemistry, total tonnes and cost of the parts taken."""
    tonnes = sum(t for _, t in parts)
    if tonnes <= 0:
        return np.zeros(len(ELEMENTS)), 0.0, 0.0
    chem = sum(lot.chem * t for lot, t in parts) / tonnes
    cost = sum(lot.cost_usd * t / lot.tonnes for lot, t in parts if lot.tonnes > 0)
    return chem, float(tonnes), float(cost)


class Pile:
    def __init__(self) -> None:
        self._layers: list[list] = []  # [lot, tonnes left], in order of arrival

    def add(self, lot: Lot) -> None:
        self._layers.append([lot, lot.tonnes])

    def _ready(self, day: int | None) -> list[list]:
        return [x for x in self._layers if day is None or x[0].day_available <= day]

    def tonnes(self, day: int | None = None) -> float:
        return float(sum(left for _, left in self._ready(day)))

    def parts(self) -> list[tuple[Lot, float]]:
        """Every lot of the pile, with its tonnes left."""
        return [(lot, left) for lot, left in self._layers]

    def average(self) -> np.ndarray | None:
        if self.tonnes() <= 0:
            return None
        return blend(self.parts())[0]

    def withdraw(
        self, tonnes: float, day: int, mode: str = "oldest"
    ) -> list[tuple[Lot, float]]:
        ready = self._ready(day)
        if mode == "mixed":
            total = sum(left for _, left in ready)
            take = min(tonnes, total)
            takes = [(x, x[1] * take / total) for x in ready] if total > 0 else []
        elif mode in ("oldest", "newest"):
            ordered = sorted(
                ready, key=lambda x: x[0].day_available, reverse=mode == "newest"
            )
            takes, need = [], tonnes
            for x in ordered:
                t = min(need, x[1])
                if t > 0:
                    takes.append((x, t))
                    need -= t
        else:
            raise ValueError(f"unknown mode {mode}")
        for x, t in takes:
            x[1] -= t
        self._layers = [x for x in self._layers if x[1] > 1e-9]
        return [(x[0], t) for x, t in takes]
