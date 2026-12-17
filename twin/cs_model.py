"""Cs forward: from the seven elements of a rock to the Cs an acid plant should measure."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from twin.chemistry import acid_coefficients, cs_formula
from twin.constants import ELEMENTS
from twin.params import Params

Z90 = 1.645  # 90 % of a normal law lies within +- 1.645 sd


@dataclass(frozen=True)
class CsForecast:
    formula: float  # OCP's formula
    mean: float  # predicted Cs at the plant
    sd: float  # uncertainty of the plant level and response, and plant noise, together
    low: float
    high: float
    parts: dict[str, float]  # they add up to the mean


class CsModel:
    """Cs = level + phi x (formula - reference), with what is not known about level and phi."""

    def __init__(self, params: Params, mean=None, cov=None):
        self.p = params
        self.mean = np.array([params["client.level"], params["client.phi"]] if mean is None else mean, float)
        sds = [params["client.level_sd"], params["client.phi_sd"]]
        self.cov = np.diag(np.square(sds)) if cov is None else np.array(cov, float)

    def _cs(self, formula: float) -> float:
        return float(self.mean[0] + self.mean[1] * (formula - self.p["client.reference"]))

    def forward(self, chem: Sequence[float]) -> CsForecast:
        """ValueError when there is no P2O5."""
        formula = cs_formula(chem, self.p)
        mean, gap = self._cs(formula), np.array([1.0, formula - self.p["client.reference"]])
        sd = float(np.sqrt(gap @ self.cov @ gap + self.p["client.noise"] ** 2))
        return CsForecast(formula, mean, sd, mean - Z90 * sd, mean + Z90 * sd, self._parts(chem, formula))

    def _parts(self, chem: Sequence[float], formula: float) -> dict[str, float]:
        a, b, _ = acid_coefficients(self.p)
        level, phi = self.mean
        per_p2o5 = phi / (self.p["client.eta"] * chem[0])
        cao, so4 = per_p2o5 * a * chem[1], -per_p2o5 * b * chem[3]
        return {
            "CaO": float(cao),
            "SO4": float(so4),
            "Free acid (set by MgO)": float(phi * formula - cao - so4),
            "Plant level": float(level - phi * self.p["client.reference"]),
        }

    def sensitivity(self, chem: Sequence[float]) -> dict[str, float]:
        """Change of Cs when one element rises by 1 % of its value."""
        chem = np.asarray(chem, float)
        base, change = cs_formula(chem, self.p), {}
        for i, element in enumerate(ELEMENTS):
            raised = chem.copy()
            raised[i] *= 1.01
            change[element] = self._cs(cs_formula(raised, self.p)) - self._cs(base)
        return change

    def cao_for(self, cs: float, p2o5: np.ndarray, chem: Sequence[float]) -> np.ndarray:
        """The CaO that gives this Cs at each P2O5, with the MgO class and the SO4 of `chem`."""
        a, b, _ = acid_coefficients(self.p)
        formula = self.p["client.reference"] + (cs - self.mean[0]) / self.mean[1]
        free_acid = self.p["client.eta"] * cs_formula(chem, self.p) - (a * chem[1] - b * chem[3]) / chem[0]
        return (np.asarray(p2o5) * (self.p["client.eta"] * formula - free_acid) + b * chem[3]) / a

    def around(self, chem: Sequence[float], spread: dict[str, float], n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
        """n rocks around this one and their predicted Cs. spread: relative sd of each element, in %."""
        sd = np.array([spread.get(e, 0.0) for e in ELEMENTS]) / 100
        draws = np.clip(np.random.default_rng(seed).standard_normal((n, len(ELEMENTS))), -3, 3)
        rocks = np.asarray(chem, float) * (1 + sd * draws)
        return rocks, np.array([self._cs(cs_formula(rock, self.p)) for rock in rocks])
