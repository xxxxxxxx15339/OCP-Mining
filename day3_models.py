"""Fixed development contrasts. All predictors move on the complete calendar."""

import json

import numpy as np
import pandas as pd

from audit_config import VALIDATE, require
from day2_features import CAL, CORE, P
from day2_models import CTX, SCENARIOS, context, evaluate
from day2_validation import blocks, metrics
from day3_analysis import BASE, CARB, COMBO, DERIVED, IMP, MG, SILICA, extend
from day3_mapping import D2

TIMING = ["L1-C1", "L2-C1", "L2-C2"]
HIST = ["B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7_full", "E0", "T"]
REFERENCE = HIST + ["A1", "A3", "E1", "E3"]
# Scientific priority precedes support and lexical tie-breaking. Core quantities
# precede their derived contrast. Each new family has a nested parent.
PLANS = {
    "F0": CTX,
    "Core": CORE,
    "F1": BASE,
    "F2": BASE + [CARB],
    "F3": BASE + [CARB, CARB + "_over_raw_P"],
    "F4": BASE + [k + "_over_raw_P" for k in IMP],
    "F5": BASE + SILICA,
    "F7": COMBO,
    "Mg": BASE + [MG],
    "SiR": BASE + [SILICA[0]],
    "SiT": BASE + [SILICA[1]],
    "M3_core": CTX + BASE,
    "M3": CTX + COMBO,
    "M4_core": BASE,
    "M4": COMBO,
    **{"only_" + k: BASE + [k] for k in list(DERIVED)[1:]},
}
PARENTS = {
    "F0": "B2",
    "Core": "A1",
    "F1": "Core",
    "F2": "F1",
    "F3": "F2",
    "F4": "F1",
    "F5": "F1",
    "F7": "F2",
    "M3_core": "F0",
    "M3": "M3_core",
    "M4_core": "B5",
    "M4": "M4_core",
}
PRIORITY = CTX + BASE + [CARB, MG, *SILICA, *DERIVED]
RIDGE = 16.0


def weights(months, mode):
    _, ix, n = np.unique(months, return_inverse=True, return_counts=True)
    require(mode in ("pooled", "month"), "training weight")
    return np.ones(len(months)) if mode == "pooled" else len(months) / (len(n) * n[ix])


def screen(train, test, features, months, w):
    # Median and support operate on distinct profiles for shared inputs.
    _, first = np.unique(months, return_index=True)
    indices = []
    stats = {}
    for j, name in enumerate(features):
        col = train[:, j] if name in CTX else train[first, j]
        ok = col[np.isfinite(col)]
        if len(ok) < max(3, len(col) * 0.5):
            continue
        priority = PRIORITY.index(name) if name in PRIORITY else len(PRIORITY)
        indices.append((priority, -len(ok), name, j, float(np.median(ok))))
    cols = []
    future = []
    for _, negative, name, j, median in sorted(indices):
        v = np.where(np.isfinite(train[:, j]), train[:, j], median)
        mean = np.average(v, weights=w)
        sd = np.sqrt(np.average((v - mean) ** 2, weights=w))
        if sd <= 1e-10 * max(1, abs(mean)):
            continue
        z = (v - mean) / sd
        if cols and (
            np.max(np.abs(np.array(cols) @ (w * z) / w.sum())) >= 0.995
            or np.linalg.matrix_rank(np.column_stack(cols + [z])) <= len(cols)
        ):
            continue
        cols.append(z)
        future.append(
            (np.where(np.isfinite(test[:, j]), test[:, j], median) - mean) / sd
        )
        stats[name] = (median, float(mean), float(sd), -negative)
    return (
        np.array(cols).T if cols else train[:, :0],
        np.array(future).T if cols else test[:, :0],
        stats,
    )


def ridge(x, z, y, w):
    a = np.average(x, axis=0, weights=w)
    b = np.average(y, weights=w)
    u = x - a
    beta = np.linalg.solve(
        u.T @ (u * w[:, None]) + RIDGE * np.eye(x.shape[1]), u.T @ (w * (y - b))
    )
    return b + (z - a) @ beta


def design(y, x, scenario):
    lag, c = SCENARIOS[scenario]
    h = context(y, lag)
    data = {k: v.to_numpy().ravel() for k, v in h.items()}
    n = len(y.columns)
    chem = extend(x).reindex(CAL).shift(c)
    data.update({k: np.repeat(chem[k].to_numpy(), n) for k in set(PRIORITY) - set(CTX)})
    return data, np.repeat(np.arange(len(CAL)), n), np.tile(np.arange(n), len(CAL))


def forecast(y, x, scenario):
    require(
        scenario in TIMING and y.index.equals(CAL) and x.index.isin(CAL).all(),
        "development calendar",
    )
    lag, c = SCENARIOS[scenario]
    data, t, client = design(y, x, scenario)
    outputs = []
    audit = []
    target = y.to_numpy().ravel()
    valid = np.isfinite(target) & np.isfinite(data["latest"])
    ids = np.eye(len(y.columns))[client, :-1]
    matrices = {
        model: np.column_stack([data[f] for f in features])
        for model, features in PLANS.items()
    }
    for i, m in enumerate(CAL):
        if str(m) < VALIDATE:
            continue
        test = valid & (t == i)
        tr = valid & (t <= i - lag) & np.isfinite(data[P])
        months = t[tr]
        time, first, count = np.unique(months, return_index=True, return_counts=True)
        require(len(time) > 0 and np.isfinite(data[P][test]).all(), "missing chemistry")
        result = pd.DataFrame(
            {"month": str(m), "client": y.columns[client[test]], "actual": target[test]}
        )
        for model, features in PLANS.items():
            hybrid = model.startswith("M3") or model == "F0"
            residual = model.startswith("M4")
            offset = (
                data["latest"]
                if hybrid
                else data["ewm"]
                if residual
                else np.zeros_like(target)
            )
            response = (target - offset)[tr]
            for mode in ["pooled", "month"] + (["shared"] if residual else []):
                a = matrices[model][tr]
                b = matrices[model][test]
                r = response
                if mode == "shared":
                    a = a[first]
                    r = np.add.reduceat(response, first) / count
                    w = np.full(len(time), len(months) / len(time))
                    index = time
                else:
                    w = weights(months, mode)
                    index = months
                u, v, stats = screen(a, b, features, index, w)
                names = list(stats)
                if hybrid:
                    u = np.column_stack([u, ids[tr]])
                    v = np.column_stack([v, ids[test]])
                    names += ["id_" + s for s in y.columns[:-1]]
                name = model + "_" + mode
                result[name] = offset[test] + ridge(u, v, r, w)
                selected = [features.index(k) for k in stats]
                outside = (b[:, selected] < np.nanmin(a[:, selected], axis=0)) | (
                    b[:, selected] > np.nanmax(a[:, selected], axis=0)
                )
                audit.append(
                    {
                        "month": str(m),
                        "model": name,
                        "train_start": str(CAL[time[0]]),
                        "cutoff": str(CAL[i - lag]),
                        "source_month": str(CAL[i - c]),
                        "training_months": len(time),
                        "training_rows": len(months),
                        "weight_sum": w.sum(),
                        "candidates": len(features) + (ids.shape[1] if hybrid else 0),
                        "features": ",".join(features),
                        "estimator": "Ridge 16",
                        "preprocessing": json.dumps(stats, allow_nan=False),
                        "retained": len(names),
                        "retained_features": ",".join(names),
                        "extrapolation": bool(outside.any()),
                        "imputed_test_cells": int((~np.isfinite(b[:, selected])).sum()),
                    }
                )
        outputs.append(result)
    return pd.concat(outputs, ignore_index=True), pd.DataFrame(audit)


def replay(y, x, policy, scenario, bench):
    old = bench[(bench.policy == policy) & (bench.scenario == scenario)].reset_index(
        drop=True
    )
    new, _ = evaluate(y, x, scenario, REFERENCE[6:])
    for k in ["month", "client"]:
        require(new[k].equals(old[k]), "baseline key mismatch")
    np.testing.assert_allclose(
        new[["actual", *REFERENCE[6:]]],
        old[["actual", *REFERENCE[6:]]],
        atol=1e-12,
        rtol=0,
    )
    h = context(y, SCENARIOS[scenario][0])
    for model, key in zip(
        REFERENCE[:6],
        ["historical_mean", "historical_median", "latest", "mean2", "mean3", "ewm"],
        strict=True,
    ):
        np.testing.assert_allclose(
            [h[key].loc[m, k] for m, k in zip(old.month, old.client, strict=True)],
            old[model],
            atol=1e-12,
            rtol=0,
        )
    scores, folds = forecast(y, x, scenario)
    require(scores[["month", "client"]].equals(old[["month", "client"]]), "paired keys")
    np.testing.assert_allclose(scores.actual, old.actual, atol=1e-12, rtol=0)
    for model in ["M4", "M4_core"]:
        np.testing.assert_allclose(
            scores[model + "_month"], scores[model + "_shared"], atol=1e-12, rtol=0
        )
    for source, expected in [("Core_pooled", "A1"), ("F0_pooled", "E0")]:
        np.testing.assert_allclose(scores[source], old[expected], atol=1e-12, rtol=0)
    scores[REFERENCE] = old[REFERENCE]
    scores["period"] = old.period
    return scores.assign(policy=policy, scenario=scenario), folds.assign(
        policy=policy, scenario=scenario
    )


KEY = ["policy", "scenario", "month", "period", "client", "actual"]


def parent(name):
    exp, mode = name.rsplit("_", 1)
    key = PARENTS.get(exp, "F1")
    return key if key in REFERENCE else key + "_" + mode


def paired(months, delta, equal):
    _, ix, n = np.unique(months, return_inverse=True, return_counts=True)
    sums = np.bincount(ix, weights=delta)
    if equal:
        sums, n = sums / n, np.ones(len(n))
    idx = blocks(len(n), 4)
    boot = sums[idx].sum(axis=1) / n[idx].sum(axis=1)
    return {
        "gain": sums.sum() / n.sum(),
        "wins": int((sums / n > 1e-12).sum()),
        "losses": int((sums / n < -1e-12).sum()),
        "ties": int((abs(sums / n) <= 1e-12).sum()),
        "low": np.quantile(boot, 0.025),
        "high": np.quantile(boot, 0.975),
    }


def reference_folds(y):
    folds = pd.read_csv(D2 / "fold_inventory.csv")
    folds = folds[folds.scenario.isin(TIMING) & folds.model.isin(REFERENCE)]
    direct = []
    for (policy, scenario, m), g in folds.groupby(["policy", "scenario", "month"]):
        lag = SCENARIOS[scenario][0]
        cutoff = pd.Period(m) - lag
        for model in REFERENCE[:6]:
            direct.append(
                {
                    "policy": policy,
                    "scenario": scenario,
                    "month": m,
                    "model": model,
                    "cutoff": str(cutoff),
                    "training_months": int(y.loc[:cutoff].notna().any(axis=1).sum()),
                    "retained": 1,
                    "retained_features": model + " history summary",
                }
            )
    return pd.concat([folds, pd.DataFrame(direct)], ignore_index=True)


def evaluate_models(out, pred, folds):
    require(not pred.duplicated(KEY[:3] + ["client"]).any(), "duplicate label")
    models = pred.columns.difference(KEY).tolist()
    require(np.isfinite(pred[models + ["actual"]]).all().all(), "incomplete comparison")
    comparisons = []
    summary = []
    details = []
    for (policy, scenario), g in pred.groupby(["policy", "scenario"]):
        scope = {"policy": policy, "scenario": scenario}
        f = folds[(folds.policy == policy) & (folds.scenario == scenario)]
        require(
            set(f.model) == set(models) and len(f) == 24 * len(models), "fold metadata"
        )
        loss = g[models].sub(g.actual, axis=0).abs()
        for equal in [False, True]:
            meta = {**scope, "evaluation": "month" if equal else "client_month"}
            mae = loss.groupby(g.month).mean().mean() if equal else loss.mean()
            best = mae[REFERENCE].idxmin()
            hist = mae[HIST].idxmin()
            for model in models:
                b = f[f.model == model]
                score = metrics(g.actual, g[model], g.month, equal)
                summary.append(
                    {
                        **meta,
                        "model": model,
                        **score,
                        "best_history": hist,
                        "gain_history": mae[hist] - score["mae"],
                        "strongest_reference": best,
                        "min_training_months": b.training_months.min(),
                        "max_training_months": b.training_months.max(),
                        "min_features": b.retained.min(),
                        "max_features": b.retained.max(),
                        **paired(g.month, loss[best] - loss[model], equal),
                    }
                )
                if model in REFERENCE:
                    continue
                for kind, ref in [
                    ("parent", parent(model)),
                    ("history", hist),
                    ("reference", best),
                ]:
                    comparisons.append(
                        {
                            **meta,
                            "model": model,
                            "comparison": kind,
                            "comparator": ref,
                            "n": len(g),
                            **paired(g.month, loss[ref] - loss[model], equal),
                        }
                    )
            for dimension in ["client", "period", "month"]:
                for key, z in g.groupby(dimension):
                    for model in models:
                        details.append(
                            {
                                **meta,
                                "model": model,
                                "dimension": dimension,
                                "group": key,
                                **metrics(z.actual, z[model], z.month, equal),
                            }
                        )
    pred.to_csv(out / "model_predictions.csv", index=False)
    folds.to_csv(out / "feature_selection_by_fold.csv", index=False)
    pd.DataFrame(summary).to_csv(out / "model_scores.csv", index=False)
    pd.DataFrame(details).to_csv(out / "temporal_robustness.csv", index=False)
    p = pd.DataFrame(comparisons)
    p.to_csv(out / "paired_comparisons.csv", index=False)
    p[p.comparison == "parent"].to_csv(out / "ablation_results.csv", index=False)


def run_models(out, y, frames, bench):
    results = []
    audit = [reference_folds(y)]
    for policy, x in frames.items():
        for scenario in TIMING:
            pred, folds = replay(y, x, policy, scenario, bench)
            results.append(pred)
            audit.append(folds)
    evaluate_models(
        out, pd.concat(results, ignore_index=True), pd.concat(audit, ignore_index=True)
    )
