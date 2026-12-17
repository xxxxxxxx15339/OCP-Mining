"""The map state of one day: plain dicts and floats, missing chemistry as None."""

from __future__ import annotations

import numpy as np

from twin.chemistry import client_cs
from twin.constants import ARCS, CORRIDORS, EXPORT, FAMILIES, MINES, PLANTS, ROUTES
from twin.lot import blend


def map_links(clients) -> list[tuple[str, str]]:
    """Links always on the map, even on a day nothing moves along them."""
    return [
        *((f"mine.{m}", f"raw.{m}") for m in MINES), *((f"raw.{m}", f"plant.{p}") for m, p in ARCS),
        *((f"plant.{p}", "treated") for p in PLANTS), *(("treated", c) for c in CORRIDORS),
        *((c, f"jorf.{j}") for c in CORRIDORS for j in clients),
    ]


def chem_view(chem) -> tuple[float | None, float | None]:
    """P2O5 and CaO/P2O5 (recomputed from the chemistry), or None."""
    if chem is None or chem[0] <= 0:
        return None, None
    return float(chem[0]), float(chem[1] / chem[0])


class Links:
    """Tonnes and chemistry moved along each link during one day."""

    def __init__(self, clients) -> None:
        self._sum = {k: [0.0, np.zeros(7)] for k in map_links(clients)}

    def add(self, src: str, dst: str, parts) -> None:
        total = self._sum.setdefault((src, dst), [0.0, np.zeros(7)])
        for lot, t in parts:
            total[0] += t
            total[1] += lot.chem * t

    def as_dict(self) -> dict:
        out = {}
        for key, (t, chem_t) in self._sum.items():
            p2o5, ratio = chem_view(chem_t / t if t > 1e-9 else None)
            out[key] = {"t": float(t), "P2O5": p2o5, "ratio": ratio}
        return out


def _average(parts):
    chem, tonnes, _ = blend(parts)
    return chem if tonnes > 0 else None


def day_state(world, mines, plants, ship, missing, links: Links, totals) -> dict:
    a, p, av = world.agents, world.params, world.avail
    raw_piles, client = a["raw_stock"].piles, a["client"]
    state = {"day": world.day, "totals": {k: float(v) for k, v in totals.items()}}
    state["mines"] = {
        m: {"t": float(mines[m]), "capacity": a["extraction"].capacity(m), "available": av(f"mine.{m}")}
        for m in MINES
    }
    state["raw"] = {}
    for m in MINES:
        parts = [(pile, pile.tonnes()) for f in FAMILIES if (pile := raw_piles[(m, f)]).tonnes() > 0]
        chem = sum(pile.average() * t for pile, t in parts) / sum(t for _, t in parts) if parts else None
        p2o5, ratio = chem_view(chem)
        state["raw"][m] = {
            "t": world.raw_tonnes(m), "capacity": a["raw_stock"].capacity(m), "P2O5": p2o5, "ratio": ratio,
        }
    state["plants"] = {}
    for pl in PLANTS:
        row = plants[pl]
        state["plants"][pl] = {
            "t": float(row["t"]),
            "capacity": a["washing"].capacity(pl),
            "available": av(f"plant.{pl}"),
            "routes": {r: float(row["routes"][r]) for r in ROUTES},
            "P2O5_in": chem_view(_average(row["in"]))[0],
            "P2O5_out": chem_view(_average(row["out"]))[0],
            "reject_t": float(row["reject_t"]),
        }
    state["treated"] = {"t": world.treated_tonnes(), "capacity": world.treated_capacity}
    state["dryers"] = {
        "t": ship["corridor_t"]["rail"], "capacity": a["drying"].capacity(), "available": av("drying"),
    }
    state["pipeline"] = {
        "t": ship["corridor_t"]["pipeline"],
        "capacity": a["transport"].capacity("pipeline"),
        "available": av("transport.pipeline"),
    }
    state["rail"] = {"t": ship["corridor_t"]["rail"]}
    state["jorf"] = {}
    for j in p.everyone:
        pile = client.stock[j]
        tonnes, need = pile.tonnes(), client.need(j, world.day)
        held = tonnes if j == EXPORT or tonnes <= 0 else tonnes * pile.average()[0] / 100
        week = _average(world.shipped_week[j]) if j != EXPORT else None
        state["jorf"][j] = {
            "t": tonnes,
            "days": float(held / need) if need > 0 else None,
            "missing_t": float(missing[j]),
            "cs_week": client_cs(week, p, j) if week is not None else None,
            "ceiling": None if j == EXPORT else world.limit(j, world.day),
            "used_t": float(world.consumed[j][0]),
        }
    state["links"] = links.as_dict()
    state["detail"] = _detail(world)
    return state


def _detail(world) -> dict:
    """What twin/physical.py needs to tell lines, tanks and clients apart: stocks by ore quality, and the
    batches still held at Jorf."""
    def held(piles):
        return {k: (pile.tonnes(), pile.average()) for k, pile in piles.items() if pile.tonnes() > 0}

    return {
        "raw": held(world.agents["raw_stock"].piles),
        "treated": held(world.treated),
        "jorf": {j: [(lot.id, float(t)) for lot, t in world.agents["client"].stock[j].parts()] for j in world.params.everyone},
        "used": {j: world.consumed[j] for j in world.params.everyone},
    }
