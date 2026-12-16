"""Reconcile development caches against source components. Never evaluate reserved outcomes."""

from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.worksheet import Worksheet

from audit_config import ATOL, FILES, development, months, number, require, role

# Exceptions explicitly inspected on the fingerprinted baseline, indexed by target cell.
ZERO = {
    "AX23": "zero_zero",
    "AY23": "zero_zero",
    "R26": "zero_zero",
    "P27": "zero_positive",
    "Q27": "zero_positive",
    "AY28": "zero_zero",
}


def reconcile(prod: object, acid: object, reported: object) -> dict:
    """Numerical check on development only. Relative error undefined at zero."""
    out = {
        "production_valid": number(prod) and prod > 0,
        "consumption_valid": number(acid) and acid >= 0,
        "reported_cs_valid": number(reported),
        "reconstructed_cs": None,
        "reported_cs": reported if number(reported) else None,
        "absolute_error": None,
        "relative_error": None,
        "numerical_match": None,
        "exclusion_reason": "",
        "plausibility_flag": "",
    }

    def reject(reason: str) -> dict:
        return out | {"exclusion_reason": reason}

    for name, v in [("production", prod), ("consumption", acid)]:
        if v is None or isinstance(v, str) and not v.strip():
            return reject("missing_" + name)
        if not number(v):
            return reject("invalid_" + name)
        if v < 0:
            return reject("negative_" + name)
    if prod == 0:
        if not isinstance(reported, str) or reported.strip():
            return reject("unexpected_zero_cache")
        return reject("zero_positive" if acid else "zero_zero")
    ref = acid / prod
    if not number(ref):
        return reject("nonfinite_ratio")
    out.update(reconstructed_cs=ref, plausibility_flag="zero_acid" if acid == 0 else "")
    if reported is None:
        return reject("missing_cache")
    if isinstance(reported, str) and not reported.strip():
        return reject("empty_IFERROR")
    if not number(reported):
        return reject("invalid_cache")
    error = abs(reported - ref)
    out.update(
        absolute_error=error,
        relative_error=error / abs(ref) if ref else None,
        numerical_match=error <= ATOL,
    )
    return out if error <= ATOL else reject("numerical_mismatch")


def reconstruct(raw: Worksheet, cache: Worksheet) -> list[dict]:
    """Check the three labelled series independently before pairing by column."""
    require(raw.title == cache.title == "Hist Cs_", "unexpected target sheet")
    index = {}
    for k in range(3, raw.max_column + 1):
        dt = raw.cell(2, k).value
        require(
            isinstance(dt, date) and dt.day == 1 and dt == cache.cell(2, k).value,
            f"invalid month header {k}",
        )
        month = dt.strftime("%Y-%m")
        require(month not in index, f"duplicate month {month}")
        index[month] = k
    require(
        [m for m in index if m in months()] == months(),
        "missing or reordered historical month",
    )
    merged = {x for r in raw.merged_cells.ranges for x in r.cells}
    rows = []
    for j in range(3, 11):
        client = raw.cell(j, 1).value
        require(client == f"Client{j - 2:02}_Axe01", f"client identity row {j}")
        for r, label in [
            (j, "ACP produced"),
            (j + 8, "ACS consummed"),
            (j + 18, "Cs ACS"),
        ]:
            for ws in (raw, cache):
                require(
                    ws.cell(r, 1).value == client and ws.cell(r, 2).value == label,
                    f"client/metric mismatch row {r}",
                )
        for m, k in index.items():
            col = letter(k)
            p, a, c = [col + str(r) for r in (j, j + 8, j + 18)]
            is_merged = any((r, k) in merged for r in (2, j, j + 8, j + 18))
            formula = raw[c].data_type == "f"
            valid = formula and raw[c].value == f'=IFERROR({a}/{p}," ")'
            block = role(m)
            row = {
                "source_file": FILES[0],
                "source_sheet": raw.title,
                "client": client,
                "month": m,
                "temporal_block": block,
                "production_cell": p,
                "consumption_cell": a,
                "reported_cs_cell": c,
                "formula_present": formula,
                "formula_structure_valid": valid,
                "tolerance": ATOL,
                "merged": is_merged,
            }
            reason = ""
            if block == "quarantine":
                reason = "merged_quarantine" if is_merged else "outside_calendar"
                status = "QUARANTINE"
            elif is_merged or not valid:
                reason = (
                    "merged"
                    if is_merged
                    else "wrong_formula"
                    if formula
                    else "missing_formula"
                )
                status = "FAILED"
            elif block == "reserved":
                status = "DEFERRED"
                if any(raw[x].value is None for x in [p, a]):
                    reason = "missing_component"
                    status = "FAILED"
            else:
                values = reconcile(cache[p].value, cache[a].value, cache[c].value)
                row.update(values)
                reason = values["exclusion_reason"]
                if any(
                    raw[x].data_type == "f" or raw[x].value != cache[x].value
                    for x in [p, a]
                ):
                    reason = "component_source"
                if any(cache[x].data_type == "e" for x in (a, p, c)):
                    reason = "spreadsheet_error"
                status = "FAILED" if reason else "VERIFIED"
                if reason and reason == ZERO.get(c):
                    status = "EXCLUDED"
                elif c in ZERO:
                    status = "FAILED"
                    reason = "changed_baseline_exclusion"
            row.update(
                exclusion_reason=reason,
                verification_status=status,
                eligibility_status="candidate"
                if status in ("VERIFIED", "DEFERRED")
                else "excluded",
            )
            rows.append(row)
    return rows


def enforce(rows: list[dict]) -> None:
    require(bool(rows), "empty target audit")
    seen = set()
    for r in rows:
        key = r["client"], r["month"]
        require(key not in seen, f"duplicate target key {key}")
        seen.add(key)
        require(
            r["verification_status"] != "FAILED",
            f"target {r['reported_cs_cell']} {r['exclusion_reason']}",
        )


def summaries(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for r in rows:
        if r["temporal_block"] == "quarantine":
            continue
        labels = ["overall", r["client"], r["temporal_block"]]
        if development(r["month"]):
            labels.append("development")
        for group in labels:
            groups[group].append(r)
    result = []
    for group, items in groups.items():
        errors = [
            r["absolute_error"] for r in items if r.get("absolute_error") is not None
        ]
        relative = [
            r["relative_error"] for r in items if r.get("relative_error") is not None
        ]
        reasons = [r["exclusion_reason"] for r in items]
        result.append(
            {
                "group": group,
                "theoretical_slots": len(items),
                "candidates": sum(
                    r["eligibility_status"] == "candidate" for r in items
                ),
                "verified_development": sum(
                    r["verification_status"] == "VERIFIED" for r in items
                ),
                "reserved_keys": sum(
                    r["verification_status"] == "DEFERRED" for r in items
                ),
                "excluded": sum(bool(s) for s in reasons),
                "numerical_checked": len(errors),
                "numerical_status": "DEFERRED"
                if group == "reserved"
                else "DEVELOPMENT_ONLY",
                "zero_with_acid": reasons.count("zero_positive"),
                "zero_without_acid": reasons.count("zero_zero"),
                "zero_production": sum(s.startswith("zero_") for s in reasons),
                "missing_components": sum(
                    s
                    in (
                        "missing_component",
                        "missing_production",
                        "missing_consumption",
                    )
                    for s in reasons
                ),
                "formula_inconsistencies": sum(
                    not r["formula_structure_valid"] for r in items
                ),
                "invalid_cache": sum(
                    s
                    in (
                        "missing_cache",
                        "invalid_cache",
                        "empty_IFERROR",
                        "spreadsheet_error",
                        "numerical_mismatch",
                    )
                    for s in reasons
                ),
                "numerical_mismatches": reasons.count("numerical_mismatch"),
                "maximum_absolute_error": max(errors, default=None),
                "mean_absolute_error": mean(errors) if errors else None,
                "maximum_relative_error": max(relative, default=None),
            }
        )
    return result


def xml_precision(path: "Path", rows: list[dict]) -> list[dict]:
    """Independent development check using serialized decimal strings, bypassing openpyxl."""
    from decimal import Decimal, localcontext
    from xml.etree import ElementTree
    from zipfile import ZipFile

    wanted = {
        r[k]
        for r in rows
        if r["verification_status"] == "VERIFIED"
        for k in ("production_cell", "consumption_cell", "reported_cs_cell")
    }
    with ZipFile(path) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet3.xml"))
    values = {
        c.get("r"): Decimal(c.findtext("{*}v"))
        for c in sheet.iterfind(".//{*}c")
        if c.get("r") in wanted
    }
    errors = []
    with localcontext() as ctx:
        ctx.prec = 40
        for r in rows:
            if r["verification_status"] != "VERIFIED":
                continue
            p, a, c = [
                values[r[k]]
                for k in ("production_cell", "consumption_cell", "reported_cs_cell")
            ]
            error = abs(c - a / p)
            require(
                error <= Decimal(str(ATOL)),
                f"XML reconciliation failed {r['reported_cs_cell']}",
            )
            r["decimal_xml_absolute_error"] = str(error)
            errors.append(error)
    require(bool(errors), "No XML development comparisons")
    return [
        {
            "method": "XML decimal, precision 40",
            "comparisons": len(errors),
            "max_abs": str(max(errors)),
            "tolerance": ATOL,
        }
    ]
