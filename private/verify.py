"""Cross-check frozen report against original source coordinates."""

import csv
import hashlib
from collections import Counter
from pathlib import Path

import openpyxl
from data_audit import FILES, OUT, role


def read(name: str) -> list[dict]:
    with (OUT / f"{name}.csv").open() as source:
        return list(csv.DictReader(source))


def verify() -> None:
    """Check presence and keys only for reserved data."""
    inv = read("workbook_inventory")
    for file in FILES:
        digest = hashlib.sha256(Path(file).read_bytes()).hexdigest()
        rows = [r for r in inv if r["file"] == file]
        book = openpyxl.load_workbook(file, data_only=True)
        assert [r["sheet"] for r in rows] == book.sheetnames
        for r, ws in zip(rows, book, strict=True):
            assert r["sha256"] == digest and ws.dimensions == r["extent"]
            if r["id"] in ("1.1", "1.2", "1.3", "2.1", "2.2"):
                assert int(r["records"]) == ws.max_row - 1
    hist = openpyxl.load_workbook(FILES[0], data_only=True)["Hist Cs_"]
    assert abs(hist["C11"].value / hist["C3"].value - hist["C21"].value) < 1e-12
    expected = set()
    for j in range(3, 11):
        for k in range(3, 74):
            if hist.cell(j, k).value > 0:
                expected.add(
                    (hist.cell(j, 1).value, hist.cell(2, k).value.strftime("%Y-%m"))
                )
    splits = read("splits")
    assert (
        len(splits) == len(expected)
        and {(r["client"], r["month"]) for r in splits} == expected
    )
    assert all(
        role(r["month"]) == r["block"] and r["label_release"] == "unknown"
        for r in splits
    )
    assert (
        sum(
            int(r["development_slots"])
            for r in read("data_dictionary")
            if r["variable_role"] == "Cs"
        )
        == 8 * 60
    )
    assert all(
        r["passed"] == "True" for r in read("simulator_checks") + read("sensitivities")
    )
    print("Source checks passed", Counter(r["block"] for r in splits))


if __name__ == "__main__":
    verify()
