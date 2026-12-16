"""Small-multiple diagnostics on the same monthly response."""

import matplotlib.pyplot as plt
import numpy as np

from day4.figures import GOLD, GREEN, INK, RED, grid, save

COLORS = {"B0": "#757d86", "B2": GOLD, "Ridge_G0": "#577dac", "PCR_G9": GREEN}
NAMES = {
    "p2o5_proxy": "P raw",
    "cao_proxy": "Ca raw",
    "rock_so4_proxy": "Rock sulfate",
    "anon_E": "Cd?",
    "anon_R": "Total silica?",
}


def draw(out, pred, scores, comparisons, coef, intervals, domain, timing, associations):
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.titlecolor": INK,
            "axes.titleweight": "bold",
        }
    )

    def strict(df):
        return df[df.policy == "strict"]

    g = strict(pred).pivot(index="month", columns="model", values="prediction")
    y = strict(pred).groupby("month").actual.first()
    t = np.arange(len(y))

    def ticks(ax):
        ax.set_xticks(t[::3], y.index[::3], rotation=30)

    fig, (a, b, c, d) = grid(
        (2, 2), (13, 8), "Supplied profiles   /   24 monthly means, strict dates"
    )
    a.plot(t, y, color=INK, lw=2.3, label="Observed")
    limits = [
        min(y.min(), g[["B2", "PCR_G9"]].min().min()),
        max(y.max(), g[["B2", "PCR_G9"]].max().max()),
    ]
    b.plot(limits, limits, "--", c="#9ba3ad")
    bins = np.linspace(-0.035, 0.035, 17)
    for name in ["B2", "PCR_G9"]:
        col = COLORS[name]
        a.plot(t, g[name], c=col, label=name, marker=".", lw=1.6)
        b.scatter(y, g[name], label=name, c=col, s=36, alpha=0.85)
        err = g[name] - y
        c.hist(err, bins=bins, alpha=0.55, label=name, color=col)
        d.plot(t, abs(g.B2 - y) - abs(err), color=col)
    a.set_title("Cs by supplied month")
    b.set(
        xlabel="Observed Cs",
        ylabel="Estimated Cs",
        title="Agreement with the monthly mean",
    )
    c.set(
        xlabel="Estimate minus observed Cs",
        ylabel="Months",
        title="Residual distribution",
    )
    c.axvline(0, c=INK, ls=":")
    d.set_title("Absolute error saved by PCR_G9 versus B2")
    d.axhline(0, color=INK, lw=0.8)
    for ax in [a, b, c]:
        ax.legend(fontsize=8)
    for ax in [a, d]:
        ticks(ax)
    save(fig, out, "direct_predictions")
    s = strict(scores).set_index("model")
    fig, (a, b, c, d) = grid(
        (2, 2), (14, 9), "Strict direct validation   /   all months retained"
    )
    for ax, models, title in [
        (
            a,
            [
                "B0",
                "B2",
                "B3",
                "Ridge_G0",
                "Count_G0",
                "Elastic_G0",
                "Bayes_G0",
                "PLS_G0",
                "PCR_G0",
                "PCR_G9",
                "Correction_H3",
                "Curve",
            ],
            "Algorithm and reference MAE",
        ),
        (
            b,
            ["Ridge_G" + str(i) for i in range(11)] + ["Ridge_Na", "Ridge_Cd"],
            "Tuned Ridge by input group",
        ),
    ]:
        ax.barh(
            models, s.loc[models, "mae"], color=[COLORS.get(k, INK) for k in models]
        )
        ax.invert_yaxis()
        ax.set_title(title)
        ax.set_xlabel("MAE   /   lower is better")
    direct = s[~s.index.isin(["B0", "B1", "B4", "B5"])]
    for k, v in direct.groupby("algorithm"):
        c.scatter(v.mean_complexity, v.mae, s=26, label=k, alpha=0.8)
    c.set(
        title="Complexity and error",
        xlabel="Active slopes or latent components",
        ylabel="MAE",
    )
    c.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    h = strict(timing).query('day5_model=="B2"')
    d.barh(
        [*h.scenario, "Supplied"],
        [*h.historical_monthly_mae, s.loc["B2", "mae"]],
        color=[INK] * 3 + [GREEN],
    )
    d.set(
        title="A1 forecast versus B2 current profile",
        xlabel="MAE against identical client means, 24 dates",
    )
    save(fig, out, "model_comparison")
    fig, (a, b) = grid(
        (1, 2),
        (14, 6),
        "Provisional identities   /   shared information and matched additions",
    )
    corr = (
        strict(associations).set_index("feature").loc[["anon_" + k for k in "FLQRBJME"]]
    )
    names = corr.name + "?"
    for col, color in [("pearson", INK), ("partial", GREEN)]:
        a.scatter(
            corr[col],
            names,
            color=color,
            label="Marginal" if col == "pearson" else "Core-adjusted",
            s=45,
        )
    a.axvline(0, c=".7")
    a.set(
        xlim=(-0.8, 0.8),
        xlabel="Same-month correlation",
        title="Strict complete pairs, 33–36 months",
    )
    a.legend(loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.2))
    pairs = strict(comparisons).query('comparison=="parent"').set_index("model")
    labels = {
        "G2": "CO₂?",
        "G3": "MgO?",
        "G5": "Reactive silica?",
        "G6": "Total silica?",
        "G7": "Both silica fields",
        "G9": "Training-selected",
    }
    for j, (method, color) in enumerate([("Ridge", INK), ("PCR", GREEN)]):
        h = pairs.loc[[method + "_" + k for k in labels]]
        pos = np.arange(len(h)) + 0.2 * j
        b.hlines(pos, 1000 * h.low_4, 1000 * h.high_4, lw=2, color=color)
        b.scatter(1000 * h.gain, pos, c=color, label=method, s=30)
    b.axvline(0, c=".7")
    b.set_yticks(np.arange(len(labels)) + 0.1, labels.values())
    b.set(
        title="Gains over matched core, 95% block ranges",
        xlabel="MAE gain × 1,000   /   positive favors addition",
    )
    b.legend(loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    save(fig, out, "feature_evidence")
    fig, axes = grid(
        (2, 2),
        (13, 8),
        "Coefficient stability   /   standardized inputs at each strict origin",
    )
    for ax, model in zip(axes, ["B2", "Bayes_G0", "Elastic_G9", "PCR_G9"], strict=True):
        w = (
            strict(coef)
            .query("model==@model")
            .pivot(index="month", columns="feature", values="standardized_slope")
        )
        for k in w:
            ax.plot(t, w[k] * 1000, marker=".", label=NAMES.get(k, k))
        ax.axhline(0, c=".7", lw=0.8)
        ax.set(title=model, ylabel="Slope × 1,000")
        ax.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.24))
        ticks(ax)
    save(fig, out, "coefficient_stability")
    fig, (a, b, c, d) = grid(
        (2, 2), (13, 8), "Interval calibration and abstention   /   strict development"
    )
    for ax, model in [(a, "B2"), (b, "PCR_G9")]:
        v = strict(intervals).query(
            'model==@model and method=="empirical" and available'
        )
        ax.fill_between(
            y.index.get_indexer(v.month),
            v.lower,
            v.upper,
            alpha=0.22,
            color=COLORS[model],
            label="Nominal 90% band",
        )
        ax.scatter(t, y, c=INK, s=15, label="Observed")
        ax.plot(t, g[model], c=COLORS[model], label=model)
        ax.set_title("After nine earlier errors   /   " + model)
        ax.legend(ncol=3, fontsize=8)
        ticks(ax)
    for ax, model in [(c, "B2"), (d, "PCR_G9")]:
        z = strict(domain).query("model==@model").copy()
        pos = np.arange(len(z))
        ax.scatter(z.mae_accepted, pos, c=GREEN, label="Accepted")
        ax.scatter(z.mae_rejected, pos, c=RED, label="Rejected")
        ax.axvline(z.mae_all.iloc[0], c=INK, ls=":", label="All")
        ax.set_yticks(
            pos, [f"{k}   {n}/24" for k, n in zip(z.rule, z.accepted, strict=True)]
        )
        ax.set(
            title=model + "   /   coverage and error",
            xlabel="MAE conditional on each rule",
        )
        ax.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    save(fig, out, "uncertainty_support")
