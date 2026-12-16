"""Profile integrity, joint support and a strictly predictor-only calendar audit."""

import json
from collections import Counter
from contextlib import closing

import numpy as np
import openpyxl
import pandas as pd

from audit_config import END, FILES, HERE, LOCK, number, require
from date_resolution import parse
from day2_features import CORE, RATIOS
from day3_analysis import CONTRAST
from day4.data import chemistry
from day4.features import mapping
from day4.service import support
from day5.models import DATES, PRIORITY


def predictor_coverage():
    """Count strictly dated worksheet observations, no target workbook or KPI sheet."""
    fields = CORE + PRIORITY
    reg = mapping().loc[fields]
    with closing(
        openpyxl.load_workbook(HERE / FILES[2], read_only=True, data_only=True)
    ) as wb:
        sheet = iter(wb["Sheet_02"].values)
        header = next(sheet)
        ix = {k: header.index(reg.loc[k, "original_header"]) for k in fields}
        data = Counter(r for r in sheet if LOCK <= parse(r[0], wb.epoch)[0][:7] <= END)
        grouped = {str(m): [] for m in pd.period_range(LOCK, END, freq="M")}
        for r, n in data.items():
            if n == 1:
                grouped[parse(r[0], wb.epoch)[0][:7]].append(r)
    rows = []
    for m, values in grouped.items():
        counts = {k: sum(number(r[i]) for r in values) for k, i in ix.items()}
        positive = all(r[ix[CORE[0]]] > 0 for r in values if number(r[ix[CORE[0]]]))
        rows.append(
            {
                "month": m,
                **counts,
                "core_present": positive and all(counts[k] for k in CORE),
                "publication": "UNVERIFIED",
            }
        )
    return pd.DataFrame(rows)


def physical_inputs(names, offset):
    # Evaluate the measured inputs. Checking a one-dimensional contrast could hide extrapolation.
    derived = [CONTRAST, *RATIOS, "z_proxy_squared"]
    core = CORE if offset or any(k in derived for k in names) else []
    return list(dict.fromkeys([*core, *[k for k in names if k not in derived]]))


def geometry(x, fields):
    a = x[fields].dropna().to_numpy()
    require(
        len(a) > len(fields) and np.linalg.matrix_rank(a - a.mean(0)) == len(fields),
        "insufficient geometry",
    )
    return {
        "features": fields,
        "support": a.tolist(),
        "minimum": a.min(0).tolist(),
        "maximum": a.max(0).tolist(),
    }


def assess(x, month, fields):
    training = x[x.index < month]
    m = geometry(training, fields)
    v = x.loc[month, fields].to_numpy(dtype=float)
    missing = [k for k, val in zip(fields, v, strict=True) if not np.isfinite(val)]
    valid = not missing
    test = support(m, v) if valid else {}
    passed = valid and not test["outside_ranges"]
    near = valid and test["nearest_standardized"] <= test["largest_loo_distance"] + 1e-9
    joint = valid and test["inside_hull"]
    return {
        "required": ",".join(fields),
        "complete_training": len(m["support"]),
        "missing": ",".join(missing),
        "out_of_range": ",".join(test.get("outside_ranges", [])),
        "distance": test.get("nearest_standardized"),
        "limit": test.get("largest_loo_distance"),
        "physical_basis": "UNVERIFIED",
        "complete": valid,
        "marginal": passed,
        "near": near,
        "marginal_near": passed and near,
        "hull": joint,
        "full": valid and test["supported"],
    }


def analysis(pred, trace):
    rows = []
    cache = {}
    for policy in ["strict", "context"]:
        x = chemistry(policy)
        for row in trace[trace.policy == policy].itertuples():
            names = physical_inputs(json.loads(row.features), row.offset_model)
            if not names:
                continue
            key = (policy, row.month, tuple(names))
            if key not in cache:
                cache[key] = assess(x, pd.Period(row.month, freq="M"), names)
            rows.append(
                {"policy": policy, "month": row.month, "model": row.model, **cache[key]}
            )
    by_origin = pd.DataFrame(rows).merge(
        pred[["policy", "month", "model", "error"]],
        on=["policy", "month", "model"],
        validate="one_to_one",
    )
    summary = []
    for (policy, model), g in by_origin.groupby(["policy", "model"]):
        require(
            g.month.nunique() == len(DATES[12:]) == len(g), "incomplete domain audit"
        )
        e = g.error.abs()
        for rule in ("complete", "marginal", "near", "marginal_near", "hull", "full"):
            ok = g[rule]
            summary.append(
                {
                    "policy": policy,
                    "model": model,
                    "rule": rule,
                    "accepted": ok.sum(),
                    "rejected": (~ok).sum(),
                    "coverage": ok.mean(),
                    "mae_accepted": e[ok].mean(),
                    "mae_rejected": e[~ok].mean(),
                    "mae_all": e.mean(),
                    "missing_inputs": (~g.complete).sum(),
                    "range_failures": (g.complete & ~g.marginal).sum(),
                    "distance_failures": (g.complete & ~g.near).sum(),
                    "hull_failures": (g.complete & ~g.hull).sum(),
                    "unverified_physical_units": len(g),
                }
            )
    return by_origin, pd.DataFrame(summary)


def overlap(audit, reference, leader):
    """Descriptive follow-up comparing the two models on precisely the same origins."""
    data = []
    for policy, g in audit.groupby("policy"):
        ok = g.pivot(index="month", columns="model", values="full")
        err = g.pivot(index="month", columns="model", values="error").abs()
        both = ok[reference] & ok[leader]
        for group, mask in [("common", both), ("outside_common", ~both)]:
            rows = err[mask]
            data.append(
                {
                    "policy": policy,
                    "stratum": group,
                    "n": len(rows),
                    "months": " ".join(rows.index),
                    "reference": reference,
                    "leader": leader,
                    "reference_mae": rows[reference].mean(),
                    "leader_mae": rows[leader].mean(),
                    "gain": (rows[reference] - rows[leader]).mean(),
                }
            )
    return pd.DataFrame(data)
