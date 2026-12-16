"""Date policies independent of Cs. Contextual dates are retrospective only."""

import re
import statistics as st
from collections import Counter, defaultdict
from datetime import date, datetime
from itertools import pairwise

from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH, from_excel

from audit_config import DATE_VERSION, development, number, role


def parse(v: object, epoch: datetime = WINDOWS_EPOCH) -> tuple[str, str]:
    if isinstance(v, date):
        return v.isoformat(), "native"
    if number(v):
        if epoch == MAC_EPOCH and v == 0:
            return epoch.isoformat(), "serial"
        if v < 1 or (epoch == WINDOWS_EPOCH and 60 <= v < 61):
            return "", "invalid"
        try:
            return from_excel(v, epoch).isoformat(), "serial"
        except (OverflowError, ValueError):
            return "", "invalid"
    if v is None or not str(v).strip():
        return "", "missing"
    text = str(v).strip()
    if not re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        return "", "unsupported_format"
    try:
        dt = datetime.strptime(text, "%d/%m/%Y")
    except ValueError:
        return "", "invalid"
    if dt.day <= 12 and dt.day != dt.month:
        return "", "ambiguous"
    return dt.isoformat(), "text"


def resolve(
    values: list, epoch: datetime = WINDOWS_EPOCH, as_of: str | None = None
) -> list[dict]:
    """Use nearest original development days in source order. No recursive anchors."""
    rows = []
    for value in values:
        strict, kind = parse(value, epoch)
        a = b = ""
        if kind == "ambiguous":
            a, b = [
                datetime.strptime(str(value).strip(), fmt).isoformat()
                for fmt in ("%d/%m/%Y", "%m/%d/%Y")
            ]
        m = (strict or a)[:7]
        allowed = development(m) and (not as_of or max(strict, a, b) < as_of)
        rows.append(
            {
                "original": value,
                "kind": kind,
                "strict": strict,
                "candidate_dmy": a,
                "candidate_mdy": b,
                "selected": strict if not as_of or allowed else "",
                "status": "invalid_date" if kind == "invalid" else kind,
                "temporal_block": role(m)
                if m
                else "undated"
                if kind == "missing"
                else "invalid",
                "development": development(m),
                "policy_version": DATE_VERSION,
                "allowed": allowed,
                "planning_available": "unknown",
            }
        )
    anchors = [
        (i, r["strict"][:10])
        for i, r in enumerate(rows)
        if r["allowed"] and r["strict"]
    ]
    plus = sum(x[1] < y[1] for x, y in pairwise(anchors))
    minus = sum(x[1] > y[1] for x, y in pairwise(anchors))
    # Conservative diagnostic gate and local monotone segment check.
    reliable = max(plus, minus) > 0 and min(plus, minus) / (plus + minus) <= 0.01
    direction = "ascending" if plus > minus else "descending"
    step = 1 if plus > minus else -1
    pos = 0
    for i, r in enumerate(rows):
        while pos < len(anchors) and anchors[pos][0] < i:
            pos += 1
        prev = anchors[pos - 1][1] if pos else ""
        end = pos + int(bool(r["strict"] and r["allowed"]))
        nxt = anchors[end][1] if end < len(anchors) else ""
        r.update(
            order=direction if reliable else "unreliable",
            ascending_pairs=plus,
            descending_pairs=minus,
            previous=prev if r["allowed"] else "",
            following=nxt if r["allowed"] else "",
            evidence="original strict policy",
            dmy_consistent=None,
            mdy_consistent=None,
        )
        if r["kind"] != "ambiguous":
            continue
        r["evidence"] = "original development anchors only, retrospective"
        if not r["allowed"]:
            r.update(status="unresolved", evidence="outside permitted window")
            continue
        if not prev or not nxt:
            r["status"] = "insufficient_anchors"
            continue
        lo, hi = (prev, nxt) if step == 1 else (nxt, prev)
        dmy, mdy = [lo <= r[k][:10] <= hi for k in ("candidate_dmy", "candidate_mdy")]
        r.update(dmy_consistent=dmy, mdy_consistent=mdy)
        if not reliable:
            r["status"] = "unreliable_source_order"
        elif lo > hi:
            r["status"] = "conflicting_evidence"
        elif dmy and mdy:
            r["status"] = "both_candidates_consistent"
        elif not dmy and not mdy:
            r["status"] = "neither_candidate_consistent"
        else:
            choice = "dmy" if dmy else "mdy"
            r.update(status="resolved_" + choice, selected=r["candidate_" + choice])
    for r in rows:
        r["temporal_block"] = (
            role(r["selected"][:7])
            if r["selected"]
            else "undated"
            if r["kind"] in ("ambiguous", "missing")
            else "invalid"
        )
    return rows


def monthly(x: list) -> dict:
    vals = [v for v in x if number(v)]
    quartiles = st.quantiles(vals, n=4, method="inclusive") if len(vals) > 1 else None
    return {
        "n": len(vals),
        "missing": 1 - len(vals) / len(x) if x else None,
        "mean": st.mean(vals) if vals else None,
        "median": st.median(vals) if vals else None,
        "sd": st.stdev(vals) if len(vals) > 1 else None,
        "iqr": quartiles[2] - quartiles[0] if quartiles else None,
    }


def diagnostics(profiles: dict) -> tuple[dict, dict]:
    """Separate date-field inventory from development-only assay comparisons."""
    audit = []
    comparison = []
    sensitivity = []
    groups = {}
    for sid, (file, sheet, epoch, header, rows, start, offset) in profiles.items():
        for idx in [offset, 2] if start == 4 else [offset]:
            decisions = resolve([row[idx] for _, row in rows], epoch)
            for (j, row), r in zip(rows, decisions, strict=True):
                r.update(
                    numeric_assay=any(number(x) for x in row[start:]),
                    file=file,
                    worksheet=sheet,
                    sheet=sid,
                    row=j,
                    field=header[idx],
                )
                audit.append(r)
            for window in ("inventory", "development"):
                pairs = [
                    (row, r)
                    for (_, row), r in zip(rows, decisions, strict=True)
                    if window == "inventory" or r["development"]
                ]
                kinds = Counter(r["kind"] for _, r in pairs)
                for policy, field in [("strict", "strict"), ("context", "selected")]:
                    pool = defaultdict(list)
                    stamps = []
                    keys = []
                    for row, r in pairs:
                        t = r[field]
                        if not t:
                            continue
                        stamps.append(t)
                        keys.append((row[0] if offset else "", t))
                        if any(number(x) for x in row[start:]):
                            pool[t[:7]].append(row[start:])
                    counts = Counter({k: len(v) for k, v in pool.items()})
                    if policy == "strict":
                        base = counts
                    if idx == offset and window == "development":
                        groups[sid, policy] = pool
                    n = sum(counts.values())
                    initial = sum(base.values())
                    comparison.append(
                        {
                            "sheet": sid,
                            "field": header[idx],
                            "window": window,
                            "policy": policy,
                            "total": len(pairs),
                            "native": kinds["native"],
                            "serial": kinds["serial"],
                            "text": kinds["text"],
                            "ambiguous": kinds["ambiguous"],
                            "invalid": kinds["invalid"] + kinds["unsupported_format"],
                            "missing": kinds["missing"],
                            "resolved_dmy": sum(
                                r["status"] == "resolved_dmy" and policy == "context"
                                for _, r in pairs
                            ),
                            "resolved_mdy": sum(
                                r["status"] == "resolved_mdy" and policy == "context"
                                for _, r in pairs
                            ),
                            "unresolved": len(pairs) - len(stamps),
                            "numeric_retained": n,
                            "days": len({t[:10] for t in stamps}),
                            "months": len(pool),
                            "first": min(pool, default=""),
                            "last": max(pool, default=""),
                            "collisions": len(stamps) - len(set(stamps)),
                            "duplicate_keys": len(keys) - len(set(keys)),
                            "additional": n - initial,
                            "increase_pct": 100 * (n - initial) / initial
                            if initial
                            else None,
                            "months_affected": sum(
                                counts[k] != base[k] for k in counts
                            ),
                        }
                    )
        strict, context = groups[sid, "strict"], groups[sid, "context"]
        for m in sorted(set(strict) | set(context)):
            for col, name in enumerate(header[start:]):
                a, b = [
                    monthly([r[col] for r in group.get(m, [])])
                    for group in (strict, context)
                ]
                delta = abs(a["mean"] - b["mean"]) if a["n"] and b["n"] else None
                sensitivity.append(
                    dict(
                        sheet=sid,
                        month=m,
                        variable=name,
                        strict_rows=len(strict.get(m, [])),
                        context_rows=len(context.get(m, [])),
                        absolute_change=delta,
                        relative_change=delta / abs(a["mean"])
                        if delta is not None and a["mean"]
                        else None,
                        **{"strict_" + k: v for k, v in a.items()},
                        **{"context_" + k: v for k, v in b.items()},
                    )
                )
    impact = []
    for sid in profiles:
        affected = [
            r
            for r in sensitivity
            if r["sheet"] == sid and r["context_rows"] != r["strict_rows"]
        ]
        valid = [r for r in affected if r["relative_change"] is not None]
        deltas = [r["relative_change"] for r in valid]
        largest = max(valid, key=lambda r: r["relative_change"], default={})
        impact.append(
            {
                "sheet": sid,
                "affected_variable_months": len(affected),
                "defined_relative": len(valid),
                "changed_means": sum(v > 0 for v in deltas),
                "median_relative": st.median(deltas) if deltas else None,
                "maximum_relative": max(deltas, default=None),
                "maximum_month": largest.get("month"),
                "maximum_variable": largest.get("variable"),
            }
        )
    return {
        "date_sensitivity_summary": impact,
        "date_resolution_audit": audit,
        "date_policy_comparison": comparison,
        "monthly_date_sensitivity": sensitivity,
    }, groups
