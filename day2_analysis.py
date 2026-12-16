"""Descriptive analyses. Never feed these full-history summaries into fitting."""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from scipy.stats import false_discovery_control, rankdata, t

from audit_config import VALIDATE
from day2_features import CAL, CORE
from day2_models import context
from day2_validation import blocks


def matrix(x: pd.DataFrame, method: str) -> tuple:
    mask = x.notna().astype(int)
    corr = x.corr(method=method, min_periods=3)
    return corr.where((x.nunique() > 1), axis=0).T.where(
        (x.nunique() > 1), axis=0
    ).T, mask.T @ mask


def describe(a: pd.DataFrame, x: pd.DataFrame, out: Path) -> dict:
    daily = a.groupby(level=0).mean()
    monthly = x[a.columns]
    frames = {
        "assay": a,
        "day": daily,
        "monthly": monthly,
        "engineered": x.drop(columns=a.columns),
    }
    rows = []
    annual = []
    for level, b in frames.items():
        for name, v in b.items():
            s = v.dropna()
            if s.empty:
                continue
            dates = (
                s.index.to_timestamp()
                if level in ["monthly", "engineered"]
                else s.index
            )
            days = a[name].dropna().index.nunique() if name in a else np.nan
            q = s.quantile([0.01, 0.1, 0.25, 0.75, 0.9, 0.99])
            sd = s.std()
            time = (dates - dates.min()).days.to_numpy() / 365.25
            trend = np.polyfit(time, s, 1)[0] if time.max() > 0 else np.nan
            prev = v.shift()
            if level == "day":
                prev = prev.where(v.index.to_series().diff().dt.days == 1)
            lag = v.corr(prev) if min(v.std(), prev.std()) > 0 else np.nan
            rows.append(
                dict(
                    level=level,
                    feature=name,
                    n=len(s),
                    days=days,
                    months=dates.to_period("M").nunique(),
                    unique=s.nunique(),
                    missing_pct=100 * v.isna().mean(),
                    zero_frequency=(s == 0).mean(),
                    minimum=s.min(),
                    maximum=s.max(),
                    mean=s.mean(),
                    median=s.median(),
                    sd=sd,
                    mad=(s - s.median()).abs().median(),
                    iqr=q[0.75] - q[0.25],
                    skew=s.skew() if len(s) >= 8 else np.nan,
                    kurtosis=s.kurt() if len(s) >= 20 else np.nan,
                    cv=sd / s.mean() if s.min() >= 0 and s.mean() > 0 else np.nan,
                    annual_slope=trend,
                    lag1=lag,
                    lag_pairs=(prev.notna() & v.notna()).sum(),
                    near_constant=sd < 1e-8 * max(1, abs(s.mean())),
                    rounded_2=(abs(s - s.round(2)) < 1e-10).mean(),
                    discrete=s.nunique() <= 10,
                    min_mass=(s == s.min()).mean(),
                    **{f"q{int(i * 100)}": j for i, j in q.items()},
                )
            )
            for year, w in v.groupby(v.index.year):
                annual.append(
                    {
                        "level": level,
                        "feature": name,
                        "year": year,
                        "n": w.count(),
                        "mean": w.mean(),
                        "sd": w.std(),
                        "median": w.median(),
                        "missing": w.isna().mean(),
                        "shift_sd": (w.mean() - s.mean()) / sd if sd > 0 else np.nan,
                    }
                )
    pd.DataFrame(rows).to_csv(out / "feature_statistics.csv", index=False)
    pd.DataFrame(annual).to_csv(out / "feature_temporal_stability.csv", index=False)
    missing = a.isna().groupby(a.index.to_period("M")).mean()
    missing.to_csv(out / "feature_missingness.csv")
    daily.to_csv(out / "daily_means.csv")
    return frames


def reduce_dimensions(frames: dict, x: pd.DataFrame, out: Path) -> dict:
    scree = []
    loads = []
    diagnostics = []
    clusters = []
    trees = {}
    for level, b in [
        ("assay", frames["assay"]),
        ("monthly", frames["monthly"]),
        ("combined", x.iloc[:, :36]),
    ]:
        for year in sorted(set(b.index.year)):
            f = b[b.index.year <= year]
            f = f.loc[:, (f.count() >= len(f) / 2) & (f.std() > 1e-10)]
            z = f.fillna(f.median())
            z = (z - z.mean()) / z.std(ddof=0)
            _, s, v = np.linalg.svd(z, full_matrices=False)
            rank = np.linalg.matrix_rank(z)
            for i, (sv, w) in enumerate(zip(s, v), 1):
                w = w * np.sign(w[np.argmax(abs(w))])
                scree.append(
                    {
                        "level": level,
                        "through": year,
                        "component": i,
                        "singular_value": sv,
                        "explained": sv**2 / (s @ s),
                        "rank": rank,
                        "condition": s[0] / s[-1] if rank == z.shape[1] else np.inf,
                        "n": len(z),
                        "fields": z.shape[1],
                    }
                )
                loads.extend(
                    {
                        "level": level,
                        "through": year,
                        "component": i,
                        "feature": k,
                        "loading": j,
                    }
                    for k, j in zip(z, w)
                )
            if year != max(b.index.year):
                continue
            dist = (1 - z.corr().abs()).clip(lower=0)
            tree = linkage(squareform(dist, checks=False), method="average")
            trees[level] = (tree, z.columns, len(z))
            for k, label in zip(z, fcluster(tree, 0.15, criterion="distance")):
                others = z.drop(columns=k).values
                err = z[k] - others @ np.linalg.lstsq(others, z[k], rcond=None)[0]
                diagnostics.append(
                    {
                        "level": level,
                        "feature": k,
                        "vif": 1 / np.mean(err**2)
                        if np.mean(err**2) > 1e-12
                        else np.inf,
                    }
                )
                clusters.append(
                    {"level": level, "feature": k, "cluster": label, "n": len(z)}
                )
    for name, data in [
        ("pca_explained_variance", scree),
        ("pca_loadings", loads),
        ("vif", diagnostics),
        ("redundancy_clusters", clusters),
    ]:
        pd.DataFrame(data).to_csv(out / (name + ".csv"), index=False)
    return trees


def paired(x: np.ndarray, y: np.ndarray, rank=False) -> np.ndarray:
    """Vectorized correlation along final axis with pairwise deletion and tie ranks."""
    ok = np.isfinite(x) & np.isfinite(y)
    n = ok.sum(-1)

    def demean(a):
        a = np.where(ok, a, np.nan)
        if rank:
            a = rankdata(a, axis=-1, nan_policy="omit")
        return np.where(
            ok,
            a - np.nansum(a, axis=-1, keepdims=True) / np.maximum(n[..., None], 1),
            0,
        )

    a, b = demean(x), demean(y)
    denom = np.sqrt((a * a).sum(-1) * (b * b).sum(-1))
    return np.divide(
        (a * b).sum(-1),
        denom,
        out=np.full(n.shape, np.nan),
        where=(n >= 3) & (denom > 1e-17),
    )


def residualize(a: np.ndarray, ok: np.ndarray) -> np.ndarray:
    v = np.where(ok, a, np.nan)
    for row, mask in zip(v, ok):
        time = np.where(mask)[0]
        if len(time) >= 3:
            row[mask] -= np.polyval(np.polyfit(time, row[mask], 1), time)
    return v


def correlations(
    x: pd.DataFrame, y: pd.DataFrame, pred: pd.DataFrame, out: Path
) -> dict:
    h = context(y, 1)
    mean = y.mean(axis=1)
    centered = y - y.mean()
    forecast = pred.pivot(index="month", columns="client", values="B7")
    forecast.index = pd.PeriodIndex(forecast.index, freq="M")
    residual = (y - h["latest"]).mean(axis=1)
    targets = {
        "equal": mean,
        "centered": centered.mean(axis=1),
        "change": mean.diff(),
        "persistence": residual,
        "validation_persistence": residual.where(residual.index >= pd.Period(VALIDATE)),
        "ma2": (y - h["mean2"]).mean(axis=1),
        "ma3": (y - h["mean3"]).mean(axis=1),
        "context": (y - forecast).mean(axis=1),
        "delta_residual": residual.diff(),
        "active_clients": y.count(axis=1),
        "balanced": y.loc[:, y.loc[x.index].notna().all()].mean(axis=1),
    }
    for k in y:
        targets[k] = y[k]
        targets["relative_" + k] = y[k] - mean
        targets["centered_" + k] = centered[k]
    data = []
    stable = []
    for name, response in targets.items():
        for lag in range(
            4
            if name
            in (
                "equal",
                "persistence",
                "validation_persistence",
                "context",
                "ma3",
                "change",
            )
            else 1
        ):
            for transform in (
                ["level", "difference", "detrended"]
                if name == "equal"
                else ["level", "difference"]
                if name in ["change", "delta_residual", "persistence"]
                else ["level"]
            ):
                a = x.shift(lag)
                b = response.reindex(x.index)
                if transform == "difference":
                    a = a.diff()
                    if name == "equal":
                        b = b.diff()
                u, v = a.values.T, b.values
                ok = np.isfinite(u) & np.isfinite(v)
                if transform == "detrended":
                    u, v = residualize(u, ok), residualize(v, ok)
                table = pd.DataFrame(
                    {
                        "feature": x.columns,
                        "target": name,
                        "lag": lag,
                        "transform": transform,
                        "n": ok.sum(1),
                        "pearson": paired(u, v),
                        "spearman": paired(u, v, True),
                    }
                )
                table["months"] = [" ".join(map(str, x.index[mask])) for mask in ok]
                data.append(table)
                if (
                    transform != "level"
                    or lag
                    or name not in ["equal", "persistence", *y.columns]
                ):
                    continue
                for kind, labels in [
                    ("month", np.arange(len(a))),
                    ("half", a.index.year * 2 + (a.index.month > 6)),
                ]:
                    leave = np.array(
                        [
                            paired(u[:, labels != j], v[labels != j])
                            for j in np.unique(labels)
                        ]
                    )
                    for i, key in enumerate(x):
                        r = leave[:, i]
                        r = r[np.isfinite(r)]
                        if len(r):
                            stable.append(
                                {
                                    "target": name,
                                    "feature": key,
                                    "omit": kind,
                                    "n": ok[i].sum(),
                                    "replicates": len(r),
                                    "minimum": r.min(),
                                    "maximum": r.max(),
                                    "sign_consistency": np.mean(
                                        np.sign(r) == np.sign(table.pearson[i])
                                    ),
                                }
                            )
                if name in ("equal", "persistence"):
                    for size in [2, 4, 6]:
                        ix = blocks(len(a), size)
                        for i, key in enumerate(x):
                            if ok[i].sum() < 24:
                                continue
                            r = paired(u[i, ix], v[ix])
                            if not np.isfinite(r).any():
                                continue
                            lo, hi = np.nanquantile(r, [0.025, 0.975])
                            stable.append(
                                {
                                    "target": name,
                                    "feature": key,
                                    "omit": "bootstrap" + str(size),
                                    "n": ok[i].sum(),
                                    "replicates": np.isfinite(r).sum(),
                                    "low": lo,
                                    "high": hi,
                                }
                            )
    df = pd.concat(data, ignore_index=True)
    mask = (
        (df.target == "equal")
        & (df.lag == 0)
        & (df["transform"] == "level")
        & df.feature.isin(x.columns[:28])
        & df.pearson.notna()
    )
    d = df[mask]
    p = 2 * t.sf(abs(d.pearson) * np.sqrt((d.n - 2) / (1 - d.pearson**2)), d.n - 2)
    df.loc[mask, "iid_only_p"] = p
    df.loc[mask, "iid_only_BH"] = false_discovery_control(p)
    pd.DataFrame(stable).to_csv(out / "correlation_stability.csv", index=False)
    tables = {
        "target_correlations": df,
        "lagged_correlations": df[df.lag > 0],
        "residual_correlations": df[
            df.target.isin(
                ["persistence", "validation_persistence", "context", "ma2", "ma3"]
            )
        ],
        "first_difference_correlations": df[df["transform"] == "difference"],
        "client_feature_correlations": df[df.target.isin(y.columns)],
    }
    for name, tab in tables.items():
        tab.to_csv(out / (name + ".csv"), index=False)
    subsets = {}
    show = list(x.columns[:36]) + ["aggregation_gap", "assays", "missing_fraction"]
    for name, target, trans in [
        ("target", "equal", "level"),
        ("lagged", "equal", "level"),
        ("residual", "persistence", "level"),
        ("changes", "equal", "difference"),
        ("residual_changes", "delta_residual", "difference"),
        ("clients", list(y), "level"),
    ]:
        d = df[
            df.target.isin(target if isinstance(target, list) else [target])
            & (df["transform"] == trans)
        ].copy()
        if name == "target":
            d = d[d.lag == 0]
        if name == "clients":
            d["label"] = d.target.str[:8]
        else:
            d["label"] = "lag " + d.lag.astype(str)
        for method in ("pearson", "spearman"):
            mat, count = [
                d.pivot(index="feature", columns="label", values=k)
                for k in [method, "n"]
            ]
            save_matrix(out, method + "_" + name, mat, count)
            if method == "pearson":
                subsets[name] = (mat.loc[show], count.loc[show])
    return subsets


def save_matrix(out: Path, name: str, mat: pd.DataFrame, count: pd.DataFrame) -> None:
    mat.to_csv(out / (name + ".csv"))
    count.to_csv(out / (name + "_counts.csv"))


def analyze(
    a: pd.DataFrame, x: pd.DataFrame, y: pd.DataFrame, pred: pd.DataFrame, out: Path
) -> tuple:
    frames = describe(a, x, out)
    trees = reduce_dimensions(frames, x, out)
    charts = correlations(x, y, pred, out)
    for level, b, methods in [
        ("assay", a, ["pearson", "spearman"]),
        ("monthly", frames["monthly"], ["pearson", "spearman", "kendall"]),
        ("dispersion", a.groupby(a.index.to_period("M")).std(), ["pearson"]),
        (
            "physics",
            x.iloc[:, :36].join(x[["aggregation_gap", "F_cov", "F_var", "F_taylor"]]),
            ["pearson", "spearman"],
        ),
    ]:
        for method in methods:
            name = method + "_" + level
            mat, n = matrix(b, method)
            save_matrix(out, name, mat, n)
            charts[name] = (mat, n)
            if name == "pearson_monthly":
                n.to_csv(out / "correlation_pair_counts.csv")
    return charts, trees


def screen(
    x: pd.DataFrame, y: pd.DataFrame, scenario: str, pred: pd.DataFrame, out: Path
) -> None:
    """Secondary fold-only relevance. Earlier forward context errors only."""
    from sklearn.feature_selection import mutual_info_regression

    from day2_models import SCENARIOS, align

    l, _ = SCENARIOS[scenario]
    design = align(x, scenario)
    forward = (pred.actual - pred.B7).groupby(pred.month).mean()
    forward.index = pd.PeriodIndex(forward.index, freq="M")
    targets = {
        "equal": y.mean(axis=1),
        "persistence": (y - context(y, l)["latest"]).mean(axis=1),
        "context": forward.reindex(y.index),
    }
    results = []
    for m in CAL[CAL >= pd.Period(VALIDATE)]:
        a = design.loc[: m - l]
        for label, b in targets.items():
            u = a.values.T
            v = b.reindex(a.index).values
            n = (np.isfinite(u) & np.isfinite(v)).sum(1)
            table = pd.DataFrame(
                {
                    "month": str(m),
                    "cutoff": str(m - l),
                    "feature": a.columns,
                    "target": label,
                    "n": n,
                    "pearson": paired(u, v),
                    "spearman": paired(u, v, True),
                }
            )
            if label == "persistence" and m.month in [1, 7, 12]:
                complete = a[CORE].notna().all(axis=1).values & np.isfinite(v)
                if complete.sum() >= 8:
                    for k in [3, 5]:
                        mi = mutual_info_regression(
                            a.loc[complete, CORE],
                            v[complete],
                            n_neighbors=k,
                            random_state=216,
                        )
                        table["mi" + str(k)] = table.feature.map(dict(zip(CORE, mi)))
            results.append(table)
    pd.concat(results).to_csv(out / "fold_relevance.csv", index=False)
