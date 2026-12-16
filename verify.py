"""Fail closed on stale artifacts, data drift and incorrect scientific evidence."""

import csv
import json
import math
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from audit_config import (
    APPROVED,
    ATOL,
    CASES,
    DATE_VERSION,
    OUT,
    PARTIALS,
    ROOT,
    VERSION,
    VerificationError,
    digest,
    fingerprints,
    require,
    role,
)
from data_audit import build
from parity import calculate
from report_io import publish, write
from simulator import POINTS, sensitivities


def read(folder: Path, name: str, mandatory: tuple = ()) -> list[dict]:
    path = folder / (name + ".csv")
    require(path.is_file(), f"{name} missing file")
    try:
        with path.open(encoding="utf8", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            fields = reader.fieldnames
            require(bool(fields), f"{name} empty file")
            require(
                len(fields) == len(set(fields)) and all(x.strip() for x in fields),
                f"{name} invalid headers",
            )
            require(
                set(mandatory) <= set(fields),
                f"{name} missing columns {set(mandatory) - set(fields)}",
            )
            rows = list(reader)
    except (csv.Error, UnicodeError) as err:
        raise VerificationError(f"{name} malformed CSV {err}") from err
    require(bool(rows) or name == "issues", f"{name} header only")
    for i, r in enumerate(rows, 2):
        require(None not in r and None not in r.values(), f"{name} malformed row {i}")
        require(
            all(r[k].strip() for k in mandatory),
            f"{name} missing required value row {i}",
        )
        require(
            not any(
                v.lower().strip()
                in {"nan", "inf", "-inf", "infinity", "-infinity", "+inf"}
                for v in r.values()
            ),
            f"{name} nonfinite row {i}",
        )
    return rows


def identities(rows: list, keys: tuple, expected: set, name: str) -> None:
    ids = [tuple(r[k] for k in keys) for r in rows]
    require(len(ids) == len(set(ids)), f"{name} duplicate identity")
    require(
        set(ids) == expected,
        f"{name} missing {expected - set(ids)} unexpected {set(ids) - expected}",
    )


def finite(row: dict, key: str) -> float:
    try:
        value = float(row[key])
    except (TypeError, ValueError) as e:
        raise VerificationError(f"invalid numeric {key}") from e
    require(math.isfinite(value), f"nonfinite {key}")
    return value


def verify_numerics(folder: Path) -> dict:
    checks = read(
        folder,
        "simulator_checks",
        (
            "test",
            "inputs",
            "scenario",
            "unit",
            "sulfate_python",
            "sulfate_calc",
            "calc",
            "python",
            "absolute",
            "relative",
            "tolerance",
            "passed",
            "reference",
        ),
    )
    identities(checks, ("test",), {(x,) for x in CASES}, "simulator")
    for r in checks:
        label = r["test"]
        require(
            r["scenario"] == label[-1]
            and r["unit"] == "fraction"
            and r["reference"] == "LibreOffice independent recalculation",
            f"{label} scenario or provenance",
        )
        ref, got, err, rel, tol, s1, s2 = [
            finite(r, k)
            for k in [
                "calc",
                "python",
                "absolute",
                "relative",
                "tolerance",
                "sulfate_python",
                "sulfate_calc",
            ]
        ]
        require(tol == ATOL, f"{label} tolerance expected {ATOL}")
        require(
            err == abs(ref - got) and ref != 0 and rel == err / abs(ref),
            f"{label} inconsistent error",
        )
        require(
            err <= ATOL and s1 == s2 and r["passed"] == "True", f"{label} failed parity"
        )
    rows = read(
        folder,
        "sensitivities",
        ("point", "key", "h", "analytic", "finite", "error", "passed"),
    )
    expected = {(str(i), k) for i in range(3) for k in PARTIALS}
    require(len(POINTS) == 3, "derivative point specification drift")
    identities(rows, ("point", "key"), expected, "derivative")
    fresh = {(str(x["point"]), x["key"]): x for x in sensitivities()}
    for r in rows:
        key = r["point"], r["key"]
        h, a, b, e = [finite(r, k) for k in ("h", "analytic", "finite", "error")]
        require(
            h > 0
            and e == abs(a - b)
            and e <= 1e-9 + 1e-7 * abs(b)
            and r["passed"] == "True",
            f"{key} derivative discrepancy",
        )
        require(
            all(finite(r, k) == fresh[key][k] for k in ("h", "analytic", "finite")),
            f"{key} derivative changed",
        )
    return {
        "cases": [r["test"] for r in checks],
        "partials": [r["point"] + "/" + r["key"] for r in rows],
    }


def verify_temporal(folder: Path) -> None:
    targets = read(
        folder,
        "target_audit",
        (
            "client",
            "month",
            "verification_status",
            "eligibility_status",
            "temporal_block",
        ),
    )
    keys = set()
    seen = set()
    for r in targets:
        key = r["client"], r["month"]
        require(key not in seen, f"duplicate target key {key}")
        seen.add(key)
        block = role(key[1])
        require(block == r["temporal_block"], f"target calendar {key}")
        status = r["verification_status"]
        if block in ("reserved", "quarantine"):
            require(
                all(
                    not r[k]
                    for k in (
                        "decimal_xml_absolute_error",
                        "reported_cs",
                        "reconstructed_cs",
                        "absolute_error",
                        "relative_error",
                        "numerical_match",
                        "reported_cs_valid",
                        "production_valid",
                        "consumption_valid",
                    )
                ),
                f"protected data {key}",
            )
            require(
                status == ("DEFERRED" if block == "reserved" else "QUARANTINE"),
                f"protected status {key}",
            )
        elif status == "VERIFIED":
            ref = finite(r, "reconstructed_cs")
            err = abs(ref - finite(r, "reported_cs"))
            require(
                err == finite(r, "absolute_error")
                and err <= ATOL
                and r["numerical_match"] == "True",
                f"target mismatch {key}",
            )
        else:
            require(
                status == "EXCLUDED"
                and r["exclusion_reason"] in ("zero_positive", "zero_zero"),
                f"invalid target {key}",
            )
        candidate = status in ("VERIFIED", "DEFERRED")
        require(
            candidate == (r["eligibility_status"] == "candidate"), f"eligibility {key}"
        )
        if candidate:
            keys.add(key)
    splits = read(folder, "splits", ("client", "month", "block", "label_release"))
    identities(splits, ("client", "month"), keys, "splits")
    for r in splits:
        require(
            r["block"] == role(r["month"]) and r["label_release"] == "unknown",
            f"inconsistent temporal split {r['month']}",
        )
    total = read(folder, "target_reconciliation_summary", ("group", "candidates"))[0]
    require(int(total["candidates"]) == len(keys), "target summary mismatch")


def compare(folder: Path, expected: dict) -> None:
    """Full typed source replay, including exact header order, nulls and multiplicities."""
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        for name, records in expected.items():
            rows = read(folder, name)
            write(name, records, Path(tmp))
            wanted = read(Path(tmp), name)
            require(
                len(rows) == len(wanted),
                f"{name} rows {len(rows)} expected {len(wanted)}",
            )
            for i, (got, ref) in enumerate(zip(rows, wanted, strict=True), 2):
                if got != ref:
                    fields = [
                        k for k in got.keys() | ref.keys() if got.get(k) != ref.get(k)
                    ]
                    raise VerificationError(
                        f"{name} row {i} differs from fresh source calculation in {sorted(fields)}"
                    )
            require(
                digest(folder / (name + ".csv")) == digest(Path(tmp) / (name + ".csv")),
                f"{name} noncanonical schema or encoding",
            )


def receipts(folder: Path, names: set) -> dict:
    state = json.loads((folder / ".execution.json").read_text())
    paths = {}
    for stage in ("audit", "parity", "figures"):
        require(bool(state.get(stage)), f"stale or incomplete {stage} stage")
        for name, h in state[stage].items():
            path = folder / name
            require(
                path.is_file()
                and path.stat().st_mtime_ns >= state["started"]
                and digest(path) == h,
                f"stale or changed {name}",
            )
            paths[name] = h
    require(set(paths) == names, f"report inventory differs {set(paths) ^ names}")
    return paths


def verify_intersections(folder: Path) -> None:
    """Recompute intersections independently from row-level calendar evidence."""
    target = {
        (r["client"], r["month"])
        for r in read(folder, "target_audit")
        if r["verification_status"] == "VERIFIED"
    }
    dates = [
        r
        for r in read(folder, "date_resolution_audit")
        if r["sheet"] == "2.2" and r["development"] == "True"
    ]
    samples = read(folder, "sample_size_audit")
    flags = read(folder, "simulator_eligibility")
    mappings = read(folder, "mapping_registry")
    require(
        all(
            r["eligibility_status"] == "blocked"
            for r in mappings
            if r["availability_timestamp"] == "unknown"
            and r["mapping_status"] != "VERIFIED"
        ),
        "unknown mapping promoted",
    )
    for policy, field in [("strict", "strict"), ("context", "selected")]:
        months = [
            r[field][:7] for r in dates if r[field] and r["numeric_assay"] == "True"
        ]
        shared = {key for key in target if key[1] in set(months)}
        sample = next(
            r for r in samples if r["sheet"] == "2.2" and r["policy"] == policy
        )
        require(
            len(shared) == int(sample["overlapping_client_months"])
            and len(months) == int(sample["n_assays"])
            and len({m for _, m in shared}) == int(sample["shared_months"]),
            f"{policy} sample size mismatch",
        )
        for scenario in "BC":
            subset = [
                r for r in flags if r["scenario"] == scenario and r["policy"] == policy
            ]
            identities(subset, ("client", "month"), target, "coverage")
            observed = {
                (r["client"], r["month"])
                for r in subset
                if r["has_numeric_chemistry"] == "True"
            }
            require(observed == shared, f"{policy} coverage intersection")
            for r in subset:
                if r["has_planning_time_inputs"] == "True":
                    require(
                        r["has_complete_simulator_inputs"] == "True"
                        and not r["missing"],
                        "planning without complete evidence",
                    )
                if r["has_recipe_computable_inputs"] == "True":
                    require(
                        r["has_planning_time_inputs"] == "True",
                        "recipe without release",
                    )
            for stage in read(folder, "coverage_funnel"):
                if (
                    stage["policy"] == policy
                    and stage["scenario"] == scenario
                    and stage["stage"].startswith("has_")
                ):
                    require(
                        int(stage["count"])
                        == sum(x[stage["stage"]] == "True" for x in subset),
                        f"funnel {stage['stage']} inconsistent",
                    )


def git(*args: str) -> str | None:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else None


def verify(folder: Path = OUT) -> None:
    manifest = folder / "run_manifest.json"
    manifest.unlink(missing_ok=True)
    inputs = fingerprints()
    observed = verify_numerics(folder)
    verify_temporal(folder)
    verify_intersections(folder)
    expected = build()
    expected.update(calculate(folder))
    compare(folder, expected)
    from figures import FIGURES

    paths = receipts(
        folder, {n + ".csv" for n in expected} | {n + ".png" for n in FIGURES}
    )
    require(fingerprints() == inputs, "inputs changed during verification")
    dirty = git("status", "--porcelain")
    publish(
        manifest,
        {
            "timestamp": datetime.now(UTC).isoformat(),
            "execution_id": json.loads((folder / ".execution.json").read_text())["run"],
            "code": {
                p.name: digest(p)
                for p in sorted(Path(__file__).resolve().parent.glob("*.py"))
            },
            "git_commit": git("rev-parse", "HEAD"),
            "modified": None if dirty is None else bool(dirty),
            "python": sys.version,
            "packages": {
                n: version(n)
                for n in ("numpy", "openpyxl", "matplotlib", "pytest", "ruff")
            },
            "libreoffice": subprocess.check_output(
                ["libreoffice", "--version"], text=True
            ).strip(),
            "approved": APPROVED,
            "observed": inputs,
            "specification": VERSION,
            "date_policy": DATE_VERSION,
            "protocol": "Frozen calendar v1",
            "tolerances": {
                "target": ATOL,
                "parity": ATOL,
                "derivative_rtol": 1e-7,
                "derivative_atol": 1e-9,
            },
            "reports": paths,
            "expected_ids": {
                "cases": CASES,
                "partials": [f"{i}/{k}" for i in range(3) for k in PARTIALS],
            },
            "observed_ids": observed,
            "status": "VERIFIED",
            "reserved": "DEFERRED",
            "native_excel": "UNVERIFIED",
        },
    )
    print("Verified", len(paths), "artifacts. Reserved numerical checks deferred.")


if __name__ == "__main__":
    verify()
