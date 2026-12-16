"""Independent Calc run on isolated copies of the two Excel formula columns."""

import subprocess
import tempfile
from pathlib import Path

import openpyxl

from audit_config import ATOL, CASES, OUT, require
from development_book import development_book
from report_io import begin, finish, write
from simulator import sensitivities, simulate


def calculate(out: Path = OUT) -> dict:
    """Recalculate original formulas without including other sheets or links."""
    from contextlib import ExitStack

    with ExitStack() as stack:
        return recalculate(out, stack)


def recalculate(out: Path, stack) -> dict:
    src = openpyxl.load_workbook(development_book())["Cs ACS SIMULATOR"]
    stack.callback(src.parent.close)
    cache = openpyxl.load_workbook(development_book(), data_only=True)[src.title]
    stack.callback(cache.parent.close)
    expected = {"C6": "=IF(C5<0.6,32,IF(C5<=0.8,35,38))"}
    for c in "BC":
        expected[c + "10"] = (
            f"=(98/56*0.991*0.98*{c}2/{c}3-98/96*{c}4/{c}3+1/{c}8/{c}7*{c}6*98/96)/{c}9"
        )
    if {
        x.coordinate: x.value for row in src for x in row if x.data_type == "f"
    } != expected:
        raise ValueError("Formula drift. Review before recalculation.")
    book = openpyxl.Workbook()
    stack.callback(book.close)
    book.remove(book.active)
    cases = [
        {},
        {5: 0.59999, 9: 0.88},
        {5: 0.6, 9: 0.9},
        {5: 0.60001},
        {5: 0.79999},
        {5: 0.80001, 9: 0.96},
        {5: 1.0, 2: 50, 3: 29},
    ]
    for i, changes in enumerate(cases):
        sheet = book.create_sheet(f"T{i}")
        for row in src:
            for x in row:
                if x.column > 1 and x.row > 1:
                    if x.data_type not in ("n", "f"):
                        raise ValueError(x.coordinate)
                    sheet[x.coordinate] = (
                        changes.get(x.row, x.value) if x.column == 3 else x.value
                    )
                    sheet[x.coordinate].number_format = x.number_format
    checks = []
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        tmp = Path(folder).resolve()
        file = tmp / "cases.xlsx"
        book.save(file)
        subprocess.run(
            [
                "libreoffice",
                "-env:UserInstallation=" + (tmp / "profile").as_uri(),
                "--headless",
                "--convert-to",
                "xlsx",
                "--outdir",
                str(tmp / "result"),
                str(file),
            ],
            check=True,
            timeout=90,
        )
        ref = openpyxl.load_workbook(tmp / "result" / file.name, data_only=True)
        stack.callback(ref.close)
        for i, sheet in enumerate(book):
            for c in "BC" if i == 0 else "C":
                args = {
                    key: sheet[f"{c}{r}"].value
                    for key, r in zip(
                        ["e4", "e1", "e15", "d", "k", "eta"],
                        [2, 3, 4, 7, 8, 9],
                        strict=True,
                    )
                }
                if c == "B":
                    args["s"] = sheet["B6"].value
                else:
                    args["e3"] = sheet["C5"].value
                result = simulate(**args, scenario=c, unit="fraction")
                target = ref[sheet.title][c + "10"].value
                diff = abs(target - result.cs)
                checks.append(
                    {
                        "test": sheet.title + c,
                        "scenario": c,
                        "inputs": str(args),
                        "unit": "fraction",
                        "sulfate_python": float(result.sulfate),
                        "sulfate_calc": ref[sheet.title][c + "6"].value,
                        "excel_cache_unverified": cache[c + "10"].value
                        if not i
                        else None,
                        "calc": target,
                        "python": result.cs,
                        "absolute": diff,
                        "relative": diff / abs(target) if target else None,
                        "tolerance": ATOL,
                        "passed": diff <= ATOL
                        and result.sulfate == ref[sheet.title][c + "6"].value,
                        "reference": "LibreOffice independent recalculation",
                    }
                )

    require(tuple(r["test"] for r in checks) == CASES, "parity case drift")
    deriv = sensitivities()
    require(
        bool(deriv) and all(r["passed"] for r in checks + deriv), "Numerical mismatch"
    )
    return {"simulator_checks": checks, "sensitivities": deriv}


def parity() -> None:
    begin("parity")
    reports = calculate()
    for name, rows in reports.items():
        write(name, rows)
    finish("parity", reports)


if __name__ == "__main__":
    parity()
