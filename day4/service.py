"""Serializable affine estimators and strictly separate raw-scale research interfaces."""

import json
import math
from numbers import Real

import numpy as np
import pandas as pd
from scipy.spatial import ConvexHull, distance

from audit_config import HERE, digest, require
from day2_features import CORE
from day2_models import SCENARIOS
from day2_validation import metrics
from day3_models import TIMING
from day4.data import chemistry, development
from day4.evaluate import radius
from day4.forward import estimate, preprocess

RAW = "Axe01 Sheet_02 raw monthly assay means"
BLOCKED = "BLOCKED BY DATA"
OUTSIDE = "OUTSIDE VALIDATED MODEL DOMAIN"
SPEC = HERE / "reports/day4/frozen_model_specification.json"


def load_specification():
    pin = json.loads((HERE / "day4_freeze.json").read_text())
    require(digest(SPEC) == pin["model_sha256"], "unregistered coefficients")
    return json.loads(SPEC.read_text())


def number(value):
    return (
        isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
    )


def fitted(x, y, c, lag, scenario):
    # Deployment snapshot after the last development label permitted at the boundary.
    months = x.index[c : len(x) - lag + 1]
    design = x.shift(c).loc[months, CORE].to_numpy()
    response = y.loc[months]
    w = response.count(axis=1).to_numpy(dtype=float)
    z, _, stats = preprocess(design, design[-1], CORE, w)
    require(list(stats) == CORE, "core unavailable")
    fit = estimate("Fixed", 16, z, z[-1], response.mean(axis=1).to_numpy(), w)
    mu = np.array([stats[k][1] for k in CORE])
    sd = np.array([stats[k][2] for k in CORE])
    beta = fit["coef"] / sd
    return {
        "scenario": scenario,
        "features": CORE,
        "preprocessing": stats,
        "alpha": 16,
        "months": list(map(str, months)),
        "cutoff": str(months[-1]),
        "rows": int(sum(w)),
        "intercept": float(fit["intercept"] - mu @ beta),
        "beta": beta.tolist(),
        "support": design.tolist(),
        "minimum": design.min(0).tolist(),
        "maximum": design.max(0).tolist(),
    }


def select_reference(pairs):
    test = pairs[pairs.comparison == "A1"]
    eligible = []
    for name, g in test.groupby("model"):
        strict = g[(g.policy == "strict") & (g.weighting == "client_month")]
        if (
            len(g) == 12
            and (g.gain > 1e-12).all()
            and (strict.winning_halves >= 3).all()
            and strict.loc[strict.scenario == "L1-C1", "low_4"].item() > 0
        ):
            eligible.append(name)
    require(not eligible, f"new eligible models require documented review {eligible}")
    return "A1"


def freeze(out, pred, pairs, scores, profile, hashes):
    y, _ = development()
    x = chemistry("strict")
    spec = {
        "version": "D4.1",
        "axis": "Axe01",
        "basis": RAW,
        "approved_for_interventions": False,
        "historical": select_reference(pairs),
        "history_only": {
            "model": "B5",
            "alpha": 0.5,
            "adjust": True,
            "start": "2019-01",
            "missing": "explicit null, retain calendar spacing",
        },
        "evaluation": "strict 2022-01 to 2023-12 chronological refits, no intervention evidence",
        "domain": "original scale, training hull and max training leave-one-out nearest distance",
        "training": "verified development panel, 2019–2023; strict assays 2021–2023",
        "assumption": "conditional on release, shared proxy, unknown physical units",
        "calibration": "nominal 90%, released max absolute client error per date or absolute monthly mean error for supplied, order ceil(.9*(n+1))",
        "hashes": hashes,
        "models": {},
    }
    for scenario in TIMING:
        lag, c = SCENARIOS[scenario]
        d = fitted(x, y, c, lag, scenario)
        g = pred[
            (pred.policy == "strict")
            & (pred.scenario == scenario)
            & (pred.month <= d["cutoff"])
        ]
        d["source_month"] = str(x.index[-c])
        d["label_delay"] = lag
        d["chemistry_delay"] = c
        d["radius"] = {
            k: radius((g.actual - g[k]).abs().groupby(g.month).max())
            for k in ["A1", "B5"]
        }
        d["metrics"] = scores[
            (scores.policy == "strict")
            & (scores.scenario == scenario)
            & scores.model.isin(["A1", "B5"])
        ].to_dict("records")
        spec["models"][scenario] = d
    d = fitted(x, y, 0, 1, "supplied")
    d["radius"] = {
        "Profile_core": radius((profile.actual - profile.Profile_core).abs())
    }
    d["metrics"] = metrics(profile.actual, profile.Profile_core, profile.month)
    spec["models"]["supplied"] = d
    (out / SPEC.name).write_text(
        json.dumps(
            spec, indent=2, sort_keys=True, allow_nan=False, default=lambda z: z.item()
        )
        + "\n"
    )
    return spec


def support(model, values):
    x = np.asarray(model["support"], float)
    mu = x.mean(axis=0)
    sd = x.std(axis=0)
    z = (x - mu) / sd
    point = (values - mu) / sd
    hull = ConvexHull(z).equations
    gap = float((hull[:, :-1] @ point + hull[:, -1]).max())
    nearest = float(distance.cdist(point[None, :], z).min())
    nn = distance.cdist(z, z)
    np.fill_diagonal(nn, np.inf)
    limit = float(nn.min(axis=1).max())
    outside = [
        f
        for f, a, b, v in zip(
            model["features"], model["minimum"], model["maximum"], values, strict=True
        )
        if not a <= v <= b
    ]
    return {
        "outside_ranges": outside,
        "inside_hull": gap <= 1e-9,
        "nearest_standardized": nearest,
        "largest_loo_distance": limit,
        "supported": not outside and gap <= 1e-9 and nearest <= limit + 1e-9,
    }


def predict(
    profile,
    *,
    basis,
    scenario="supplied",
    source_month=None,
    intent="association",
    spec=None,
):
    """No industrial unit conversion, overrides of domain checks or inverse ranking."""
    if spec is None:
        spec = load_specification()
    require(scenario in spec["models"], "unsupported timing")
    d = spec["models"][scenario]
    key = "Profile_core" if scenario == "supplied" else "A1"
    result = {
        "model": key,
        "version": spec["version"],
        "features": d["features"],
        "prediction": None,
        "uncertainty": None,
        "support_status": BLOCKED,
        "warnings": [],
        "diagnostics": {},
    }
    missing = [k for k in d["features"] if not number(profile.get(k))]
    if missing:
        result["warnings"].append("missing or invalid: " + ",".join(missing))
    if basis != RAW:
        result["warnings"].append("unsupported unit or basis")
    if intent != ("association" if scenario == "supplied" else "forecast"):
        result["warnings"].append("unverified usage")
    if scenario != "supplied" and source_month != d["source_month"]:
        result["warnings"].append("incorrect source vintage")
    if result["warnings"]:
        return result
    values = np.array([profile[k] for k in d["features"]], dtype=float)
    check = support(d, values)
    result["diagnostics"] = check
    if not check["supported"]:
        result.update(support_status=OUTSIDE, warnings=["outside empirical support"])
        return result
    p = float(d["intercept"] + values @ d["beta"])
    r = d["radius"][key]
    result.update(
        prediction=p,
        uncertainty=[p - r, p + r],
        support_status="WITHIN EMPIRICAL SUPPORT",
        warnings=[
            "raw scale only, conditional timing, no validated intervention response",
            "empirical interval, no coverage guarantee",
        ],
    )
    return result


def historical(history, *, client, scenario, origin, spec=None):
    """Frozen B5 snapshot with one complete calendar of released client observations, gaps explicit."""
    if spec is None:
        spec = load_specification()
    require(
        scenario in TIMING and client in [f"Client{i:02}_Axe01" for i in range(1, 9)],
        "invalid context",
    )
    d = spec["models"][scenario]
    cutoff = pd.Period(origin, freq="M") - d["label_delay"]
    require(str(cutoff) == d["cutoff"], "origin outside frozen deployment window")
    expected = pd.period_range("2019-01", cutoff, freq="M")
    require(
        set(history) == set(map(str, expected)), "missing or unreleased calendar slots"
    )
    values = [history[str(m)] for m in expected]
    require(
        all(v is None or (number(v) and v > 0) for v in values)
        and any(v is not None for v in values),
        "invalid history",
    )
    p = float(
        pd.Series(values, dtype=float).ewm(alpha=0.5, adjust=True).mean().iloc[-1]
    )
    r = d["radius"]["B5"]
    return {
        "model": "B5",
        "client": client,
        "prediction": p,
        "uncertainty": [p - r, p + r],
        "features": ["released Cs"],
        "support_status": "CONDITIONAL FORECAST",
        "warnings": ["publication and revisions unverified", "no composition ranking"],
    }


def rolling_support(out):
    """Audit abstention using only each origin's fitting profiles. Keep all rows for MAE."""
    x = chemistry("strict")[CORE]
    rows = []
    for scenario in [*TIMING, "supplied"]:
        lag, c = (1, 0) if scenario == "supplied" else SCENARIOS[scenario]
        for i in range(12, len(x)):
            train = x.iloc[: i - lag + 1 - c].to_numpy()
            point = x.iloc[i - c].to_numpy()
            model = {
                "features": CORE,
                "support": train,
                "minimum": train.min(0),
                "maximum": train.max(0),
            }
            d = support(model, point)
            d["outside_ranges"] = ",".join(d["outside_ranges"])
            rows.append(
                dict(
                    scenario=scenario,
                    month=str(x.index[i]),
                    training_months=len(train),
                    **d,
                )
            )
    pd.DataFrame(rows).to_csv(out / "rolling_support.csv", index=False)
