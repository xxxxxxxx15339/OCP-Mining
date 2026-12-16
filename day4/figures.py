"""Diagnostic panels. Keep artificial quantities on a separate page."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.spatial.distance import squareform

from day3_analysis import labels
from day3_models import TIMING
from day4.data import chemistry, development
from day4.features import mapping

INK = "#14395b"
GREEN = "#07877a"
RED = "#cb5449"
GOLD = "#d69127"


def grid(shape, size, title):
    fig, axes = plt.subplots(*shape, figsize=size, layout="constrained")
    fig.suptitle(title, fontsize=15, color=INK, fontweight="bold")
    return fig, axes.ravel()


def save(fig, out, name):
    fig.savefig(Path(out) / (name + ".png"), dpi=145)
    plt.close(fig)


def draw(out):
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.titlecolor": INK,
            "axes.titleweight": "bold",
        }
    )
    reg = mapping()
    data = chemistry("strict", True)[reg.index].rename(columns=labels(reg))
    y = development()[0].mean(axis=1).reindex(data.index)
    corr = data.corr()
    fig, (left, right) = grid(
        (1, 2),
        (16, 8),
        "Shared monthly chemistry    /    strict dates    •    ? denotes provisional crosswalk",
    )
    im = left.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    left.set_xticks(range(len(corr)), corr.columns, rotation=90, fontsize=8)
    left.set_yticks(range(len(corr)), corr.columns, fontsize=8)
    fig.colorbar(im, ax=left, shrink=0.55)
    left.set_title("Pearson correlation")
    dist = (1 - corr.abs()).clip(lower=0).to_numpy(copy=True)
    np.fill_diagonal(dist, 0.0)
    dendrogram(
        linkage(squareform(dist, checks=False), method="average"),
        labels=corr.columns.tolist(),
        orientation="right",
        ax=right,
        leaf_font_size=8,
    )
    right.set_title("Redundancy    /    average linkage")
    right.set_xlabel("1 − absolute Pearson r, pairwise support varies")
    save(fig, out, "chemistry")
    d = (
        pd.read_csv(out / "chemical_feature_assessment.csv")
        .query("policy=='strict'")
        .set_index("feature")
    )
    fig, axes = grid(
        (2, 2),
        (11, 7),
        "Candidate CO₂ and shared composition    /    descriptive monthly pairs",
    )
    for ax, values, name in zip(
        axes,
        [y, data["P2O5_raw"], data["CaO_raw"], data["MgO?"]],
        ["Cs mean", "P₂O₅ raw", "CaO raw", "MgO candidate"],
        strict=True,
    ):
        for year, color in zip([2021, 2022, 2023], [INK, GREEN, GOLD], strict=True):
            ok = data.index.year == year
            ax.scatter(data["CO2?"][ok], values[ok], label=year, color=color)
        ax.set(
            xlabel="CO₂ candidate, worksheet scale",
            ylabel=name,
            title=f"{name}   •   r = {data['CO2?'].corr(values):.3f}",
        )
    axes[0].legend()
    save(fig, out, "carbonates")
    fig, (a, b, c) = grid(
        (1, 3), (14, 8), "Support and sensitivity    /    strict monthly profiles"
    )
    d = d[~d.index.isin(["p2o5_proxy", "cao_proxy", "rock_so4_proxy"])].sort_values(
        "partial"
    )
    lbl = d.name + "?"
    a.scatter(d.pearson, lbl, c=INK, label="Marginal")
    a.scatter(d.partial, lbl, c=GREEN, label="Core-adjusted")
    a.legend(loc="lower right", fontsize=8)
    a.set_title("Association with Cs")
    b.hlines(lbl, d.half_low, d.half_high, color=GREEN, lw=3)
    b.scatter(d.partial, lbl, c=INK, s=12)
    b.set_title("Partial r    /    omit one half-year")
    for ax in (a, b):
        ax.axvline(0, color=".6", lw=1)
        ax.set_xlim(-1, 1)
    c.barh(lbl, d.missing_months, color=GOLD)
    c.set_title("Missing months out of 36")
    save(fig, out, "stability")
    p = pd.read_csv(out / "forward_predictions.csv").query(
        "policy=='strict' and scenario=='L1-C1'"
    )
    s = pd.read_csv(out / "forward_model_scores.csv").query(
        "policy=='strict' and weighting=='client_month'"
    )
    stats = s.pivot(index="model", columns="scenario", values="mae")
    g = p.groupby("month")[["A1", "actual", "B5"]].mean()
    fig, (a, b, c, d) = grid(
        (2, 2),
        (13, 8),
        "A1 forecast diagnostics    /    strict L1-C1    •    24 shared origins",
    )
    t = np.arange(len(g))
    for name, col in [("actual", INK), ("A1", GREEN), ("B5", GOLD)]:
        a.plot(t, g[name], label=name, color=col, lw=2)
    a.set_title("Monthly averages in Cs units")
    a.legend(ncol=3)
    b.scatter(p.actual, p.A1, alpha=0.45, color=GREEN)
    lim = [min(p.actual.min(), p.A1.min()), max(p.actual.max(), p.A1.max())]
    b.plot(lim, lim, "--", c=INK)
    b.set(xlabel="Observed Cs", ylabel="A1", title="Client-month observations")
    c.scatter(p.month, p.A1 - p.actual, c=INK, s=13, alpha=0.6)
    c.axhline(0, color=RED)
    c.set_title("Residuals    /    prediction − actual")
    u = pd.read_csv(out / "prediction_uncertainty.csv").query(
        "policy=='strict' and scenario=='L1-C1' and model=='A1'"
    )
    tx = g.index.get_indexer(u.month)
    d.fill_between(tx, u.lower, u.upper, color=GREEN, alpha=0.2, label="90% empirical")
    d.plot(t, g.A1, color=GREEN)
    d.scatter(g.index.get_indexer(p.month), p.actual, c=INK, s=8)
    d.legend()
    d.set_title("Client bands after nine released origins")
    for ax in [a, c, d]:
        ax.set_xticks(t[::4], g.index[::4], rotation=30)
    save(fig, out, "forecasts")
    fig, (a, b, c, d) = grid(
        (2, 2),
        (15, 10),
        "Strict development    /    client-month MAE    •    lower is better",
    )
    compare = [
        "A1",
        "B5",
        "T",
        "Ridge_E0",
        "Elastic_E0",
        "PLS_E0",
        "PCR_E0",
        "Bayes_E0",
        "Residual_H3",
        "Curve_H4",
    ]
    for ax, names, title in [
        (a, compare, "By algorithm and timing"),
        (b, ["Ridge_E" + str(j) for j in range(12)], "Tuned Ridge by feature group"),
    ]:
        for j, (t, color) in enumerate(zip(TIMING, [INK, GREEN, GOLD], strict=True)):
            ax.scatter(
                stats.loc[names, t],
                np.arange(len(names)) + (j - 1) * 0.18,
                color=color,
                label=t,
            )
        ax.set_yticks(range(len(names)), names)
        ax.grid(axis="x", alpha=0.25)
        ax.set_xlabel("MAE")
        ax.set_title(title)
        ax.invert_yaxis()
    a.legend(ncol=3, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, -0.25))
    client = pd.read_csv(out / "segment_scores.csv").query(
        "dimension=='client' and policy=='strict' and scenario=='L1-C1' and weighting=='client_month' and model in ['A1','B5','Bayes_E0']"
    )
    client.pivot(index="group", columns="model", values="mae").plot.barh(
        ax=c, color=[INK, GOLD, GREEN]
    )
    c.legend(ncol=3, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, -0.22))
    c.set_xlabel("MAE")
    c.set_title("By client    /    L1-C1")
    c.set_ylabel("")
    for t, col in zip(TIMING, [INK, GREEN, GOLD], strict=True):
        h = s[s.scenario == t]
        d.scatter(h.mean_complexity, h.mae, label=t, c=col, alpha=0.6)
    d.set(
        xlabel="Mean active slopes or latent dimensions",
        ylabel="MAE",
        title="Complexity diagnostic",
    )
    d.legend()
    save(fig, out, "comparisons")
    pairs = pd.read_csv(out / "paired_model_comparisons.csv").query(
        "policy=='strict' and weighting=='client_month' and comparison=='A1'"
    )
    fig, axes = grid(
        (1, 3),
        (15, 6),
        "Paired MAE gain over A1 × 1,000    /    four-month resampling    •    positive favors challenger",
    )
    for ax, scenario in zip(axes, TIMING, strict=True):
        z = (
            pairs[pairs.scenario == scenario]
            .set_index("model")
            .loc[compare[1:] + ["Ridge_E2", "PLS_E4", "PCR_E4"]]
        )
        ax.hlines(z.index, z.low_4 * 1000, z.high_4 * 1000, color=GREEN, lw=3)
        ax.scatter(z.gain * 1000, z.index, color=INK)
        ax.axvline(0, c=".5")
        ax.set_title(scenario)
    save(fig, out, "paired")
    synthetic(out)


def synthetic(out):
    tab = pd.read_csv(out / "synthetic_tradeoff.csv")
    fig, (a, b, c, d) = grid(
        (2, 2),
        (13, 8),
        "ARTIFICIAL BENCHMARK ONLY    /    dimensionless LP    •    no industrial interpretation",
    )
    for scale, g in tab.groupby("scale"):
        a.plot(g.maximum, g.objective, label=str(scale))
    a.legend(title="Error scale")
    a.set(
        title="Cost versus response ceiling",
        xlabel="Maximum response",
        ylabel="Worst-case artificial cost",
    )
    table = tab.pivot(index="scale", columns="maximum", values="objective")
    b.imshow(
        table.notna(),
        origin="lower",
        aspect="auto",
        cmap="RdYlGn",
        extent=(0.1375, 0.8625, -0.25, 2.25),
    )
    b.set(
        title="Uncertainty sensitivity    /    green feasible, red infeasible",
        xlabel="Maximum response",
        ylabel="Error scale",
    )
    items = json.loads((out / "candidate_verification.json").read_text())
    for j, item in enumerate(items):
        c.scatter(
            item["forward"]["prediction"],
            item["objective"],
            s=70,
            label=f"Candidate {j + 1}",
        )
    c.legend()
    c.set(
        title="Three feasible candidates", xlabel="Response", ylabel="Artificial cost"
    )
    u, v = np.meshgrid(np.linspace(0, 1, 201), np.linspace(0, 1, 201))
    ok = (
        (u >= 0.2)
        & (u <= 0.8)
        & (v >= 0.1)
        & (v <= 0.7)
        & (u + v <= 0.9)
        & (2 * u + v <= 1.4)
        & (0.5 * u + v >= 0.4)
    )
    d.contourf(u, v, ok, levels=[-0.5, 0.5, 1.5], colors=["#eeeeee", "#99d9c5"])
    d.plot(0.2, 0.3, "o", color=INK, label="Verified nominal minimum")
    d.legend()
    d.set(xlabel="u", ylabel="v", title="Feasible region at 0.60    /    nominal")
    save(fig, out, "synthetic")
