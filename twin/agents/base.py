"""What every agent has in common, and the registry of agent models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from twin.params import Params


@dataclass(frozen=True)
class Offer:
    stage: str
    option: str
    max_t_day: float
    cost_t: float
    chem: np.ndarray | None = None
    delay_days: int = 0


@dataclass(frozen=True)
class Target:
    max_ratio: float
    min_p2o5: float
    max_mgo: float
    tonnes_day: float
    note: str = ""


class Agent(ABC):
    key: str
    model_name: str
    title: str
    role: str
    decides: str
    equations: str  # plain text, shown on the agent's page
    inputs: dict[str, dict]  # widgets for "try it alone"

    def __init__(self, params: Params, rng: np.random.Generator | None = None):
        self.p = params
        self.rng = rng if rng is not None else np.random.default_rng(0)

    def parameter_ids(self) -> list[str]:
        table = self.p.table
        return [i for i in table.index if table.at[i, "component"] == self.key]

    @abstractmethod
    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]: ...

    def translate(self, target: Target) -> Target:
        return target

    @abstractmethod
    def try_once(self, **inputs) -> dict:
        """Run alone: {"summary": str, "table": list[dict], "balance_ok": bool}."""


MODELS: dict[str, dict[str, type[Agent]]] = {}


def register(key: str, model_name: str):
    def wrap(cls: type[Agent]) -> type[Agent]:
        cls.key, cls.model_name = key, model_name
        MODELS.setdefault(key, {})[model_name] = cls
        return cls

    return wrap


def create(
    key: str,
    params: Params,
    rng: np.random.Generator | None = None,
    model: str | None = None,
) -> Agent:
    if key not in MODELS:
        raise ValueError(f"unknown agent {key}; known agents: {', '.join(MODELS)}")
    models = MODELS[key]
    if model is None:
        model = next(iter(models))
    if model not in models:
        raise ValueError(f"unknown model {model} for {key}; known: {', '.join(models)}")
    return models[model](params, rng)


def per_day(mt_per_year: float) -> float:
    return mt_per_year * 1e6 / 365
