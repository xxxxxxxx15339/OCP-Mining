"""Two pinned raw-scale research equations and a separate gated decision interface."""

import json

import numpy as np

from audit_config import HERE, digest, require
from day2_features import CORE
from day4 import inverse
from day4.data import chemistry
from day4.evaluate import radius
from day4.requirements import costs, quality, readiness, target_bounds
from day4.service import BLOCKED, RAW, load_specification
from day4.service import predict as affine_predict
from day5.domain import geometry
from day5.models import DATES, inputs

OUT = HERE / "reports/day5"
PIN = HERE / "day5_freeze.json"
MODEL = "frozen_profile_model.json"
REFERENCE = "B2"
LEADER = "PCR_G9"


def snapshot(name, fit, pred, scores):
    fields = fit["features"]
    x = chemistry("strict")
    require(
        fields[:3] == CORE and not fit["conditional"] and not fit["offset_model"],
        "review non-affine export",
    )
    coeff = np.array(fit["coef"])
    stats = fit["preprocessing"]
    beta = coeff / [stats[k][2] for k in fields]
    intercept = float(fit["intercept"] - beta @ [stats[k][1] for k in fields])
    errors = (
        pred[(pred.policy == "strict") & (pred.model == name)]
        .sort_values("month")
        .error.abs()
        .to_numpy()
    )
    rows = scores[scores.model == name]
    return {
        **geometry(x, fields),
        "model": name,
        "parameter": fit["parameter"],
        "preprocessing": stats,
        "train_end": fit["train_end"],
        "months": list(DATES.astype(str)),
        "client_observations": fit["training_client_count"],
        "beta": beta.tolist(),
        "intercept": intercept,
        "G9_choice": fit["G9_choice"],
        "G9_mae": fit["G9_mae"],
        "inner_mae": fit["inner_mae"],
        "radius": {"Profile_core": radius(errors)},
        "development": rows.set_index("policy")[
            ["mae", "rmse", "bias", "r2", "median_ae"]
        ].to_dict("index"),
    }


def freeze(fitted, pred, scores, selected, leader, hashes, coverage):
    require(
        selected == REFERENCE and leader == LEADER,
        "model decision changed, review deployment and protocol",
    )
    models = {k: snapshot(k, fitted[k], pred, scores) for k in (selected, leader)}
    original = load_specification()["models"]["supplied"]
    for k in ["beta", "intercept", "support"]:
        np.testing.assert_allclose(models[selected][k], original[k], rtol=0, atol=1e-12)
    for d in models.values():
        d["predictor_months_present"] = int(
            (coverage[d["features"]] > 0).all(axis=1).sum()
        )
    return {
        "version": "D5.1",
        "reference": selected,
        "exploratory_only": leader,
        "axis": "Axe01",
        "basis": RAW,
        "target": "equal mean of available verified client Cs ratios, contemporaneous",
        "input_use": "original numerical means, no conversion or causal interpretation",
        "support": "require complete fields, training ranges, standardized hull and max training leave-one-out nearest distance, tolerance 1e-9",
        "interval": "90% higher absolute error rank ceil(.9*(n+1)) over all 24 strict rolling predictions",
        "fixed_training_mean": float(inputs("strict")[1].mean()),
        "B2": "count-weighted Ridge 16 after weighted population scaling, unpenalized intercept",
        "PCR_G9": "equal-month PCR expressed in raw coordinates, training-selected extra, exploratory snapshot only",
        "metrics": [
            "mae",
            "rmse",
            "bias",
            "median_ae",
            "r2",
            "paired gains",
            "wins/losses/ties",
            "domain coverage",
            "interval hits/width",
        ],
        "predictor_calendar_complete": bool(
            coverage.core_present.all() and len(coverage) == 11
        ),
        "approved_for_interventions": False,
        "reserved_authorization": False,
        "provenance": hashes,
        "models": models,
    }


def load_model():
    pin = json.loads(PIN.read_text())
    require(digest(OUT / MODEL) == pin["profile_sha256"], "profile hash mismatch")
    return json.loads((OUT / MODEL).read_text())


def predict(profile, *, basis, model="B2", intent="association"):
    spec = load_model()
    require(
        model in spec["models"] and isinstance(profile, dict),
        "unknown model or profile",
    )
    d = spec["models"][model]
    # Reuse the exact Day 4 raw input, marginal, joint and distance guards.
    result = affine_predict(
        profile,
        basis=basis,
        intent=intent,
        spec={"version": spec["version"], "models": {"supplied": d}},
    )
    result.update(
        model=model,
        scope="observational monthly association",
        eligible_for_ranking=False,
    )
    if model == spec["exploratory_only"]:
        result["warnings"].append(
            "Exploratory adaptive PCR snapshot with a provisional historical join"
        )
    return result


def review(
    profile,
    *,
    basis,
    client,
    period,
    rules,
    records,
    routes,
    components,
    currency,
    quantity_basis,
    target,
    evidence,
):
    """Audit a single historical observation. Never substitute candidate costs or rank materials."""
    # The same measurements supply both interfaces. No silent conversion to client units.
    raw = {
        k: val[0]
        for k, val in profile.items()
        if isinstance(val, (list, tuple))
        and len(val) == 3
        and val[1] == "raw"
        and val[2] == basis
    }
    prediction = predict(raw, basis=basis)
    checks = quality(profile, rules, client, period)
    warnings = []
    try:
        target_bounds(target)
    except (TypeError, ValueError) as error:
        warnings.append(str(error))
    try:
        costs(records, routes, components, client, period, currency, quantity_basis)
        cost_status = "VALID FOR SUBMITTED SCOPE"
    except (TypeError, ValueError) as error:
        warnings.append(str(error))
        cost_status = BLOCKED
    gate = readiness(evidence)
    return {
        "status": gate["status"],
        "forward": prediction,
        "quality": checks,
        "cost_status": cost_status,
        "objective": None,
        "missing": gate["missing"],
        "warnings": warnings + gate["warnings"],
        "eligible_for_ranking": False,
    }


def synthetic_review(case):
    """Only the existing artificial response is suitable for this solver."""
    result = inverse.solve(case)
    if result["status"] == inverse.FEASIBLE:
        proof = inverse.verify(case, result["shares"], result["objective"])
        require(
            proof["valid"] and proof["forward"] == result["forward"],
            "independent verification failed",
        )
        result["checked_again"] = True
    return result
