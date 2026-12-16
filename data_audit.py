"""D1 structural audit. Run from project root. No supervised rows exported."""

import hashlib
import re
import statistics as st
from collections import Counter
from contextlib import closing
from functools import partial
from zipfile import ZipFile

import openpyxl
from openpyxl.utils import get_column_letter as letter

from audit_config import (
    FILES,
    ROOT,
    development,
    fingerprints,
    number,
    require,
    role,
)
from date_resolution import diagnostics, parse
from development_book import development_book
from mapping_registry import coverage as assess
from report_io import begin, finish, write
from target_reconstruction import enforce, reconstruct, summaries, xml_precision


def present(v: object) -> bool:
    return v is not None and str(v).strip() != ""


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
    safe = [v for v, m in zip(vals, when, strict=True) if sim or development(m)]
    missing = sum(not present(v) for v in safe)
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
        "original_data_type": str(Counter(type(v).__name__ for v in safe)),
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
        "missing_percentage": 100 * missing / len(safe) if safe else None,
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
        "remarks": "development missingness, value statistics only dated development or simulator",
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
        for year in sorted({m[:4] for m in when if development(m)}):
            sample = [
                v
                for v, m in zip(vals, when, strict=True)
                if development(m) and m.startswith(year)
            ]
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


def inventory_row(
    sid: str,
    file: str,
    digest: str,
    ws,
    orig,
    table: list,
    header: int,
    links: list,
    formulas: list,
    original_extent: str,
) -> dict:
    fs = [x for row in orig for x in row if x.data_type == "f"]
    cache_count = 0
    for x in fs:
        protected = (
            sid == "0.3"
            and x.row >= 21
            and role(table[1][x.column - 1].strftime("%Y-%m")) == "reserved"
        )
        value = None if protected else ws[x.coordinate].value
        cache_count += value is not None
        formulas.append(
            {
                "sheet": sid,
                "cell": x.coordinate,
                "expression": "'" + str(x.value),
                "cache_type": "DEFERRED" if protected else type(value).__name__,
                "cache_present": None if protected else present(value),
                "format": x.number_format,
                "external": "[" in str(x.value),
            }
        )
    meta = {
        "id": sid,
        "file": file,
        "sha256": digest,
        "sheets": len(orig.parent.sheetnames),
        "sheet": ws.title,
        "state": ws.sheet_state,
        "extent": original_extent,
        "rows": ws.max_row,
        "columns": ws.max_column,
        "header": header,
        "hidden_rows": [j for j, r in ws.row_dimensions.items() if r.hidden],
        "hidden_columns": [
            (j, c.min, c.max) for j, c in ws.column_dimensions.items() if c.hidden
        ],
        "merged": str(ws.merged_cells),
        "names": str(
            list(orig.parent.defined_names.items()) + list(orig.defined_names.items())
        ),
        "tables": str(list(ws.tables)),
        "external": links,
        "formula_count": len(fs),
        "cached": cache_count,
        "summary_rows": [
            j
            for j, row in enumerate(table, 1)
            if any(
                re.search(r"^(total|objectif|somme|moyenne)", str(v), re.IGNORECASE)
                for v in row[:3]
            )
        ],
        "repeated_headers": table[header:].count(table[header - 1]),
        "empty_rows": [
            j for j, row in enumerate(table, 1) if not any(map(present, row))
        ],
    }

    return meta


def profile_rows(
    sid: str,
    table: list,
    ws,
    field,
    meta: dict,
    issues: list,
    sources: dict,
    train: bool,
    file: str,
) -> tuple:
    dates = []
    primary = []
    observed = []
    offset = int(train)
    start = 4 if sid == "1.1" else offset + 1
    rows = [(j, r) for j, r in enumerate(table[1:], 2) if any(map(present, r))]
    sources[sid] = (file, ws.title, ws.parent.epoch, table[0], rows, start, offset)
    records = len(rows)
    for j, row in rows:
        dt, status = parse(row[offset], ws.parent.epoch)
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
            unload, flag = parse(row[2], ws.parent.epoch)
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
    devrows = [r for r, dt in zip(rows, dates, strict=True) if development(dt[:7])]
    meta.update(
        full_duplicates=len(devrows) - len({tuple(r) for j, r in devrows}),
        candidate_key="train + timestamp" if train else "timestamp",
        undated=dates.count(""),
        feature_cells=sum(number(v) for j, r in rows for v in r[start:]),
        with_numeric=sum(any(number(v) for v in r[start:]) for j, r in rows),
        distinct_vectors=len(
            {tuple(r[start:]) for j, r in devrows if any(number(v) for v in r[start:])}
        ),
    )

    return dates, primary, observed, records


def monthly_grid(
    sid: str,
    table: list,
    ws,
    orig,
    field,
    meta: dict,
    dictionary: list,
    issues: list,
    keys: dict,
    metrics: dict,
    targets: dict,
    yields: dict,
    by_cell: dict,
) -> tuple:
    spec = sid == "1.4"
    obj = sid == "2.5"
    hist = sid == "0.3"
    header = meta["header"]
    b = int(sid[0])
    records = 0
    dates = []
    primary = []
    observed = []
    left = {"0.2": 4, "2.3": 3, "1.4": 3, "2.5": 1}.get(sid, 2)
    grid = []
    spans = {r.min_row for r in ws.merged_cells.ranges if r.max_col - r.min_col >= 5}
    meta["merged_period_entries"] = 0
    for col in range(left):
        if spec and col != 1:
            continue
        labels = [row[col] for row in table[header:] if any(map(present, row))]
        field(
            table[header - 1][col] or ("scope" if col == left - 2 else "metric"),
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
            times = [parse(x, ws.parent.epoch)[0][:7] for x in table[1][left:]]
            if not all(times):
                raise ValueError((sid, "bad month", times))
        vals = row[left:]
        if sid == "0.2":
            require(metric == "Rendement industriel", "yield metric changed")
            for m, v in zip(times, vals, strict=True):
                if development(m):
                    require((group, m) not in yields, "duplicate yield key")
                    yields[group, m] = v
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
            {ws.cell(j, k).number_format for k in range(left + 1, len(row) + 1)},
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
            if hist and j >= 21 and role(m) == "reserved":
                # Structure only. Do not depend on formula cache existence or value.
                v = orig.cell(j, k).data_type == "f"
            if not present(v):
                if hist and j >= 21 and development(m):
                    issues.append(
                        {
                            "sheet": sid,
                            "row": j,
                            "field": m,
                            "status": by_cell[letter(k) + str(j)]["exclusion_reason"],
                        }
                    )
                continue
            records += 1
            primary.append((group, metric, m or k))
            if m:
                observed.append(m)
                grid.append((group, m))
            if hist and j >= 21:
                rec = by_cell[letter(k) + str(j)]
                if rec["eligibility_status"] == "candidate":
                    seen.append(m)
                else:
                    issues.append(
                        {
                            "sheet": sid,
                            "row": j,
                            "field": m,
                            "status": rec["exclusion_reason"],
                        }
                    )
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

    return dates, primary, observed, records


def relationships(
    counts: dict, joins: list, keys: dict, metrics: dict, targets: dict, splits: list
) -> None:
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


def profile_overlap(hidden: list, visible: list, epoch) -> list[dict]:
    """Check projection identity within each scope, without stacking source records."""
    common = sorted(set(hidden[0]) & set(visible[0]))
    records = []
    for window in ["inventory", "strict development"]:
        projected = []
        for table in (hidden, visible):
            indices = [table[0].index(k) for k in common]
            projected.append(
                [
                    tuple(r[k] for k in indices)
                    for r in table[1:]
                    if window == "inventory" or development(parse(r[0], epoch)[0][:7])
                ]
            )
        records.append(
            dict(
                left="2.1",
                right="2.2",
                key=f"{window} raw date and {len(common) - 1} common fields",
                **overlap(*projected),
            )
        )
    return records


def coverage_reports(
    sources: dict,
    profiles: dict,
    targets: dict,
    inventory: list,
    joins: list,
    target_rows: list,
    yields: dict,
) -> tuple:
    """Retain source-level counts separately from evidence-based eligibility."""
    coverage = []
    date_reports, groups = diagnostics(sources)
    date_rows = date_reports["date_resolution_audit"]
    records = {
        sid: [r for r in date_rows if r["sheet"] == sid and r["field"] == "record_day"]
        for sid in profiles
    }
    calendar = {
        policy: {r[field][:7] for r in records["2.2"] if r["development"] and r[field]}
        for policy, field in [("strict", "strict"), ("context", "selected")]
    }
    evidence = assess(target_rows, groups, records, yields, calendar)
    for sid, obs in profiles.items():
        info = next(r for r in inventory if r["id"] == sid)
        for scope in targets if sid.startswith("2") else [sid]:
            ms = targets.get(scope, [])
            eligible = [
                r
                for r in evidence["simulator_eligibility"]
                if sid == "2.2" and r["policy"] == "strict" and r["client"] == scope
            ]

            def measured(field: str, eligible: list = eligible) -> int | None:
                return (
                    len({r["month"] for r in eligible if r[field]})
                    if eligible
                    else None
                )

            coverage.append(
                {
                    "scope": scope,
                    "profile": sid,
                    "raw_shared_if_axis01": info["records"],
                    "development_distinct_vectors": info["distinct_vectors"],
                    "numeric_assay_candidates": info["with_numeric"],
                    "numeric_cells": info["feature_cells"],
                    "distinct_days": info["dates"],
                    "dated_profile_months": len(set(obs)),
                    "history_proxy_months": len(set(obs)),
                    "formula_backed_Cs": len(ms),
                    "label_months": len(set(ms)),
                    "calendar_overlap": len(set(ms) & set(obs)),
                    "verified_consumed_histories": measured(
                        "has_verified_consumption_attribution"
                    ),
                    "verified_full_simulator": measured(
                        "has_complete_simulator_inputs"
                    ),
                    "verified_planning": measured("has_planning_time_inputs"),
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
    return coverage, date_reports, evidence


def build() -> dict:
    """Read originals in formula and cache modes. Keep observations local."""
    fingerprints()
    inventory = []
    dictionary = []
    formulas = []
    splits = []
    joins = []
    sources = {}
    yields = {}
    by_cell = {}
    issues = []
    counts = {}
    keys = {}
    profiles = {}
    targets = {}
    metrics = {}
    months_by_field = []
    hidden = None
    for b, file in enumerate(FILES):
        digest = hashlib.sha256((ROOT / file).read_bytes()).hexdigest()
        with (
            closing(
                openpyxl.load_workbook(development_book() if b == 0 else ROOT / file)
            ) as raw,
            closing(
                openpyxl.load_workbook(
                    development_book() if b == 0 else ROOT / file, data_only=True
                )
            ) as cached,
        ):
            with ZipFile(ROOT / file) as archive:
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
                if sid == "0.3":
                    for col, dt in enumerate(table[1][2:], 2):
                        if role(dt.strftime("%Y-%m")) == "reserved":
                            for row in table[20:]:
                                row[col] = None
                train = b == 1 and i <= 3
                profile = train or b == 2 and i <= 2
                spec = sid == "1.4"
                obj = sid == "2.5"
                sim = sid == "0.1"
                hist = sid == "0.3"
                if hist:
                    target_rows = reconstruct(orig, ws)
                    enforce(target_rows)
                    by_cell = {r["reported_cs_cell"]: r for r in target_rows}
                axis = (
                    "unknown"
                    if sim
                    else "01"
                    if b == 0
                    else ("02?" if b == 1 else "01?")
                )
                header = 1 if profile or sim else 3 if spec or obj else 2
                meta = inventory_row(
                    sid,
                    file,
                    digest,
                    ws,
                    orig,
                    table,
                    header,
                    links,
                    formulas,
                    original_extent,
                )
                inventory.append(meta)
                dates = []
                observed = []
                records = 0
                primary = []

                field = partial(describe_field, meta, axis, dictionary, months_by_field)
                if profile:
                    dates, primary, observed, records = profile_rows(
                        sid, table, ws, field, meta, issues, sources, train, file
                    )
                    profiles[sid] = observed
                    keys[sid] = primary
                    if sid == "2.1":
                        hidden = table
                    if sid == "2.2":
                        joins.extend(profile_overlap(hidden, table, ws.parent.epoch))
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
                    dates, primary, observed, records = monthly_grid(
                        sid,
                        table,
                        ws,
                        orig,
                        field,
                        meta,
                        dictionary,
                        issues,
                        keys,
                        metrics,
                        targets,
                        yields,
                        by_cell,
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
        if digest != hashlib.sha256((ROOT / file).read_bytes()).hexdigest():
            raise ValueError("Workbook changed")
    relationships(counts, joins, keys, metrics, targets, splits)
    coverage, date_reports, evidence = coverage_reports(
        sources, profiles, targets, inventory, joins, target_rows, yields
    )
    calendar = sorted(set().union(*counts.values()))
    outputs = {
        "precision_check": xml_precision(development_book(), target_rows),
        "target_audit": target_rows,
        "target_reconciliation_summary": summaries(target_rows),
        "workbook_inventory": inventory,
        "formula_inventory": formulas,
        "data_dictionary": dictionary,
        "data_coverage": coverage,
        "splits": splits,
        "joins": joins,
        "issues": issues,
        "annual_diagnostics": months_by_field,
        **date_reports,
        **evidence,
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
    return outputs


def audit() -> None:
    begin("audit")
    outputs = build()
    for name, rows in outputs.items():
        write(name, rows)
    finish("audit", outputs)
    print("Candidate keys", len(outputs["splits"]))


if __name__ == "__main__":
    audit()
