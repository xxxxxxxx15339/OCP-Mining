"""Availability and structure only. No target levels."""

import csv

import matplotlib

from audit_config import END, LOCK, OUT, VALIDATE
from report_io import begin, finish

FIGURES = ("development", "dependencies", "coverage", "missing")

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def read(name: str) -> list[dict]:
    with (OUT / f"{name}.csv").open() as source:
        return list(csv.DictReader(source))


def plots() -> None:
    """Render source and client coverage with separate scales."""
    begin("figures")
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
        for pos in (months.index(VALIDATE), months.index(LOCK), months.index(END) + 1):
            ax.axvline(pos - 0.5, color="darkorange", ls="--")
    fig.suptitle(
        "Calendar overlap   /   totals in parentheses   /   warmup  |  validation  |  reserved  |  quarantine"
    )
    fig.savefig(OUT / "coverage.png", dpi=150)
    fig, ax = plt.subplots(figsize=(12, 6), layout="constrained")
    inv = read("workbook_inventory")
    data = read("data_dictionary")
    arrays = [
        [
            float(d["missing_percentage"] or "nan")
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
        "Development missingness   /   white outside table or no eligible observations",
        loc="left",
    )
    fig.colorbar(im, ax=ax, label="Missing (%)")
    fig.savefig(OUT / "missing.png", dpi=150)

    diagnostics()
    plt.close("all")
    finish("figures", FIGURES)


def diagnostics() -> None:
    """Plot development results and explicitly separate marginal counts."""
    blue, orange = "#126080", "#cd651c"
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), layout="constrained")
    ax, b, c, d = axes.flat
    rows = [r for r in read("target_audit") if r["verification_status"] == "VERIFIED"]
    tol = float(rows[0]["tolerance"])
    ax.hist(
        [float(r["absolute_error"]) for r in rows],
        bins=np.linspace(0, tol * 1.1, 23),
        color=blue,
    )
    ax.axvline(tol, color=orange, ls="--", label="Tolerance")
    ax.set(
        xlabel="Absolute error in workbook ratio units",
        ylabel="Client-months",
        title="Development Cs reconstruction • binary64",
    )
    ax.legend()
    data = [r for r in read("monthly_date_sensitivity") if r["sheet"] == "2.2"]
    variables = list(dict.fromkeys(x["variable"] for x in data))
    first = [r for r in data if r["variable"] == variables[0]]
    for key, label, color in [
        ("strict_rows", "Strict", blue),
        ("context_rows", "Retrospective", orange),
    ]:
        b.plot(
            [r["month"] for r in first],
            [int(r[key]) for r in first],
            label=label,
            color=color,
        )
    b.set(title="Visible profile • retained observations", ylabel="Assays per month")
    b.legend()
    for v in variables[:3]:
        series = [r for r in data if r["variable"] == v]
        c.plot(
            [r["month"] for r in series],
            [100 * float(r["relative_change"] or "nan") for r in series],
            label=v,
        )
    c.set(
        title="First three columns in source order",
        ylabel="Absolute shift in monthly mean (%)",
    )
    c.legend(fontsize=8)
    for a in (b, c):
        a.set_xticks(range(0, len(first), 6))
    sizes = [r for r in read("sample_size_audit") if r["sheet"] == "2.2"]
    for i, r in enumerate(sizes):
        x = np.arange(4) + (i - 0.5) * 0.35
        bars = d.bar(
            x,
            [
                int(r[k])
                for k in (
                    "n_assays",
                    "n_client_months",
                    "overlapping_client_months",
                    "shared_months",
                )
            ],
            0.35,
            label=r["policy"],
            color=[blue, orange][i],
        )
        d.bar_label(bars)
    d.set_xticks(range(4), ["Assays", "All labels", "Paired labels", "Shared months"])
    d.set_title("Development counts by observation unit")
    d.legend()
    fig.savefig(OUT / "development.png", dpi=150)
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    stages = [
        "historical_candidates",
        "development_candidates",
        "has_numeric_chemistry",
        "has_complete_simulator_inputs",
        "has_planning_time_inputs",
        "has_recipe_computable_inputs",
    ]
    for i, scenario in enumerate("BC"):
        data = {
            r["stage"]: int(r["count"])
            for r in read("coverage_funnel")
            if r["scenario"] == scenario and r["policy"] == "strict"
        }
        bars = left.barh(
            np.arange(len(stages)) + (i - 0.5) * 0.36,
            [data[k] for k in stages],
            0.36,
            label=scenario,
            color=[blue, orange][i],
        )
        left.bar_label(bars, padding=3)
    left.set_yticks(
        range(6),
        [
            "Candidates",
            "Verified development",
            "Calendar + numeric",
            "Complete",
            "Planning",
            "Recipe",
        ],
    )
    left.invert_yaxis()
    left.margins(x=0.15)
    left.set(
        title="Strict coverage by scenario",
        xlabel="Client-months meeting evidence requirements",
    )
    left.legend()
    right.axis("off")
    right.set_title("Historical dependencies • verified counts")
    matrix = [
        [r["input"], r["status"], r["verified"], r["unverified"]]
        for r in read("missing_dependency_analysis")
        if r["scenario"] == "B" or r["input"] == "e3"
    ]
    table = right.table(
        cellText=matrix,
        colLabels=["Input", "Source status", "Verified", "Unverified"],
        loc="center",
        cellLoc="center",
        colWidths=[0.14, 0.34, 0.2, 0.22],
    )
    table.scale(1, 2)
    for i, r in enumerate(matrix, 1):
        table[i, 1].set_facecolor(
            {
                "UNKNOWN": "#e6ebef",
                "PROVISIONAL": "#fbe1bc",
                "UNAVAILABLE": "#f6c6bc",
                "VERIFIED": "#b7e6cf",
            }.get(r[1], "white")
        )
    right.text(0.5, 0.07, "B uses sulfate directly. C uses E3.", ha="center")
    fig.savefig(OUT / "dependencies.png", dpi=150)


if __name__ == "__main__":
    plots()
