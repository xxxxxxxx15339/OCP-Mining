"""Approval-gated reserved backtest. Without approval, only check frozen metadata."""

import argparse
import json
import platform
from collections import Counter
from contextlib import closing
from datetime import date
from importlib.metadata import version
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from audit_config import END, FILES, HERE, LOCK, START, digest, number, require
from date_resolution import parse
from day2_features import CORE, physics
from day2_models import SCENARIOS, context, evaluate
from day2_validation import metrics
from day3_mapping import D1, D2
from day3_models import TIMING, paired
from mapping_registry import PROXIES
from run_day3 import code_hashes, outputs, sources
from target_reconstruction import reconcile

FROZEN = HERE / "day3_freeze.json"
RUN = HERE / "reports/day3"
SPEC = {
    "window": [LOCK, END],
    "policy": "strict",
    "models": ["B2", "B5", "T", "A1", "E3"],
    "primary": "A1 vs B5 on L1-C1, client-month MAE",
    "timing": TIMING,
    "preprocessing": "Day 2 prepare, train only, pooled, Ridge 16, no tuning",
    "metrics": [
        "mae",
        "rmse",
        "bias",
        "r2",
        "paired gain vs B5",
        "wins/losses",
        "4-month block sensitivity",
    ],
    "weighting": ["client_month", "month"],
    "action": "approve one reserved 2024 evaluation and disclosure",
}


def validate_freeze():
    frozen = json.loads(FROZEN.read_text())
    require(
        frozen["spec"] == SPEC
        and frozen["protocol"] == digest(HERE / "day3_protocol.md"),
        "specification drift",
    )
    manifest = RUN / "manifest.json"
    require(digest(manifest) == frozen["manifest"], "manifest drift")
    d = json.loads(manifest.read_text())
    require(
        d["python"] == platform.python_version()
        and all(version(k) == v for k, v in d["packages"].items())
        and d["code"] == code_hashes()
        and d["sources"] == sources()
        and d["outputs"] == outputs(RUN),
        "frozen build drift",
    )


def authorize(approval, freeze_hash):
    require(
        approval.get("decision") == SPEC["action"]
        and approval.get("freeze_sha256") == freeze_hash
        and approval.get("role") == "project lead"
        and bool(str(approval.get("name") or "").strip())
        and bool(approval.get("approval_record")),
        "explicit project-lead approval required",
    )
    date.fromisoformat(approval["date"])


def released_inputs(approval):
    """Only called after approval. Keep training history tied to the exact development snapshot."""
    authorize(approval, digest(FROZEN))
    y = pd.read_csv(D1 / "monthly_panel.csv").pivot(
        index="month", columns="client", values="actual"
    )
    y.index = pd.PeriodIndex(y.index, freq="M")
    y = y.reindex(pd.period_range(START, END, freq="M", name="month"))
    with closing(openpyxl.load_workbook(HERE / FILES[0], data_only=True)) as w:
        s = w["Hist Cs_"]
        for m in y.loc[LOCK:].index:
            j = 3 + y.index.get_loc(m)
            require(s.cell(2, j).value.strftime("%Y-%m") == str(m), "month mismatch")
            for i, client in enumerate(y.columns, 3):
                require(s.cell(i, 1).value == client, "client mismatch")
                r = reconcile(*(s.cell(k, j).value for k in [i, i + 8, i + 18]))
                require(
                    r["numerical_match"] is True
                    or r["exclusion_reason"] in ["zero_positive", "zero_zero"],
                    "unverified reserved outcome",
                )
                if r["numerical_match"]:
                    y.loc[m, client] = r["reconstructed_cs"]
    x = pd.read_csv(D2 / "strict/cutoff_features.csv", index_col=0)[CORE]
    x.index = pd.PeriodIndex(x.index, freq="M")
    with closing(
        openpyxl.load_workbook(HERE / FILES[2], read_only=True, data_only=True)
    ) as w:
        rows = iter(w["Sheet_02"].values)
        header = next(rows)
        ix = [header.index(h) for _, h, _ in PROXIES.values()]
        valid = [r for r in rows if LOCK <= parse(r[0])[0][:7] < END]
        occurrences = Counter(valid)
        for m in y.loc[LOCK:].index[:-1]:
            data = [
                [r[i] if number(r[i]) else np.nan for i in ix]
                for r in valid
                if occurrences[r] == 1 and parse(r[0])[0][:7] == str(m)
            ]
            x.loc[m] = pd.DataFrame(data, columns=CORE).mean()
    require(
        np.isfinite(x.to_numpy()).all() and (x[CORE[0]] > 0).all(),
        "incomplete strict chemistry",
    )
    return y, pd.concat([x, physics(x)], axis=1)


def locked_predictions(y, x, scenario, start):
    frame, _ = evaluate(
        y, x, scenario, ["A1", "T", "E3"], calendar=y.index, start=start
    )
    history = context(y, SCENARIOS[scenario][0], calendar=y.index)
    for model, k in [("B2", "latest"), ("B5", "ewm")]:
        frame[model] = [
            history[k].loc[m, c] for m, c in zip(frame.month, frame.client, strict=True)
        ]
    require(
        len(frame) == y.loc[start:].count().sum()
        and frame.month.nunique() == len(y.loc[start:]),
        "incomplete evaluation",
    )
    return frame


def execute(approval_path):
    validate_freeze()
    record = approval_path.read_bytes()
    approval = json.loads(record)
    authorize(approval, digest(FROZEN))
    dest = HERE / "reports/reserved_2024"
    dest.mkdir(exist_ok=False)
    (dest / "authorization.json").write_bytes(record)
    y, x = released_inputs(approval)
    results = []
    pred = []
    for scenario in TIMING:
        g = locked_predictions(y, x, scenario, LOCK)
        pred.append(g)
        for model in SPEC["models"]:
            for equal in [True, False]:
                delta = (g.actual - g.B5).abs() - (g.actual - g[model]).abs()
                results.append(
                    {
                        "scenario": scenario,
                        "model": model,
                        "equal_month": equal,
                        **metrics(g.actual, g[model], g.month, equal),
                        **paired(g.month, delta, equal),
                    }
                )
    pd.concat(pred).to_csv(dest / "predictions.csv", index=False)
    pd.DataFrame(results).to_csv(dest / "scores.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--lead-approval", type=Path)
    args = parser.parse_args()
    if args.check:
        validate_freeze()
        print(
            "Frozen specification verified. Reserved evaluation remains locked.",
            digest(FROZEN),
        )
    else:
        execute(args.lead_approval)
