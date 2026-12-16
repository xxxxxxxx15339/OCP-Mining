"""Descriptive diagnostics only. No fitted object or full-sample ranking feeds a forecast."""

import re

import numpy as np
import pandas as pd
from matplotlib import pyplot as plt

from audit_config import require
from day2_features import CORE, RATIOS, C, P, physics
from day2_validation import blocks
from day3_mapping import D2, divide

CARB = "anon_F"
MG = "anon_L"
SILICA = ["anon_Q", "anon_R"]
IMP = [MG, "anon_J", "anon_B"]
DERIVED = {f"{k}_over_raw_P": k for k in [CARB, *IMP]}
CONTRAST = "A_proxy"
BASE = CORE + [CONTRAST]
COMBO = BASE + [CARB, MG]


def extend(x):
    x = x.copy()
    np.testing.assert_allclose(x[CONTRAST], physics(x)[CONTRAST], rtol=1e-12)
    for name, source in DERIVED.items():
        x[name] = divide(x[source], x[P])
    return x


def labels(reg):
    names = {
        k: r.canonical_name + ("?" if r.confidence_status != "VERIFIED" else "_raw")
        for k, r in reg.iterrows()
    }
    names.update({k: names[v] + "/P2O5_raw" for k, v in DERIVED.items()})
    names.update(dict(zip(RATIOS, ["CaO_raw/P2O5_raw", "Rock_SO4_raw/P2O5_raw"])))
    return names


def export_matrices(folder, policy, names):
    # Round-trip strings to keep original decimal values and date lists.
    dest = folder / policy
    dest.mkdir()
    for f in sorted((D2 / policy).glob("*.csv")):
        if not re.match(
            r"(pearson_|spearman_|kendall_|target_correlations|lagged_correlations|residual_correlations|first_difference_correlations|client_feature_correlations|correlation_stability)",
            f.name,
        ):
            continue
        d = pd.read_csv(f, dtype=str, keep_default_na=False, index_col=0)
        d = d.rename(index=names, columns=names)
        if "feature" in d:
            d["feature"] = d.feature.replace(names)
        d.to_csv(dest / f.name)


def partial(a, b, ctrl):
    sample = pd.concat([a, b, ctrl], axis=1).dropna()
    n = len(sample)
    X = np.column_stack([np.ones(n), sample.iloc[:, 2:].to_numpy()])
    if n < X.shape[1] + 3 or np.linalg.matrix_rank(X) < X.shape[1]:
        return n, np.nan
    y = sample.iloc[:, :2].to_numpy()
    e = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    if np.min(e.std(0)) < 1e-12:
        return n, np.nan
    return n, np.corrcoef(e.T)[0, 1]


def uncertainty(x, y):
    ok = x.notna() & y.notna()
    if ok.sum() < 24:
        return np.nan, np.nan
    idx = blocks(len(x), 4)
    a, b = x.where(ok).to_numpy()[idx], y.where(ok).to_numpy()[idx]
    a -= np.nanmean(a, axis=1, keepdims=True)
    b -= np.nanmean(b, axis=1, keepdims=True)
    den = np.sqrt(np.nansum(a * a, 1) * np.nansum(b * b, 1))
    return np.nanquantile(
        np.divide(np.nansum(a * b, 1), den, out=np.full(len(a), np.nan), where=den > 0),
        [0.025, 0.975],
    )


def heatmap(corr, dest, policy):
    fig, ax = plt.subplots(figsize=(12, 10), layout="constrained")
    im = ax.imshow(corr, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(corr)), corr.columns, rotation=90, fontsize=8)
    ax.set_yticks(range(len(corr)), corr.columns, fontsize=8)
    ax.set_title(
        f"{policy}   /   Monthly Pearson correlations   •   ? indicates provisional identity",
        pad=16,
    )
    fig.colorbar(im, ax=ax, shrink=0.75)
    fig.savefig(dest, dpi=140)
    plt.close(fig)


def diagnostics(out, reg, frames, y, bench):
    names = labels(reg)
    stability = []
    partials = []
    matrices = []
    for policy, raw in frames.items():
        export_matrices(out, policy, names)
        source = extend(pd.read_csv(D2 / policy / "cutoff_features.csv", index_col=0))
        source.index = pd.PeriodIndex(source.index, freq="M")
        x = extend(raw)[[*reg.index, *RATIOS, CONTRAST, *DERIVED]]
        mean = y.mean(axis=1).reindex(x.index)
        centered = (y - y.mean()).mean(axis=1).reindex(x.index)
        persistence = (y - y.shift().ffill()).mean(axis=1).reindex(x.index)
        trend = pd.DataFrame({"trend": np.arange(len(x))}, index=x.index)
        history = y.mean(axis=1).shift().reindex(x.index).rename("Cs_lag1")
        periods = x.index.year * 2 + (x.index.month > 6)
        corr = x.assign(Cs=mean).rename(columns=names).corr(min_periods=3)
        heatmap(corr, out / policy / "chemical_heatmap.png", policy)
        arr = x.assign(Cs=mean).rename(columns=names)
        support = arr.notna().astype(int)
        for method in ["pearson", "spearman", "kendall"]:
            table = arr.corr(method=method, min_periods=3)
            table = (
                table.rename_axis(index="left", columns="right")
                .stack()
                .rename("r")
                .to_frame()
            )
            table["n"] = (support.T @ support).stack()
            matrices.append(table.reset_index().assign(policy=policy, method=method))
        for k, a in x.items():
            common = {"policy": policy, "alias": k, "feature": names.get(k, k)}
            halves = [a[periods != p].corr(mean) for p in np.unique(periods)]
            delete = [a.drop(m).corr(mean) for m in a.index]
            low, high = uncertainty(a, mean)
            row = {
                **common,
                "n": a.count(),
                "missing": a.isna().sum(),
                "pearson": a.corr(mean),
                "spearman": a.corr(mean, method="spearman"),
                "detrended": partial(a, mean, trend)[1],
                "difference": a.diff().corr(mean.diff()),
                "n_difference": a.diff().count(),
                "lag1": a.shift().corr(mean),
                "n_lag1": a.shift().count(),
                "lag2": a.shift(2).corr(mean),
                "n_lag2": a.shift(2).count(),
                "persistence_residual": a.corr(persistence),
                "min_omit_month": min(delete),
                "max_omit_month": max(delete),
                "min_omit_half": min(halves),
                "max_omit_half": max(halves),
                "block4_low": low,
                "block4_high": high,
                "max_abs_other_r": x.corr()[k].drop(k).abs().max(),
            }
            stability.append(row)
            controls = {
                "P+Ca": x[[P, C]],
                "core": x[CORE],
                "trend+history": pd.concat([trend, history], axis=1),
                "core+trend+history": pd.concat([x[CORE], trend, history], axis=1),
            }
            if k in SILICA:
                controls["core+other_silica"] = x[CORE + [j for j in SILICA if j != k]]
            for tag, ctrl in controls.items():
                if k in ctrl:
                    continue
                for response, b in [("Cs", mean), ("client_centered", centered)]:
                    n, r = partial(a, b, ctrl)
                    partials.append(
                        {
                            **common,
                            "target": response,
                            "controls": tag,
                            "n": n,
                            "r": r,
                            "timing": "same month",
                        }
                    )
            for scenario, g in bench[bench.policy == policy].groupby("scenario"):
                lag = int(scenario[-1])
                for model in ["A1", "B7"]:
                    err = (g.actual - g[model]).groupby(g.month).mean()
                    err.index = pd.PeriodIndex(err.index, freq="M")
                    pred = source[k].shift(lag).reindex(err.index)
                    partials.append(
                        {
                            **common,
                            "target": model + " OOS residual",
                            "controls": "none",
                            "n": pred.count(),
                            "r": pred.corr(err),
                            "timing": scenario,
                        }
                    )
    pd.concat(matrices).to_csv(out / "chemical_correlation_matrix.csv", index=False)
    pd.DataFrame(partials).to_csv(out / "partial_correlations.csv", index=False)
    tab = pd.DataFrame(stability)
    tab.to_csv(out / "chemical_feature_stability.csv", index=False)
    old = pd.read_csv(D2 / "strict/pearson_target.csv", index_col=0)
    common = tab.query("policy=='strict'").set_index("alias").loc[reg.index]
    np.testing.assert_allclose(common.pearson, old.loc[reg.index, "lag 0"], atol=1e-11)
    require(len(common) == 28, "feature coverage")
    fig, ax = plt.subplots(figsize=(10, 9), layout="constrained")
    common = common.sort_values("pearson")
    ax.hlines(
        common.feature, common.block4_low, common.block4_high, color="#71a5b8", lw=3
    )
    for col, color in [
        ("pearson", "#12436c"),
        ("difference", "#d1495b"),
        ("lag1", "#e49825"),
    ]:
        ax.scatter(common[col], common.feature, label=col, color=color, s=22)
    ax.axvline(0, c="0.7")
    ax.set_title(
        "Strict   /   Cs association   •   95% block ranges for levels with ≥24 pairs"
    )
    ax.legend(loc="lower right")
    fig.savefig(out / "stability.png", dpi=140)
    plt.close(fig)
