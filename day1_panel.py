"""Development-only monthly exposure proxies. One outcome key per view."""

import calendar
import itertools
import statistics as st
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from math import fsum
from pathlib import Path

import openpyxl

from audit_config import FILES, ROOT, development, number, require
from date_resolution import monthly
from verify import read

WINDOWS = {"S0": [(0, 1.0)], "S1": [(1, 1.0)], "S2": [(0, 0.75), (1, 0.25)]}
PRIMARY = "strict.assay.S0"


def shift(month: str, lag: int) -> str:
    y, m = map(int, month.split("-"))
    y, m = divmod(y * 12 + m - 1 - lag, 12)
    return f"{y:04}-{m + 1:02}"


def ratio(acid: list, production: list) -> float:
    """All matched intervals contribute, including consumption during downtime."""
    require(
        len(acid) == len(production)
        and all(number(v) and v >= 0 for v in acid + production),
        "invalid component totals",
    )
    require(fsum(production) > 0, "zero production")
    return fsum(acid) / fsum(production)


def mass_grade(shipments: list) -> float:
    """One verified compatible mass per shipment. Not used for the untracked profiles."""
    require(len({s for s, _, _ in shipments}) == len(shipments), "repeated shipment")
    require(
        all(s and number(m) and m >= 0 and number(x) for s, m, x in shipments),
        "invalid shipment",
    )
    total = fsum(m for _, m, _ in shipments)
    require(total > 0, "zero mass")
    return fsum(m * x for _, m, x in shipments) / total


def unique(rows: list, fields: tuple) -> dict:
    index = {}
    for r in rows:
        k = tuple(r[f] for f in fields)
        require(k not in index, f"duplicate key {k}")
        index[k] = r
    return index


def clean(audit: Path) -> tuple:
    """Never repair raw cells in place. Retain original coordinates and quarantine reasons."""
    decisions = read(audit, "date_resolution_audit")
    dates = unique(
        [r for r in decisions if r["field"] == "record_day"], ("sheet", "row")
    )
    logs = []
    counts = []
    pools = defaultdict(list)
    names = []
    for b in (1, 2):
        with closing(
            openpyxl.load_workbook(ROOT / FILES[b], read_only=True, data_only=True)
        ) as w:
            for i, ws in enumerate(w.worksheets[: 3 if b == 1 else 2], 1):
                sid = f"{b}.{i}"
                source = iter(ws.values)
                header = next(source)
                start = 4 if sid == "1.1" else 2 if b == 1 else 1
                if sid == "2.2":
                    names = header[start:]
                observed = []
                keycounts = Counter()
                exact = Counter()
                for j, row in enumerate(source, 2):
                    d = dates[sid, str(j)]
                    in_dev = d["development"] == "True"
                    stamp = d["strict"]
                    key = (row[0] if b == 1 else sid, stamp)
                    if in_dev:
                        exact[row] += 1
                        if stamp:
                            keycounts[key] += 1
                    observed.append((j, row, d, key))
                actions = Counter()
                for j, row, d, key in observed:
                    in_dev = d["development"] == "True"
                    flags = []
                    if not in_dev:
                        flags.append("outside development or undated")
                    if d["status"] not in ("text", "native", "serial"):
                        flags.append(d["status"])
                    if in_dev and keycounts[key] > 1:
                        flags.append(
                            "repeated key retained, assay or revision unresolved"
                        )
                    if in_dev and exact[row] > 1:
                        flags.append("exact duplicate quarantined pending lineage")
                    cells = row[start:] if in_dev else ()
                    values = [v if number(v) else None for v in cells]
                    strings = [
                        str(v).strip() for v in cells if v is not None and not number(v)
                    ]
                    if strings:
                        flags.append("non-numeric excluded from numeric statistics")
                    if any(s.startswith(("<", ">")) for s in strings):
                        flags.append("censoring unresolved")
                    if any("," in s for s in strings):
                        flags.append("decimal convention unresolved")
                    if any(v is not None and v < 0 for v in values):
                        flags.append("negative review")
                    if values.count(None):
                        flags.append("incomplete")
                    if values.count(0):
                        flags.append("recorded zeros retained")
                    if row == header:
                        flags.append("repeated header")
                    if sid == "2.1":
                        flags.append("overlap, never stack")
                    used = []
                    for policy, field in [
                        ("strict", "strict"),
                        ("context", "selected"),
                    ]:
                        t = d[field]
                        if (
                            sid == "2.2"
                            and in_dev
                            and development(t[:7])
                            and any(number(x) for x in values)
                            and exact[row] <= 1
                            and row != header
                        ):
                            pools[policy, t[:7]].append((j, t, values))
                            used.append(policy)
                    action = "+".join(used) or (
                        "separate scope" if sid != "2.2" else "quarantine"
                    )
                    actions[action] += 1
                    logs.append(
                        {
                            "file": FILES[b],
                            "sheet": sid,
                            "row": j,
                            "action": action,
                            "flags": " | ".join(flags),
                            "unit": "unknown",
                            "missing": values.count(None) if in_dev else None,
                            "zeros": values.count(0) if in_dev else None,
                            "strict": d["strict"],
                            "context": d["selected"],
                            "availability": "unknown",
                            "resolution_evidence_day": d["following"]
                            if d["status"].startswith("resolved_")
                            else d["strict"][:10],
                            "lineage": "source workbook unchanged",
                        }
                    )
                counts.extend(
                    {"sheet": sid, "action": k, "rows": v}
                    for k, v in sorted(actions.items())
                )
    return logs, counts, pools, names


def aggregate(rows: list, names: list, weight: str) -> tuple:
    """Use the empirical assay distribution or daily means, separately for each field."""
    by_day = defaultdict(list)
    for _, stamp, vals in rows:
        by_day[stamp[:10]].append(vals)
    days = sorted(date.fromisoformat(x) for x in by_day)
    stamps = [x[1] for x in rows]
    details = []
    means = []
    for i, name in enumerate(names):
        raw = [r[2][i] for r in rows]
        sample = raw
        if weight == "day":
            sample = []
            for group in by_day.values():
                x = [r[i] for r in group if number(r[i])]
                sample.append(st.mean(x) if x else None)
        summary = monthly(sample)
        means.append(summary["mean"])
        details.append(
            dict(
                variable=name,
                raw_numeric=sum(map(number, raw)),
                unit="unknown",
                **summary,
            )
        )
    meta = {
        "assays": len(rows),
        "days": len(days),
        "span_days": (days[-1] - days[0]).days,
        "max_gap_days": max(
            ((b - a).days for a, b in itertools.pairwise(days)), default=None
        ),
        "day_coverage": len(days) / calendar.monthrange(days[0].year, days[0].month)[1],
        "first": min(stamps),
        "last": max(stamps),
        "source_rows": " ".join(str(r[0]) for r in rows),
        "missing_fraction": sum(r[2].count(None) for r in rows)
        / (len(names) * len(rows)),
    }
    return means, details, meta


def align(histories: dict, scope: str, m: str, scenario: str) -> tuple:
    refs = [(histories.get((scope, shift(m, lag))), w) for lag, w in WINDOWS[scenario]]
    if any(r is None for r, _ in refs):
        return (
            [],
            [],
            "missing "
            + ",".join(
                shift(m, lag)
                for lag, _ in WINDOWS[scenario]
                if (scope, shift(m, lag)) not in histories
            ),
        )
    means = [
        fsum(v * w for v, (_, w) in zip(xs, refs, strict=True))
        if all(map(number, xs))
        else None
        for xs in zip(*(r["means"] for r, _ in refs), strict=True)
    ]
    return (
        [r for r, _ in refs],
        means,
        "" if any(map(number, means)) else "no complete field",
    )


def panels(spine: list, pools: dict, names: list) -> dict:
    """History IDs identify analytical proxies, not physical consumption lots."""
    require(len(names) == len(set(names)), "duplicate chemical headers")
    unique(spine, ("axis", "client", "month"))
    require(all(development(r["month"]) for r in spine), "nondevelopment outcome")
    periods = sorted({r["month"] for r in spine})
    frequencies = Counter(r["month"] for r in spine)
    histories = {}
    stats = []
    catalog = []
    aligned = []
    joins = []
    effects = []
    primary = []
    alts = []
    reference = {}
    for policy in ("strict", "context"):
        for weight in ("assay", "day"):
            scope = f"2.2.{policy}.{weight}"
            for (source, m), rows in sorted(pools.items()):
                if policy != source:
                    continue
                means, details, meta = aggregate(rows, names, weight)
                hid = scope + "." + m
                histories[scope, m] = dict(history_id=hid, means=means, **meta)
                catalog.append(
                    dict(
                        history_id=hid,
                        source="2.2",
                        policy=policy,
                        weight=weight,
                        month=m,
                        **meta,
                    )
                )
                stats.extend(dict(history_id=hid, **r) for r in details)
            for scenario in WINDOWS:
                view = f"{policy}.{weight}.{scenario}"
                index = {}
                deltas = []
                matched = 0
                for m in periods:
                    components, means, reason = align(histories, scope, m, scenario)
                    hid = view + "." + m if not reason else None
                    if not reason:
                        matched += frequencies[m]
                        aligned.append(
                            dict(
                                aligned_id=hid,
                                month=m,
                                view=view,
                                **dict(zip(names, means, strict=True)),
                            )
                        )
                        for name, value in zip(names, means, strict=True):
                            if view == PRIMARY:
                                reference[m, name] = value
                            base = reference.get((m, name))
                            if number(base) and base and number(value):
                                deltas.append(abs(value - base) / abs(base))
                    quality = []
                    if reason:
                        quality.append(reason)
                    if any(x["missing_fraction"] for x in components):
                        quality.append("missing cells")
                    if None in means:
                        quality.append("undefined fields")
                    index[m] = {
                        "view": view,
                        "policy": policy,
                        "weight": weight,
                        "scenario": scenario,
                        "aligned_id": hid,
                        "history_ids": " ".join(r["history_id"] for r in components),
                        "source": "2.2",
                        "input_start": min(
                            (r["first"] for r in components), default=None
                        ),
                        "input_end": max((r["last"] for r in components), default=None),
                        "assays": sum(r["assays"] for r in components)
                        if components
                        else None,
                        "days": sum(r["days"] for r in components)
                        if components
                        else None,
                        "missing_fraction": max(
                            (r["missing_fraction"] for r in components), default=None
                        ),
                        **{
                            f"mean_{k}": v
                            for k, v in zip(
                                names, means or [None] * len(names), strict=True
                            )
                        },
                        "fields_available": sum(map(number, means)),
                        "quality": " | ".join(quality) or "complete proxy",
                        "availability": "unknown",
                        "attribution": "unverified",
                        "hindsight": bool(hid),
                        "historical_forecast": False,
                        "recipe": False,
                        "reason": reason
                        or "proxy only, release and consumption unverified",
                    }
                joined = [r | index[r["month"]] for r in spine]
                unique(joined, ("axis", "client", "month"))
                (primary if view == PRIMARY else alts).extend(joined)
                n = len(spine)
                joins.append(
                    {
                        "view": view,
                        "cardinality": "many to one",
                        "spine": n,
                        "joined": len(joined),
                        "matched": matched,
                        "unmatched": n - matched,
                        "dropped": n - len(joined),
                        "multiplied": len(joined) - n,
                        "distinct_aligned": sum(r["hindsight"] for r in index.values()),
                    }
                )
                effects.append(
                    {
                        "view": view,
                        "reference": PRIMARY,
                        "matched": matched,
                        "monthly_histories": sum(
                            r["hindsight"] for r in index.values()
                        ),
                        "defined_relative_pairs": len(deltas),
                        "median_absolute_relative_change": st.median(deltas)
                        if deltas
                        else None,
                        "max_absolute_relative_change": max(deltas, default=None),
                    }
                )
    return {
        "monthly_panel": primary,
        "alternative_panels": alts,
        "history_catalog": catalog,
        "monthly_fields": stats,
        "aligned_chemistry": aligned,
        "join_audit": joins,
        "alignment_sensitivity": effects,
    }
