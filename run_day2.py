"""Run from repository root with .venv/bin/python private/run_day2.py."""

import os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[key] = "1"
os.environ["MPLBACKEND"] = "Agg"
import json
import uuid
from pathlib import Path

import pandas as pd

from audit_config import HERE, VALIDATE, digest, fingerprints
from day2_analysis import analyze, screen
from day2_features import engineer, source
from day2_models import CTX, SCENARIOS, evaluate
from day2_validation import (
    fold_inventory,
    intervals,
    removal,
    robustness,
    scores,
    stability,
)


def run(out: Path, inputs=None, plots=True) -> None:
    out.mkdir(parents=True, exist_ok=False)
    y, frames = source(out) if inputs is None else inputs
    predictions = []
    selection = []
    summary = []
    for policy, (a, b, r) in frames.items():
        print(policy, "development", len(a), len(b), flush=True)
        folder = out / policy
        folder.mkdir()
        x, registry, count = engineer(a, r)
        forecast = engineer(b)[0]
        summary.append(
            {
                "policy": policy,
                "assays": len(a),
                "asof_assays": len(b),
                "days": a.index.nunique(),
                "months": len(x),
                "shared_unique": len(x[a.columns].drop_duplicates()),
                "clients": len(y.columns),
                "verified": y.count().sum(),
                "overlap": y.loc[x.index].count().sum(),
                "validation_months": len(y.loc[VALIDATE:]),
                "validation_rows": y.loc[VALIDATE:].count().sum(),
                "raw": len(a.columns),
                "supported": x[a.columns].notna().all().sum(),
                "complete_months": len(x[a.columns].dropna()),
                "engineered": len(x.columns) - len(a.columns),
            }
        )
        x.to_csv(folder / "engineered_features.csv")
        forecast.to_csv(folder / "cutoff_features.csv")
        count.to_csv(folder / "assay_support.csv")
        for scenario in SCENARIOS:
            p, s = evaluate(
                y, x if scenario.startswith("retro") else forecast, scenario
            )
            predictions.append(p.assign(policy=policy))
            selection.append(s.assign(policy=policy))
            if scenario == "L1-C1":
                primary = p
            if not scenario.startswith("retro"):
                (folder / scenario).mkdir()
                screen(forecast, y, scenario, p, folder / scenario)
        print(policy, "analysis", flush=True)
        charts, trees = analyze(a, x, y, primary, folder)
        print(policy, "controls", flush=True)
        for scenario in ["L1-C1", "L2-C1", "L2-C2"]:
            dest = folder / scenario
            robustness(y, forecast, scenario, policy, dest)
            removal(y, forecast, scenario, dest)
        if plots:
            from day2_figures import exploratory

            exploratory(folder, a, x, y, charts, trees)
    pd.DataFrame(summary).to_csv(out / "sample_size.csv", index=False)
    f = pd.concat(predictions, ignore_index=True)
    s = pd.concat(selection, ignore_index=True)
    f.to_csv(out / "model_predictions.csv", index=False)
    s.to_csv(out / "feature_selection_by_fold.csv", index=False)
    stability(s, out)
    fold_inventory(s, out)
    intervals(f, out)
    print("paired scores", flush=True)
    result = scores(f, out)
    for k in CTX + ["historical_mean", "historical_median", "client", "time"]:
        registry.loc[k] = {
            "feature_name": k,
            "feature_family": "F7",
            "mathematical_definition": k,
            "source_columns": "calendar"
            if k == "time"
            else "client"
            if k == "client"
            else "historical Cs",
            "required_inputs": "client calendar history",
            "aggregation_order": "within client",
            "scientific_rationale": "historical context",
            "valid_domain": "development",
            "temporal_dependencies": "through t-L",
            "measurement_basis": "workbook",
            "missing_value_policy": "see protocol",
            "retrospective_eligibility": True,
            "forecast_eligibility": "conditional",
            "recipe_computability": "fixed context only",
            "mapping_status": "context",
        }
    registry.to_csv(out / "feature_registry.csv", index=False)
    eligibility = registry[
        [
            "feature_name",
            "retrospective_eligibility",
            "forecast_eligibility",
            "recipe_computability",
        ]
    ].copy()
    for k in result.model.unique():
        eligibility.loc["model_" + k] = [
            "model_" + k,
            True,
            "scenario only, retrospective S0/S2 excluded",
            "blocked",
        ]
    eligibility.to_csv(out / "optimization_eligibility.csv", index=False)
    if plots:
        from day2_figures import performance

        performance(out, f, result)
    print("finished", out, flush=True)


if __name__ == "__main__":
    root = HERE / "reports"
    out = root / ("day2-" + uuid.uuid4().hex)
    run(out)
    manifest = {
        "sources": fingerprints(),
        "numerical": {
            str(p.relative_to(out)): digest(p) for p in sorted(out.rglob("*.csv"))
        },
        "code": {
            p.name: digest(p)
            for p in sorted(HERE.glob("*.py"))
            if not p.name.startswith("test")
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    link = root / (out.name + ".link")
    link.symlink_to(out.name)
    link.replace(root / "day2_latest")
