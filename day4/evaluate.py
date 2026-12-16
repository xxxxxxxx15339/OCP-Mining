"""Paired forecast evaluation on complete client keys, using months as blocks."""

import numpy as np
import pandas as pd
from scipy.stats import norm

from audit_config import require
from day2_models import SCENARIOS
from day2_validation import blocks
from day3_models import HIST, TIMING
from day4.data import D3, chemistry, development
from day4.forward import REFERENCES, fit_path, matrix, registry

KEY = ["policy", "scenario", "month", "period", "client", "actual"]


def radius(loss):
    k = int(np.ceil(0.9 * (len(loss) + 1)))
    return float(np.sort(loss)[k - 1]) if len(loss) >= 9 and k <= len(loss) else np.nan


def intervals(g, models, posterior):
    lag = 1 if g.scenario.iloc[0] == "supplied" else SCENARIOS[g.scenario.iloc[0]][0]
    out = []
    errors = g[models].sub(g.actual, axis=0).abs()
    maxima = errors.groupby(g.month).max()
    for j, (m, s) in enumerate(g.groupby("month")):
        released = max(0, j - lag + 1)
        if released >= 9:
            q = np.sort(maxima.to_numpy()[:released], axis=0)[
                int(np.ceil(0.90 * (released + 1))) - 1
            ]
            cover = errors.loc[s.index].to_numpy() <= q
            for k, name in enumerate(models):
                out.append(
                    [
                        m,
                        name,
                        "empirical",
                        released,
                        s[name].mean(),
                        s.actual.mean(),
                        q[k],
                        cover[:, k].mean(),
                        cover[:, k].all(),
                        len(s),
                    ]
                )
        if posterior is not None:
            for r in posterior[
                (posterior.month == m) & posterior.posterior_sd.notna()
            ].itertuples():
                q0 = norm.ppf(0.95) * r.posterior_sd
                hit = abs(r.prediction - s.actual.mean()) <= q0
                out.append(
                    [
                        m,
                        r.model,
                        "Bayes_mean",
                        0,
                        r.prediction,
                        s.actual.mean(),
                        q0,
                        float(hit),
                        hit,
                        1,
                    ]
                )
    t = pd.DataFrame(
        out,
        columns=[
            "month",
            "model",
            "interval",
            "calibration_months",
            "mean_prediction",
            "mean_actual",
            "radius",
            "coverage",
            "whole_month_hit",
            "n",
        ],
    )
    t["width"] = 2 * t.radius
    t["lower"] = t.mean_prediction - t.radius
    t["upper"] = t.mean_prediction + t.radius
    return t


def paired_table(g, models, meta, summary, equal):
    loss = g[models].sub(g.actual, axis=0).abs()
    sums = loss.groupby(g.month).sum()
    n = g.groupby("month").size().to_numpy()
    rates = sums.to_numpy() / n[:, None]
    if equal:
        n = np.ones_like(n)
    mean = np.average(rates, axis=0, weights=n)
    idx = {k: i for i, k in enumerate(models)}
    best = min(HIST, key=lambda name: mean[idx[name]])
    bootstrap = {}
    for size in [2, 4, 6]:
        b = blocks(len(n), size)
        # Every resample uses the same calendar blocks for all participants.
        counts = np.array([np.bincount(v, minlength=len(n)) for v in b]) * n
        bootstrap[size] = counts @ rates / counts.sum(1)[:, None]
    rows = []
    for i, k in enumerate(models):
        comparable = [
            h for h in models if h != k and abs(mean[idx[h]] / mean[i] - 1) <= 0.01
        ]
        simple = min(
            comparable,
            key=lambda h: (summary.loc[h, "mean_complexity"], h not in REFERENCES, h),
            default=None,
        )
        refs = {
            "A1": "A1",
            "historical": best,
            "simple": simple,
            "parent": meta.loc[k, "parent"],
        }
        for label, ref in refs.items():
            if pd.isna(ref):
                continue
            j = idx[ref]
            delta = rates[:, j] - rates[:, i]
            half = np.average(delta.reshape(4, 6), axis=1, weights=n.reshape(4, 6))
            row = {
                "model": k,
                "comparison": label,
                "reference": ref,
                "gain": mean[j] - mean[i],
                "relative_gain": 1 - mean[i] / mean[j],
                "median_month_gain": np.median(delta),
                "wins": (delta > 1e-12).sum(),
                "losses": (delta < -1e-12).sum(),
                "ties": (abs(delta) <= 1e-12).sum(),
                "winning_halves": (half > 1e-12).sum(),
                "worst_half": half.min(),
                "best_half": half.max(),
            }
            for length, draws in bootstrap.items():
                row["low_" + str(length)], row["high_" + str(length)] = np.quantile(
                    draws[:, j] - draws[:, i], [0.025, 0.975]
                )
            rows.append(row)
    return pd.DataFrame(rows)


def score(g, models, equal):
    y = g.actual.to_numpy()
    w = (
        1 / g.groupby("month").month.transform("size").to_numpy()
        if equal
        else np.ones(len(y))
    )
    w /= w.sum()
    errors = g[models].to_numpy() - y[:, None]
    mse = w @ (errors**2)
    denom = w @ (y - w @ y) ** 2
    return pd.DataFrame(
        {
            "model": models,
            "mae": w @ abs(errors),
            "rmse": np.sqrt(mse),
            "bias": w @ errors,
            "r2": 1 - mse / denom if np.ptp(y) > 0 else np.nan,
            "n": len(g),
            "months": g.month.nunique(),
        }
    )


def run(out):
    y, b = development()
    meta = registry().set_index("model")
    meta.to_csv(out / "experiment_registry.csv")
    models = meta.index.tolist()
    traces = []
    params = []
    pred = []
    comparisons = []
    scores = []
    segments = []
    bands = []
    prior = pd.read_csv(D3 / "feature_selection_by_fold.csv")
    for policy in ["strict", "context"]:
        x = chemistry(policy)
        for scenario in TIMING:
            case = {"policy": policy, "scenario": scenario}
            a, trace, coef = fit_path(y, x, scenario, policy)
            traces.append(trace)
            params.append(coef)
            old = b[(b.policy == policy) & (b.scenario == scenario)][KEY + REFERENCES]
            g = old.merge(
                a.pivot(index="month", columns="model", values="prediction"),
                left_on="month",
                right_index=True,
                how="left",
                validate="many_to_one",
            )
            require(
                len(g) == 189
                and not g.duplicated(["month", "client"]).any()
                and np.isfinite(g[models]).all().all(),
                "unaligned",
            )
            np.testing.assert_allclose(g.A1, g.Fixed_E0, rtol=0, atol=1e-12)
            np.testing.assert_allclose(g.A3, g.Fixed_E1, rtol=0, atol=1e-12)
            pred.append(g[KEY + models])
            bands.append(intervals(g, models, a).assign(**case))
            archive = prior[
                (prior.policy == policy)
                & (prior.scenario == scenario)
                & prior.model.isin(REFERENCES)
            ]
            f = pd.concat(
                [trace, archive.assign(complexity=archive.retained)], ignore_index=True
            )
            support = f.groupby("model").agg(
                min_train=("training_months", "min"),
                max_train=("training_months", "max"),
                min_retained=("retained", "min"),
                max_retained=("retained", "max"),
                mean_complexity=("complexity", "mean"),
            )
            for equal in [False, True]:
                detail = {**case, "weighting": "month" if equal else "client_month"}
                p = paired_table(g, models, meta, support, equal).assign(**detail)
                comparisons.append(p)
                primary = p[p.comparison == "A1"][
                    ["model", "gain", "relative_gain", "wins", "losses", "ties"]
                ]
                scores.append(
                    score(g, models, equal)
                    .join(support, on="model")
                    .merge(primary, on="model")
                    .assign(**detail)
                )
                for dim in ["client", "period"]:
                    for group, z in g.groupby(dim):
                        segments.append(
                            score(z, models, equal).assign(
                                dimension=dim, group=group, **detail
                            )
                        )
    f = pd.concat(pred, ignore_index=True)
    logs = pd.concat(traces, ignore_index=True)
    beta = pd.concat(params, ignore_index=True)
    pairs = pd.concat(comparisons, ignore_index=True)
    all_scores = pd.concat(scores, ignore_index=True)
    # Retrospective supplied-profile association stays in its own product.
    profile, _plog, _ = fit_path(
        y, chemistry("strict"), "supplied", "strict", [matrix()[0]], profile=True
    )
    profile = profile.rename(columns={"prediction": "Profile_core"}).assign(
        client="monthly_mean"
    )
    profile["actual"] = [y.loc[m].mean() for m in profile.month]
    profile.to_csv(out / "profile_association.csv", index=False)
    bands.append(
        intervals(profile, ["Profile_core"], None).assign(
            policy="strict", scenario="supplied"
        )
    )
    uncertainty = pd.concat(bands, ignore_index=True)
    uncertainty["hits"] = uncertainty.coverage * uncertainty.n
    summary = (
        uncertainty.groupby(["policy", "scenario", "model", "interval"])
        .agg(
            width=("width", "mean"),
            n=("n", "sum"),
            hits=("hits", "sum"),
            months=("month", "size"),
            whole_month_coverage=("whole_month_hit", "mean"),
        )
        .reset_index()
    )
    summary["coverage"] = summary.hits / summary.n
    for name, tab in [
        ("forward_predictions", f),
        ("hyperparameter_selection_by_fold", logs),
        ("coefficients_by_fold", beta),
        ("forward_model_scores", all_scores),
        ("paired_model_comparisons", pairs),
        ("feature_ablation_results", pairs[pairs.comparison == "parent"]),
        ("segment_scores", pd.concat(segments)),
        ("prediction_uncertainty", uncertainty),
        ("interval_coverage", summary),
    ]:
        tab.to_csv(out / (name + ".csv"), index=False, float_format="%.15g")
    return f, logs, beta, pairs, all_scores, profile
