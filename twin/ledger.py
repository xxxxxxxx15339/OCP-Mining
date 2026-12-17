"""Register of every lot and event, with mass balance checks."""

from __future__ import annotations

from collections import Counter
from dataclasses import fields

import numpy as np

from twin.constants import ELEMENTS
from twin.lot import Lot

TOLERANCE = 1e-6


class BalanceError(ValueError):
    pass


class Ledger:
    def __init__(self) -> None:
        self.lots: dict[str, Lot] = {}
        self.recent: list[Lot] = []  # lots registered since the owner last cleared it
        self.events: list[dict] = []
        self._counts: Counter = Counter()

    def new_id(self, prefix: str, day: int) -> str:
        self._counts[(prefix, day)] += 1
        return f"{prefix}-{day:04d}-{self._counts[(prefix, day)]:02d}"

    def register(self, lot: Lot) -> Lot:
        self.lots[lot.id] = lot
        self.recent.append(lot)
        return lot

    def event(self, day: int, stage: str, kind: str, text: str, **data) -> None:
        self.events.append(
            {"day": day, "stage": stage, "kind": kind, "text": text, **data}
        )

    def check_transform(self, inputs, outputs, rejects, where: str) -> None:
        """Dry mass and every element must be conserved. Parts are (Lot, tonnes)."""

        def total(parts):
            mass = sum(t for _, t in parts)
            return np.array(
                [
                    mass,
                    *(
                        sum(lot.chem[i] * t for lot, t in parts)
                        for i in range(len(ELEMENTS))
                    ),
                ]
            )

        before, after = total(inputs), total(list(outputs) + list(rejects))
        for name, a, b in zip(("dry mass", *ELEMENTS), before, after):
            if abs(a - b) > TOLERANCE * max(abs(a), 1e-12):
                raise BalanceError(f"{where}: {name} in {a:.6g}, out {b:.6g}")

    def trace(self, lot_id: str) -> list[dict]:
        """The lot and every ancestor, nearest first."""
        rows, seen, queue = [], set(), [(lot_id, 0, self.lots[lot_id].tonnes)]
        while queue:
            id, depth, share = queue.pop(0)
            if id in seen:
                continue
            seen.add(id)
            lot = self.lots[id]
            rows.append(
                {f.name: getattr(lot, f.name) for f in fields(Lot)}
                | {"depth": depth, "share_t": share}
            )
            queue.extend((pid, depth + 1, t) for pid, t in lot.parents)
        return rows
