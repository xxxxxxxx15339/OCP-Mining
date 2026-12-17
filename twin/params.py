"""Parameter file and tables: every number the twin uses, with its source."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from twin.constants import ELEMENTS, EXPORT, FAMILIES, PLANTS, SITE_NAMES

DATA = Path(__file__).parent / "data"
LABELS = {"Provided", "Measured", "Published", "Science", "Assumed"}
REQUIRED = ("unit", "label", "source")
USUAL_LIMIT = 3.12  # t/t, the Cs a client accepts when it has sent no request (decision of 17 December 2026)


@dataclass(frozen=True)
class Client:
    """An acid plant that buys the rock. Each one is planned, served and followed on its own."""

    name: str
    demand_kt: float  # kt of P2O5 a year
    cs_gap: float = 0.0  # what its plant truly adds to the predicted Cs; only its measured Cs shows it
    cs_limit: float = USUAL_LIMIT  # highest Cs it accepts without a request
    id: str = ""  # never changes, so a new name keeps the history; the first name when not given
    since: int | None = None  # day it was added to the chain: no history before; None: always there

    def __post_init__(self):
        if not self.id:
            object.__setattr__(self, "id", self.name)


@dataclass
class Params:
    table: pd.DataFrame
    families: dict[str, np.ndarray]
    washing: dict[tuple[str, str, str], np.ndarray]
    mixes: dict[str, np.ndarray]
    clients: tuple[Client, ...]
    gaps: dict[str, float] = field(default_factory=dict)  # client -> its usual Cs gap, as its history shows it

    @property
    def acid(self) -> tuple[str, ...]:
        """Identities of the clients that make acid."""
        return tuple(c.id for c in self.clients)

    @property
    def everyone(self) -> tuple[str, ...]:
        """The acid clients, then export."""
        return (*self.acid, EXPORT)

    def client(self, id: str) -> Client:
        return next(c for c in self.clients if c.id == id)

    def name(self, id: str) -> str:
        """The client's name, for a text."""
        return SITE_NAMES[EXPORT] if id == EXPORT else self.client(id).name

    def share(self, id: str) -> float:
        """Share of this client in the acid plants' demand."""
        return self.client(id).demand_kt / sum(c.demand_kt for c in self.clients)

    def gap(self, id: str) -> float:
        """Usual measured minus predicted Cs of this client; 0 when its history does not tell."""
        return self.gaps.get(id, 0.0)

    def __getitem__(self, id: str) -> float:
        return float(self.table.at[id, "value"])

    def with_overrides(self, changes: dict[str, float]) -> Params:
        table = self.table.copy()
        for id, value in changes.items():
            if id not in table.index:
                raise ValueError(f"unknown parameter {id}")
            low, high = table.at[id, "min"], table.at[id, "max"]
            if not low <= value <= high:
                raise ValueError(f"{id}={value} is outside [{low}, {high}]")
            table.at[id, "value"] = float(value)
        return replace(self, table=table)

    def base_chem(self, family: str) -> np.ndarray:
        return self.families[family].mean(axis=1)


def _check(table: pd.DataFrame) -> None:
    for id, row in table.iterrows():
        for column in REQUIRED:
            if pd.isna(row[column]) or str(row[column]).strip() == "":
                raise ValueError(f"{id}: missing {column}")
        if row["label"] not in LABELS:
            raise ValueError(f"{id}: unknown label {row['label']}")


def read_clients(folder: Path) -> tuple[Client, ...]:
    """The clients of the starting configuration (twin/layout.py)."""
    return tuple(client_of(x) for x in json.loads((folder / "layout.json").read_text())["clients"])


def client_of(x: dict) -> Client:
    return Client(x["name"], float(x["demand_kt"]), float(x["cs_gap"]), float(x.get("cs_limit", USUAL_LIMIT)),
                  x.get("id", ""), x.get("since"))


def load(folder: Path | None = None) -> Params:
    folder = Path(folder) if folder else DATA
    table = pd.read_csv(folder / "parameters.csv", index_col="id")
    _check(table)
    fam = pd.read_csv(folder / "families.csv")
    families = {
        f: np.array(
            [
                fam[(fam.family == f) & (fam.element == e)][["low", "high"]].iloc[0]
                for e in ELEMENTS
            ],
            float,
        )
        for f in FAMILIES
    }
    wash = pd.read_csv(folder / "washing.csv")
    washing = {}
    for plant in PLANTS:
        for f in FAMILIES:
            rows = wash[(wash.plant == plant) & (wash.family == f)].set_index("element")
            for route in ("LS", "LF"):
                washing[(plant, f, route)] = np.array(
                    [rows.at[e, route] for e in ELEMENTS], float
                )
    mix = pd.read_csv(folder / "mixes.csv")
    mixes = {
        m: np.array([g[g.family == f].share.iloc[0] for f in FAMILIES], float)
        for m, g in mix.groupby("mine")
    }
    return Params(table, families, washing, mixes, read_clients(folder))
