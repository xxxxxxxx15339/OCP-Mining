"""What a client asks for, and what we promised it. Plain values, so that the history can keep them."""

from __future__ import annotations

from dataclasses import dataclass, field

from twin.constants import ELEMENTS

WEEK = 7
LEAD = 1  # days from the head station to a client's tanks: its plant uses a delivery one day after it leaves


@dataclass(frozen=True)
class Terms:
    """What a client's rock must respect in a week."""

    cs: float | None  # highest Cs at its plant; None: no limit
    floor: float  # lowest P2O5, %
    limits: tuple[tuple[int, float | None, float | None], ...] = ()  # element index, min, max


@dataclass(frozen=True)
class Request:
    client: str  # identity
    p2o5_t: float  # t of P2O5 in the rock, over the whole delivery
    first_week: int
    weeks: int
    cs: float  # highest Cs accepted
    limits: dict[str, list] = field(default_factory=dict)  # element -> [min or None, max or None]

    @property
    def last_week(self) -> int:
        return self.first_week + self.weeks - 1

    @property
    def days(self) -> tuple[int, int]:
        """First and last day its rock leaves."""
        return self.first_week * WEEK, (self.last_week + 1) * WEEK - 1

    def use(self, day: int) -> float:
        """t of P2O5 its plant takes from it on a day: the same every day."""
        first, last = self.days
        return self.p2o5_t / (last - first + 1) if first <= day - LEAD <= last else 0.0

    def terms(self, cs: float | None = -1.0) -> Terms:
        """An empty field is no limit: without a lowest P2O5, even the usual 30.2 % floor is lifted."""
        low, high = self.limits.get("P2O5", [None, None])
        others = [(ELEMENTS.index(e), *pair) for e, pair in self.limits.items() if e != "P2O5"]
        return Terms(self.cs if cs == -1.0 else cs, low or 0.0, ((0, None, high), *others))


@dataclass(frozen=True)
class Delivery:
    """An accepted request: what is reserved for it."""

    request: Request
    sulfate: int
    flows: tuple  # (class, corridor, week, kt)
    agreed: int = -1  # day it was accepted: the chain knows it from the next morning


def delivery(terms: dict, day: int = -1) -> Delivery:
    """From what the history keeps (twin/desk.py, agreement)."""
    flows = tuple((tuple(cls), c, w, t) for cls, c, w, t in terms["flows"])
    return Delivery(Request(**terms["request"]), terms["sulfate"], flows, day)
