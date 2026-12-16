"""All comparisons use common, equal-weight target months."""

import numpy as np
import pandas as pd
from scipy.stats import norm

from audit_config import require
from day2_validation import blocks, metrics
from day4.evaluate import radius
from day4.service import SPEC
from day5.models import DATES, REFS, registry


def measures(a, p):
    s = metrics(a, p, np.arange(len(p)))
    return {**s, "median_ae": float(np.median(np.abs(np.asarray(a) - np.asarray(p))))}


def paired(frame, plans):
    losses = frame.pivot(index="month", columns="model", values="error").abs()
    require(
        list(losses.index) == list(DATES[12:].astype(str))
        and set(losses) == set(plans.index)
        and np.isfinite(losses).all().all()
        and frame.groupby("month").actual.nunique().eq(1).all(),
        "scoring keys differ",
    )
    draws = {}
    for l in (2, 4, 6):
        w = np.array([np.bincount(b, minlength=24) for b in blocks(24, l)]) / 24
        draws[l] = pd.DataFrame(w @ losses.to_numpy(), columns=losses.columns)
    rows = []
    for name in losses:
        for comparison, ref in [
            ("core", "B2"),
            ("mean", "B0"),
            ("parent", plans.loc[name, "parent"]),
        ]:
            if not ref:
                continue
            d = (losses[ref] - losses[name]).to_numpy()
            row = {
                "model": name,
                "comparison": comparison,
                "reference": ref,
                "gain": d.mean(),
                "relative_gain": d.mean() / losses[ref].mean(),
                "median_gain": np.median(d),
                "wins": sum(d > 1e-12),
                "losses": sum(d < -1e-12),
                "ties": sum(abs(d) <= 1e-12),
                "winning_halves": sum(d.reshape(4, 6).mean(axis=1) > 1e-12),
            }
            for l, q in draws.items():
                row[f"low_{l}"], row[f"high_{l}"] = np.quantile(
                    q[ref] - q[name], [0.025, 0.975]
                )
            rows.append(row)
    return pd.DataFrame(rows)


def evaluate(pred, trace):
    plans = registry().set_index("model")
    comps = []
    stats = []
    periods = []
    for policy, f in pred.groupby("policy"):
        c = paired(f, plans).assign(policy=policy)
        comps.append(c)
        for model, g in f.groupby("model"):
            info = plans.loc[model]
            t = trace[(trace.policy == policy) & (trace.model == model)]
            row = {
                "policy": policy,
                "model": model,
                "algorithm": info.algorithm,
                "group": info.group,
                "weight": info.weight,
                "min_train": t.train_months.min(),
                "max_train": t.train_months.max(),
                "min_features": t.retained.min(),
                "max_features": t.retained.max(),
                "mean_complexity": t.complexity.mean(),
                "fallbacks": t.fallback.sum(),
                "parameters": " | ".join(sorted(t.parameter.unique())),
                **measures(g.actual, g.prediction),
            }
            for label in ["core", "mean"]:
                r = c[(c.model == model) & (c.comparison == label)].iloc[0]
                for k in (
                    "gain",
                    "relative_gain",
                    "wins",
                    "losses",
                    "ties",
                    "winning_halves",
                    "low_4",
                    "high_4",
                ):
                    row[k + "_vs_" + label] = r[k]
            stats.append(row)
            for period, h in g.groupby("period"):
                periods.append(
                    dict(
                        policy=policy,
                        model=model,
                        period=period,
                        **measures(h.actual, h.prediction),
                    )
                )
    scores = pd.DataFrame(stats).sort_values(["policy", "mae", "model"])
    return scores, pd.concat(comps, ignore_index=True), pd.DataFrame(periods)


def decide(scores):
    strict = scores[scores.policy == "strict"].set_index("model")
    context = scores[scores.policy == "context"].set_index("model")
    require(set(context.index) == set(strict.index), "policy model sets differ")
    context = context.loc[strict.index]
    mask = pd.Series(~strict.index.isin(REFS), index=strict.index)
    for ref in ["core", "mean"]:
        mask = (
            mask
            & (strict["relative_gain_vs_" + ref] >= 0.05)
            & (strict["winning_halves_vs_" + ref] >= 3)
            & (strict["low_4_vs_" + ref] > 0)
            & (context["gain_vs_" + ref] > 0)
        )
    eligible = strict[mask].sort_values(["mae", "mean_complexity", "model"])
    return (eligible.index[0] if len(eligible) else "B2"), eligible.index.tolist()


def intervals(pred):
    records = []
    for (policy, model), g in pred.groupby(["policy", "model"]):
        g = g.sort_values("month")
        errors = g.error.abs().to_numpy()
        for i, r in enumerate(g.itertuples()):
            b = i // 2
            samples = errors[: 2 * b].reshape(b, 2).max(axis=1)
            for label, amount, size, q in [
                ("empirical", i, i, radius(errors[:i])),
                ("paired_month_max", 2 * b, b, radius(samples)),
                ("Bayes_normal", 0, 0, norm.ppf(0.95) * r.posterior_sd),
            ]:
                if label == "Bayes_normal" and not np.isfinite(q):
                    continue
                ready = np.isfinite(q)
                records.append(
                    {
                        "policy": policy,
                        "model": model,
                        "month": r.month,
                        "period": r.period,
                        "method": label,
                        "nominal": 0.9,
                        "calibration_months": amount,
                        "calibration_units": size,
                        "available": ready,
                        "actual": r.actual,
                        "prediction": r.prediction,
                        "lower": r.prediction - q,
                        "upper": r.prediction + q,
                        "width": 2 * q,
                        "hit": float(abs(r.error) <= q) if ready else np.nan,
                        "block_end_hit": float(max(errors[i - 1 : i + 1]) <= q)
                        if label == "paired_month_max" and i % 2 and ready
                        else np.nan,
                    }
                )
    table = pd.DataFrame(records)

    def summarize(t):
        return (
            t.groupby(["policy", "model", "method", "period"])
            .agg(
                predictions=("month", "size"),
                intervals=("hit", "count"),
                coverage=("hit", "mean"),
                mean_width=("width", "mean"),
                min_calibration=("calibrated", "min"),
                max_calibration=("calibrated", "max"),
                completed_blocks=("block_end_hit", "count"),
                joint_coverage=("block_end_hit", "mean"),
            )
            .reset_index()
        )

    table["calibrated"] = table.calibration_units.where(table.available)
    return table.drop(columns="calibrated"), pd.concat(
        [summarize(table), summarize(table.assign(period="all"))], ignore_index=True
    )


def timing(pred):
    """Compare on monthly means only. Check the archived target rather than duplicating client exposures."""
    old = pd.read_csv(SPEC.parent / "forward_predictions.csv")
    require(old.month.max() < "2024-01", "development only")
    rows = []
    lookup = {
        "B2": "A1",
        "Fixed_G2": "Fixed_E2",
        "Fixed_G3": "Fixed_E3",
        "Fixed_G5": "Fixed_add_Q",
        "Fixed_G6": "Fixed_add_R",
    }
    for policy, f in pred.groupby("policy"):
        a = f[f.model == "B2"].set_index("month").actual.sort_index()
        for scenario, t in old[old.policy == policy].groupby("scenario"):
            y = t.groupby("month").actual.mean()
            require(a.index.equals(y.index), "unaligned dates")
            np.testing.assert_allclose(a, y, atol=1e-12, rtol=0)
            for model, k in lookup.items():
                p = f[f.model == model].set_index("month").prediction.sort_index()
                require(p.index.equals(a.index), "unaligned predictions")
                lag = t.groupby("month")[k].mean()
                rows.append(
                    {
                        "policy": policy,
                        "scenario": scenario,
                        "day4_model": k,
                        "day5_model": model,
                        "months": len(a),
                        "historical_monthly_mae": (lag - a).abs().mean(),
                        "supplied_monthly_mae": (p - a).abs().mean(),
                    }
                )
    table = pd.DataFrame(rows)
    for k in ["historical", "supplied"]:
        v = table[k + "_monthly_mae"]
        table[k + "_gain_vs_core"] = (
            v.where(table.day5_model == "B2")
            .groupby([table.policy, table.scenario])
            .transform("first")
            - v
        )
    return table


def stability(coef):
    g = coef.assign(
        active=coef.standardized_slope.abs() > 1e-12,
        positive=coef.standardized_slope > 1e-12,
    )
    return (
        g.groupby(["policy", "model", "feature"])
        .agg(
            retained=("month", "size"),
            active=("active", "sum"),
            positive=("positive", "sum"),
            mean_slope=("standardized_slope", "mean"),
            sd_slope=("standardized_slope", "std"),
            min_slope=("standardized_slope", "min"),
            max_slope=("standardized_slope", "max"),
        )
        .reset_index()
    )
