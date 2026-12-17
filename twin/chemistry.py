"""Cs: OCP's formula, the scaled prediction and the ceiling arithmetic."""

from __future__ import annotations

from collections.abc import Sequence

import simulator
from twin.params import Params

SULFUR_PER_ACID = 32 / 98
S_CLASSES = (32.0, 35.0, 38.0)


def cs_formula(chem: Sequence[float], p: Params) -> float:
    """OCP's Cs in t H2SO4 per t P2O5. chem is in ELEMENTS order."""
    p2o5, cao, mgo, so4 = chem[0], chem[1], chem[2], chem[3]
    if p2o5 <= 0:
        raise ValueError("P2O5 must be positive")
    result = simulator.simulate(
        e1=p2o5,
        e4=cao,
        e15=so4,
        e3=mgo,
        d=p["client.density"],
        k=p["client.k"],
        eta=p["client.eta"],
        scenario="C",
        unit="fraction",
    )
    return float(result.cs)


def predict_cs(chem: Sequence[float], p: Params) -> float:
    return p["client.level"] + p["client.phi"] * (
        cs_formula(chem, p) - p["client.reference"]
    )


def client_cs(chem: Sequence[float], p: Params, client: str) -> float:
    """Cs expected at one client's plant: the prediction, and its usual gap."""
    return float(predict_cs(chem, p)) + p.gap(client)


def ceiling_on_formula(ceiling: float, p: Params, margin: float = 0.0) -> float:
    """The formula value whose prediction equals ceiling minus margin."""
    return (
        p["client.reference"] + (ceiling - margin - p["client.level"]) / p["client.phi"]
    )


def acid_coefficients(p: Params) -> tuple[float, float, tuple[float, float, float]]:
    """A, B and the constant term for each sulfate class."""
    kd = p["client.k"] * p["client.density"]
    return (
        simulator.ALPHA,
        simulator.BETA,
        tuple(simulator.BETA * s / kd for s in S_CLASSES),
    )


def max_ratio(ceiling: float, p: Params, so4_ratio: float = 0.0625) -> float:
    """Highest CaO/P2O5 that stays under the ceiling, in the lowest sulfate class."""
    a, b, h = acid_coefficients(p)
    target = ceiling_on_formula(ceiling, p, p["coordinator.margin"]) * p["client.eta"]
    return (target + b * so4_ratio - h[0]) / a


def to_sulfur(cs: float) -> float:
    return cs * SULFUR_PER_ACID
