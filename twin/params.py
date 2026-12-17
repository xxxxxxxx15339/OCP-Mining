"""Parameter file and tables: every number the twin uses, with its source."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from twin.constants import ELEMENTS, FAMILIES, PLANTS

DATA = Path(__file__).parent / "data"
LABELS = {"Provided", "Measured", "Published", "Science", "Assumed"}
REQUIRED = ("unit", "label", "source")


@dataclass
class Params:
    table: pd.DataFrame
    families: dict[str, np.ndarray]
    washing: dict[tuple[str, str, str], np.ndarray]
    mixes: dict[str, np.ndarray]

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
        return Params(table, self.families, self.washing, self.mixes)

    def base_chem(self, family: str) -> np.ndarray:
        return self.families[family].mean(axis=1)


def _check(table: pd.DataFrame) -> None:
    for id, row in table.iterrows():
        for column in REQUIRED:
            if pd.isna(row[column]) or str(row[column]).strip() == "":
                raise ValueError(f"{id}: missing {column}")
        if row["label"] not in LABELS:
            raise ValueError(f"{id}: unknown label {row['label']}")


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
    return Params(table, families, washing, mixes)
