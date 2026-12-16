"""Development only. The approved evaluation entry point remains day3_final.py."""

import argparse
import json
import os
from pathlib import Path

for key in ["OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"]:
    os.environ[key] = "1"
os.environ["MPLBACKEND"] = "Agg"

from audit_config import HERE, digest, require
from day3_final import FROZEN, RUN, validate_freeze
from day4 import (
    assessment,
    data,
    evaluate,
    features,
    figures,
    inverse,
    requirements,
    service,
)
from run_day3 import outputs


def provenance():
    validate_freeze()
    pin = RUN / "manifest.json"
    archive = json.loads(pin.read_text())
    code = [
        *sorted((HERE / "day4").glob("*.py")),
        HERE / "master_pipeline_protocol.md",
        HERE / "inverse_optimization_design.md",
    ]
    return {
        "code": {str(p.relative_to(HERE)): digest(p) for p in code},
        "inputs": archive["sources"]
        | {
            "data_dictionary.csv": digest(HERE / "data_dictionary.csv"),
            "day3_freeze.json": digest(FROZEN),
            "reports/day3/manifest.json": digest(pin),
        },
        "python": archive["python"],
        "packages": archive["packages"],
    }


def run(out):
    hashes = provenance()
    out.mkdir(parents=True, exist_ok=False)
    data.coverage().to_csv(out / "predictor_coverage.csv", index=False)
    diag = features.diagnostics(data.development()[0])
    pred, _, beta, pairs, scores, profile = evaluate.run(out)
    assessment.assessment(out, diag, beta, pairs)
    requirements.registries(out)
    inverse.cases(out)
    service.rolling_support(out)
    figures.draw(out)
    service.freeze(out, pred, pairs, scores, profile, hashes)
    require(hashes == provenance(), "evidence changed during execution")
    manifest = {"provenance": hashes, "outputs": outputs(out)}
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    print("Development build complete", out, digest(out / "manifest.json"))


def check(out):
    path = out / "manifest.json"
    m = json.loads(path.read_text())
    require(m["provenance"] == provenance(), "source, code or protocol drift")
    require(m["outputs"] == outputs(out), "development output drift")
    frozen = json.loads((out / service.SPEC.name).read_text())
    require(
        frozen["hashes"] == m["provenance"]
        and frozen["historical"] == "A1"
        and frozen["approved_for_interventions"] is False,
        "model scope drift",
    )
    anchor = HERE / "day4_freeze.json"
    if anchor.exists() or out.resolve() == service.SPEC.parent.resolve():
        registered = json.loads(anchor.read_text())
        require(
            registered["manifest_sha256"] == digest(path)
            and registered["model_sha256"] == digest(out / service.SPEC.name)
            and registered["day3_freeze_sha256"] == digest(FROZEN),
            "unregistered development build",
        )
    return digest(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path, help="new directory for a fresh run")
    action.add_argument(
        "--check",
        nargs="?",
        type=Path,
        const=service.SPEC.parent,
        help="verify code and outputs only",
    )
    action.add_argument(
        "--compare",
        nargs=2,
        type=Path,
        help="verify two builds, including all output bytes",
    )
    args = ap.parse_args()
    if args.out:
        run(args.out)
    elif args.check:
        print("Verified development freeze. Reserved test locked.", check(args.check))
    else:
        left, right = args.compare
        require(left.resolve() != right.resolve(), "two distinct builds required")
        a, b = check(left), check(right)
        require(a == b, "manifest mismatch")
        print("Identical manifests and outputs", a)


if __name__ == "__main__":
    main()
