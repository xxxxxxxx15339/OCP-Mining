"""Predictor evidence does not define contract requirements."""

import numpy as np
import pandas as pd

from day2_features import CORE
from day3_analysis import CARB, MG
from day4.data import D3
from day4.features import SINGLE, mapping


def assessment(out, diag, coeff, pairs):
    reg = mapping()
    coef = coeff.copy()
    coef["active"] = coef.coefficient.abs() > 1e-12
    coef["positive"] = coef.coefficient > 1e-12
    coef["absolute_direction"] = coef.direction_1.abs()
    summary = (
        coef.groupby(["policy", "scenario", "model", "feature"])
        .agg(
            retained=("month", "size"),
            nonzero=("active", "sum"),
            positive=("positive", "sum"),
            coefficient=("coefficient", "mean"),
            coefficient_sd=("coefficient", "std"),
            direction_mean=("direction_1", "mean"),
            direction_sd=("direction_1", "std"),
            mean_abs_direction=("absolute_direction", "mean"),
        )
        .reset_index()
    )
    summary["retention_rate"] = summary.retained / 24
    summary["selection_rate"] = summary.nonzero / 24
    summary["feature_label"] = summary.feature.map(reg.canonical_name).fillna(
        summary.feature
    )
    summary.to_csv(out / "feature_stability.csv", index=False)
    d3 = pd.read_csv(D3 / "chemical_feature_stability.csv").set_index(
        ["policy", "alias"]
    )
    extra = {
        CARB: "Fixed_E2",
        MG: "Fixed_E3",
        **{k: "Fixed_add_" + k[5:] for k in SINGLE},
    }
    rows = []
    for rec in diag.to_dict(orient="records"):
        k, policy = rec["feature"], rec["policy"]
        core = k in CORE
        model = extra.get(k, "Fixed_E0" if core else None)
        sub = summary[(summary.policy == policy) & (summary.feature == k)]
        g = pairs[
            (pairs.model == model)
            & (pairs.policy == policy)
            & (pairs.comparison == "A1")
            & (pairs.weighting == "client_month")
        ]
        gains = {} if core else dict(zip(g.scenario, g.gain, strict=True))
        old = d3.loc[policy, k]
        coefficient = sub[sub.model == model]
        importances = sub[sub.model.str.startswith("PLS")].mean_abs_direction
        if core:
            status = "ACCEPTED FOR PREDICTION"
        elif not gains:
            status = "BLOCKED BY MISSING INFORMATION"
        elif max(gains.values()) <= 0:
            status = "NOT SUPPORTED BY VALIDATION"
        else:
            status = "EXPLORATORY"
        rows.append(
            {
                **rec,
                "assay_column": reg.loc[k, "source_column"],
                "prediction_availability": "conditional only" if model else "blocked",
                "incremental_model": model if not core else "reference",
                "coefficient_model": model,
                "positive_folds": coefficient.positive.sum() if model else None,
                "coefficient_folds": coefficient.retained.sum() if model else None,
                "between_scenario_mean_sd": coefficient.coefficient.std(),
                "mean_abs_first_pls_weight": importances.mean(),
                "pls_groups": ",".join(
                    sorted(sub[sub.model.str.startswith("PLS")].model.unique())
                ),
                "max_pair_abs_r_with_derived": old.max_abs_other_r,
                "marginal_block_low": old.block4_low,
                "marginal_block_high": old.block4_high,
                "verified_recipe": False,
                "client_relevance": "UNKNOWN, preserve independently",
                "evidence_status": status,
                **{"gain_" + s: v for s, v in gains.items()},
            }
        )
    pd.DataFrame(rows).to_csv(out / "chemical_feature_assessment.csv", index=False)
    # Component orientation is arbitrary, use absolute cosine on the common named axes.
    stable = []
    for key, g in coef[coef.direction_1.notna()].groupby(
        ["policy", "scenario", "model"]
    ):
        mat = (
            g.pivot(index="month", columns="feature", values="direction_1")
            .fillna(0)
            .sort_index()
        )
        cosine = np.abs((mat.to_numpy()[1:] * mat.to_numpy()[:-1]).sum(1))
        stable.append([*key, len(mat), np.min(cosine), np.median(cosine)])
    pd.DataFrame(
        stable,
        columns=[
            "policy",
            "scenario",
            "model",
            "origins",
            "min_adjacent_cosine",
            "median_adjacent_cosine",
        ],
    ).to_csv(out / "component_stability.csv", index=False)
