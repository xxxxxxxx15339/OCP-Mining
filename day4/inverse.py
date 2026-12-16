"""Isolated, dimensionless synthetic benchmark. Never accepts an industrial forward model."""

import json
from dataclasses import asdict
from itertools import product

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from audit_config import require
from day4.requirements import Cost, Rule, costs, quality, target_bounds
from day4.service import BLOCKED, OUTSIDE, number

SCOPE = "SYNTHETIC_DIMENSIONLESS"
FEASIBLE = "CONDITIONALLY FEASIBLE"
INFEASIBLE = "INFEASIBLE"
ROUTES = ["A", "B", "C"]
PROPS = ["u", "v"]
ZERO = "2000-01"
EPS = 1e-8


def example(bound=0.6, scale=0.0):
    return {
        "scope": SCOPE,
        "client": "artificial",
        "period": ZERO,
        "profiles": [[0, 0], [1, 0], [0, 1]],
        "available": [1, 1, 1],
        "capacity": 0.9,
        "rules": [
            asdict(
                Rule(
                    "artificial",
                    k,
                    lo,
                    hi,
                    "1",
                    "test",
                    "hard",
                    ZERO,
                    ZERO,
                    "artificial benchmark",
                    "VERIFIED",
                )
            )
            for k, lo, hi in [("u", 0.2, 0.8), ("v", 0.1, 0.7)]
        ],
        "costs": [
            asdict(
                Cost(
                    key,
                    "source",
                    amount,
                    "artificial",
                    "unit share",
                    "artificial",
                    ZERO,
                    ZERO,
                    "artificial benchmark",
                    "VERIFIED",
                )
            )
            for key, amount in zip(ROUTES, [1, 3, 4], strict=True)
        ],
        "target": {"mode": "maximum", "maximum": bound},
        "uncertainty": {
            "material": [[0.01 * scale] * 2 for _ in ROUTES],
            "measurement": [0.005 * scale] * 2,
            "transformation": [0.005 * scale] * 2,
            "model": 0.01 * scale,
            "economic": [0.05 * scale] * 3,
        },
    }


def check(data):
    require(
        data["scope"] == SCOPE and data["client"] == "artificial",
        "benchmark scope only",
    )
    rules = [Rule(**entry) for entry in data["rules"]]
    require(
        {r.property for r in rules if r.hardness == "hard"} == set(PROPS),
        "missing hard quality rule",
    )
    require(
        quality(
            {p: (0, "1", "test") for p in PROPS}, rules, data["client"], data["period"]
        )["status"]
        != BLOCKED,
        "incomplete quality evidence",
    )
    cost = costs(
        [Cost(**entry) for entry in data["costs"]],
        ROUTES,
        ["source"],
        data["client"],
        data["period"],
        "artificial",
        "unit share",
    )
    target_bounds(data["target"])
    u = data["uncertainty"]
    for value, shape in [
        (data["profiles"], (3, 2)),
        (data["available"], (3,)),
        (data["capacity"], ()),
        (u["material"], (3, 2)),
        (u["measurement"], (2,)),
        (u["transformation"], (2,)),
        (u["economic"], (3,)),
        (u["model"], ()),
    ]:
        a = np.asarray(value)
        require(
            a.shape == shape
            and a.dtype.kind in "iuf"
            and np.isfinite(a).all()
            and (a >= 0).all(),
            "invalid benchmark array",
        )
    return rules, np.array(cost, dtype=float)


def synthetic_forward(q, radius, model_error):
    u, v = q
    value = 1 - 0.5 * u - v
    width = 0.5 * radius[0] + radius[1] + model_error
    return {
        "model": "synthetic affine",
        "prediction": float(value),
        "interval": [float(value - width), float(value + width)],
        "features": PROPS,
        "assumption": SCOPE,
    }


def verify(data, x, objective=None):
    """Re-evaluate uncertain feasibility via explicit corners, independently of LP assembly."""
    rules, price = check(data)
    x = np.asarray(x, dtype=float)
    require(x.shape == (3,) and np.isfinite(x).all(), "invalid weights")
    unc = data["uncertainty"]
    q = x @ data["profiles"]
    r = x @ unc["material"] + unc["measurement"] + unc["transformation"]
    lo, hi = target_bounds(data["target"])
    issues = []
    if (
        abs(sum(x) - 1) > EPS
        or min(x) < -EPS
        or (x > np.array(data["available"]) + EPS).any()
    ):
        issues.append("shares")
    if sum(x[1:]) > data["capacity"] + EPS:
        issues.append("capacity")
    details = []
    for sign in product([-1, 1], repeat=2):
        point = q + np.array(sign) * r
        u, v = point
        if min(point) < -EPS or max(point) > 1 + EPS or 2 * u + v > 1.4 + EPS:
            issues.append("domain")
        result = quality(
            {k: (float(z), "1", "test") for k, z in zip(PROPS, point, strict=True)},
            rules,
            data["client"],
            data["period"],
        )
        details.append(result)
        if result["status"] not in ["COMPLIANT", "SOFT DEVIATIONS"]:
            issues.append("quality")
        for error in [-unc["model"], unc["model"]]:
            value = 1 - u / 2 - v + error
            if (lo is not None and value < lo - EPS) or value > hi + EPS:
                issues.append("response")
    nominal = float(sum(w * c for w, c in zip(x, price, strict=True)))
    worst = nominal + sum(float(w * d) for w, d in zip(x, unc["economic"], strict=True))
    if objective is not None and (
        not number(objective) or abs(worst - objective) > EPS
    ):
        issues.append("objective")
    return {
        "valid": not issues,
        "violations": sorted(set(issues)),
        "nominal_cost": nominal,
        "objective": worst,
        "shares": x.tolist(),
        "profile": q.tolist(),
        "quality_by_corner": details,
        "forward": synthetic_forward(q, r, unc["model"]),
    }


def assemble(data, robust):
    rules, prices = check(data)
    q = np.asarray(data["profiles"])
    unc = data["uncertainty"]
    rad = (
        np.asarray(unc["material"]) + unc["measurement"] + unc["transformation"]
    ) * robust
    model = unc["model"] * robust
    rows = []

    def add(key, a, b):
        rows.append((key, np.array(a), b))

    def limit(key, a, b):
        add(key, q @ a + rad @ np.abs(a), b)

    for j, key in enumerate(ROUTES):
        add("availability " + key, np.eye(3)[j], data["available"][j])
    add("capacity", [0, 1, 1], data["capacity"])
    for j, r in enumerate(rules):
        if r.hardness == "soft":
            continue
        axis = np.eye(2)[PROPS.index(r.property)]
        label = f"rule {j} {r.property}"
        if r.minimum is not None:
            limit(label + " min", -axis, -r.minimum)
        if r.maximum is not None:
            limit(label + " max", axis, r.maximum)
    lo, hi = target_bounds(data["target"])
    limit("response max", [-0.5, -1], hi - 1 - model)
    if lo is not None:
        limit("response min", [0.5, 1], 1 - lo - model)
    for j, a in enumerate(np.eye(2)):
        limit("domain min " + PROPS[j], -a, 0)
        limit("domain max " + PROPS[j], a, 1)
    limit("domain joint", [2, 1], 1.4)
    return rows, prices + robust * np.asarray(unc["economic"])


def lp(rows, price):
    return linprog(
        price,
        A_ub=np.array([r[1] for r in rows]) if rows else None,
        b_ub=[r[2] for r in rows] if rows else None,
        A_eq=[[1.0, 1.0, 1.0]],
        b_eq=[1.0],
        bounds=(0, None),
        method="highs",
    )


def solve(data):
    base = {
        "scope": SCOPE,
        "solver": "HiGHS LP",
        "status": BLOCKED,
        "solver_status": "NOT RUN",
        "objective": None,
        "profile": None,
        "warnings": ["artificial test data only; no industrial ranking"],
        "assumptions": "independent bounded errors, common dimensionless basis",
    }
    try:
        rows, price = assemble(data, True)
    except (ValueError, TypeError, KeyError, IndexError) as error:
        return {**base, "reason": str(error)}
    result = lp(rows, price)
    if result.success:
        proof = verify(data, result.x, result.fun)
        require(proof["valid"], "solver failed independent feasibility check")
        return {**base, **proof, "status": FEASIBLE, "solver_status": "OPTIMAL"}
    if result.status != 2:
        return {**base, "solver_status": "ERROR", "reason": result.message}
    nominal = lp(*assemble(data, False))
    unrestricted = lp([row for row in rows if not row[0].startswith("domain")], price)
    conflict = rows.copy()
    for row in rows:
        subset = [v for v in conflict if v[0] != row[0]]
        if lp(subset, price).status == 2:
            conflict = subset
    return {
        **base,
        "status": OUTSIDE if unrestricted.success else INFEASIBLE,
        "solver_status": INFEASIBLE,
        "reason": "uncertainty"
        if nominal.success
        else "domain"
        if unrestricted.success
        else "hard requirements",
        "conflict": [v[0] for v in conflict],
        "implicit_constraints": "unit simplex",
        "nominal_feasible": bool(nominal.success),
    }


def enumerate_example(bound, scale):
    """Independent 0.01 lattice oracle only for the declared default benchmark family."""
    best = np.inf
    for j in range(101):
        for k in range(101 - j):
            u, v = j / 100, k / 100
            if u + v > 0.9 + EPS or 2 * u + v + 0.06 * scale > 1.4 + EPS:
                continue
            if not 0.2 + 0.02 * scale - EPS <= u <= 0.8 - 0.02 * scale + EPS:
                continue
            if not 0.1 + 0.02 * scale - EPS <= v <= 0.7 - 0.02 * scale + EPS:
                continue
            if 1 - 0.5 * u - v + 0.04 * scale > bound + EPS:
                continue
            best = min(best, 1 + 2 * u + 3 * v + 0.05 * scale)
    return float(best)


def cases(out):
    inputs = {
        "nominal": example(),
        "robust": example(scale=1),
        "impossible": example(0.1),
        "uncertain": example(0.22, 1),
        "nominal_tight": example(0.22),
        "missing_cost": example(),
        "domain": example(),
        "interval": example(),
        "target": example(),
    }
    inputs["missing_cost"]["costs"].pop()
    inputs["domain"]["rules"][0]["minimum"] = 0.75
    inputs["interval"]["target"] = {
        "mode": "interval",
        "minimum": 0.45,
        "maximum": 0.55,
    }
    inputs["target"]["target"] = {"mode": "target", "value": 0.5, "tolerance": 0.02}
    outcomes = {k: solve(v) for k, v in inputs.items()}
    require(
        outcomes["impossible"]["status"] == INFEASIBLE
        and outcomes["uncertain"]["reason"] == "uncertainty",
        "feasibility drift",
    )
    require(
        outcomes["domain"]["status"] == OUTSIDE
        and outcomes["missing_cost"]["status"] == BLOCKED,
        "eligibility drift",
    )
    for k in ["nominal", "robust", "nominal_tight"]:
        data = inputs[k]
        oracle = enumerate_example(data["target"]["maximum"], int(k == "robust"))
        require(abs(outcomes[k]["objective"] - oracle) < EPS, "enumeration disagrees")
        outcomes[k]["lattice_objective"] = oracle
    comparisons = []
    for shares in [[0.5, 0.2, 0.3], [0.4, 0.4, 0.2], [0.45, 0.2, 0.35]]:
        p = verify(inputs["nominal"], shares)
        require(p["valid"], "invalid comparison")
        comparisons.append(p)
    for k, obj in [
        ("benchmark_cases", inputs),
        ("solver_results", outcomes),
        ("candidate_verification", comparisons),
    ]:
        (out / f"{k}.json").write_text(
            json.dumps(obj, indent=2, allow_nan=False) + "\n"
        )
    sweep = []
    for scale in [0, 0.5, 1, 1.5, 2]:
        for b in np.round(np.arange(0.15, 0.851, 0.025), 4):
            result = solve(example(float(b), scale))
            sweep.append(
                {
                    "scale": scale,
                    "maximum": b,
                    "status": result["status"],
                    "reason": result.get("reason", ""),
                    "objective": result["objective"],
                    "verified_by_substitution": result.get("valid", False),
                }
            )
    pd.DataFrame(sweep).to_csv(out / "synthetic_tradeoff.csv", index=False)
