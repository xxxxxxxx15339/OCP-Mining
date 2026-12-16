"""Availability and structure only. No target levels."""

import csv

import matplotlib
from data_audit import OUT

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def read(name: str) -> list[dict]:
    with (OUT / f"{name}.csv").open() as source:
        return list(csv.DictReader(source))


def plots() -> None:
    """Render source and client coverage with separate scales."""
    rows = read("monthly_counts")
    series = list(dict.fromkeys(r["series"] for r in rows))
    months = sorted({r["month"] for r in rows})
    values = np.array([int(r["count"]) for r in rows]).reshape(len(series), -1)
    fig, axes = plt.subplots(3, 1, figsize=(15, 10), layout="constrained")
    for ax, idx, title in zip(
        axes,
        [
            [
                i
                for i, k in enumerate(series)
                if k in ("1.1", "1.2", "1.3", "2.1", "2.2")
            ],
            [
                i
                for i, k in enumerate(series)
                if k in ("0.2", "0.3", "1.4", "2.3", "2.4")
            ],
            list(range(len(series) - 8, len(series))),
        ],
        [
            "Dated profiles • rows with numeric attributes",
            "Monthly grids • populated cells including specifications and standalone entries",
            "Formula-backed Cs • available client-months",
        ],
        strict=True,
    ):
        image = ax.imshow(
            values[idx], aspect="auto", interpolation="nearest", cmap="Blues"
        )
        ax.set_yticks(
            range(len(idx)),
            [series[i] + "   (" + str(values[i].sum()) + ")" for i in idx],
        )
        ax.set_xticks(range(0, len(months), 6), months[::6], rotation=35, ha="right")
        ax.set_title(title, loc="left", weight="bold")
        fig.colorbar(image, ax=ax, label="Count")
        ax.axvline(months.index("2024-01") - 0.5, color="darkorange", ls="--")
    fig.suptitle(
        "Calendar overlap   /   totals in parentheses   /   dashed line begins reserved period"
    )
    fig.savefig(OUT / "coverage.png", dpi=150)
    fig, ax = plt.subplots(figsize=(12, 6), layout="constrained")
    inv = read("workbook_inventory")
    data = read("data_dictionary")
    arrays = [
        [
            float(d["missing_percentage"])
            for d in data
            if d["source_file"] == s["file"] and d["source_sheet"] == s["sheet"]
        ]
        for s in inv
    ]
    im = ax.imshow(
        [a + [np.nan] * (max(map(len, arrays)) - len(a)) for a in arrays],
        cmap="magma",
        vmin=0,
        vmax=100,
        aspect="auto",
        interpolation="nearest",
    )
    ax.set_yticks(range(len(inv)), [r["id"] + " " + r["sheet"] for r in inv])
    ax.set_xlabel("Variable index within source (zero based, dictionary order)")
    ax.set_title(
        "Missing slots including structural gaps   /   white outside table", loc="left"
    )
    fig.colorbar(im, ax=ax, label="Missing (%)")
    fig.savefig(OUT / "missing.png", dpi=150)


if __name__ == "__main__":
    plots()
