"""Rebuild from blinded originals, then verify the development evidence."""

import os

for variable in ["OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"]:
    os.environ[variable] = "1"
os.environ["MPLBACKEND"] = "Agg"
import argparse
import json
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd

from audit_config import HERE, digest, fingerprints, require
from day2_features import engineer, source
from day3_analysis import diagnostics
from day3_mapping import ALT, D1, D2, GRADES, MAP, registry, scales
from day3_materials import inventory
from day3_models import TIMING, run_models
from day3_registry import feature_tables, gain_plot


def code_hashes():
    return {
        p.name: digest(p)
        for p in sorted(
            [
                *HERE.glob("*.py"),
                HERE / "requirements.txt",
                HERE / "evaluation_protocol.md",
            ]
        )
        if not p.name.startswith("test_")
    }


def sources():
    baseline = fingerprints()
    hashes = {
        name: digest(HERE / name)
        for name in [
            MAP,
            GRADES,
            ALT,
            "date_resolution_audit.csv",
            "day3_before.sha256",
        ]
    }
    recorded = {
        line.split()[1]: line.split()[0]
        for line in (HERE / "day3_before.sha256").read_text().splitlines()
    }
    for f in (MAP, GRADES, ALT):
        require(hashes[f] == recorded[f], f"new file changed: {f}")
    manifest = D2 / "manifest.json"
    require(
        digest(manifest)
        == "d01b21072b588da54bea257a0a0ad126b2ab4767a76e4a3df6b6e90f557f8de1",
        "Day 2 snapshot drift",
    )
    hashes[str(manifest.relative_to(HERE))] = digest(manifest)
    for k, h in json.loads(manifest.read_text())["numerical"].items():
        require(digest(D2 / k) == h, f"Day 2 drift {k}")
    for name in ["monthly_panel.csv", "baseline_scores.csv"]:
        hashes[str(D1.name + "/" + name)] = digest(D1 / name)
    return baseline | hashes


def outputs(out):
    return {
        str(p.relative_to(out)): digest(p)
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "manifest.json"
    }


def replay_sources():
    with TemporaryDirectory() as tmp:
        y, raw = source(Path(tmp))
    old = pd.read_csv(D1 / "monthly_panel.csv").pivot(
        index="month", columns="client", values="actual"
    )
    old.index = pd.PeriodIndex(old.index, freq="M")
    pd.testing.assert_frame_equal(y, old, atol=1e-12, rtol=0)
    require(
        y.count().sum() == 474 and y.index.max() < pd.Period("2024-01"), "target drift"
    )
    monthly = {}
    forecast = {}
    for policy, (a, b, r) in raw.items():
        monthly[policy] = engineer(a, r)[0]
        forecast[policy] = engineer(b)[0]
        for name, x in [
            ("engineered_features", monthly[policy]),
            ("cutoff_features", forecast[policy]),
        ]:
            archive = pd.read_csv(D2 / policy / (name + ".csv"), index_col=0)
            archive.index = pd.PeriodIndex(archive.index, freq="M")
            pd.testing.assert_frame_equal(
                x, archive, check_dtype=False, atol=1e-10, rtol=1e-12
            )
    return y, {p: f[0] for p, f in raw.items()}, monthly, forecast


def alternative(out):
    # Hashing the archive is sufficient for provenance. Only central metadata and
    # two explicitly development-only table columns are admitted here.
    with ZipFile(HERE / ALT) as archive:
        pd.DataFrame(
            [(i.filename, i.file_size, i.CRC) for i in archive.infolist()],
            columns=["member", "bytes", "crc"],
        ).to_csv(out / "alternative_inventory.csv", index=False)
        results = []
        for key in ["all", "rec12"]:
            member = "Cs_team_package_v2/tables/axe1_full_" + key + ".csv"
            require(archive.getinfo(member).file_size < 64000, "review archive")
            with archive.open(member) as f:
                results.append(
                    pd.read_csv(f, usecols=["model", "MAE_2022H2_2023"]).assign(
                        offset=key, verified=False
                    )
                )
        pd.concat(results).to_csv(
            out / "alternative_reported_development.csv", index=False
        )


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    inputs = sources()
    code = code_hashes()
    reg = registry(out)
    y, assays, monthly, forecast = replay_sources()
    scales(out, reg, assays)
    baseline = pd.read_csv(D2 / "model_predictions.csv")
    baseline = baseline[baseline.scenario.isin(TIMING)]
    require(
        baseline.month.max() == "2023-12" and len(baseline) == 6 * 189,
        "unexpected comparison keys",
    )
    diagnostics(out, reg, monthly, y, baseline)
    inventory(out)
    alternative(out)
    run_models(out, y, forecast, baseline)
    feature_tables(out, reg)
    gain_plot(out)
    require(code == code_hashes() and inputs == sources(), "change during execution")
    versions = {
        k: version(k)
        for k in ["numpy", "openpyxl", "matplotlib", "scikit-learn", "pandas", "scipy"]
    }
    manifest = {
        "sources": inputs,
        "code": code,
        "packages": versions,
        "python": platform.python_version(),
        "outputs": outputs(out),
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )
    print(f"Verified {len(manifest['outputs'])} development files in {out}")


def compare(a, b):
    runs = []
    for path in [a, b]:
        evidence = json.loads((path / "manifest.json").read_text())
        require(outputs(path) == evidence["outputs"], "output tampering")
        runs.append(evidence)
    require(
        a.resolve() != b.resolve() and runs[0] == runs[1],
        "runs differ or identical paths",
    )
    print(
        "Independent directories have identical inputs, code, environment and output hashes."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--compare", type=Path, nargs=2)
    args = parser.parse_args()
    if args.compare:
        compare(*args.compare)
    else:
        run(args.out)
