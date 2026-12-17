"""Everything a planner needs, read from the agents, so a swapped model reaches the planner."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import twin.agents  # noqa: F401  (registers every agent model)
from twin.agents.base import MODELS, Agent, create
from twin.constants import ARCS, CORRIDORS, EXPORT, FAMILIES, MINES, PLANTS, ROUTES
from twin.params import Params

PRODUCT_CLASSES = [(p, f, r) for p in PLANTS for f in FAMILIES for r in ROUTES]
DIRECT_CLASSES = [("direct", m, f) for m in MINES for f in FAMILIES]


@dataclass
class Network:
    classes: list[tuple]  # 54 treated (plant, family, route), then 24 ("direct", mine, family)
    chem: np.ndarray  # (78, 7), % of dry mass
    yields: np.ndarray  # (78,), 1.0 for direct
    mine_capacity: dict[str, float]  # t/day after availability, as every capacity here
    mine_min: dict[str, float]  # lowest rate a mine may run at
    link_capacity: dict[tuple[str, str], float]
    plant_capacity: dict[str, float]
    dryer_capacity: float
    pipeline_capacity: float
    min_rate: float
    tilt: float
    mixes: dict[str, np.ndarray]
    ore_cost: dict[str, float]
    route_cost: dict[str, float]
    corridor_cost: dict[tuple[str, str], float]  # (corridor, client), drying included where it applies
    need: dict[str, float]  # t of P2O5 in rock per day (acid clients); t of rock per day (export)
    floor: dict[str, float]
    rail_to_acid: bool
    export_rail_min: float

    @property
    def acid(self) -> tuple[str, ...]:
        return tuple(j for j in self.need if j != EXPORT)


def plant_split(capacity: dict[str, float], to_daoui: float, to_beni_amir: float) -> dict[str, dict[str, float]]:
    """For each mine, the share of its ore sent to each plant. the Daoui mine, Beni Amir and MEA have
    one plant each; Sidi Chennane goes by free capacity: what Daoui and Beni Amir have left after
    the ore of the other mines (to_daoui, to_beni_amir, in the unit of capacity)."""
    free_d = max(capacity["Daoui"] - to_daoui, 0.0)
    free_b = max(capacity["BeniAmir"] - to_beni_amir, 0.0)
    share_d = free_d / (free_d + free_b) if free_d + free_b > 0 else 0.0
    return {
        "SC": {"Daoui": share_d, "BeniAmir": 1 - share_d},
        "BA": {"BeniAmir": 1.0},
        "MEA": {"MEA": 1.0},
        "DA": {"Daoui": 1.0},
    }


def make_agents(
    params: Params, seed: int = 0, models: dict[str, str] | None = None
) -> dict[str, Agent]:
    """One agent per key, each with its own random generator derived from the seed."""
    models = models or {}
    streams = np.random.SeedSequence(seed).spawn(len(MODELS))
    return {
        key: create(key, params, np.random.default_rng(stream), models.get(key))
        for key, stream in zip(MODELS, streams)
    }


def build_network(
    params: Params,
    agents: dict[str, Agent] | None = None,
    raw_chem: dict | None = None,
    treated_chem: dict | None = None,
    availability: dict[str, float] | None = None,
) -> Network:
    """raw_chem: ore chemistry by family or (mine, family); treated_chem: product chemistry by class."""
    agents = agents if agents is not None else make_agents(params)
    avail = availability or {}
    raw_chem, treated_chem = raw_chem or {}, treated_chem or {}
    extraction, washing, drying = agents["extraction"], agents["washing"], agents["drying"]
    transport, client, blending = agents["transport"], agents["client"], agents["blending"]
    p = washing.p

    def raw(mine: str, family: str) -> np.ndarray:
        for key in ((mine, family), family):
            if key in raw_chem:
                return np.asarray(raw_chem[key], float)
        return p.base_chem(family)

    chem, yields = [], []
    for plant, family, route in PRODUCT_CLASSES:
        c, y = washing.transform(raw("", family), plant, family, route)
        chem.append(np.asarray(treated_chem.get((plant, family, route), c), float))
        yields.append(y)
    for _, mine, family in DIRECT_CLASSES:
        key = ("direct", mine, family)
        chem.append(np.asarray(treated_chem.get(key, raw(mine, family)), float))
        yields.append(1.0)

    mine_capacity = {m: extraction.capacity(m) * avail.get(f"mine.{m}", 1.0) for m in MINES}
    min_rate = p["extraction.min_rate"]
    mine_min = {
        m: min(min_rate * extraction.capacity(m), mine_capacity[m]) for m in MINES
    }
    pipeline = transport.capacity("pipeline") * avail.get("transport.pipeline", 1.0)
    dryers = min(
        drying.capacity() * avail.get("drying", 1.0),
        transport.capacity("rail") * avail.get("transport.rail", 1.0),
    )
    return Network(
        classes=PRODUCT_CLASSES + DIRECT_CLASSES,
        chem=np.array(chem),
        yields=np.array(yields),
        mine_capacity=mine_capacity,
        mine_min=mine_min,
        link_capacity={
            (m, plant): p[f"washing.link.{plant}"] * 1e6 / 365
            for m, plant in ARCS
            if m == "SC"  # the only mine with a limit on its link
        },
        plant_capacity={
            plant: washing.capacity(plant) * avail.get(f"plant.{plant}", 1.0)
            for plant in PLANTS
        },
        dryer_capacity=dryers,
        pipeline_capacity=pipeline,
        min_rate=min_rate,
        tilt=p["extraction.tilt"],
        mixes=params.mixes,
        ore_cost={f: extraction.unit_cost(f) for f in FAMILIES},
        route_cost={r: washing.unit_cost(r) for r in ROUTES},
        corridor_cost={
            (c, j): transport.unit_cost(c, j) for c in CORRIDORS for j in params.everyone
        },
        need={j: client.need(j) for j in params.everyone},
        floor={j: blending.floor(j) for j in params.everyone},
        rail_to_acid=bool(round(p["transport.rail_to_acid"])),
        export_rail_min=p["transport.export_rail_min"],
    )
