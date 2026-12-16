"""Day 5 development, verification and replay. No outcome-release option."""

import argparse
import json
import os
from pathlib import Path
from shutil import copyfile

for k in ["OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"]:
    os.environ[k] = "1"
os.environ["MPLBACKEND"] = "Agg"

import numpy as np
import pandas as pd

from audit_config import HERE, digest, require
from day4.__main__ import check as check_previous
from day4.service import SPEC
from day5 import domain, evaluation, models, plots, service
from run_day3 import outputs


def provenance():
    previous = check_previous(SPEC.parent)
    old = json.loads((SPEC.parent / "manifest.json").read_text())["provenance"]
    files = [*sorted((HERE / "day5").glob("*.py")), *sorted(service.OUT.glob("*.md"))]
    return {
        "base_commit": "7c0f3ffb03b0603af036ecff8117e9c7369b5f11",
        "day4_manifest": previous,
        "day4_pin": digest(HERE / "day4_freeze.json"),
        "inputs": old["inputs"],
        "python": old["python"],
        "packages": old["packages"],
        "implementation": {str(f.relative_to(HERE)): digest(f) for f in files},
    }


def write_json(path, value):
    path.write_text(
        json.dumps(
            value, indent=2, sort_keys=True, allow_nan=False, default=lambda x: x.item()
        )
        + "\n"
    )


def pipeline(out):
    provenance_before = provenance()
    out.mkdir(parents=True, exist_ok=False)
    for doc in service.OUT.glob("*.md"):
        copyfile(doc, out / doc.name)
    runs = {k: models.path(k, *models.inputs(k)) for k in ["strict", "context"]}
    pred, traces, coef = [
        pd.concat([r[j] for r in runs.values()], ignore_index=True) for j in range(3)
    ]
    old = pd.read_csv(SPEC.parent / "profile_association.csv")
    b2 = pred[(pred.policy == "strict") & (pred.model == "B2")]
    require(b2.month.tolist() == old.month.tolist(), "reference origins")
    np.testing.assert_allclose(
        b2[["actual", "prediction"]],
        old[["actual", "Profile_core"]],
        rtol=0,
        atol=1e-12,
    )
    scores, pairs, periods = evaluation.evaluate(pred, traces)
    selected, eligible = evaluation.decide(scores)
    leader = (
        scores[
            (scores.policy == "strict") & (~scores.model.isin(["B0", "B1", "B4", "B5"]))
        ]
        .iloc[0]
        .model
    )
    bands, calibration = evaluation.intervals(pred)
    timing = evaluation.timing(pred)
    by_month, coverage = domain.analysis(pred, traces)
    predictors = domain.predictor_coverage()
    checks = json.loads((SPEC.parent / "benchmark_cases.json").read_text())
    original = json.loads((SPEC.parent / "solver_results.json").read_text())
    replay = {}
    for key, case in checks.items():
        result = service.synthetic_review(case)
        require(
            result["status"] == original[key]["status"]
            and result["objective"] == original[key]["objective"],
            "artificial case drift",
        )
        replay[key] = {
            k: result.get(k)
            for k in [
                "scope",
                "status",
                "objective",
                "solver_status",
                "reason",
                "checked_again",
            ]
        }
    write_json(out / "synthetic_integration.json", replay)
    for name, frame in {
        "experiment_registry": models.registry(),
        "supplied_profile_model_scores": scores,
        "supplied_profile_predictions": pred,
        "supplied_profile_ablation": pairs[pairs.comparison == "parent"],
        "supplied_profile_hyperparameters": traces,
        "supplied_profile_coefficients": coef,
        "coefficient_stability": evaluation.stability(coef),
        "supplied_profile_uncertainty": bands,
        "interval_coverage": calibration,
        "prediction_domain_analysis": coverage,
        "domain_by_month": by_month,
        "paired_support": domain.overlap(by_month, selected, leader),
        "paired_profile_comparisons": pairs,
        "half_year_scores": periods,
        "historical_vs_supplied": timing,
        "predictor_coverage": predictors,
    }.items():
        frame.to_csv(out / (name + ".csv"), index=False, float_format="%.15g")
    frozen = service.freeze(
        runs["strict"][3], pred, scores, selected, leader, provenance_before, predictors
    )
    frozen["eligible_challengers"] = eligible
    write_json(out / service.MODEL, frozen)
    plots.draw(
        out,
        pred,
        scores,
        pairs,
        coef,
        bands,
        coverage,
        timing,
        pd.read_csv(SPEC.parent / "chemical_feature_assessment.csv"),
    )
    require(provenance_before == provenance(), "source or implementation changed")
    write_json(
        out / "manifest.json",
        {"provenance": provenance_before, "outputs": outputs(out)},
    )
    print("Completed development", out, selected, leader, digest(out / "manifest.json"))


def verify(out):
    m = json.loads((out / "manifest.json").read_text())
    require(
        m["provenance"] == provenance() and outputs(out) == m["outputs"], "build drift"
    )
    pin = json.loads(service.PIN.read_text())
    require(
        digest(out / service.MODEL) == pin["profile_sha256"]
        and digest(out / "manifest.json") == pin["manifest_sha256"]
        and pin["reserved_authorization"] is False,
        "frozen study mismatch",
    )
    return digest(out / "manifest.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path, nargs="?", const=service.OUT)
    group.add_argument("--compare", type=Path, nargs=2)
    args = p.parse_args()
    if args.out:
        pipeline(args.out)
    elif args.check:
        print("Profile freeze verified. Outcomes locked.", verify(args.check))
    else:
        a, b = args.compare
        require(
            a.resolve() != b.resolve() and verify(a) == verify(b),
            "distinct identical builds required",
        )
        print("Identical manifests and outputs", digest(a / "manifest.json"))


if __name__ == "__main__":
    main()
