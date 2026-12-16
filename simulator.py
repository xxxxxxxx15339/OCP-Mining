"""Private numeric reference. Inputs use simulator cell scales."""

from typing import NamedTuple

import numpy as np
from numpy.typing import ArrayLike

ALPHA = 98 / 56 * 0.991 * 0.98
BETA = 98 / 96


class Result(NamedTuple):
    chemical: ArrayLike
    operating: ArrayLike
    sulfate: ArrayLike
    cs: ArrayLike


def numeric(name: str, value: ArrayLike, positive: bool = False) -> np.ndarray:
    """Fail the entire call on missing, nonnumeric or invalid inputs."""
    if isinstance(value, (list, tuple)) and any(
        isinstance(x, (bool, np.bool_)) for x in np.asarray(value, dtype=object).flat
    ):
        raise ValueError(f"{name} contains boolean")
    raw = np.asarray(value)
    if raw.dtype.kind not in "iuf" or not raw.size or not np.isfinite(raw).all():
        raise ValueError(f"{name} requires finite numbers")
    if positive and (raw <= 0).any():
        raise ValueError(f"{name} must be positive")
    result = raw.astype(float)
    if not np.isfinite(result).all() or positive and (result <= 0).any():
        raise ValueError(f"{name} invalid in float64")
    return result


def yield_fraction(eta: ArrayLike, unit: str) -> np.ndarray:
    """Convert explicitly declared percentage points once."""
    if not isinstance(unit, str) or unit not in ("fraction", "points"):
        raise ValueError("Expected fraction or points")
    values = numeric("eta", eta, True)
    limit = 1 if unit == "fraction" else 100
    if (values > limit).any():
        raise ValueError(f"eta exceeds {limit} {unit}")
    if unit == "points" and (values <= 1).any():
        raise ValueError(
            "Ambiguous eta points <=1. Quarantine pending verified source basis"
        )
    return values / limit


def sulfate_rule(
    scenario: str, s: ArrayLike | None, e3: ArrayLike | None
) -> np.ndarray:
    """B uses supplied sulfate. C uses only E3."""
    if scenario == "B" and e3 is None:
        return numeric("s", s)
    if scenario == "C" and s is None:
        x = numeric("e3", e3)
        return np.where(x < 0.6, 32.0, np.where(x <= 0.8, 35.0, 38.0))
    raise ValueError("Supply only s for B or only e3 for C")


def chemical(e1: ArrayLike, e4: ArrayLike, e15: ArrayLike) -> ArrayLike:
    """Signed chemical terms in worksheet order."""
    base = numeric("e1", e1, True)
    return ALPHA * numeric("e4", e4) / base - BETA * numeric("e15", e15) / base


def operating(s: ArrayLike, d: ArrayLike, k: ArrayLike) -> ArrayLike:
    """Preserve sequential divisions from the sheet."""
    return 1 / numeric("k", k, True) / numeric("d", d, True) * numeric("s", s) * 98 / 96


def simulate(
    *,
    e1: ArrayLike,
    e4: ArrayLike,
    e15: ArrayLike,
    d: ArrayLike,
    k: ArrayLike,
    eta: ArrayLike,
    scenario: str,
    s: ArrayLike | None = None,
    e3: ArrayLike | None = None,
    unit: str,
) -> Result:
    """Broadcast numeric inputs. Density in g/L, other scales as in Excel."""
    with np.errstate(all="raise"):
        sulfate = sulfate_rule(scenario, s, e3)
        a = chemical(e1, e4, e15)
        b = operating(sulfate, d, k)
        eta_fraction = yield_fraction(eta, unit)
        g = (a + b) / eta_fraction
        return Result(a, b, sulfate, g)


def derivatives(
    e1: float,
    e4: float,
    e15: float,
    s: float,
    d: float,
    k: float,
    eta: float,
    *,
    unit: str,
) -> dict[str, float]:
    """Independent partials with other cells held fixed."""
    eta = yield_fraction(eta, unit)
    b = operating(s, d, k)
    g = (chemical(e1, e4, e15) + b) / eta
    return {
        "e4": ALPHA / (eta * e1),
        "e15": -BETA / (eta * e1),
        "e1": -(ALPHA * e4 - BETA * e15) / (eta * e1**2),
        "s": BETA / (eta * d * k),
        "eta": -g / eta,
        "d": -b / (eta * d),
        "k": -b / (eta * k),
    }


POINTS = [
    (2, 4, 1, 1, 2, 1, 0.8),
    (30, 47, 2, 35, 1270, 0.25, 0.92),
    (5, 1, 9, 4, 8, 2, 0.7),
]


def sensitivities() -> list[dict]:
    """Central differences on independent synthetic points."""
    rows = []
    for i, point in enumerate(POINTS):
        p = dict(zip(["e1", "e4", "e15", "s", "d", "k", "eta"], point, strict=True))
        for key, v in derivatives(**p, unit="fraction").items():
            h = 1e-5 * abs(p[key])
            plus, minus = [
                simulate(**(p | {key: p[key] + step}), scenario="B", unit="fraction").cs
                for step in (h, -h)
            ]
            fd = (plus - minus) / (2 * h)
            rows.append(
                {
                    "point": i,
                    "key": key,
                    "h": h,
                    "analytic": v,
                    "finite": fd,
                    "error": abs(fd - v),
                    "passed": np.isclose(fd, v, rtol=1e-7, atol=1e-9),
                }
            )
    return rows
