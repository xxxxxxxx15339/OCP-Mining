"""What the chain is made of: loading points, washing lines, tanks and clients.

The engine plans with mines, plants and two groups of clients. A layout gives their detail, and sets the
engine's mixes, demand, share of Client A and stock capacities. The starting layout changes none of them.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import numpy as np

from twin.constants import FAMILIES, MINES, PLANTS, SITE_NAMES
from twin.params import DATA, Params

SAVED = DATA.parent / "saved" / "layout.json"
# The engine's parameters that a layout sets.
SET_BY_LAYOUT = ("client.demand", "client.share_A", "washing.stock_capacity", "client.stock_capacity")
HEAD_TANKS, TERMINAL_TANKS = 4, 8  # the tanks counted in the two stock capacities of the parameter file
TANK_M3 = 5500  # Published for the terminal station (press 2014), assumed the same at the head station
MAX_SOURCES, MAX_LINES, MAX_TANKS, MAX_CLIENTS, MAX_NAME = 6, 3, 6, 16, 24
DEMAND_KT = (2000.0, 6000.0)  # all clients, kt of P2O5 a year: inside the engine's range, with +15 % in a scenario
SHARE_A = (0.05, 0.95)
MAX_GAP = 0.05
USUAL_LIMIT = 3.12  # t/t, the Cs a client accepts when it has sent no request (decision of 17 December 2026)
CS_LIMIT = (2.5, 3.5)


@dataclass(frozen=True)
class Source:
    """A loading point of a mine."""

    mine: str
    name: str
    weight: float  # its share of the mine's ore, against the mine's other sources
    mix: tuple[float, ...]  # ore qualities, in the order of FAMILIES


@dataclass(frozen=True)
class Line:
    """A product line of a washing plant: what it carries stays apart up to the terminal station."""

    plant: str
    name: str  # empty when the plant does not separate its product
    families: tuple[str, ...]
    head_tanks: int
    terminal_tanks: int

    @property
    def label(self) -> str:
        return f"{SITE_NAMES[self.plant]} {self.name}".strip()


@dataclass(frozen=True)
class Client:
    name: str
    demand_kt: float  # kt of P2O5 a year
    cs_gap: float  # its plant's true Cs gap in the simulation; the platform only sees it through its history
    negotiating: bool = False  # True: part of the engine's group "Client A"
    cs_limit: float = USUAL_LIMIT  # highest Cs it accepts without a request
    id: str = ""  # never changes, so a new name keeps the history; the first name when not given
    since: int | None = None  # day it was added to the chain: no history before; None: always there

    def __post_init__(self):
        if not self.id:
            object.__setattr__(self, "id", self.name)


@dataclass(frozen=True)
class Layout:
    sources: tuple[Source, ...]
    lines: tuple[Line, ...]
    clients: tuple[Client, ...]

    # ----- reading -----
    def of_mine(self, mine: str) -> list[Source]:
        return [s for s in self.sources if s.mine == mine]

    def weights(self, mine: str) -> np.ndarray:
        """(source, family): share of the mine's ore; the whole adds up to 1."""
        sources = self.of_mine(mine)
        total = sum(s.weight for s in sources)
        return np.array([np.array(s.mix) / sum(s.mix) * s.weight / total for s in sources])

    def of_plant(self, plant: str) -> list[Line]:
        return [line for line in self.lines if line.plant == plant]

    def separates(self, plant: str) -> bool:
        return len(self.of_plant(plant)) > 1

    def line(self, plant: str, family: str) -> Line:
        return next(line for line in self.of_plant(plant) if family in line.families)

    @property
    def head_tanks(self) -> int:
        return sum(line.head_tanks for line in self.lines)

    @property
    def terminal_tanks(self) -> int:
        return sum(line.terminal_tanks for line in self.lines)

    def of_group(self, group: str) -> list[Client]:
        """Group A: the clients under negotiation; group B: all others."""
        return [c for c in self.clients if c.negotiating == (group == "A")]

    def client(self, id: str) -> Client:
        return next(c for c in self.clients if c.id == id)

    # ----- changing the clients: each gives a new layout, to be checked with problems() -----
    def add_client(self, name: str, demand_kt: float, cs_limit: float = USUAL_LIMIT, since: int | None = None) -> Layout:
        new = Client(name.strip(), demand_kt, 0.0, cs_limit=cs_limit, id=uuid4().hex[:8], since=since)
        return replace(self, clients=(*self.clients, new))

    def change_client(self, id: str, **changes) -> Layout:
        return replace(self, clients=tuple(replace(c, **changes) if c.id == id else c for c in self.clients))

    def remove_client(self, id: str) -> Layout:
        return replace(self, clients=tuple(c for c in self.clients if c.id != id))

    def group(self, name: str) -> str:
        return "A" if next(c for c in self.clients if c.name == name).negotiating else "B"

    def share(self, name: str) -> float:
        """Share of this client in its group's demand."""
        members = {c.name: c.demand_kt for c in self.of_group(self.group(name))}
        return members[name] / sum(members.values())

    # ----- the engine's view -----
    def apply(self, params: Params) -> Params:
        problems = self.problems()
        if problems:
            raise ValueError(" ".join(problems))
        mixes = {}
        for mine in MINES:
            mix = self.weights(mine).sum(axis=0)
            mixes[mine] = params.mixes[mine] if np.allclose(mix, params.mixes[mine], atol=1e-9) else mix
        demand = sum(c.demand_kt for c in self.clients)
        tank = tank_kt(params)
        values = {
            "client.demand": demand / 1000,
            "client.share_A": sum(c.demand_kt for c in self.of_group("A")) / demand,
            "washing.stock_capacity": params["washing.stock_capacity"] + (self.head_tanks - HEAD_TANKS) * tank,
            "client.stock_capacity": params["client.stock_capacity"] + (self.terminal_tanks - TERMINAL_TANKS) * tank,
        }
        changes = {id: v for id, v in values.items() if abs(v - params[id]) > 1e-9}
        table = params.with_overrides(changes).table if changes else params.table
        return Params(table, params.families, params.washing, mixes)

    # ----- checks -----
    def problems(self) -> list[str]:
        """What is wrong, one plain sentence each; empty when the layout can be used."""
        return [*self._source_problems(), *self._line_problems(), *self._client_problems()]

    def _source_problems(self) -> list[str]:
        out = []
        for mine in MINES:
            where, sources = f"{SITE_NAMES[mine]} mine", self.of_mine(mine)
            if not sources:
                out.append(f"{where}: no source. Add at least one.")
                continue
            if len(sources) > MAX_SOURCES:
                out.append(f"{where}: {len(sources)} sources. The map has room for {MAX_SOURCES}.")
            out += _name_problems(where, "source", [s.name for s in sources])
            if any(not _positive(s.weight) or any(not _positive(x) for x in s.mix) for s in sources):
                out.append(f"{where}: a weight or a share is missing or negative.")
                continue
            if sum(s.weight for s in sources) <= 0:
                out.append(f"{where}: every weight is 0. Give at least one source a weight.")
            out += [f"{where}, {s.name}: the mix is empty. Give at least one ore quality a share."
                    for s in sources if sum(s.mix) <= 0]
        return out

    def _line_problems(self) -> list[str]:
        out = []
        for plant in PLANTS:
            where, lines = f"{SITE_NAMES[plant]} washing plant", self.of_plant(plant)
            if len(lines) > MAX_LINES:
                out.append(f"{where}: {len(lines)} lines. The map has room for {MAX_LINES}.")
            if len(lines) > 1:
                out += _name_problems(where, "line", [line.name for line in lines])
            carried = Counter(f for line in lines for f in line.families)
            for f in FAMILIES:
                if carried[f] == 0:
                    out.append(f"{where}: {f} is in no line. Put it in one.")
                elif carried[f] > 1:
                    out.append(f"{where}: {f} is in two lines. Keep it in one.")
            if any(not 1 <= n <= MAX_TANKS for line in lines for n in (line.head_tanks, line.terminal_tanks)):
                out.append(f"{where}: each line needs 1 to {MAX_TANKS} tanks at each station.")
        return out

    def _client_problems(self) -> list[str]:
        clients = self.clients
        if not 2 <= len(clients) <= MAX_CLIENTS:
            return [f"Clients: {len(clients)}. The number must be between 2 and {MAX_CLIENTS}."]
        out = _name_problems("Clients", "client", [c.name for c in clients])
        if any(not _positive(c.demand_kt) or c.demand_kt <= 0 for c in clients):
            return [*out, "Clients: every client needs a consumption above 0."]
        if any(not np.isfinite(c.cs_gap) or abs(c.cs_gap) > MAX_GAP for c in clients):
            out.append(f"Clients: a usual Cs gap must be between -{MAX_GAP} and +{MAX_GAP}.")
        if any(not np.isfinite(c.cs_limit) or not CS_LIMIT[0] <= c.cs_limit <= CS_LIMIT[1] for c in clients):
            out.append(f"Clients: a usual Cs limit must be between {CS_LIMIT[0]} and {CS_LIMIT[1]}.")
        if len({c.id for c in clients}) < len(clients):
            out.append("Clients: two have the same identity.")
        total = sum(c.demand_kt for c in clients)
        low, high = DEMAND_KT
        if not low <= total <= high:
            out.append(f"Clients: they consume {total:,.0f} kt of P2O5 a year in all. "
                       f"It must be between {low:,.0f} and {high:,.0f}.")
        share = sum(c.demand_kt for c in clients if c.negotiating) / total
        if not SHARE_A[0] <= share <= SHARE_A[1]:
            out.append(f"Clients: those under negotiation take {share:.0%} of the consumption. "
                       f"It must be between {SHARE_A[0]:.0%} and {SHARE_A[1]:.0%}.")
        return out


def tank_kt(params: Params) -> float:
    """Dry kt of rock in one full tank of slurry."""
    solids, grain = params["transport.solids"], params["transport.grain_density"]
    return TANK_M3 * solids / (solids / grain + (1 - solids)) / 1000


def _positive(value) -> bool:
    return value is not None and bool(np.isfinite(value)) and value >= 0


def _name_problems(where: str, what: str, names: list[str]) -> list[str]:
    out = []
    if any(not str(name).strip() for name in names):
        out.append(f"{where}: a {what} has no name.")
    if any(len(str(name)) > MAX_NAME for name in names):
        out.append(f"{where}: a name is longer than {MAX_NAME} characters.")
    out += [f"{where}: two have the same name, {name}." for name, n in Counter(names).items()
            if n > 1 and str(name).strip()]
    return out


# ----- files -----
def _read(path: Path) -> Layout:
    data = json.loads(path.read_text())
    layout = Layout(
        tuple(Source(x["mine"], x["name"], float(x["weight"]), tuple(map(float, x["mix"]))) for x in data["sources"]),
        tuple(Line(x["plant"], x["name"], tuple(x["families"]), int(x["head_tanks"]), int(x["terminal_tanks"]))
              for x in data["lines"]),
        tuple(Client(x["name"], float(x["demand_kt"]), float(x["cs_gap"]), bool(x["negotiating"]),
                     float(x.get("cs_limit", USUAL_LIMIT)), x.get("id", ""), x.get("since")) for x in data["clients"]),
    )
    problems = layout.problems()
    if problems:
        raise ValueError(problems[0])
    return layout


@lru_cache(maxsize=1)
def default_layout() -> Layout:
    return _read(DATA / "layout.json")


def load_layout() -> tuple[Layout, str | None]:
    """The saved layout, or the starting one; and a sentence when the saved file cannot be used."""
    if not SAVED.exists():
        return default_layout(), None
    try:
        return _read(SAVED), None
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        return default_layout(), (f"The saved configuration could not be read ({error}). "
                                  "The starting configuration is used.")


def save_layout(layout: Layout) -> None:
    problems = layout.problems()
    if problems:
        raise ValueError(" ".join(problems))
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    SAVED.write_text(json.dumps(asdict(layout), indent=1, ensure_ascii=False))


def forget_layout() -> None:
    SAVED.unlink(missing_ok=True)
