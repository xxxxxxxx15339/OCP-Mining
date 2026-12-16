"""Expanding profile regressions. Candidate inner errors are cached by forecast origin."""

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import BayesianRidge, ElasticNet

from audit_config import require
from day2_features import CAL, P
from day2_models import SCENARIOS
from day3_models import HIST, TIMING
from day4.features import GROUPS

REFERENCES = HIST + ["A1", "A3", "E3"] + ["F" + k + "_pooled" for k in "123457"]
GRIDS = {
    "Fixed": [16],
    "Ridge": [16, 64, 256, 4, 1, 0.1],
    "Elastic": [(0.002, 0.5), (0.002, 0.2), (0.0005, 0.5), (0.0005, 0.2)],
    "PLS": [1, 2, 3],
    "PCR": [1, 2, 3],
    "Bayes": ["evidence"],
    "Residual": [16],
    "Curve": [16],
}


@dataclass(frozen=True)
class Experiment:
    algorithm: str
    group: str
    weighting: str
    parent: str

    @property
    def name(self):
        return f"{self.algorithm}_{self.group}" + (
            "_month" if self.weighting == "equal_ridge" else ""
        )


def matrix():
    plans = []
    for method, groups in [
        ("Fixed", list(range(12))),
        ("Ridge", list(range(12))),
        ("Elastic", [0, 4, 7]),
        ("PLS", [0, 1, 4, 5, 6, 7, 9]),
        ("PCR", [0, 4, 5, 6, 7]),
        ("Bayes", [0, 1, 4, 7, 9]),
    ]:
        mode = "pooled" if method in ["Fixed", "Ridge"] else "month"
        for i in groups:
            base = {7: 4, 9: 1, 10: 4, 11: 4}.get(i, 0)
            if i == 0:
                parent = "A1"
            else:
                parent = f"{method}_E{base}"
            plans.append(Experiment(method, f"E{i}", mode, parent))
    plans.extend(
        [
            Experiment("Ridge", "E0", "equal_ridge", "Ridge_E0"),
            Experiment("Ridge", "E4", "equal_ridge", "Ridge_E0_month"),
        ]
    )
    plans.extend(
        Experiment("Fixed", k, "pooled", "Fixed_E0")
        for k in GROUPS
        if k.startswith("add_")
    )
    plans.extend(
        [
            Experiment("Residual", "H3", "month", "A1"),
            Experiment("Curve", "H4", "pooled", "A3"),
        ]
    )
    return plans


def registry():
    records = [
        {
            "model": k,
            "algorithm": "Day3",
            "group": "reference",
            "weighting": "archived",
            "features": "see Day 3 folds",
        }
        for k in REFERENCES
    ]
    for e in matrix():
        records.append(
            {
                "model": e.name,
                **vars(e),
                "features": ",".join(GROUPS[e.group])
                + {"H4": ",z_proxy_squared", "H3": ",Fixed_E0 offset"}.get(e.group, ""),
                "grid": json.dumps(GRIDS[e.algorithm]),
                "fallback": str(GRIDS[e.algorithm][0]),
            }
        )
    tab = pd.DataFrame(records)
    require(
        tab.model.is_unique and set(tab.parent.dropna()) <= set(tab.model),
        "experiment definitions",
    )
    return tab


def preprocess(train, test, features, w, curve=False):
    """Each input row is a distinct month. Median counts are never inflated by clients."""
    stats = {}
    u = []
    v = []
    for k, col, z in zip(features, train.T, test, strict=True):
        ok = col[np.isfinite(col)]
        if len(ok) < max(3, len(col) / 2):
            continue
        median = float(np.median(ok))
        val = np.where(np.isfinite(col), col, median)
        center = np.average(val, weights=w)
        scale = np.average((val - center) ** 2, weights=w) ** 0.5
        if scale <= 1e-10 * max(1, abs(center)):
            continue
        vec = (val - center) / scale
        if u and (
            np.max(abs(np.array(u) @ (vec * w) / sum(w))) >= 0.995
            or np.linalg.matrix_rank(np.array([*u, vec])) <= len(u)
        ):
            continue
        u.append(vec)
        v.append(((z if np.isfinite(z) else median) - center) / scale)
        stats[k] = [median, float(center), float(scale), len(ok)]
    require(bool(u), "no supported predictors")
    if curve:
        square = u[0] ** 2
        mu = np.average(square, weights=w)
        sd = np.average((square - mu) ** 2, weights=w) ** 0.5
        require(sd > 1e-10, "unsupported curvature")
        u.append((square - mu) / sd)
        v.append((v[0] ** 2 - mu) / sd)
        stats["z_proxy_squared"] = [None, float(mu), float(sd), len(square)]
    return np.array(u).T, np.array(v), stats


def estimate(method, param, u, z, y, w):
    """Return prediction and standardized coefficients, without saving fitted estimators."""
    bayes_sd = np.nan
    axes = None
    info = np.nan
    if method in ("Fixed", "Ridge", "Residual", "Curve"):
        a = np.average(y, weights=w)
        coef = np.linalg.solve(
            u.T @ (u * w[:, None]) + param * np.eye(u.shape[1]), u.T @ (w * (y - a))
        )
    elif method == "PLS":
        fitted = PLSRegression(n_components=param, scale=False).fit(u, y)
        coef = fitted.coef_.ravel()
        a = y.mean() - u.mean(axis=0) @ coef
        axes = fitted.x_weights_.T
        info = 1 - np.sum((u - fitted.x_scores_ @ fitted.x_loadings_.T) ** 2) / np.sum(
            u**2
        )
        np.testing.assert_allclose(
            fitted.predict(z[None, :]).item(), a + z @ coef, atol=1e-10
        )
    elif method == "PCR":
        pca = PCA(n_components=param, svd_solver="full").fit(u)
        scores = pca.transform(u)
        axes = pca.components_
        coef = axes.T @ np.linalg.lstsq(scores, y - y.mean(), rcond=None)[0]
        a = y.mean() - pca.mean_ @ coef
        info = pca.explained_variance_ratio_.sum()
    elif method == "Bayes":
        fitted = BayesianRidge().fit(u, y)
        a, coef = fitted.intercept_, fitted.coef_
        bayes_sd = fitted.predict(z[None, :], return_std=True)[1].item()
    elif method == "Elastic":
        fitted = ElasticNet(
            alpha=param[0], l1_ratio=param[1], max_iter=200000, tol=1e-8
        ).fit(u, y)
        require(fitted.n_iter_ < fitted.max_iter, "Elastic Net did not converge")
        a, coef = fitted.intercept_, fitted.coef_
    else:
        raise ValueError(method)
    if axes is not None:
        axes = (
            axes
            * np.where(axes[np.arange(len(axes)), abs(axes).argmax(axis=1)] < 0, -1, 1)[
                :, None
            ]
        )
    return {
        "prediction": float(a + z @ coef),
        "intercept": float(a),
        "coef": coef,
        "axes": axes,
        "x_variance": info,
        "posterior_sd": bayes_sd,
    }


def select(losses, cutoff, grid):
    # Each cached entry was itself a forecast from the earlier origin's allowed labels.
    common = [
        idx
        for idx, values in losses.items()
        if idx <= cutoff and all(g in values for g in grid)
    ]
    if len(common) < 4 or len(grid) == 1:
        return grid[0], common, {}
    means = {str(g): np.mean([losses[idx][g] for idx in common]) for g in grid}
    return min(grid, key=lambda g: means[str(g)]), common, means


def fit_path(y, x, scenario, policy, plans=None, profile=False):
    require(
        y.index.equals(CAL) and x.index.equals(CAL[-36:]), "development window only"
    )
    if profile:
        lag, c = 1, 0
        require(scenario == "supplied" and policy == "strict", "profile scope")
    else:
        require(scenario in TIMING, "timing")
        lag, c = SCENARIOS[scenario]
    dates = CAL[-36:]
    # Earlier history determines label-only comparator eligibility through the first chemistry month.
    actual = y.where(y.shift(lag).ffill().notna()).loc[dates].to_numpy()
    counts = np.isfinite(actual).sum(axis=1)
    require((counts > 0).all(), "month without labels")
    target = np.nanmean(actual, axis=1)
    all_x = x.shift(c)
    require(all_x[P].iloc[c:].notna().all(), "missing core")
    if plans is None:
        plans = matrix()
    arrays = {p.group: all_x[GROUPS[p.group]].to_numpy() for p in plans}
    history = {p.name: {} for p in plans}
    errors = {}
    core_predictions = {}
    trace = []
    coefs = []
    outputs = []
    for i, m in enumerate(dates):
        stop = i - lag
        ids = np.arange(c, stop + 1)
        if len(ids) < 6:
            continue
        for e in plans:
            method = e.algorithm
            residual = method == "Residual"
            ix = (
                np.array([t for t in ids if t in errors], dtype=int)
                if residual
                else ids
            )
            offset = core_predictions[i] if residual else 0.0
            fallback = residual and len(ix) < 6
            param = None
            inner = []
            risk = {}
            stats = {}
            if fallback:
                fit = {
                    "prediction": 0.0,
                    "coef": np.array([]),
                    "axes": None,
                    "posterior_sd": np.nan,
                    "x_variance": np.nan,
                    "intercept": 0.0,
                }
            else:
                train_y = np.array([errors[t] for t in ix]) if residual else target[ix]
                w = counts[ix].astype(float)
                if e.weighting == "month":
                    w[:] = 1.0
                if e.weighting == "equal_ridge":
                    w[:] = w.mean()
                mat = arrays[e.group]
                u, v, stats = preprocess(
                    mat[ix], mat[i], GROUPS[e.group], w, method == "Curve"
                )
                grid = GRIDS[method]
                if method in ("PLS", "PCR"):
                    grid = grid[: min(np.linalg.matrix_rank(u), len(ix) // 3)]
                param, inner, risk = select(history[e.name], stop, grid)
                results = {g: estimate(method, g, u, v, train_y, w) for g in grid}
                fit = results[param]
                history[e.name][i] = {
                    g: float(np.nanmean(abs(actual[i] - (f["prediction"] + offset))))
                    for g, f in results.items()
                }
            value = fit["prediction"] + offset
            if e.name == "Fixed_E0":
                core_predictions[i] = value
                errors[i] = target[i] - value
            if i < 12:
                continue
            key = {
                "policy": policy,
                "scenario": scenario,
                "month": str(m),
                "model": e.name,
            }
            outputs.append(
                {**key, "prediction": value, "posterior_sd": fit["posterior_sd"]}
            )
            latent = method in ("PLS", "PCR")
            trace.append(
                {
                    **key,
                    "label_cutoff": str(dates[stop]),
                    "source_month": str(dates[i - c]),
                    "training_months": len(ids),
                    "training_rows": int(counts[ids].sum()),
                    "fit_start": str(dates[ids[0]]),
                    "residual_months": len(ix) if residual else None,
                    "core_only": fallback,
                    "parameter": str(param),
                    "inner_months": len(inner) if len(GRIDS[method]) > 1 else 0,
                    "inner_dates": " ".join(str(dates[t]) for t in inner)
                    if len(GRIDS[method]) > 1
                    else "",
                    "inner_mae": json.dumps(risk),
                    "fallback": fallback or (len(GRIDS[method]) > 1 and not risk),
                    "features": ",".join(stats),
                    "retained": len(stats) + (3 if residual else 0),
                    "complexity": param
                    if latent
                    else int((abs(fit["coef"]) > 1e-12).sum()) + (3 if residual else 0),
                    "preprocessing": json.dumps(stats, allow_nan=False),
                    "intercept": fit["intercept"],
                    "x_variance": fit["x_variance"],
                }
            )
            for j, k in enumerate(stats):
                directions = fit["axes"]
                coefs.append(
                    {
                        **key,
                        "feature": k,
                        "coefficient": fit["coef"][j],
                        "direction_1": np.nan,
                        "direction_2": np.nan,
                        "direction_3": np.nan,
                        **(
                            {
                                f"direction_{n + 1}": d[j]
                                for n, d in enumerate(directions)
                            }
                            if latent
                            else {}
                        ),
                    }
                )
    return pd.DataFrame(outputs), pd.DataFrame(trace), pd.DataFrame(coefs)
