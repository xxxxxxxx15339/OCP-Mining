"""Independent client, economic and readiness checks. Absence of a rule is unknown."""

import re
from dataclasses import dataclass

import pandas as pd

from audit_config import HERE, require
from day3_materials import GATES, require_recipe
from day4.data import D3
from day4.service import BLOCKED, number


@dataclass(frozen=True)
class Rule:
    client: str
    property: str
    minimum: float | None
    maximum: float | None
    unit: str
    basis: str
    hardness: str
    start: str
    end: str
    source: str
    status: str


@dataclass(frozen=True)
class Cost:
    route: str
    component: str
    amount: float | None
    currency: str
    quantity_basis: str
    client: str
    start: str
    end: str
    source: str
    status: str


def month(text):
    return (
        isinstance(text, str)
        and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text) is not None
    )


def applies(record, client, period):
    return (
        record.status == "VERIFIED"
        and bool(record.source)
        and record.client == client
        and bool(client)
        and all(month(k) for k in [record.start, record.end, period])
        and record.start <= period <= record.end
    )


def quality(profile, rules, client, period):
    """Profile maps property to (value, unit, basis). Supply the complete client rule set."""
    report = []
    for rule in rules:
        prop = rule.property
        item = profile.get(prop)
        lo, hi = rule.minimum, rule.maximum
        lower = upper = None
        if (
            not applies(rule, client, period)
            or rule.hardness not in ["hard", "soft"]
            or not prop
        ):
            state = "UNVERIFIED SPECIFICATION"
        elif not rule.unit or not rule.basis or "UNKNOWN" in (rule.unit, rule.basis):
            state = "UNVERIFIED BASIS"
        elif (
            (lo is None and hi is None)
            or any(v is not None and not number(v) for v in (lo, hi))
            or (lo is not None and hi is not None and lo > hi)
        ):
            state = "INVALID BOUNDS"
        elif (
            not isinstance(item, (tuple, list)) or len(item) != 3 or not number(item[0])
        ):
            state = "MISSING PROPERTY"
        elif item[1] != rule.unit:
            state = "UNSUPPORTED UNIT"
        elif item[2] != rule.basis:
            state = "UNSUPPORTED BASIS"
        else:
            lower = item[0] - lo if lo is not None else None
            upper = hi - item[0] if hi is not None else None
            state = (
                "VIOLATED"
                if any(v is not None and v < -1e-9 for v in [lower, upper])
                else "PASS"
            )
        report.append(
            {
                "property": prop,
                "status": state,
                "hardness": rule.hardness,
                "lower_margin": lower,
                "upper_margin": upper,
            }
        )
    unknown = [v for v in report if v["status"] not in ["PASS", "VIOLATED"]]
    hard = [v for v in report if v["status"] == "VIOLATED" and v["hardness"] == "hard"]
    soft = [v for v in report if v["status"] == "VIOLATED" and v["hardness"] == "soft"]
    return {
        "status": BLOCKED
        if unknown or not report
        else "NONCOMPLIANT"
        if hard
        else "SOFT DEVIATIONS"
        if soft
        else "COMPLIANT",
        "constraints": report,
        "violations": hard + soft,
        "unknown": unknown,
    }


def costs(records, routes, components, client, period, currency, basis):
    require(
        routes
        and components
        and len(set(routes)) == len(routes)
        and len(set(components)) == len(components),
        "cost scope",
    )
    require(
        bool(currency and basis) and "UNKNOWN" not in (currency, basis),
        "unknown currency or basis",
    )
    seen = {}
    for r in records:
        key = (r.route, r.component)
        require(
            key not in seen and r.route in routes and r.component in components,
            "duplicate or out-of-scope cost",
        )
        require(
            applies(r, client, period)
            and r.currency == currency
            and r.quantity_basis == basis
            and number(r.amount)
            and r.amount >= 0,
            "unverified cost or incompatible basis",
        )
        require(
            r.component in ["source", "processing", "transport", "other"],
            "undocumented cost conversion",
        )
        seen[key] = r.amount
    require(len(seen) == len(routes) * len(components), "missing costs")
    return [sum(seen[r, k] for k in components) for r in routes]


def target_bounds(target):
    require(isinstance(target, dict), "explicit target required")
    mode = target.get("mode")
    if (
        mode == "maximum"
        and set(target) == {"mode", "maximum"}
        and number(target["maximum"])
    ):
        return None, target["maximum"]
    if mode == "interval" and set(target) == {"mode", "minimum", "maximum"}:
        a, b = target["minimum"], target["maximum"]
        require(number(a) and number(b) and a <= b, "invalid interval")
        return a, b
    if mode == "target" and set(target) == {"mode", "value", "tolerance"}:
        v, eps = target["value"], target["tolerance"]
        require(number(v) and number(eps) and eps >= 0, "invalid tolerance")
        return v - eps, v + eps
    raise ValueError("invalid or underspecified target mode")


def readiness(evidence):
    gates = [
        *GATES,
        "verified_costs",
        "complete_client_specifications",
        "validated_response_domain",
        "available_inventory",
        "verified_capacity",
        "measurement_uncertainty",
    ]
    missing = [k for k in gates if evidence.get(k) is not True]
    if not missing:
        require_recipe(evidence)
    return {
        "status": BLOCKED,
        "missing": missing,
        "warnings": ["industrial model not authorized; independent review required"],
    }


def registries(out):
    reg = pd.read_csv(D3 / "chemical_mapping_registry.csv")
    reg["day4_unit_eligibility"] = "UNVERIFIED historical conversion"
    reg.to_csv(out / "chemical_registry_extension.csv", index=False)
    clients = [f"Client{i:02}_Axe01" for i in range(1, 9)]
    rules = []
    for row in reg.itertuples():
        for client in clients if row.axis == "Axe01" else [row.client + "_Axe02"]:
            rules.append(
                vars(
                    Rule(
                        client,
                        row.canonical_name,
                        None,
                        None,
                        "UNKNOWN",
                        "UNKNOWN",
                        "unknown",
                        "",
                        "",
                        "no signed specification",
                        "UNAVAILABLE",
                    )
                )
            )
    rules.append(
        vars(
            Rule(
                "unresolved Axe02 scope",
                "feature_f2ytnoe00a",
                None,
                None,
                "UNKNOWN",
                "UNKNOWN",
                "unknown",
                "",
                "",
                "dataset_01.xlsx / CS Spec B2:O30",
                "UNKNOWN meaning",
            )
        )
    )
    pd.DataFrame(rules).to_csv(out / "client_specifications_registry.csv", index=False)
    p = pd.read_csv(D3 / "washing_plant_transformations.csv")
    routes = (p.grade + " / " + p.plant).unique()
    entries = [
        vars(
            Cost(
                route,
                k,
                None,
                "UNKNOWN",
                "UNKNOWN",
                "unassigned",
                "",
                "",
                "no documented economic schedule",
                "UNAVAILABLE",
            )
        )
        for route in routes
        for k in ["source", "processing", "transport", "other"]
    ]
    pd.DataFrame(entries).to_csv(out / "economic_cost_registry.csv", index=False)
    fields = pd.read_csv(HERE / "data_dictionary.csv")
    fields = fields[
        ["source_file", "source_sheet", "original_column_name"]
    ].drop_duplicates()
    extra = pd.concat([reg.original_label, p.variable]).drop_duplicates()
    fields = pd.concat(
        [
            fields,
            pd.DataFrame(
                {
                    "source_file": "mapping or grade",
                    "source_sheet": "measurement labels",
                    "original_column_name": extra,
                }
            ),
        ]
    )
    fields["cost_term"] = fields.original_column_name.str.contains(
        r"cost|coût|prix|price|currency|devise|\b(?:MAD|USD|EUR|dirham)\b",
        case=False,
        na=False,
    )
    fields.to_csv(out / "economic_header_audit.csv", index=False)
    grade = pd.read_csv(D3 / "mining_grades.csv")
    grade.assign(
        analytical_uncertainty="UNAVAILABLE",
        transformation="UNKNOWN",
        recovery="UNAVAILABLE",
    ).to_csv(out / "material_registry.csv", index=False)
    pd.read_csv(D3 / "feature_registry.csv").assign(
        validated_response=False, approved_for_ranking=False
    ).to_csv(out / "recipe_computability_registry.csv", index=False)
    blocked = readiness({})
    p[["grade", "plant", "variable"]].assign(
        status=BLOCKED, missing=",".join(blocked["missing"])
    ).to_csv(out / "optimization_eligibility.csv", index=False)
    pd.concat(
        [
            pd.read_csv(D3 / name).assign(source=name)
            for name in [
                "material_data_quality.csv",
                "chemical_quality.csv",
                "mapping_conflicts.csv",
            ]
        ],
        ignore_index=True,
        sort=False,
    ).to_csv(out / "data_quality_report.csv", index=False)
