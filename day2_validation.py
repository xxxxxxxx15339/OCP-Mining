"""Paired scores, descriptive uncertainty and falsification experiments."""

import numpy as np
import pandas as pd

from day2_features import CORE
from day2_models import SCENARIOS, context, evaluate

SEED = 216
KEY = ["policy", "scenario", "month", "period", "client", "actual"]


def blocks(n: int, length: int, reps=1000) -> np.ndarray:
    starts = np.random.default_rng(SEED + length).integers(
        n, size=(reps, (n + length - 1) // length)
    )
    return ((starts[:, :, None] + np.arange(length)) % n).reshape(reps, -1)[:, :n]


def metrics(y: np.ndarray, p: np.ndarray, months: np.ndarray, equal=False) -> dict:
    y, p = np.asarray(y), np.asarray(p)
    _, ix, n = np.unique(months, return_inverse=True, return_counts=True)
    w = 1 / n[ix] if equal else np.ones(len(y))
    w = w / w.sum()
    err = p - y
    den = w @ (y - w @ y) ** 2
    return {
        "rows": len(y),
        "months": len(n),
        "mae": w @ abs(err),
        "rmse": np.sqrt(w @ (err**2)),
        "bias": w @ err,
        "r2": 1 - w @ (err**2) / den if np.ptp(y) > 0 and den > 0 else np.nan,
    }


def scores(frame: pd.DataFrame, out) -> pd.DataFrame:
    frame = frame.reset_index(drop=True)
    if frame.duplicated(["policy", "scenario", "month", "client"]).any():
        raise ValueError("duplicate key")
    tables = []
    for (policy, scenario), g in frame.groupby(["policy", "scenario"]):
        models = g.drop(columns=KEY).dropna(axis=1, how="all")
        for dim in ["all", "client", "month", "period"]:
            groups = [("all", g)] if dim == "all" else g.groupby(dim)
            for label, b in groups:
                actual = b.actual.values
                months = b.month.values
                for model in models:
                    ref = (
                        "B2"
                        if model.startswith(("D", "Ridge", "PLS", "Lasso", "Elastic"))
                        else "B5"
                        if model.startswith("W_")
                        else "E0"
                    )
                    candidate = b[model].values
                    baseline = b[ref].values
                    ok = (
                        np.isfinite(candidate)
                        & np.isfinite(baseline)
                        & np.isfinite(actual)
                    )
                    if not ok.any():
                        continue
                    y = actual[ok]
                    pred = candidate[ok]
                    e = abs(baseline[ok] - y)
                    _, ids, counts = np.unique(
                        months[ok], return_inverse=True, return_counts=True
                    )
                    gain = np.bincount(ids, weights=e - abs(pred - y)) / counts
                    for equal in [False, True] if dim == "all" else [False]:
                        d = metrics(y, pred, months[ok], equal)
                        reference = (
                            (np.bincount(ids, weights=e) / counts).mean()
                            if equal
                            else e.mean()
                        )
                        chemistry = model.startswith(
                            (
                                "C",
                                "E",
                                "omit",
                                "W_",
                                "D",
                                "Ridge",
                                "PLS",
                                "Lasso",
                                "Elastic",
                            )
                        ) and model not in ("E0", "D0")
                        row = dict(
                            policy=policy,
                            scenario=scenario,
                            dimension=dim,
                            group=label,
                            model=model,
                            weighting="month" if equal else "row",
                            available=np.isfinite(candidate).sum(),
                            eligible=len(b),
                            **d,
                            reference=ref,
                            matched_mae=reference,
                            gain=reference - d["mae"],
                            skill=1 - d["mae"] / reference
                            if reference > 0 and chemistry
                            else np.nan,
                            improved=(gain > 1e-13).sum(),
                            worse=(gain < -1e-13).sum(),
                            median_gain=np.median(gain),
                            mean_gain=gain.mean(),
                        )
                        if dim == "all":
                            for length in [2, 4, 6]:
                                boot = gain[blocks(len(gain), length)].mean(1)
                                row[f"low{length}"], row[f"high{length}"] = np.quantile(
                                    boot, [0.025, 0.975]
                                )
                        tables.append(row)
    result = pd.DataFrame(tables)
    for dim, name in zip(
        ["all", "client", "month", "period"],
        [
            "model_scores",
            "client_model_comparison",
            "monthly_model_comparison",
            "period_comparison",
        ],
    ):
        result[result.dimension == dim].to_csv(out / (name + ".csv"), index=False)
    summary = result[result.dimension == "all"]
    for key, mask in {
        "ablation_results": summary.model.str.fullmatch("E[0-8]"),
        "alignment_robustness": summary.model.isin(["E0", "E1", "E2", "E3"]),
        "date_policy_robustness": ~summary.scenario.str.startswith("retro"),
    }.items():
        summary[mask].to_csv(out / (key + ".csv"), index=False)
    return result


def intervals(frame: pd.DataFrame, out) -> None:
    records = []
    for (policy, scenario), g in frame.groupby(["policy", "scenario"]):
        if scenario.startswith("retro"):
            continue
        l = SCENARIOS[scenario][0]
        periods = pd.PeriodIndex(g.month, freq="M")
        for model in ["B2", "B5", "E0", "E1", "E3"]:
            for window in [6, 12]:
                for m in periods.unique():
                    old = (periods <= m - l) & (periods > m - l - window)
                    if len(periods[old].unique()) < window:
                        continue
                    width = (
                        (g.actual - g[model])
                        .abs()[old]
                        .quantile(0.9, interpolation="higher")
                    )
                    for r in g[periods == m].to_dict("records"):
                        records.append(
                            {k: r[k] for k in KEY}
                            | {
                                "model": model,
                                "window": window,
                                "calibration_end": str(m - l),
                                "prediction": r[model],
                                "lower": r[model] - width,
                                "upper": r[model] + width,
                                "width": 2 * width,
                                "covered": abs(r[model] - r["actual"]) <= width,
                            }
                        )
    q = pd.DataFrame(records)
    q.to_csv(out / "prediction_uncertainty.csv", index=False)
    for key in ["client", "period", "scenario"]:
        q.groupby(
            list(dict.fromkeys(["policy", "scenario", "model", "window", key]))
        ).agg(
            coverage=("covered", "mean"),
            width=("width", "mean"),
            rows=("actual", "size"),
            months=("month", "nunique"),
        ).to_csv(out / f"coverage_{key}.csv")


def robustness(
    y: pd.DataFrame, x: pd.DataFrame, scenario: str, policy: str, out
) -> None:
    rng = np.random.default_rng(SEED)
    records = []
    plans = ["E0", "E1", "E3", "D2", "Ridge16"]
    observed, _ = evaluate(y, x, scenario, plans)
    base = context(y, SCENARIOS[scenario][0])["latest"]
    persistence = np.array(
        [base.loc[m, k] for m, k in zip(observed.month, observed.client)]
    )
    for length in [0, 3, 6]:
        for j in range(1 if not length else 24):
            order = np.arange(len(x))
            if length:
                chunks = [order[k : k + length] for k in range(0, len(x), length)]
                while np.array_equal(order, np.arange(len(x))):
                    order = np.concatenate(
                        [chunks[i] for i in rng.permutation(len(chunks))]
                    )
            fake = x.iloc[order].set_axis(x.index)
            p, _ = evaluate(y, fake, scenario, plans) if length else (observed, None)
            for model in plans[1:]:
                ref = p.E0 if model.startswith("E") else persistence
                records.append(
                    {
                        "model": model,
                        "block": length,
                        "replicate": j,
                        "order": " ".join(map(str, order)),
                        "gain": (abs(p.actual - ref) - abs(p.actual - p[model])).mean(),
                        "mae": abs(p.actual - p[model]).mean(),
                    }
                )
    pd.DataFrame(records).to_csv(out / "placebo_results.csv", index=False)
    influence = []
    omitted = []
    for k, client in enumerate(y.columns):
        p, s = evaluate(y, x, scenario, plans, omit=k)
        s["omitted"] = client
        omitted.append(s)
        for m in ["E1", "E3"]:
            mask = p.client != client
            gain = abs(p.actual - p.E0) - abs(p.actual - p[m])
            influence.append(
                {
                    "model": m,
                    "client": client,
                    "remaining_gain": gain[mask].mean(),
                    "held_out_gain": gain[~mask].mean(),
                }
            )
    pd.concat(omitted).to_csv(out / "omitted_coefficients.csv", index=False)
    pd.DataFrame(influence).to_csv(out / "client_influence.csv", index=False)
    unusual = []
    for m, b in observed.groupby("month"):
        t = pd.Period(m) - SCENARIOS[scenario][1]
        past = x.loc[x.index < t, CORE]
        score = ((x.loc[t, CORE] - past.mean()) / past.std()).abs().max()
        for model in ["E1", "E3"]:
            gain = abs(observed.actual - observed.E0) - abs(
                observed.actual - observed[model]
            )
            unusual.append(
                {
                    "month": m,
                    "max_standardized_shift": score,
                    "model": model,
                    "omitted_gain": gain[observed.month != m].mean(),
                    "gain": gain.loc[b.index].mean(),
                }
            )
    pd.DataFrame(unusual).to_csv(out / "month_influence.csv", index=False)


def stability(s: pd.DataFrame, out) -> None:
    s["selected"] = s.coefficient.abs() > 1e-10
    s["positive"] = s.coefficient > 1e-10
    g = s.groupby(["policy", "scenario", "model", "feature"])
    a = g.agg(
        eligible=("eligible", "sum"),
        folds=("month", "size"),
        selected=("selected", "sum"),
        positive=("positive", "sum"),
        mean=("coefficient", "mean"),
        sd=("coefficient", "std"),
    )
    a["frequency"] = a.selected / a.folds
    a["sign_consistency"] = np.maximum(a.positive, a.selected - a.positive) / a.selected
    a.to_csv(out / "coefficient_stability.csv")


def removal(y: pd.DataFrame, x: pd.DataFrame, scenario: str, out) -> None:
    """Fixed-screen drop-one Ridge sensitivity on monthly persistence errors."""
    from audit_config import VALIDATE
    from day2_models import align, fit, prepare

    l, _ = SCENARIOS[scenario]
    residual = y - context(y, l)["latest"]
    target = residual.mean(axis=1)
    a = align(x, scenario)
    names = [f for f in a if f.startswith("anon_")] + CORE
    rows = []
    for m in target.loc[VALIDATE:].index:
        train = (a.index <= m - l) & target.notna() & a[CORE[0]].notna()
        u, v, kept, _ = prepare(
            a.loc[train, names].values, a.loc[[m], names].values, names
        )
        response = target[train].values
        baseline = fit(u, v, response, "Ridge16")[0][0]
        for j, k in enumerate(kept):
            dropped = fit(np.delete(u, j, 1), np.delete(v, j, 1), response, "Ridge16")[
                0
            ][0]
            errors = residual.loc[m].dropna().values
            rows.append(
                {
                    "month": str(m),
                    "feature": k,
                    "rows": len(errors),
                    "mae_full": abs(errors - baseline).mean(),
                    "mae_without": abs(errors - dropped).mean(),
                }
            )
    pd.DataFrame(rows).to_csv(out / "ridge_removal.csv", index=False)


def fold_inventory(s: pd.DataFrame, out) -> None:
    keys = ["policy", "scenario", "month", "model"]
    tab = s.groupby(keys).agg(
        candidates=("candidates", "first"),
        retained=("retained", "first"),
        training_months=("training_months", "first"),
        cutoff=("cutoff", "first"),
        features=("feature", ",".join),
        selected=("selected", "sum"),
    )
    tab["retained_features"] = s[s.eligible].groupby(keys).feature.agg(",".join)
    tab["estimator"] = "Ridge 16"
    for model in tab.index.get_level_values("model").unique():
        if model in ("B6", "D1"):
            spec = "OLS"
        elif model in ("Lasso", "ElasticNet"):
            spec = model + " alpha=.002"
        elif model.startswith(("PLS", "Ridge")):
            spec = model
        else:
            continue
        tab.loc[tab.index.get_level_values("model") == model, "estimator"] = spec
    tab.to_csv(out / "fold_inventory.csv")
