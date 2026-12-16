"""One monthly target per origin. Earlier predictive errors are reused as inner folds."""

import json
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from audit_config import require
from day2_features import CAL, CORE, RATIOS
from day3_analysis import CARB, CONTRAST, MG, SILICA
from day4.data import chemistry, development
from day4.forward import GRIDS, estimate, preprocess, select

DATES = CAL[-36:]
PRIORITY = [CARB, MG, *SILICA, "anon_B", "anon_J", "anon_M", "anon_E"]
GROUPS = {
    "G0": CORE,
    "G1": [CONTRAST],
    "G2": CORE + [CARB],
    "G3": CORE + [MG],
    "G4": CORE + [CARB, MG],
    "G5": CORE + SILICA[:1],
    "G6": CORE + SILICA[1:],
    "G7": CORE + SILICA,
    "G8": CORE + PRIORITY[4:6],
    "G9": CORE + PRIORITY,
    "G10": RATIOS,
    "Na": CORE + ["anon_M"],
    "Cd": CORE + ["anon_E"],
    "H2": [CONTRAST, CARB, MG],
    "RF": CORE + [CARB],
    "RL": CORE + [MG],
    "H3": [CARB, MG],
    "Curve": [CONTRAST],
}
REGULAR = [f"G{i}" for i in range(11)]
REFS = ["B0", "B1", "B2", "B3", "B4", "B5"]


@dataclass(frozen=True)
class Plan:
    model: str
    algorithm: str
    group: str
    weight: str
    parent: str


def matrix():
    plans = [
        Plan("B0", "Mean", "constant", "month", ""),
        Plan("B1", "Median", "constant", "month", "B0"),
        Plan("B2", "Fixed", "G0", "count", "B0"),
        Plan("B3", "Fixed", "G1", "count", "B2"),
        Plan("B4", "Persistence", "history", "month", "B0"),
        Plan("B5", "EWMA", "history", "month", "B4"),
    ]
    for group in [*REGULAR[2:9], "G10", "Na", "Cd", "H2"]:
        plans.append(
            Plan(
                "Fixed_" + group,
                "Fixed",
                group,
                "count",
                "B3" if group == "H2" else "B2",
            )
        )
    for g in ("G0", "G4"):
        plans.append(
            Plan("Equal_" + g, "Fixed", g, "month", "B2" if g == "G0" else "Equal_G0")
        )
        plans.append(
            Plan("Count_" + g, "Ridge", g, "count", "B2" if g == "G0" else "Count_G0")
        )
    for method in ["Ridge", "Bayes", "PLS", "PCR", "Elastic"]:
        groups = (
            REGULAR + ["H2"] + (["Na", "Cd", "RF", "RL"] if method == "Ridge" else [])
        )
        for g in groups:
            parent = {"H2": "G1", "RF": "G2", "RL": "G3"}.get(g, "G0")
            plans.append(
                Plan(
                    method + "_" + g,
                    method,
                    g,
                    "month",
                    "B2" if g == "G0" else method + "_" + parent,
                )
            )
    plans.extend(
        [
            Plan("Correction_H3", "Residual", "H3", "month", "B2"),
            Plan("Curve", "Curve", "Curve", "count", "B3"),
        ]
    )
    names = {p.model for p in plans}
    require(
        len(names) == len(plans)
        and all(not p.parent or p.parent in names for p in plans),
        "invalid matrix",
    )
    return plans


def registry():
    return pd.DataFrame(
        [
            {
                **asdict(p),
                "features_or_pool": ",".join(GROUPS.get(p.group, [])),
                "parameters": json.dumps(GRIDS.get(p.algorithm, [])),
            }
            for p in matrix()
        ]
    )


def inputs(policy):
    panel, _ = development()
    y = panel.loc[DATES]
    require(
        y.count().sum() == 285 and y.count(axis=1).gt(0).all(), "unexpected support"
    )
    return chemistry(policy), y.mean(axis=1), y.count(axis=1)


def weights(n, plan):
    if plan.weight == "count":
        return np.array(n, float)
    if plan.algorithm in ("Ridge", "Fixed", "Residual"):
        return np.full(len(n), np.mean(n))
    return np.ones(len(n))


def residualize(u, v):
    """Training-only orthogonalization, preserving the affine coordinate transform."""
    a = np.column_stack((np.ones(len(u)), u[:, :-1]))
    b = np.linalg.lstsq(a, u[:, -1], rcond=None)[0]
    r = u[:, -1] - a @ b
    scale = r.std()
    require(scale > 1e-10, "redundant conditional feature")
    z = (v[-1] - np.r_[1.0, v[:-1]] @ b) / scale
    return (
        np.column_stack((u[:, :-1], r / scale)),
        np.r_[v[:-1], z],
        {"projection": b.tolist(), "residual_scale": float(scale)},
    )


def screen(x, y, n, losses):
    """Select on previously held-out monthly errors. Append current losses only afterwards."""
    i = len(y)
    options = ["core"] + [
        k for k in PRIORITY if np.isfinite(x[k].iloc[:i]).mean() >= 0.8
    ]
    chosen, dates, risk = select(losses, i - 1, options)
    # Inner forecasts for the next date. Include an addition only if it survives preprocessing.
    if i < len(x):
        now = {}
        w = np.full(i, n.mean())
        for k in ["core", *PRIORITY]:
            cols = CORE + ([] if k == "core" else [k])
            z = x[cols].to_numpy()
            u, v, stats = preprocess(z[:i], z[i], cols, w)
            if len(stats) == len(cols):
                now[k] = estimate("Fixed", 16, u, v, y, w)["prediction"]
        return chosen, dates, risk, now
    return chosen, dates, risk, {}


def direct(plan, train, test, cols, y, n, inner, stop):
    w = weights(n, plan)
    u, v, stats = preprocess(train, test, cols, w, plan.algorithm == "Curve")
    transform = {}
    if plan.group in ["RF", "RL"] and cols[-1] in stats:
        u, v, transform = residualize(u, v)
    grid = GRIDS[plan.algorithm]
    if plan.algorithm in ("PCR", "PLS"):
        grid = grid[: min(np.linalg.matrix_rank(u), len(u) // 3)]
    param, dates, risk = select(inner, stop, grid)
    fits = {g: estimate(plan.algorithm, g, u, v, y, w) for g in grid}
    trace = {
        "parameter": str(param),
        "inner_dates": [str(DATES[j]) for j in dates]
        if len(GRIDS[plan.algorithm]) > 1
        else [],
        "inner_mae": risk,
        "fallback": len(GRIDS[plan.algorithm]) > 1 and len(grid) > 1 and not risk,
        "preprocessing": stats,
        "conditional": transform,
        "weight_sum": float(w.sum()),
    }
    return fits[param], trace, {g: f["prediction"] for g, f in fits.items()}


def path(policy, x, target, count, plans=None):
    require(
        policy in ("strict", "context")
        and all(z.index.equals(DATES) for z in (x, target, count)),
        "development calendar only",
    )
    require(np.isfinite(target).all() and (count > 0).all(), "monthly target required")
    plans = matrix() if plans is None else plans
    losses = {p.model: {} for p in plans}
    oof = {}
    selection = {}
    forecasts = []
    traces = []
    coefficients = []
    fitted = {}
    arrays = {k: x[cols].to_numpy() for k, cols in GROUPS.items()}
    for i in range(6, len(x) + 1):
        final = i == len(x)
        y = target.iloc[:i].to_numpy()
        n = count.iloc[:i].to_numpy()
        choice, screen_dates, screen_loss, screen_preds = screen(x, y, n, selection)
        baseline = {
            "B0": y.mean(),
            "B1": np.median(y),
            "B4": y[-1],
            "B5": pd.Series(y).ewm(alpha=0.5, adjust=True).mean().iloc[-1],
        }
        preds = {}
        candidate_predictions = {}
        for p in plans:
            model = p.model
            group = p.group
            offset = 0.0
            start = 0
            tr = {
                "parameter": "0.5 adjusted" if model == "B5" else "fixed",
                "inner_dates": [],
                "inner_mae": {},
                "fallback": False,
                "preprocessing": {},
                "conditional": {},
                "weight_sum": float(i),
            }
            residual = group == "H3"
            if residual:
                offset = preds["B2"]
                start = 6
            if model in baseline or (residual and len(oof) < 6):
                tr["fallback"] = residual
                fit = {
                    "prediction": baseline.get(model, 0.0),
                    "coef": np.array([]),
                    "intercept": baseline.get(model, 0.0),
                    "posterior_sd": np.nan,
                    "x_variance": np.nan,
                    "axes": None,
                }
            else:
                mat = arrays[group]
                cols = GROUPS[group]
                if group == "G9":
                    cols = CORE + ([] if choice == "core" else [choice])
                    mat = x[cols].to_numpy()
                fit, tr, raw = direct(
                    p,
                    mat[start:i],
                    mat[i - 1 if final else i],
                    cols,
                    np.array([oof[j] for j in range(start, i)]) if residual else y,
                    n[start:],
                    losses[model],
                    i - 1,
                )
                candidate_predictions[model] = {k: v + offset for k, v in raw.items()}
            preds[model] = fit["prediction"] + offset
            if i < 12:
                continue
            names = list(tr["preprocessing"])
            latent = p.algorithm in ["PLS", "PCR"]
            used = len(names) + (len(CORE) if residual else 0)
            active = int((abs(fit["coef"]) > 1e-12).sum()) + (
                len(CORE) if residual else 0
            )
            trace = {
                **tr,
                "train_months": i,
                "training_client_count": int(sum(n)),
                "train_end": str(DATES[i - 1]),
                "fit_months": i - start,
                "retained": used,
                "complexity": int(tr["parameter"]) if latent else active,
                "features": names,
                "intercept": float(fit["intercept"]),
                "x_variance": fit["x_variance"],
                "G9_choice": choice if group == "G9" else None,
                "G9_dates": [str(DATES[d]) for d in screen_dates]
                if group == "G9"
                else [],
                "G9_mae": screen_loss if group == "G9" else {},
                "offset_model": "B2" if residual else "",
            }
            if final:
                fitted[model] = {**trace, "coef": fit["coef"].tolist()}
                continue
            key = {
                "policy": policy,
                "model": model,
                "month": str(DATES[i]),
                "period": str(DATES[i].year) + "H" + str(1 + int(DATES[i].month > 6)),
            }
            traces.append(
                {
                    **key,
                    **{
                        k: json.dumps(v, allow_nan=False)
                        if isinstance(v, (list, dict))
                        else v
                        for k, v in trace.items()
                    },
                }
            )
            forecasts.append(
                {**key, "prediction": preds[model], "posterior_sd": fit["posterior_sd"]}
            )
            for j, k in enumerate(names):
                coefficients.append(
                    {
                        **key,
                        "feature": k,
                        "standardized_slope": fit["coef"][j],
                        "conditional": bool(tr["conditional"]) and j == len(names) - 1,
                        "first_direction": fit["axes"][0, j] if latent else np.nan,
                    }
                )
        if final:
            break
        # No model can use this target until all predictions at the origin are complete.
        actual = target.iloc[i]
        for model, values in candidate_predictions.items():
            losses[model][i] = {k: abs(actual - v) for k, v in values.items()}
        oof[i] = actual - preds["B2"]
        selection[i] = {k: abs(actual - v) for k, v in screen_preds.items()}
    df = pd.DataFrame(forecasts)
    df["actual"] = df.month.map(dict(zip(DATES.astype(str), target, strict=True)))
    df["error"] = df.prediction - df.actual
    return df, pd.DataFrame(traces), pd.DataFrame(coefficients), fitted
