"""Figures for development data. Missing cells use grey."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram

plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 9,
        "figure.dpi": 100,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelcolor": "#26435a",
        "axes.titlecolor": "#102f46",
    }
)
BLUE = "#126584"
RED = "#c34835"


def save(out, name):
    plt.tight_layout()
    plt.savefig(out / (name + ".png"), dpi=135, bbox_inches="tight")
    plt.close()


def heat(out, name, m, title, counts=False, annotate=False):
    fig, ax = plt.subplots(
        figsize=(max(5, len(m.columns) * 0.32 + 2), max(3, len(m) * 0.28 + 1.5))
    )
    ax.set_facecolor("#e6e8ea")
    im = ax.imshow(
        m.to_numpy(float),
        aspect="auto",
        interpolation="nearest",
        **(
            {"cmap": "viridis"} if counts else {"cmap": "RdBu_r", "vmin": -1, "vmax": 1}
        ),
    )
    ax.set_xticks(range(len(m.columns)), m.columns, rotation=65, ha="right", fontsize=8)
    ax.set_yticks(range(len(m)), m.index, fontsize=8)
    if annotate:
        for (i, j), v in np.ndenumerate(m.values):
            if np.isfinite(v):
                ax.text(
                    j,
                    i,
                    f"{v:.2f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if abs(v) > 0.6 else "black",
                )
    ax.set_title(title, pad=12)
    fig.colorbar(im, ax=ax, shrink=0.65)
    save(out, name)


def exploratory(folder, a, x, y, charts, trees):
    out = folder / "figures"
    out.mkdir()
    for key, (m, n) in charts.items():
        title = key.replace("_", " ").title()
        if not key.startswith(("pearson", "spearman", "kendall")):
            title += " · Pearson"
        heat(
            out,
            key,
            m,
            f"{title}   |   paired n {n.min().min()}–{n.max().max()}",
            annotate=len(m.columns) < 10,
        )
        heat(out, key + "_counts", n, title + "   |   valid pairs", True)
    for k, lag in [("target", 0), ("residual", 1)]:
        m, n = charts[k]
        v = m.iloc[:28, lag].dropna().sort_values()
        fig, ax = plt.subplots(figsize=(7, 8))
        ax.barh(
            [f"{i}  ({n.loc[i].iloc[lag]})" for i in v.index],
            v,
            color=np.where(v < 0, BLUE, RED),
        )
        ax.set(
            xlabel="Pearson correlation · months in parentheses",
            title="Monthly Cs and chemistry"
            if not lag
            else "Persistence error and previous chemistry",
            xlim=(-1, 1),
        )
        save(out, k + "_ranking")
    heat(
        out,
        "missing",
        pd.read_csv(folder / "feature_missingness.csv", index_col=0).T,
        f"Missing assay fraction   |   n={len(a)}",
        True,
    )
    for name, b in [("assay", a), ("physics", x.iloc[:, 28:36])]:
        for kind in (
            ["histogram", "ecdf", "annual_box", "monthly"]
            if name == "assay"
            else ["histogram"]
        ):
            fig, axes = plt.subplots(
                len(b.columns) // 4,
                4,
                figsize=(15, len(b.columns) * 0.59),
                squeeze=False,
            )
            for ax, k in zip(axes.flat, b):
                s = b[k].dropna()
                if kind == "histogram":
                    ax.hist(s, bins=18, color=BLUE)
                if kind == "ecdf":
                    ax.ecdf(s, color=BLUE)
                if kind == "annual_box":
                    g = s.groupby(s.index.year)
                    ax.boxplot(
                        [q.values for _, q in g],
                        tick_labels=[str(i) for i, _ in g],
                        showfliers=True,
                    )
                if kind == "monthly":
                    s = x[k].dropna()
                    ax.plot(x[k].index.to_timestamp(), x[k], color=BLUE)
                    ax.tick_params(axis="x", labelrotation=35)
                ax.set_title(f"{k}   n={len(s)}", fontsize=9)
                ax.tick_params(labelsize=7)
            fig.suptitle(f"{folder.name} · {name} · {kind} · proxy scale", fontsize=14)
            save(out, name + "_" + kind)
    for level in ["assay", "monthly"]:
        tree, labels, n = trees[level]
        plt.figure(figsize=(10, 5))
        dendrogram(tree, labels=list(labels), leaf_rotation=70, color_threshold=0.15)
        plt.title(f"{level} · average linkage · n={n}")
        plt.ylabel("1 − |Pearson r|")
        save(out, "clusters_" + level)
        for name in ["pca_explained_variance", "pca_loadings"]:
            b = pd.read_csv(folder / (name + ".csv"))
            b = b[(b.level == level) & (b.through == b.through.max())]
            if name == "pca_loadings":
                heat(
                    out,
                    name + level,
                    b[b.component <= 5].pivot(
                        index="feature", columns="component", values="loading"
                    ),
                    f"{level} · PC weights · n={n}",
                    annotate=True,
                )
            else:
                plt.plot(b.component, b.explained, "o-", color=BLUE)
                plt.xlabel("Component")
                plt.ylabel("Variance fraction")
                plt.title(f"{level} · n={n}")
                save(out, name + level)
    plt.scatter(x.aggregation_gap, y.loc[x.index].mean(axis=1), color=BLUE)
    plt.xlabel("Mean ratio − ratio of means (proxy)")
    plt.ylabel("Equal-client Cs")
    plt.title(f"{folder.name} · matched assays · {x.aggregation_gap.count()} months")
    save(out, "aggregation_gap")


def performance(root, f, result):
    out = root / "figures"
    out.mkdir()
    q = result[
        (result.policy == "strict")
        & (result.scenario == "L1-C1")
        & (result.weighting == "row")
    ]
    p = f[(f.policy == "strict") & (f.scenario == "L1-C1")]
    models = ["B0", "B2", "B3", "B5", "B7", "A1", "C0", "C2", "D2", "D3", "D4"]
    title = f"Strict L1-C1 · {p.month.nunique()} months · {len(p)} rows"
    for name, keys in [
        ("comparison", models),
        ("ablation", ["E" + str(i) for i in range(9)]),
    ]:
        q[q.dimension == "all"].set_index("model").loc[keys, ["mae", "rmse"]].plot.bar(
            color=[BLUE, RED], rot=0, title=title, ylabel="Cs error"
        )
        save(out, name)
    for dim, field in [("client", "mae"), ("month", "gain")]:
        tab = q[(q.dimension == dim) & q.model.isin(["E1", "E3", "E5"])].pivot(
            index="group", columns="model", values=field
        )
        tab.plot.bar(
            figsize=(11, 4),
            color=[BLUE, RED, "#499780"],
            title=title,
            ylabel="MAE" if dim == "client" else "MAE gain over E0",
            xlabel=dim,
        )
        save(out, dim)
    plt.scatter(p.actual, p.E3, color=BLUE, alpha=0.5)
    plt.axline((p.actual.mean(),) * 2, slope=1, color=RED)
    plt.xlabel("Actual Cs")
    plt.ylabel("E3 prediction")
    plt.title(title)
    save(out, "predicted_actual")
    p.groupby("month")[["actual", "B5", "E0", "E3"]].mean().plot(
        figsize=(9, 4), ylabel="Equal-client Cs", title=title
    )
    save(out, "timeline")
    summary = result[
        (result.dimension == "all")
        & (result.weighting == "row")
        & result.model.isin(["E1", "E2", "E3"])
    ]
    summary.pivot(
        index=["policy", "scenario"], columns="model", values="gain"
    ).plot.barh(
        figsize=(8, 6),
        title=title.split("·", 1)[1] + " · retro = hindsight",
        xlabel="MAE gain over E0",
    )
    save(out, "robustness")
    b = pd.read_csv(root / "strict/L1-C1/placebo_results.csv")
    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    for ax, k in zip(axes, ["E1", "E3"]):
        v = b[b.model == k]
        for size in [3, 6]:
            ax.hist(v[v.block == size].gain, alpha=0.55, label=f"{size} months")
        ax.axvline(v.iloc[0].gain, color=RED, label="aligned")
        ax.set(
            title=f"{k} · {len(v) - 1} permutations", xlabel="MAE gain", ylabel="Runs"
        )
        ax.legend()
    save(out, "placebo")
    s = pd.read_csv(root / "coefficient_stability.csv")
    s = s[
        (s.policy == "strict")
        & (s.scenario == "L1-C1")
        & s.model.isin(["ElasticNet", "Lasso", "Ridge16"])
    ]
    heat(
        out,
        "frequency",
        s.pivot(index="feature", columns="model", values="frequency"),
        "Nonzero coefficient frequency · 24 origins",
        True,
    )
    s = pd.read_csv(root / "feature_selection_by_fold.csv")
    s = s[(s.policy == "strict") & (s.scenario == "L1-C1") & (s.model == "D2")]
    s.pivot(index="month", columns="feature", values="coefficient").plot(
        title="Shared D2 · 24 origins", ylabel="Cs per training SD", figsize=(8, 4)
    )
    save(out, "coefficients")
    b = pd.read_csv(root / "prediction_uncertainty.csv")
    b = b[
        (b.policy == "strict")
        & (b.scenario == "L1-C1")
        & (b.model == "E3")
        & (b.window == 6)
    ]
    fig, axes = plt.subplots(4, 2, figsize=(12, 10))
    for ax, (k, v) in zip(axes.flat, b.groupby("client")):
        t = pd.to_datetime(v.month)
        ax.fill_between(t, v.lower, v.upper, color=BLUE, alpha=0.18)
        ax.plot(t, v.prediction, color=BLUE)
        ax.plot(t, v.actual, "o", ms=3, color=RED)
        ax.set(title=f"{k} · n={len(v)}", ylabel="Cs")
        ax.tick_params(axis="x", labelrotation=30)
    fig.suptitle("E3 · empirical 90% bands from six earlier months · red observations")
    save(out, "intervals")
