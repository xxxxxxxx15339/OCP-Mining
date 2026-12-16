"""Exposure, measurement and decision evidence, evaluated at the client-month grain."""

from collections import Counter
from datetime import datetime

from audit_config import FILES, number, require

PROXIES = {
    "e1": ("O", "feature_9160cc088e5c", "p2o5_proxy"),
    "e4": ("D", "feature_06ba777180c7", "cao_proxy"),
    "e15": ("S", "feature_9f45928fdf18", "rock_so4_proxy"),
}
CHEM = {"e1", "e4", "e15"}
OPERATING = {"d", "k", "eta"}
REQUIRED = {"B": CHEM | OPERATING | {"s"}, "C": CHEM | OPERATING | {"e3"}}
UNITS = {"eta": "fraction", "d": "g/L"}
NAMES = ("e4", "e1", "e15", "e3", "s", "d", "k", "eta")


def registry(yields: dict) -> list[dict]:
    """Anonymous fields have no signed crosswalk. Only yield has a named time series."""
    rows = []
    for j, name in enumerate(NAMES, 2):
        y = name == "eta"
        status = (
            "PROVISIONAL" if y else "UNKNOWN" if name.startswith("e") else "UNAVAILABLE"
        )
        rows.append(
            {
                "canonical_name": name,
                "simulator_cells": f"B{j}:C{j}",
                "source_workbook": FILES[0] if y else None,
                "source_sheet": "Rdmt_industriel Client" if y else None,
                "source_field": "Rendement industriel" if y else None,
                "source_scope": "Axe01 client" if y else "unknown",
                "physical_meaning": "industrial recovery candidate" if y else "unknown",
                "original_unit": "unknown",
                "canonical_unit": UNITS.get(name, "worksheet scale"),
                "measurement_basis": "unknown",
                "conversion_rule": "unverified",
                "mapping_status": status,
                "evidence": "label only" if y else "no verified historical crosswalk",
                "confidence_category": status,
                "temporal_granularity": "monthly" if y else "unknown",
                "measurement_timestamp": "month header" if y else "unknown",
                "availability_timestamp": "unknown",
                "planning_availability": "unknown",
                "recipe_computability": "unknown",
                "target_dependency": "unknown",
                "eligibility_status": "blocked",
                "exclusion_reason": "unverified basis and release" if y else "unmapped",
                "column_exists": bool(yields) if y else "unknown",
                "numeric_development": sum(number(v) for v in yields.values())
                if y
                else None,
            }
        )
        rows[-1]["excel_column"] = None
        if name in PROXIES:
            col, field, label = PROXIES[name]
            rows[-1].update(
                excel_column=col,
                source_field=field,
                physical_meaning=label,
                source_workbook=FILES[2],
                source_sheet="Sheet_02",
                source_scope="shared proxy",
                mapping_status="PROVISIONAL",
                evidence="project lead"
                if name == "e15"
                else "project lead + independent stored ratio checks (reported)",
                temporal_granularity="assay",
                confidence_category="identity only",
                exclusion_reason="unverified basis and release",
            )
        if name == "s":
            rows[-1]["physical_meaning"] = "free_sulfate"
    return rows


def compatible(name: str, e: dict, key: tuple) -> bool:
    """A VERIFIED assertion alone cannot substitute for row-level provenance."""
    if not (
        e.get("mapping_status") == "VERIFIED"
        and e.get("key") == key
        and e.get("evidence")
        and e.get("basis_verified") is True
        and e.get("meaning_verified") is True
        and e.get("aligned") is True
        and e.get("unit") == UNITS.get(name, "worksheet scale")
        and number(e.get("value"))
    ):
        return False
    if name in ("e1", "d", "k", "eta") and e["value"] <= 0:
        return False
    return name != "eta" or e["value"] <= 1


def before(e: dict, month: str) -> bool:
    try:
        return (
            e["planning_availability"] == "known"
            and e["target_dependency"] is False
            and datetime.fromisoformat(e["availability_timestamp"])
            < datetime.fromisoformat(month + "-01")
        )
    except (ValueError, TypeError, KeyError):
        return False


def eligibility(
    key: tuple,
    scenario: str,
    evidence: dict,
    calendar: bool,
    numeric: bool,
    valid: bool,
) -> dict:
    required = REQUIRED[scenario]
    verified = {
        name for name in required if compatible(name, evidence.get(name, {}), key)
    }
    chem = required - OPERATING - {"s"}
    mapped = chem <= verified
    attributed = mapped and all(evidence[n].get("consumed") is True for n in chem)
    complete = valid and numeric and calendar and attributed and verified == required
    planning = complete and all(before(evidence[n], key[1]) for n in required)
    return {
        "has_valid_target": valid,
        "has_calendar_overlap": calendar,
        "has_numeric_chemistry": numeric,
        "has_verified_chemistry_mapping": mapped,
        "has_verified_consumption_attribution": attributed,
        "has_verified_yield": "eta" in verified,
        "has_verified_operating_inputs": (required - chem) <= verified,
        "has_complete_simulator_inputs": complete,
        "has_planning_time_inputs": planning,
        "has_recipe_computable_inputs": planning
        and all(evidence[n].get("recipe_computable") is True for n in required),
        "missing": " ".join(sorted(required - verified)),
    }


def coverage(
    targets: list,
    groups: dict,
    profiles: dict,
    yields: dict,
    calendar: dict,
    evidence: dict | None = None,
) -> dict:
    """Compute joint and marginal counts by scenario. No probability multiplication."""
    mappings = registry(yields)
    source = {r["canonical_name"]: r for r in mappings}
    candidates = {
        (r["client"], r["month"])
        for r in targets
        if r["eligibility_status"] == "candidate"
    }
    dev = sorted(
        (r["client"], r["month"])
        for r in targets
        if r["verification_status"] == "VERIFIED"
    )
    require(bool(dev), "no verified development targets")
    observations = {}
    for key in dev:
        observations[key] = {
            n: r | {"value": yields.get(key) if n == "eta" else None, "key": key}
            for n, r in source.items()
        }
        if evidence:
            observations[key].update(evidence.get(key, {}))
    availability = []
    missing = []
    funnel = []
    details = []
    samples = []
    shared = []
    for name, r in source.items():
        verified = sum(compatible(name, observations[k][name], k) for k in dev)
        matched = sum(number(observations[k][name].get("value")) for k in dev)
        availability.append(
            {
                "key": name,
                "identified_cell": r["simulator_cells"],
                "meaning": r["physical_meaning"],
                "scale": r["original_unit"],
                "unit": r["canonical_unit"],
                "historical": r["mapping_status"],
                "preproduction": r["planning_availability"],
                "recipe": r["recipe_computability"],
                "operating": name in OPERATING | {"s"},
                "target_derived": r["target_dependency"],
                "aligned": "unverified",
                "backed_rows": len(dev),
                "matched": matched,
                "verified": verified,
                "percent_mapped": 100 * verified / len(dev),
            }
        )
        for scenario, names in REQUIRED.items():
            if name in names:
                missing.append(
                    {
                        "scenario": scenario,
                        "input": name,
                        "status": r["mapping_status"],
                        "verified": verified,
                        "unverified": len(dev) - verified,
                        "reason": r["exclusion_reason"],
                    }
                )
    for (sid, policy), pool in groups.items():
        history = set(pool)
        paired = [k for k in dev if sid.startswith("2.") and k[1] in history]
        per_month = Counter(k[1] for k in paired)
        vectors = {m: tuple(tuple(x) for x in pool[m]) for m in history}
        frequency = Counter(vectors.values())
        for m in sorted(history):
            shared.append(
                {
                    "sheet": sid,
                    "policy": policy,
                    "month": m,
                    "assays": len(pool[m]),
                    "clients": per_month[m],
                    "repeated_exposures": max(per_month[m] - 1, 0),
                    "matching_month_sequences": frequency[vectors[m]],
                    "attribution": "unknown",
                }
            )
        records = profiles[sid]
        days = {
            r["strict" if policy == "strict" else "selected"][:10]
            for r in records
            if r["development"]
            and r["strict" if policy == "strict" else "selected"]
            and r["numeric_assay"]
        }
        samples.append(
            {
                "sheet": sid,
                "policy": policy,
                "raw_inventory_rows": len(records),
                "n_assays": sum(map(len, pool.values())),
                "distinct_dates": len(days),
                "monthly_histories": len(history),
                "n_unique_histories": len(frequency),
                "n_client_months": len(dev) if sid.startswith("2.") else None,
                "n_calendar_months": len({k[1] for k in dev})
                if sid.startswith("2.")
                else None,
                "overlapping_client_months": len(paired),
                "shared_months": len(per_month),
                "potential_repeats": len(paired) - len(per_month),
                "verified_independent_histories": "UNKNOWN",
            }
        )
    for scenario in REQUIRED:
        for policy in ("strict", "context"):
            group = groups["2.2", policy]
            rows = []
            for key in dev:
                flags = eligibility(
                    key,
                    scenario,
                    observations[key],
                    key[1] in calendar[policy],
                    key[1] in group,
                    True,
                )
                rows.append(
                    dict(
                        client=key[0],
                        month=key[1],
                        scenario=scenario,
                        policy=policy,
                        **flags,
                    )
                )
            details.extend(rows)
            stages = {
                "historical_candidates": len(candidates),
                "development_candidates": sum(
                    r["eligibility_status"] == "candidate"
                    and r["verification_status"] != "DEFERRED"
                    for r in targets
                ),
            }
            stages.update(
                {k: sum(r[k] for r in rows) for k in rows[0] if k.startswith("has_")}
            )
            for stage, n in stages.items():
                denominator = (
                    len(candidates) if not stage.startswith("has_") else len(dev)
                )
                funnel.append(
                    {
                        "policy": policy,
                        "scenario": scenario,
                        "stage": stage,
                        "count": n,
                        "denominator": denominator,
                        "rate": n / denominator if denominator else None,
                        "evaluation_status": "UNKNOWN"
                        if not n and stage.startswith("has_verified")
                        else "COMPUTED",
                    }
                )
    return {
        "mapping_registry": mappings,
        "simulator_input_availability": availability,
        "missing_dependency_analysis": missing,
        "coverage_funnel": funnel,
        "simulator_eligibility": details,
        "sample_size_audit": samples,
        "shared_exposure_audit": shared,
    }
