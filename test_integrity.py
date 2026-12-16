"""Destructive tests operate exclusively on temporary copies."""

import random
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import pytest

from audit_config import FILES, HERE, ROOT, VerificationError, digest, fingerprints
from development_book import development_book
from report_io import write
from target_reconstruction import enforce, reconcile, reconstruct
from verify import read, receipts, verify_numerics, verify_temporal


@pytest.mark.parametrize(
    "mutation,reason",
    [
        ("D21", "numerical_mismatch"),
        ("last", "numerical_mismatch"),
        ("random", "numerical_mismatch"),
        ("D3", "numerical_mismatch"),
        ("D11", "numerical_mismatch"),
        ("formula", "wrong_formula"),
        ("constant", "missing_formula"),
        ("no_cache", "missing_cache"),
        ("duplicate", "duplicate month"),
        ("swap", "client/metric"),
        ("zero", "unexpected_zero_cache"),
        ("reference", "wrong_formula"),
        ("error", "spreadsheet_error"),
        ("missing", "missing_consumption"),
        ("negative", "negative_production"),
    ],
)
def test_corrupt_xlsx(tmp_path, mutation, reason):
    file = FILES[0]
    path = tmp_path / file
    with ZipFile(development_book()) as src, ZipFile(path, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/worksheets/sheet3.xml":
                root = ET.fromstring(data)
                cells = {x.get("r"): x for x in root.iterfind(".//{*}c")}

                def value(key, cells=cells):
                    return cells[key].find("{*}v")

                c = cells["D21"]
                if mutation == "last":
                    mutation = "BJ28"
                if mutation == "random":
                    mutation = random.Random(132).choice(
                        [f"{x}{i}" for x in "DEFGHIJKLMN" for i in range(21, 29)]
                    )
                if mutation in ("formula", "reference"):
                    c.find("{*}f").text = "D12/D3" if mutation == "formula" else "#REF!"
                elif mutation == "constant":
                    c.remove(c.find("{*}f"))
                elif mutation == "no_cache":
                    c.remove(value("D21"))
                elif mutation == "duplicate":
                    value("D2").text = value("C2").text
                elif mutation == "swap":
                    value("A11").text, value("A12").text = (
                        value("A12").text,
                        value("A11").text,
                    )
                elif mutation == "zero":
                    value("D3").text = "0"
                elif mutation == "negative":
                    value("D3").text = "-1"
                elif mutation == "missing":
                    cells["D11"].remove(value("D11"))
                elif mutation == "error":
                    c.set("t", "e")
                    value("D21").text = "#REF!"
                else:
                    value(mutation).text = "999"
                data = ET.tostring(root)
            dst.writestr(name, data)
    fingerprints(tmp_path, {file: digest(path)})
    books = [openpyxl.load_workbook(path, data_only=b) for b in (False, True)]
    try:
        with pytest.raises(VerificationError, match=reason):
            enforce(reconstruct(*(w["Hist Cs_"] for w in books)))
    finally:
        for w in books:
            w.close()


@pytest.mark.parametrize("v", [True, float("nan"), float("inf"), "12", None])
def test_invalid_component(v):
    for idx in range(3):
        args = [2, 4, 2]
        args[idx] = v
        assert reconcile(*args)["exclusion_reason"]


def test_zero():
    assert reconcile(1, 0, 0)["numerical_match"]
    assert reconcile(1, 0, 0)["relative_error"] is None
    assert reconcile(0, 0, " ")["exclusion_reason"] == "zero_zero"
    assert reconcile(0, 1, " ")["exclusion_reason"] == "zero_positive"


@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing", "missing file"),
        ("empty", "empty file"),
        ("header", "header only"),
        ("deriv_empty", "empty file"),
        ("both", "empty file"),
        ("remove", "simulator missing"),
        ("duplicate", "duplicate identity"),
        ("unexpected", "unexpected"),
        ("calc", "inconsistent error"),
        ("python", "inconsistent error"),
        ("absolute", "inconsistent error"),
        ("tolerance", "tolerance expected"),
        ("column", "missing columns"),
        ("malformed", "malformed CSV"),
        ("nan", "nonfinite"),
        ("inf", "nonfinite"),
        ("deriv_remove", "derivative missing"),
        ("deriv_duplicate", "derivative duplicate"),
        ("deriv_value", "derivative discrepancy"),
        ("sulfate_calc", "failed parity"),
        ("wrong_h", "derivative changed"),
    ],
)
def test_bad_report(tmp_path, change, reason):
    for n in ("simulator_checks", "sensitivities"):
        shutil.copy(HERE / (n + ".csv"), tmp_path)
    name = (
        "sensitivities"
        if change.startswith("deriv") or change == "wrong_h"
        else "simulator_checks"
    )
    path = tmp_path / (name + ".csv")
    rows = read(tmp_path, name)
    if change == "missing":
        path.unlink()
    elif change in ("empty", "deriv_empty", "both"):
        path.write_text("")
        if change == "both":
            (tmp_path / "sensitivities.csv").write_text("")
    elif change == "header":
        path.write_text(path.read_text().splitlines()[0])
    elif change == "malformed":
        path.write_text(path.read_text() + '"broken')
    else:
        if change.endswith("remove"):
            rows.pop()
        elif change.endswith("duplicate"):
            rows[-1] = rows[0]
        elif change == "unexpected":
            rows[0]["test"] = "T99"
        elif change == "column":
            for row in rows:
                row.pop("calc")
        elif change in ("nan", "inf"):
            rows[0]["calc"] = change
        elif change == "deriv_value":
            rows[0]["analytic"] = "100"
        elif change == "wrong_h":
            rows[0]["h"] = "0.1"
        else:
            rows[0][change] = "100"
        write(name, rows, tmp_path)
    with pytest.raises(VerificationError, match=reason):
        verify_numerics(tmp_path)


@pytest.mark.parametrize(
    "field,reason",
    [
        ("splits", "inconsistent temporal split"),
        ("target_audit", "duplicate target"),
        ("reported_cs", "target mismatch"),
    ],
)
def test_temporal_corruption(tmp_path, field, reason):
    for n in ("target_audit", "splits"):
        rows = read(HERE, n)
        if field == n == "splits":
            rows[0]["block"] = "reserved"
        if field == n == "target_audit":
            rows.append(rows[0])
        if field == "reported_cs" and n == "target_audit":
            rows[0]["reported_cs"] = "900"
        write(n, rows, tmp_path)
    with pytest.raises(VerificationError, match=reason):
        verify_temporal(tmp_path)


def test_fingerprint():
    with pytest.raises(VerificationError, match="fingerprint"):
        fingerprints(ROOT, {FILES[0]: "bad"})


def test_stale(tmp_path):
    (tmp_path / ".execution.json").write_text(
        '{"audit":{"simulator_checks.csv":"old"},"started":0}'
    )
    shutil.copy(HERE / "simulator_checks.csv", tmp_path)
    with pytest.raises(VerificationError, match="stale"):
        receipts(tmp_path, set())


def test_optimized_failure(tmp_path):
    (tmp_path / "simulator_checks.csv").write_text("")
    result = subprocess.run(
        [
            sys.executable,
            "-O",
            "-c",
            f"from verify import verify,Path;verify(Path({str(tmp_path)!r}))",
        ],
        cwd=HERE,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and "simulator_checks empty file" in result.stderr


@pytest.mark.parametrize(
    "case,reason",
    [
        ("split_loss", "splits missing"),
        ("forged", "target mismatch"),
        ("protected", "protected data"),
        ("release", "inconsistent temporal split"),
    ],
)
def test_more_temporal_corruption(tmp_path, case, reason):
    for name in ("splits", "target_audit"):
        rows = read(HERE, name)
        if name == "splits":
            if case == "split_loss":
                rows.pop()
            if case == "release":
                rows[0]["label_release"] = "2019-02-01"
        else:
            if case == "protected":
                next(r for r in rows if r["verification_status"] == "DEFERRED")[
                    "reported_cs"
                ] = "12"
            if case == "forged":
                rows[0]["absolute_error"] = "0.1"
        write(name, rows, tmp_path)
    with pytest.raises(VerificationError, match=reason):
        verify_temporal(tmp_path)


@pytest.mark.parametrize(
    "name,field,match",
    [
        ("coverage_funnel", "count", "funnel"),
        ("date_resolution_audit", "selected", "sample size mismatch"),
        ("sample_size_audit", "shared_months", "sample size mismatch"),
        (
            "simulator_eligibility",
            "has_planning_time_inputs",
            "planning without complete evidence",
        ),
        ("mapping_registry", "eligibility_status", "unknown mapping promoted"),
    ],
)
def test_intersection_corruption(tmp_path, name, field, match):
    from verify import verify_intersections

    for n in (
        "target_audit",
        "coverage_funnel",
        "date_resolution_audit",
        "sample_size_audit",
        "simulator_eligibility",
        "mapping_registry",
    ):
        shutil.copy(HERE / (n + ".csv"), tmp_path)
    rows = read(tmp_path, name)
    if name == "coverage_funnel":
        next(r for r in rows if r["stage"] == "has_numeric_chemistry")[field] = "12"
    if name == "date_resolution_audit":
        next(r for r in rows if r["sheet"] == "2.2" and r["status"] == "resolved_dmy")[
            field
        ] = ""
    if name == "sample_size_audit":
        next(r for r in rows if r["sheet"] == "2.2")[field] = "1"
    if name == "simulator_eligibility":
        rows[0][field] = "True"
    if name == "mapping_registry":
        rows[0][field] = "eligible"
    write(name, rows, tmp_path)
    with pytest.raises(VerificationError, match=match):
        verify_intersections(tmp_path)


def test_reserved_caches_never_used():
    books = [
        openpyxl.load_workbook(development_book(), data_only=b) for b in (False, True)
    ]
    try:
        src, cache = [w["Hist Cs_"] for w in books]
        before = reconstruct(src, cache)
        for r in before:
            if r["verification_status"] == "DEFERRED":
                for key in ("production_cell", "consumption_cell", "reported_cs_cell"):
                    cache[r[key]] = float("nan")
        assert before == reconstruct(src, cache)
    finally:
        for w in books:
            w.close()


def test_merged_development_rejected():
    books = [
        openpyxl.load_workbook(development_book(), data_only=b) for b in (False, True)
    ]
    try:
        src, cache = [w["Hist Cs_"] for w in books]
        src.merge_cells("C21:D21")
        with pytest.raises(VerificationError, match="merged"):
            enforce(reconstruct(src, cache))
    finally:
        for w in books:
            w.close()
