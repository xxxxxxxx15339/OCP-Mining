"""D1 structural audit. Run from project root. No supervised rows exported."""

import csv
import hashlib
import re
import statistics as st
from collections import Counter
from datetime import date, datetime
from functools import partial
from pathlib import Path
from zipfile import ZipFile

import openpyxl
from openpyxl.utils import get_column_letter as letter
from openpyxl.utils.datetime import from_excel

FILES = ["Data_to_Complete_hackathon.xlsx", "dataset_01.xlsx", "dataset_02.xlsx"]
OUT = Path(__file__).resolve().parent / "reports"
END = "2024-11"
LOCK = "2024-01"


def write(name: str, rows: list[dict]) -> None:
    """Stable columns including sparse diagnostics."""
    OUT.mkdir(exist_ok=True)
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
        )
        writer.writeheader()
        writer.writerows(rows)


def present(v: object) -> bool:
    return v is not None and str(v).strip() != ""


def number(v: object) -> bool:
    return type(v) in (float, int)


def parse(v: object) -> tuple[str, str]:
    """Accept native dates and unambiguous day/month text only."""
    if isinstance(v, date):
        return v.isoformat(), "native"
    if number(v) and 40000 < v < 50000:
        return from_excel(v).isoformat(), "serial"
    if not present(v):
        return "", "missing"
    try:
        dt = datetime.strptime(str(v).strip(), "%d/%m/%Y")
        if dt.day <= 12 and dt.day != dt.month:
            return "", "ambiguous"
        return dt.isoformat(), "text"
    except ValueError:
        return "", "invalid"


def role(m: str) -> str:
    if not m or m > END:
        return "quarantine"
    if m >= LOCK:
        return "reserved"
    if m < "2022":
        return "warmup"
    return m[:4] + ("H1" if m[5:] <= "06" else "H2")


def overlap(a: list, b: list) -> dict:
    """Compare keys without joining observations."""
    x, y = set(a), set(b)
    return {
        "left_keys": len(x),
        "right_keys": len(y),
        "left_repeat": len(a) - len(x),
        "right_repeat": len(b) - len(y),
        "matched": len(x & y),
        "left_only": len(x - y),
        "right_only": len(y - x),
        "many_many": len(
            {k for k, n in Counter(a).items() if n > 1}
            & {k for k, n in Counter(b).items() if n > 1}
        ),
    }


def stats(values: list) -> dict:
    """Numeric summaries without type coercion."""
    x = [v for v in values if number(v)]
    if not x:
        return {}
    return {
        "zero_count": x.count(0),
        "negative_count": sum(v < 0 for v in x),
        "minimum": min(x),
        "maximum": max(x),
        "mean": st.mean(x),
        "median": st.median(x),
        "standard_deviation": st.stdev(x) if len(x) > 1 else None,
    }


def describe_field(
    meta: dict,
    axis: str,
    dictionary: list,
    months_by_field: list,
    name: str,
    ref: str,
    vals: list,
    scope: str,
    kind: str,
    when: list,
    formats: set,
    meaning: bool = False,
    simkey: str = "unknown",
) -> None:
    """Restrict historical and anonymous value statistics to development."""
    sid = meta["id"]
    file = meta["file"]
    header = meta["header"]
    sim = sid == "0.1"
    spec = sid == "1.4"
    profile = sid in {"1.1", "1.2", "1.3", "2.1", "2.2"}
    safe = [v for v, m in zip(vals, when, strict=True) if sim or m and m < LOCK]
    missing = sum(not present(v) for v in vals)
    known = (meaning and simkey not in {"e1", "e4", "e15", "e3"}) or kind in (
        "timestamp",
        "identifier",
    )
    availability_class = (
        "scenario-dependent"
        if sim
        else "target-derived"
        if kind == "Cs"
        else "post-production"
        if sid.startswith("0.")
        else "unknown"
    )
    item = {
        "source_file": file,
        "source_sheet": meta["sheet"],
        "original_column_name": name,
        "standardized_column_name": re.sub(r"\W+", "_", str(name).lower()).strip("_")
        or "unlabelled",
        "source_column_or_cell": ref,
        "industrial_axis": axis,
        "client_scope": scope,
        "physical_meaning": name if known else "unknown",
        "evidence_for_mapping": f"{sid} header {header}, {ref}",
        "unit": "g/L"
        if simkey == "d"
        else "fraction"
        if simkey == "eta" and sim
        else "unknown",
        "measurement_basis": "unknown",
        "original_data_type": str(Counter(type(v).__name__ for v in vals)),
        "proposed_data_type": "datetime"
        if kind == "timestamp"
        else "string"
        if kind == "identifier"
        else "numeric candidate",
        "observation_granularity": "scenario"
        if sim
        else "sample candidate"
        if profile
        else "scope x metric x month",
        "temporal_frequency": "irregular" if profile else "none" if sim else "monthly",
        "measurement_timestamp": "record_day"
        if profile
        else "none"
        if sim
        else "month header, year unknown"
        if sid == "2.5"
        else "month header",
        "availability_timestamp": "unknown",
        "missing_count": missing,
        "missing_percentage": 100 * missing / len(vals),
        "unique_count": len({v for v in safe if present(v)}) if safe else None,
        "aggregation_rule": "sum ACS / sum ACP if matched"
        if kind == "Cs"
        else "none established",
        "variable_role": kind,
        "simulator_input": simkey,
        "planning_availability": availability_class,
        "recipe_computability": "unknown",
        "mapping_status": "VERIFIED"
        if known
        else "PROVISIONAL"
        if sim or spec
        else "UNKNOWN",
        "potential_leakage": "exclude pending timing and lineage",
        "remarks": "all-row missingness, value statistics only dated development or simulator",
        "formats": str(sorted(formats)),
        "development_slots": len(safe),
        "censored_strings": sum(
            isinstance(v, str) and v.strip().startswith(("<", ">")) for v in safe
        ),
        "decimal_comma": sum(isinstance(v, str) and "," in v for v in safe),
        "numeric_text": sum(
            isinstance(v, str) and bool(re.fullmatch(r"[+-]?\d+([.,]\d+)?", v.strip()))
            for v in safe
        ),
    }
    if kind not in ("timestamp", "identifier") and not sim:
        item.update(stats(safe))
    dictionary.append(item)
    if profile:
        for year in sorted({m[:4] for m in when if m and m < LOCK}):
            sample = [v for v, m in zip(vals, when, strict=True) if m.startswith(year)]
            months_by_field.append(
                dict(
                    sheet=sid,
                    variable=name,
                    year=year,
                    n=len(sample),
                    missing=sum(not present(v) for v in sample),
                    **(stats(sample) if kind == "anonymous" else {}),
                )
            )


def audit() -> None:
    """Read originals in formula and cache modes. Keep observations local."""
    inventory = []
    dictionary = []
    formulas = []
    coverage = []
    splits = []
    joins = []
    availability = []
    issues = []
    counts = {}
    keys = {}
    profiles = {}
    targets = {}
    metrics = {}
    months_by_field = []
    for b, file in enumerate(FILES):
        digest = hashlib.sha256(Path(file).read_bytes()).hexdigest()
        raw = openpyxl.load_workbook(file)
        cached = openpyxl.load_workbook(file, data_only=True)
        with ZipFile(file) as archive:
            links = [
                n
                for n in archive.namelist()
                if "externalLinks" in n or "connections" in n
            ]
        for i, ws in enumerate(cached, 1):
            sid = f"{b}.{i}"
            orig = raw[ws.title]
            original_extent = ws.dimensions
            table = [list(row) for row in ws.values]
            train = b == 1 and i <= 3
            profile = train or b == 2 and i <= 2
            spec = sid == "1.4"
            obj = sid == "2.5"
            sim = sid == "0.1"
            hist = sid == "0.3"
            axis = (
                "unknown" if sim else "01" if b == 0 else ("02?" if b == 1 else "01?")
            )
            header = 1 if profile or sim else 3 if spec or obj else 2
            fs = [x for row in orig for x in row if x.data_type == "f"]
            for x in fs:
                value = ws[x.coordinate].value
                formulas.append(
                    {
                        "sheet": sid,
                        "cell": x.coordinate,
                        "expression": "'" + str(x.value),
                        "cache_type": type(value).__name__,
                        "cache_present": present(value),
                        "format": x.number_format,
                        "external": "[" in str(x.value),
                    }
                )
            meta = {
                "id": sid,
                "file": file,
                "sha256": digest,
                "sheets": len(raw.sheetnames),
                "sheet": ws.title,
                "state": ws.sheet_state,
                "extent": original_extent,
                "rows": ws.max_row,
                "columns": ws.max_column,
                "header": header,
                "hidden_rows": [j for j, r in ws.row_dimensions.items() if r.hidden],
                "hidden_columns": [
                    (j, c.min, c.max)
                    for j, c in ws.column_dimensions.items()
                    if c.hidden
                ],
                "merged": str(ws.merged_cells),
                "names": str(
                    list(raw.defined_names.items()) + list(orig.defined_names.items())
                ),
                "tables": str(list(ws.tables)),
                "external": links,
                "formula_count": len(fs),
                "cached": sum(ws[x.coordinate].value is not None for x in fs),
                "summary_rows": [
                    j
                    for j, row in enumerate(table, 1)
                    if any(
                        re.search(
                            r"^(total|objectif|somme|moyenne)", str(v), re.IGNORECASE
                        )
                        for v in row[:3]
                    )
                ],
                "repeated_headers": table[header:].count(table[header - 1]),
                "empty_rows": [
                    j for j, row in enumerate(table, 1) if not any(map(present, row))
                ],
            }
            inventory.append(meta)
            dates = []
            observed = []
            records = 0
            primary = []

            field = partial(describe_field, meta, axis, dictionary, months_by_field)
            if profile:
                offset = int(train)
                start = 4 if sid == "1.1" else offset + 1
                rows = [
                    (j, r) for j, r in enumerate(table[1:], 2) if any(map(present, r))
                ]
                records = len(rows)
                for j, row in rows:
                    dt, status = parse(row[offset])
                    if status not in ("native", "text"):
                        issues.append(
                            {
                                "sheet": sid,
                                "row": j,
                                "field": "record_day",
                                "status": status,
                            }
                        )
                    dates.append(dt)
                    if dt:
                        primary.append((row[0], dt) if train else dt)
                    if dt and any(number(v) for v in row[start:]):
                        observed.append(dt[:7])
                    if start == 4:
                        unload, flag = parse(row[2])
                        if not unload or dt and unload[:10] < dt[:10]:
                            issues.append(
                                {
                                    "sheet": sid,
                                    "row": j,
                                    "field": "unload_day",
                                    "status": flag if not unload else "earlier day",
                                }
                            )
                for col, name in enumerate(table[0]):
                    field(
                        name,
                        letter(col + 1),
                        [r[col] for j, r in rows],
                        sid,
                        "anonymous"
                        if col >= start
                        else "identifier"
                        if name.endswith("_id")
                        else "timestamp",
                        [d[:7] for d in dates],
                        {ws.cell(j, col + 1).number_format for j, r in rows},
                    )
                meta.update(
                    full_duplicates=records - len({tuple(r) for j, r in rows}),
                    candidate_key="train + timestamp" if train else "timestamp",
                    undated=dates.count(""),
                    feature_cells=sum(number(v) for j, r in rows for v in r[start:]),
                    with_numeric=sum(
                        any(number(v) for v in r[start:]) for j, r in rows
                    ),
                    distinct_vectors=len(
                        {
                            tuple(r[start:])
                            for j, r in rows
                            if any(number(v) for v in r[start:])
                        }
                    ),
                )
                profiles[sid] = observed
                keys[sid] = primary
                if sid == "2.1":
                    hidden = table
                if sid == "2.2":
                    common = sorted(set(hidden[0]) & set(table[0]))
                    projected = []
                    for source in (hidden, table):
                        indices = [source[0].index(k) for k in common]
                        projected.append(
                            [tuple(r[k] for k in indices) for r in source[1:]]
                        )
                    joins.append(
                        dict(
                            left="2.1",
                            right="2.2",
                            key=f"raw date and {len(common) - 1} common fields",
                            **overlap(*projected),
                        )
                    )
            elif sim:
                records = 2
                primary = ["B", "C"]
                for j, key in enumerate(
                    ["e4", "e1", "e15", "e3", "s", "d", "k", "eta", "cs"], 2
                ):
                    field(
                        table[j - 1][0],
                        f"B{j}:C{j}",
                        table[j - 1][1:],
                        "B,C",
                        "scenario output" if j == 10 else "scenario input",
                        ["", ""],
                        {ws.cell(j, c).number_format for c in (2, 3)},
                        key != "k",
                        key,
                    )
                meta.update(candidate_key="scenario column")
            else:
                left = {"0.2": 4, "2.3": 3, "1.4": 3, "2.5": 1}.get(sid, 2)
                grid = []
                spans = {
                    r.min_row
                    for r in ws.merged_cells.ranges
                    if r.max_col - r.min_col >= 5
                }
                meta["merged_period_entries"] = 0
                for col in range(left):
                    if spec and col != 1:
                        continue
                    labels = [
                        row[col] for row in table[header:] if any(map(present, row))
                    ]
                    field(
                        table[header - 1][col]
                        or ("scope" if col == left - 2 else "metric"),
                        letter(col + 1),
                        labels,
                        "row labels",
                        "identifier",
                        [""] * len(labels),
                        set(),
                    )
                    dictionary[-1].update(
                        observation_granularity="series",
                        temporal_frequency="none",
                        unique_count=len({x for x in labels if present(x)}),
                        measurement_timestamp="none",
                        planning_availability="unknown",
                    )
                field(
                    "period header",
                    f"{letter(left + 1)}{header}:{letter(ws.max_column)}{header}",
                    table[header - 1][left:],
                    "column labels",
                    "timestamp",
                    [""] * (ws.max_column - left),
                    set(),
                )
                dictionary[-1].update(
                    observation_granularity="period",
                    planning_availability="unknown",
                    unique_count=len(set(table[header - 1][left:])),
                )
                for j, row in enumerate(table[header:], header + 1):
                    if not any(map(present, row)):
                        continue
                    if spec:
                        pos = (j - 4) % 4
                        group = table[3 + pos][1] if j <= 6 else f"position {pos + 1}"
                        metric = table[2][1]
                        year = int(table[1 if j <= 6 else j - pos - 1][1])
                        times = [f"{year}-{k:02}" for k in range(1, 13)]
                    elif obj:
                        group = row[0]
                        metric = table[2][0]
                        times = [""] * 11
                    else:
                        group, metric = row[left - 2 : left]
                        times = [parse(x)[0][:7] for x in table[1][left:]]
                        if not all(times):
                            raise ValueError((sid, "bad month", times))
                    vals = row[left:]
                    if j in spans:
                        ranges = sorted(
                            (r for r in ws.merged_cells.ranges if r.min_row == j),
                            key=lambda r: r.min_col,
                        )
                        if any(
                            present(row[c])
                            for c in range(left, len(row))
                            if c + 1 not in {r.min_col for r in ranges}
                        ):
                            raise ValueError("Unexpected values outside merged periods")
                        vals = [row[r.min_col - 1] for r in ranges]
                        times = [times[r.min_col - left - 1] for r in ranges]
                    kind = (
                        "specification?"
                        if spec
                        else "objective"
                        if group == "Objectif"
                        else "Cs"
                        if hist and j >= 21
                        else "component"
                        if hist
                        else "yield"
                        if b == 0
                        else "anonymous KPI"
                    )
                    field(
                        metric,
                        f"{letter(left + 1)}{j}:{letter(len(row))}{j}",
                        vals,
                        group,
                        kind,
                        times,
                        {
                            ws.cell(j, k).number_format
                            for k in range(left + 1, len(row) + 1)
                        },
                        b == 0,
                        "eta?" if kind == "yield" else "unknown",
                    )
                    if j in spans:
                        dictionary[-1].update(
                            observation_granularity="merged period",
                            temporal_frequency="annual or partial",
                            measurement_timestamp="span in workbook_inventory.merged",
                        )
                        meta["merged_period_entries"] += sum(map(present, vals))
                        records += sum(map(present, vals))
                        primary.extend(
                            (group, metric, "span " + m)
                            for m, v in zip(times, vals, strict=True)
                            if present(v)
                        )
                        continue
                    dates.extend(times)
                    seen = []
                    for k, (m, v) in enumerate(zip(times, vals, strict=True), left + 1):
                        if not present(v):
                            if hist and j >= 21 and m <= END:
                                issues.append(
                                    {
                                        "sheet": sid,
                                        "row": j,
                                        "field": m,
                                        "status": "zero production"
                                        if table[j - 19][k - 1] == 0
                                        else "missing Cs",
                                    }
                                )
                            continue
                        records += 1
                        primary.append((group, metric, m or k))
                        if m:
                            observed.append(m)
                            grid.append((group, m))
                        if hist and j >= 21:
                            prod = table[j - 19][k - 1]
                            acid = table[j - 11][k - 1]
                            col = letter(k)
                            formula = orig.cell(j, k).value
                            expected = f'=IFERROR({col}{j - 10}/{col}{j - 18}," ")'
                            ok = (
                                number(v)
                                and number(prod)
                                and prod > 0
                                and number(acid)
                                and formula == expected
                                and m <= END
                            )
                            if not ok:
                                issues.append(
                                    {
                                        "sheet": sid,
                                        "row": j,
                                        "field": m,
                                        "status": "unbacked or invalid Cs",
                                    }
                                )
                            if ok:
                                seen.append(m)
                        elif m and number(v):
                            seen.append(m)
                    if kind == "Cs":
                        targets[group] = seen
                    if not spec and not obj:
                        metrics[f"{sid}/{metric}/{group}"] = seen
                keys[sid] = grid
                meta.update(
                    candidate_key="scope metric month",
                    series_rows=sum(any(map(present, r)) for r in table[header:]),
                )
            valid = [d for d in dates if d]
            meta.update(
                records=records,
                keys=len(set(primary)),
                duplicate_keys=len(primary) - len(set(primary)),
                first=min(valid, default=""),
                last=max(valid, default=""),
                dates=len({d[:10] for d in valid}),
                months=len(set(observed)),
                actual_candidates=sum(map(len, targets.values())) if hist else 0,
            )
            counts[sid] = Counter(observed)
        if digest != hashlib.sha256(Path(file).read_bytes()).hexdigest():
            raise ValueError("Workbook changed")
    from itertools import combinations

    for a, bid in combinations(counts, 2):
        joins.append(
            dict(
                left=a,
                right=bid,
                key="calendar only",
                **overlap(list(counts[a].elements()), list(counts[bid].elements())),
            )
        )
    for a, bid in [
        ("0.2", "0.3"),
        ("2.3", "2.4"),
        ("1.1", "1.2"),
        ("1.1", "1.3"),
        ("1.2", "1.3"),
    ]:
        joins.append(
            dict(
                left=a,
                right=bid,
                key="scope month or train timestamp",
                **overlap(keys[a], keys[bid]),
            )
        )
    for a, bid in combinations(metrics, 2):
        if a.split("/")[-1] == bid.split("/")[-1]:
            joins.append(
                dict(
                    left=a,
                    right=bid,
                    key="same scope month",
                    **overlap(metrics[a], metrics[bid]),
                )
            )
    for scope, ms in targets.items():
        counts[scope] = Counter(ms)
        if len(set(ms)) != len(ms):
            raise ValueError("Duplicate target key")
        for m in ms:
            splits.append(
                {
                    "axis": "01",
                    "client": scope,
                    "month": m,
                    "block": role(m),
                    "origin_exclusive": m + "-01",
                    "label_release": "unknown",
                    "usable_for_training": "blocked pending publication",
                    "exposure": "unknown prior work",
                }
            )
    for sid, obs in profiles.items():
        info = next(r for r in inventory if r["id"] == sid)
        for scope in targets if sid.startswith("2") else [sid]:
            ms = targets.get(scope, [])
            coverage.append(
                {
                    "scope": scope,
                    "profile": sid,
                    "raw_shared_if_axis01": info["records"],
                    "distinct_raw_vectors": info["distinct_vectors"],
                    "numeric_assay_candidates": info["with_numeric"],
                    "numeric_cells": info["feature_cells"],
                    "distinct_days": info["dates"],
                    "dated_profile_months": len(set(obs)),
                    "history_proxy_months": len(set(obs)),
                    "formula_backed_Cs": len(ms),
                    "label_months": len(set(ms)),
                    "calendar_overlap": len(set(ms) & set(obs)),
                    "verified_consumed_histories": 0,
                    "verified_full_simulator": 0,
                    "verified_planning": 0,
                }
            )
            joins.append(
                dict(
                    left=sid,
                    right=scope,
                    key="profile vs backed Cs month only",
                    **overlap(obs, ms),
                )
            )
    for row_number, key in enumerate(
        ["e4", "e1", "e15", "e3", "s", "d", "k", "eta"], 2
    ):
        y = key == "eta"
        match = (
            sum(
                len(set(ms) & set(metrics.get("0.2/Rendement industriel/" + scope, [])))
                for scope, ms in targets.items()
            )
            if y
            else 0
        )
        availability.append(
            {
                "key": key,
                "identified_cell": f"B{row_number}:C{row_number}",
                "meaning": "unknown"
                if key == "k" or key.startswith("e") and not y
                else "label only",
                "scale": "simulator only",
                "unit": {"d": "g/L", "eta": "fraction in simulator"}.get(
                    key, "unknown"
                ),
                "historical": "candidate" if y else "unmapped",
                "preproduction": "unknown",
                "recipe": "unverified",
                "operating": key in ("s", "d", "eta")
                or ("unknown" if key == "k" else False),
                "target_derived": "possible" if y else "unknown",
                "aligned": "calendar only" if y else "unknown",
                "backed_rows": sum(map(len, targets.values())),
                "matched": match,
                "percent_mapped": 100 * match / sum(map(len, targets.values())),
            }
        )
    calendar = sorted(set().union(*counts.values()))
    outputs = {
        "workbook_inventory": inventory,
        "formula_inventory": formulas,
        "data_dictionary": dictionary,
        "data_coverage": coverage,
        "splits": splits,
        "joins": joins,
        "issues": issues,
        "annual_diagnostics": months_by_field,
        "simulator_input_availability": availability,
        "monthly_counts": [
            {"series": k, "month": m, "count": v[m]}
            for k, v in counts.items()
            for m in calendar
        ],
    }
    outputs["input_map"] = [
        {
            k: r[k]
            for k in [
                "source_file",
                "source_sheet",
                "source_column_or_cell",
                "original_column_name",
                "client_scope",
                "mapping_status",
                "simulator_input",
                "planning_availability",
            ]
        }
        for r in dictionary
    ]
    for name, rows in outputs.items():
        write(name, rows)
    print(
        [(r["id"], r["records"], r["months"]) for r in inventory],
        len(splits),
        "candidate keys",
    )


if __name__ == "__main__":
    audit()
