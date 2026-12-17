"""The history of every part of the chain: a simulated past, then the run. And its statistics.

One long table: day, node, item, tag, value, unit, source. Days before 0 are the past. `source` is where the
value would come from at OCP: PI (sensors, in real time) or LIMS (laboratory, result known the next day).
The past is the same simulator with the fixed recipe in normal operation. The slow drift of its ore is drawn
backwards from the run's first day, so the curves join.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from twin.constants import ELEMENTS, MINES, PLANTS
from twin.physical import PAST_DAYS, Physical, Rock, view
from twin.planner.network import make_agents
from twin.run import Run, simulate

COLUMNS = ("day", "node", "item", "tag", "value", "unit", "source")
PAST_SEED = 100_000  # the past draws its daily noises from another seed than the run
WHOLE_MINE, RECEIVED, REJECTS, ALL = "Whole mine", "Ore received", "Rejects", "All"
UNITS = {**dict.fromkeys(ELEMENTS, "%"), "Cd": "ppm"}


def drift_before(params, seed: int, models: dict | None, days: int) -> np.ndarray | None:
    """The ore's slow drift on the days before the run, oldest first; None for an ore without drift.
    The drift is as likely read backwards as forwards, so it is drawn from day 0 into the past."""
    deposit = make_agents(params, seed, models)["deposit"]
    if getattr(deposit, "_slow", None) is None:
        return None
    rho, rng = params["deposit.slow_persistence"], np.random.default_rng([seed, PAST_SEED])
    path = [deposit._slow]
    for _ in range(days - 1):
        path.append(rho * path[-1] + np.sqrt(1 - rho**2) * (deposit._slow_l @ rng.standard_normal(5)))
    return np.array(path[::-1])


def past_run(run: Run) -> Run:
    """The 26 weeks before this run, with its parameters, models and configuration."""
    drift = drift_before(run.params, run.seed, run.models, PAST_DAYS)
    return simulate("normal", "Fixed recipe", PAST_DAYS, run.seed + PAST_SEED, run.overrides, models=run.models,
                    layout=run.layout, drift=drift)


class History:
    def __init__(self, run: Run, past: Run):
        self.views = (Physical(past, seed=run.seed, offset=-PAST_DAYS), view(run))
        self.layout = run.layout
        self._nodes: dict[str, pd.DataFrame] = {}

    def nodes(self) -> list[str]:
        return [*(f"mine.{m}" for m in MINES), *(f"raw.{m}" for m in MINES), *(f"plant.{p}" for p in PLANTS),
                "head", "pipe", "terminal", *(f"client.{c.name}" for c in self.layout.clients), "export", "dryers"]

    def of(self, node: str) -> pd.DataFrame:
        """The history of one part of the chain."""
        if node not in self._nodes:
            kind, _, name = node.partition(".")
            rows = []
            for v in self.views:
                for day in range(v.days):
                    rows += [(day + v.offset, node, *row) for row in READERS[kind](v, day, name)]
                if kind == "client":
                    cs = v.client_cs()
                    rows += [(int(d) + v.offset, node, name, "Cs", value, "t/t", "LIMS")
                             for d, value in cs.loc[cs.name == name, ["day", "cs"]].itertuples(index=False)
                             if np.isfinite(value)]
            self._nodes[node] = pd.DataFrame(rows, columns=COLUMNS)
        return self._nodes[node]

    def table(self) -> pd.DataFrame:
        return pd.concat([self.of(node) for node in self.nodes()], ignore_index=True)


# ----- rows of one day: (item, tag, value, unit, source) -----
def _quality(item: str, rock: Rock) -> list[tuple]:
    if rock.chem is None:
        return []
    rows = [(item, e, float(x), UNITS[e], "LIMS") for e, x in zip(ELEMENTS, rock.chem)]
    return [*rows, (item, "CaO/P2O5", rock.ratio, "", "LIMS")]


def _flow(item: str, rock: Rock, tag: str = "Tonnes") -> list[tuple]:
    return [(item, tag, rock.t, "t", "PI"), *_quality(item, rock)]


def _mine(v: Physical, day: int, mine: str) -> list[tuple]:
    rows = _flow(WHOLE_MINE, v.mined(day, mine))
    for s in v.sources(day, mine):
        rows += [(s.name, "Share", 100 * s.share, "%", "PI"), *_flow(s.name, s.rock)]
    return rows


def _total(rocks) -> Rock:
    rocks = [r for r in rocks if r.t > 0]
    t = sum(r.t for r in rocks)
    return Rock(t, sum(r.t * r.chem for r in rocks) / t if t > 0 else None)


def _raw(v: Physical, day: int, mine: str) -> list[tuple]:
    held = v.raw(day, mine)
    return [*_flow(ALL, _total(held.values()), "Level"), *((f, "Level", r.t, "t", "PI") for f, r in held.items())]


def _plant(v: Physical, day: int, plant: str) -> list[tuple]:
    w = v.washing(day, plant)
    rows = _flow(RECEIVED, w.feed)
    for label, rock in w.lines.items():
        rows += _flow(label, rock)
    return rows + _flow(REJECTS, w.reject)


def _tank_rows(tanks) -> list[tuple]:
    lines: dict[str, list[Rock]] = {}
    for tank in tanks:
        lines.setdefault(tank.line, []).append(tank.rock)
    return [row for label, rocks in lines.items() for row in _flow(label, _total(rocks), "Level")]


def _pipe(v: Physical, day: int, _) -> list[tuple]:
    pumped = v.pumped(day)
    batches = {s.line: s for s in pumped if s.kind == "slurry"}
    rows = [(ALL, f"{kind.capitalize()} pumped", sum(s.m3 for s in pumped if s.kind == kind), "m³", "PI")
            for kind in ("slurry", "water")]
    for label in v.line_names:
        s = batches.get(label)
        rows.append((label, "Tonnes", s.t if s else 0.0, "t", "PI"))
        if s:
            rows += [(label, "P2O5", s.p2o5, "%", "LIMS"), (label, "CaO", s.cao, "%", "LIMS"),
                     (label, "CaO/P2O5", s.cao / s.p2o5, "", "LIMS")]
    return rows


def _client(v: Physical, day: int, name: str) -> list[tuple]:
    c = next(c for c in v.clients(day) if c.name == name)
    p2o5 = c.rock.t * c.rock.chem[0] / 100 if c.rock.chem is not None else 0.0
    return [*_flow(name, c.rock, "Rock used"), (name, "P2O5 used", p2o5, "t", "PI"),
            (name, "Stock", c.stock_t, "t", "PI"), (name, "Flow", c.meter.flow, "m³/h", "PI"),
            *([(name, "Density", c.meter.density, "g/L", "PI")] if c.meter.flow > 0 else []),
            (name, "Tonnes by the meters", c.meter.tonnes, "t", "PI")]


def _export(v: Physical, day: int, _) -> list[tuple]:
    return [*_flow("Export", _total(v.jorf(day)["EXPORT"].values()), "Stock"),
            ("Export", "Rock used", v.run.states[day]["jorf"]["EXPORT"]["used_t"], "t", "PI")]


def _dryers(v: Physical, day: int, _) -> list[tuple]:
    return [("Dryers", "Tonnes", v.run.states[day]["dryers"]["t"], "t", "PI")]


READERS = {
    "mine": _mine, "raw": _raw, "plant": _plant, "pipe": _pipe, "client": _client, "export": _export,
    "dryers": _dryers, "head": lambda v, day, _: _tank_rows(v.head_tanks(day)),
    "terminal": lambda v, day, _: _tank_rows(v.terminal_tanks(day)),
}


# ----- reading a history -----
def known(frame: pd.DataFrame, day: int) -> pd.DataFrame:
    """What is known on this day: PI at once, LIMS results the day after the sample."""
    return frame[(frame.day <= day) & ((frame.source == "PI") | (frame.day < day))]


def statistics(frame: pd.DataFrame, item: str, day: int, window: int) -> pd.DataFrame:
    """One row per element, over the last `window` days known on `day`. The mean is weighted by tonnes;
    the trend is the straight line through the values, per 30 days."""
    part = known(frame, day)
    part = part[(part.item == item) & (part.day > day - window)]
    weight_tag = next((t for t in ("Tonnes", "Level", "Rock used", "Stock") if (part.tag == t).any()), None)
    weights = part[part.tag == weight_tag].set_index("day").value
    rows = {}
    for element in ELEMENTS:
        values = part[part.tag == element].set_index("day").value
        if values.empty:
            continue
        w = weights.reindex(values.index).fillna(0.0)
        mean = float((values * w).sum() / w.sum()) if w.sum() > 0 else float(values.mean())
        sd = float(values.std(ddof=0))
        trend = float(np.polyfit(values.index, values, 1)[0] * 30) if len(values) > 2 else 0.0
        rows[element] = {
            "last": float(values.iloc[-1]), "mean": mean, "sd": sd, "cv": 100 * sd / mean if mean else 0.0,
            "min": float(values.min()), "median": float(values.median()), "max": float(values.max()),
            "trend": trend, "n": len(values),
        }
    return pd.DataFrame.from_dict(rows, orient="index")
