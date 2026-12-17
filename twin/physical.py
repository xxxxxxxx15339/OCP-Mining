"""The chain in detail, read from a run: loading points, washing steps, lines, tanks, batches, meters, clients.

Nothing here decides anything. The run gives the tonnes and the chemistry of every lot; this module shares
them out by the rules below, and every tonne is found again (tests/twin/test_physical.py).

- A source's tonnes: the mine's tonnes of each ore quality, by the source's weight and mix, with a small
  daily variation. The chemistry of an ore quality is the same at every source of the mine on a given day.
- Washing: the real lots. A washed lot knows the ore lots it came from.
- Tanks: the stock of a line is spread between the plant and the head station by capacity. The same at Jorf
  between the terminal station and the clients. Tanks of a line fill one after the other.
- Pipe: it is always full. Each line gives one batch a day; what is not slurry is water between the batches.
- Meters: flow and density of the slurry with a small reading error.
- Clients: each takes its share of its group's rock. Its Cs is the group's measured Cs, plus its usual gap
  and its own noise; gaps and noises are centred, so that the group's Cs does not move.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from zlib import crc32

import numpy as np
import pandas as pd

from twin.agents.base import create
from twin.constants import CLIENTS, FAMILIES, ROUTES
from twin.layout import Line, tank_kt
from twin.run import WEEK, Run

PIPE_KM = 187.0  # Khouribga to Jorf Lasfar, Published (OCP)
RAIL = "By train"
PAST_DAYS = 182  # 26 weeks of history before day 0 (twin/history.py)
SOURCE_SD, SOURCE_MEMORY = 0.10, 0.9  # daily variation of a source's weight and mix: Assumed
CLIENT_SD, CLIENT_MEMORY = 0.004, 0.8  # t/t, a client's own weekly Cs noise: Assumed
FLOW_ERROR, DENSITY_ERROR = 0.005, 0.001  # meters, relative: Assumed


@dataclass(frozen=True, eq=False)
class Rock:
    """Dry tonnes and their chemistry (None when there is no rock)."""

    t: float
    chem: np.ndarray | None

    def part(self, share: float) -> Rock:
        return Rock(self.t * share, self.chem if self.t * share > 0 else None)

    @property
    def ratio(self) -> float | None:
        return None if self.chem is None else float(self.chem[1] / self.chem[0])


@dataclass(frozen=True)
class SourceDay:
    name: str
    share: float  # of the mine's tonnes that day
    rock: Rock


@dataclass(frozen=True)
class RouteDay:
    feed: Rock
    product: Rock
    reject: Rock


@dataclass(frozen=True)
class Washing:
    """One washing plant, one day, step by step."""

    received: dict[str, Rock]  # mine -> ore
    qualities: dict[str, Rock]  # ore quality -> ore
    routes: dict[str, RouteDay]
    lines: dict[str, Rock]  # product line -> product
    feed: Rock
    product: Rock
    reject: Rock

    @property
    def yield_(self) -> float | None:
        return self.product.t / self.feed.t if self.feed.t > 0 else None


@dataclass(frozen=True)
class Tank:
    line: str
    number: int
    capacity_t: float
    rock: Rock


@dataclass(frozen=True)
class Segment:
    """A stretch of the pipe: a batch of slurry, or the water behind it."""

    kind: str  # "slurry" or "water"
    line: str  # product line, empty for water
    day: int  # day it was pumped
    m3: float
    t: float = 0.0  # dry tonnes
    p2o5: float | None = None
    cao: float | None = None
    start_km: float = 0.0  # from the head station
    end_km: float = 0.0

    @property
    def rock(self) -> Rock:
        chem = None if self.p2o5 is None else np.array([self.p2o5, self.cao])
        return Rock(self.t, chem)


@dataclass(frozen=True)
class Meter:
    flow: float  # m3/h, average of the day
    density: float  # g/L
    tonnes: float  # dry t a day, from the two readings


@dataclass(frozen=True)
class ClientDay:
    name: str
    group: str
    rock: Rock  # used that day
    stock_t: float  # in its own tanks
    capacity_t: float
    meter: Meter  # of the slurry it receives
    by_train_t: float  # the part of its rock that came dry


def _sum(parts) -> Rock:
    """One rock out of (tonnes, chemistry) parts."""
    total, chem_t = 0.0, np.zeros(7)
    for t, chem in parts:
        if t > 0:
            total += t
            chem_t = chem_t + t * chem
    return Rock(float(total), chem_t / total if total > 0 else None)


def _rng(seed: int, *keys) -> np.random.Generator:
    return np.random.default_rng([seed, *(k if isinstance(k, int) else crc32(str(k).encode()) for k in keys)])


def _steady(rng, n: int, width: int, sd: float, memory: float) -> np.ndarray:
    """n steps of `width` slow noises. The first steps do not depend on n."""
    noise = rng.standard_normal((n, width)) * sd
    for i in range(1, n):
        noise[i] = memory * noise[i - 1] + np.sqrt(1 - memory**2) * noise[i]
    return noise


class Physical:
    def __init__(self, run: Run, seed: int | None = None, offset: int = 0):
        """offset: -PAST_DAYS for the past run, so that its noises join the run's at day 0."""
        self.run, self.layout, self.p = run, run.layout, run.params
        self.seed = run.seed if seed is None else seed
        self.offset = offset
        self.days = len(run.states)
        transport = create("transport", self.p)
        self.dry_density = transport.dry_density()  # dry t per m3 of slurry
        self.volume = self.p["transport.pipeline_volume"]
        self.daily_m3 = self.p["transport.pipeline_flow"] * 24
        self.tank_t = tank_kt(self.p) * 1000
        for name in ("pumped", "pipe", "jorf", "washing", "clients", "mined", "treated"):
            setattr(self, name, lru_cache(maxsize=None)(getattr(self, name)))

    # ----- lots of the run, by stage and day -----
    @cached_property
    def _lots(self) -> dict[tuple[str, int], list]:
        out = defaultdict(list)
        for lot in self.run.ledger.lots.values():
            out[(lot.stage, lot.day_made)].append(lot)
        return out

    @property
    def line_names(self) -> list[str]:
        return [line.label for line in self.layout.lines]

    def _label(self, plant: str, family: str) -> str:
        return self.layout.line(plant, family).label

    # ----- mines -----
    def mined(self, day: int, mine: str) -> Rock:
        return _sum((lot.tonnes, lot.chem) for lot in self._lots[("extraction", day)] if lot.site == mine)

    @cached_property
    def _source_noise(self) -> dict[tuple[str, str], np.ndarray]:
        n = PAST_DAYS + self.offset + self.days
        return {
            (s.mine, s.name): _steady(_rng(self.seed, s.mine, s.name), n, 1 + len(FAMILIES), SOURCE_SD, SOURCE_MEMORY)
            for s in self.layout.sources
        }

    def sources(self, day: int, mine: str) -> list[SourceDay]:
        sources = self.layout.of_mine(mine)
        weights = self.layout.weights(mine)
        noise = np.array([self._source_noise[(mine, s.name)][PAST_DAYS + self.offset + day] for s in sources])
        weights = weights * np.exp(noise[:, :1] + noise[:, 1:])
        parts = [[] for _ in sources]
        total = 0.0
        for lot in self._lots[("extraction", day)]:
            if lot.site != mine:
                continue
            column = weights[:, FAMILIES.index(lot.family)]
            if column.sum() <= 0:  # an ore quality no source has: shared by weight
                column = weights.sum(axis=1)
            for i, share in enumerate(column / column.sum()):
                parts[i].append((lot.tonnes * share, lot.chem))
            total += lot.tonnes
        rocks = [_sum(part) for part in parts]
        return [SourceDay(s.name, r.t / total if total > 0 else 0.0, r) for s, r in zip(sources, rocks)]

    def raw(self, day: int, mine: str) -> dict[str, Rock]:
        held = self.run.states[day]["detail"]["raw"]
        return {f: Rock(*held.get((mine, f), (0.0, None))) for f in FAMILIES}

    # ----- washing -----
    def washing(self, day: int, plant: str) -> Washing:
        lots = self.run.ledger.lots
        received, qualities, lines = defaultdict(list), defaultdict(list), defaultdict(list)
        feed, product, reject = {r: [] for r in ROUTES}, {r: [] for r in ROUTES}, {r: [] for r in ROUTES}
        for lot in self._lots[("washing", day)]:
            if lot.site != plant:
                continue
            ore = [(lots[id], t) for id, t in lot.parents]
            for raw, t in ore:
                received[raw.site].append((t, raw.chem))
                qualities[raw.family].append((t, raw.chem))
            fed = _sum((t, raw.chem) for raw, t in ore)
            feed[lot.route].append((fed.t, fed.chem))
            product[lot.route].append((lot.tonnes, lot.chem))
            lines[self._label(plant, lot.family)].append((lot.tonnes, lot.chem))
            lost = fed.t - lot.tonnes
            if lost > 1e-9 * fed.t:
                reject[lot.route].append((lost, (fed.t * fed.chem - lot.tonnes * lot.chem) / lost))
        return Washing(
            received={m: _sum(x) for m, x in received.items()},
            qualities={f: _sum(qualities[f]) for f in FAMILIES if f in qualities},
            routes={r: RouteDay(_sum(feed[r]), _sum(product[r]), _sum(reject[r])) for r in ROUTES if feed[r]},
            lines={line.label: _sum(lines[line.label]) for line in self.layout.of_plant(plant)},
            feed=_sum(x for r in ROUTES for x in feed[r]),
            product=_sum(x for r in ROUTES for x in product[r]),
            reject=_sum(x for r in ROUTES for x in reject[r]),
        )

    # ----- head station -----
    def treated(self, day: int) -> dict[str, Rock]:
        """Washed stock of each line, at the plants and at the head station together."""
        parts = defaultdict(list)
        for (plant, family, _), (t, chem) in self.run.states[day]["detail"]["treated"].items():
            parts[self._label(plant, family)].append((t, chem))
        return {name: _sum(parts[name]) for name in self.line_names}

    def _at_station(self, stock: dict[str, Rock], tanks, capacity_t: float) -> dict[str, float]:
        """Tonnes of each line in the station's tanks: by capacity, and never more than its tanks hold."""
        total = sum(tanks(line) for line in self.layout.lines) * self.tank_t
        share = min(total / capacity_t, 1.0) if capacity_t > 0 else 1.0
        return {line.label: min(stock[line.label].t * share, tanks(line) * self.tank_t) for line in self.layout.lines}

    def _tanks(self, stock: dict[str, Rock], tanks, capacity_t: float) -> list[Tank]:
        out, held = [], self._at_station(stock, tanks, capacity_t)
        for line in self.layout.lines:
            left = held[line.label]
            for number in range(1, tanks(line) + 1):
                t = min(left, self.tank_t)
                left -= t
                out.append(Tank(line.label, number, self.tank_t, Rock(t, stock[line.label].chem if t > 0 else None)))
        return out

    def head_tanks(self, day: int) -> list[Tank]:
        return self._tanks(self.treated(day), _head, self.run.states[day]["treated"]["capacity"])

    def plant_stock(self, day: int) -> dict[str, Rock]:
        """Washed stock still at the plants, by line."""
        stock = self.treated(day)
        away = self._at_station(stock, _head, self.run.states[day]["treated"]["capacity"])
        return {k: Rock(r.t - away[k], r.chem if r.t - away[k] > 0 else None) for k, r in stock.items()}

    # ----- pipe -----
    def _made_of(self, lot_id: str) -> dict[str, tuple[float, np.ndarray]]:
        """Line -> (share of the batch's tonnes, chemistry). Rock by train is one entry, RAIL."""
        cache = self.__dict__.setdefault("_recipes", {})
        if lot_id not in cache:
            lot = self.run.ledger.lots[lot_id]
            parts = defaultdict(list)
            if lot.route == "rail":
                parts[RAIL].append((1.0, lot.chem))
            elif lot_id in self.run.opening:
                for (plant, family, _), share, chem in self.run.opening[lot_id]:
                    parts[self._label(plant, family)].append((share, chem))
            else:
                for id, t in lot.parents:
                    washed = self.run.ledger.lots[id]
                    parts[self._label(washed.site, washed.family)].append((t / lot.tonnes, washed.chem))
            cache[lot_id] = {k: (r.t, r.chem) for k, r in ((k, _sum(x)) for k, x in parts.items())}
        return cache[lot_id]

    def pumped(self, day: int) -> list[Segment]:
        """What entered the pipe that day, first in first. Before day 0: the opening batches."""
        up = self.run.states[day]["pipeline"]["available"] if day >= 0 else 1.0
        batches = defaultdict(list)
        for lot in self._lots[("blending", max(day, -1))]:
            if lot.route == "pipeline":
                for name, (share, chem) in self._made_of(lot.id).items():
                    batches[name].append((lot.tonnes * share, chem))
        rocks = [(name, _sum(batches[name])) for name in self.line_names if name in batches]
        slurry = sum(r.t for _, r in rocks) / self.dry_density
        water = max(self.daily_m3 * up - slurry, 0.0)
        if not rocks:
            return [Segment("water", "", day, water)] if water > 0 else []
        out = []
        for name, r in rocks:
            out.append(Segment("slurry", name, day, r.t / self.dry_density, r.t, float(r.chem[0]), float(r.chem[1])))
            if water > 0:
                out.append(Segment("water", "", day, water / len(rocks)))
        return out

    def pipe(self, day: int) -> list[Segment]:
        """The pipe at the end of the day, from the head station to Jorf Lasfar."""
        out, filled, d = [], 0.0, day
        km = PIPE_KM / self.volume
        while filled < self.volume * (1 - 1e-9):
            for x in reversed(self.pumped(d)):
                m3 = min(x.m3, self.volume - filled)
                if m3 <= 1e-6:
                    continue
                out.append(replace(x, m3=m3, t=x.t * m3 / x.m3, start_km=filled * km, end_km=(filled + m3) * km))
                filled += m3
            d -= 1
        return out

    # ----- Jorf Lasfar -----
    def jorf(self, day: int) -> dict[str, dict[str, Rock]]:
        """Client group -> product line (or RAIL) -> rock held at Jorf, terminal station included."""
        out = {}
        for j in CLIENTS:
            parts = defaultdict(list)
            for lot_id, left in self.run.states[day]["detail"]["jorf"][j]:
                for name, (share, chem) in self._made_of(lot_id).items():
                    parts[name].append((left * share, chem))
            out[j] = {name: _sum(x) for name, x in parts.items()}
        return out

    def _terminal_stock(self, day: int) -> dict[str, Rock]:
        """Slurry of the acid clients held at Jorf, by line. Export rock goes to drying and the port."""
        held = self.jorf(day)
        return {name: _sum((held[j][name].t, held[j][name].chem) for j in ("A", "B") if name in held[j])
                for name in self.line_names}

    def terminal_tanks(self, day: int) -> list[Tank]:
        return self._tanks(self._terminal_stock(day), _terminal, self.p["client.stock_capacity"] * 1000)

    def clients(self, day: int) -> list[ClientDay]:
        used, held = self.run.states[day]["detail"]["used"], self.jorf(day)
        stock = self._terminal_stock(day)
        at_station = self._at_station(stock, _terminal, self.p["client.stock_capacity"] * 1000)
        own_capacity = self.p["client.stock_capacity"] * 1000 - self.layout.terminal_tanks * self.tank_t
        demand = sum(c.demand_kt for c in self.layout.clients)
        out = {}
        for j in ("A", "B"):
            in_tanks = sum(at_station[k] * held[j][k].t / stock[k].t for k in stock
                           if k in held[j] and stock[k].t > 0)
            total = sum(r.t for r in held[j].values())
            by_train = held[j][RAIL].t / total if RAIL in held[j] and total > 0 else 0.0
            t = float(used[j][0])
            # mass() gives tonnes of each element; back to % of dry mass, ppm for Cd
            chem = used[j][1:] / t * np.array([1e2] * 6 + [1e6]) if t > 0 else None
            for c in self.layout.of_group(j):
                share = self.layout.share(c.name)
                rock = Rock(t * share, chem)
                out[c.name] = ClientDay(
                    c.name, j, rock, max(total - in_tanks, 0.0) * share,
                    max(own_capacity, 0.0) * c.demand_kt / demand,
                    self.meter(f"client.{c.id}", day, rock.t * (1 - by_train)), rock.t * by_train,
                )
        return [out[c.name] for c in self.layout.clients]

    def client_cs(self) -> pd.DataFrame:
        """Weekly Cs of each client: day (end of week), name, group, cs as its plant measures it, and the Cs
        predicted from the rock it received, without its usual gap."""
        weeks = (PAST_DAYS + self.offset + self.days) // WEEK + 1
        first = (PAST_DAYS + self.offset) // WEEK
        rows = []
        for j in ("A", "B"):
            members = self.layout.of_group(j)
            share = np.array([self.layout.share(c.name) for c in members])
            own = np.hstack([_steady(_rng(self.seed, "cs", c.id), weeks, 1, CLIENT_SD, CLIENT_MEMORY)
                             for c in members])
            own = own + np.array([c.cs_gap for c in members])
            own = own - (own @ share)[:, None]
            measured = self.run.weeks[self.run.weeks.client == j]
            for week, cs, predicted in zip(measured.week, measured.measured, measured.predicted):
                rows += [(int(week) * WEEK + WEEK - 1, c.name, j, float(cs + own[first + int(week), i]),
                          float(predicted)) for i, c in enumerate(members)]
        return pd.DataFrame(rows, columns=["day", "name", "group", "cs", "predicted"])

    # ----- meters -----
    def meter(self, site: str, day: int, tonnes: float) -> Meter:
        """Flow meter and density meter of a slurry line that carried these dry tonnes in the day."""
        solids, grain = self.p["transport.solids"], self.p["transport.grain_density"]
        density = self.dry_density / solids  # t per m3 of slurry
        if tonnes <= 0:
            return Meter(0.0, 0.0, 0.0)
        e_flow, e_density = _rng(self.seed, site, day + self.offset + PAST_DAYS).standard_normal(2)
        flow = tonnes / self.dry_density / 24 * (1 + FLOW_ERROR * e_flow)
        read = density * (1 + DENSITY_ERROR * e_density)
        return Meter(float(flow), float(read * 1000), float(flow * 24 * dry_per_m3(read, grain)))


def dry_per_m3(density: float, grain: float) -> float:
    """Dry t per m3 of slurry, from its density (t/m3): the grains are what is denser than water."""
    return grain * (density - 1) / (grain - 1)


def _head(line: Line) -> int:
    return line.head_tanks


def _terminal(line: Line) -> int:
    return line.terminal_tanks


def view(run: Run) -> Physical:
    """The detailed view of a run, made once."""
    if "_view" not in run.__dict__:
        run.__dict__["_view"] = Physical(run)
    return run.__dict__["_view"]
