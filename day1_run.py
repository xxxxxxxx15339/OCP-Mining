"""Local Day 1 research reports and deterministic validation."""

from pathlib import Path

from audit_config import HERE, development, digest, require, role
from day1_baselines import KEY, baselines
from day1_panel import clean, panels, unique
from verify import compare, read


def splits(audit: Path) -> list:
    return [
        r
        | {
            "revision_vintage": "unknown",
            "calendar_eligible": True,
            "operational_eligible": False,
            "partition": "development" if development(r["month"]) else "reserved",
        }
        for r in read(audit, "splits")
    ]


def spine_for(audit: Path, calendar: list) -> list:
    verified = {
        (r["client"], r["month"]): float(r["reconstructed_cs"])
        for r in read(audit, "target_audit")
        if r["verification_status"] == "VERIFIED"
    }
    unique(calendar, KEY)
    require(
        all(
            r["block"] == role(r["month"]) and r["label_release"] == "unknown"
            for r in calendar
        ),
        "split inconsistency",
    )
    rows = [
        r | {"actual": verified[r["client"], r["month"]]}
        for r in calendar
        if development(r["month"])
    ]
    require(len(rows) == len(verified), "target spine mismatch")
    return rows


def build(audit: Path, calendar: list) -> dict:
    spine = spine_for(audit, calendar)
    logs, counts, pools, names = clean(audit)
    views = panels(spine, pools, names)
    return dict(
        splits=calendar,
        cleaning_log=logs,
        cleaning_counts=counts,
        **views,
        **baselines(spine, views["monthly_panel"]),
    )


def dependencies(audit: Path) -> list:
    """Split counts by presence and classification. Unknown source is not measured absence."""
    rows = []
    for r in read(audit, "simulator_input_availability"):
        n = int(r["backed_rows"])
        candidate = int(r["matched"])
        verified = int(r["verified"])
        state = r["historical"]
        rows.append(
            {
                "input": r["key"],
                "denominator": n,
                "candidate": candidate,
                "verified": verified,
                "unknown": n if state == "UNKNOWN" else 0,
                "incompatible": n if state == "INCOMPATIBLE" else 0,
                "missing": n - candidate
                if state in ("PROVISIONAL", "UNAVAILABLE", "VERIFIED")
                else None,
                "unevaluated": n if state in ("UNKNOWN", "UNAVAILABLE") else 0,
                "verified_rate": verified / n if n else None,
                "status": state,
            }
        )
    return rows


def output_tables(audit: Path, calendar: list) -> dict:
    from day1_decision import ledger, routes

    return build(audit, calendar) | {
        "dependency_counts": dependencies(audit),
        "route_decision": routes(),
        "task_ledger": ledger(),
    }


def validate(path: Path, expected: dict) -> None:
    """Fresh source replay plus independent outcome, training and score checks."""
    from collections import defaultdict
    from math import fsum, isclose
    from statistics import median

    from day1_decision import decision
    from day1_panel import shift

    compare(path, expected)
    require(
        (path / "day1_decision.md").read_text() == decision(expected),
        "decision text mismatch",
    )
    require((path / "development_errors.png").stat().st_size > 0, "missing error plot")
    truth = unique(read(path, "monthly_panel"), KEY)
    outcomes = unique(
        [
            r
            for r in read(path / "audit", "target_audit")
            if r["verification_status"] == "VERIFIED"
        ],
        ("client", "month"),
    )
    require(len(truth) == len(outcomes), "spine missing keys")
    for (axis, client, m), r in truth.items():
        require(
            development(m)
            and axis == "01"
            and float(r["actual"]) == float(outcomes[client, m]["reconstructed_cs"]),
            "invalid panel target",
        )
    alternate = read(path, "alternative_panels")
    unique(alternate, ("view", *KEY))
    require(len(alternate) == 11 * len(truth), "alternative panel count")
    require(
        all(
            int(r["joined"]) == len(truth) == int(r["matched"]) + int(r["unmatched"])
            and r["dropped"] == r["multiplied"] == "0"
            for r in read(path, "join_audit")
        ),
        "join discrepancy",
    )
    feature_index = unique(read(path, "aligned_chemistry"), ("aligned_id",))
    for r in list(truth.values()) + alternate:
        require(
            (r["axis"], r["client"], r["month"]) in truth
            and r["historical_forecast"] == r["recipe"] == "False",
            "unverified planning row",
        )
        if r["aligned_id"]:
            x = feature_index[r["aligned_id"],]
            require(
                all(
                    r["mean_" + k] == v
                    for k, v in x.items()
                    if k not in ("aligned_id", "view", "month")
                ),
                "inconsistent panel chemistry",
            )
            require(
                x["month"] == r["month"] and x["view"] == r["view"], "history alignment"
            )
    for r in read(path / "audit", "sample_size_audit"):
        if r["sheet"] == "2.2" and r["policy"] == "strict":
            require(
                int(r["overlapping_client_months"])
                == sum(x["hindsight"] == "True" for x in truth.values()),
                "primary overlap mismatch",
            )
    preds = read(path, "baseline_predictions")
    excluded = read(path, "baseline_exclusions")
    unique(preds + excluded, (*KEY, "information", "model"))
    validation = {k for k, v in truth.items() if v["block"] != "warmup"}
    grouped = defaultdict(list)
    for r in preds:
        axis, c, t = r["axis"], r["client"], r["month"]
        require(
            (axis, c, t) in validation and r["information"] in ("L1", "L2"),
            "unauthorized score",
        )
        cutoff = shift(t, int(r["information"][1]))
        past = sorted(
            (m, float(v["actual"]))
            for (a, b, m), v in truth.items()
            if a == axis and b == c and m <= cutoff
        )
        vals = [x for _, x in past]
        ref = {
            "M1": vals[-1],
            "M0_mean": fsum(vals) / len(vals),
            "M0_median": median(vals),
        }[r["model"]]
        require(
            len(past) == int(r["prior_n"])
            and past[-1][0] == r["latest"]
            and isclose(ref, float(r["prediction"]), abs_tol=1e-12, rel_tol=0),
            "invalid prediction history",
        )
        require(
            float(r["error"])
            == float(r["prediction"]) - float(truth[axis, c, t]["actual"]),
            "signed error mismatch",
        )
        grouped[r["information"], r["model"]].append(abs(float(r["error"])))
    require(
        set(grouped)
        == {(i, k) for i in ("L1", "L2") for k in ("M0_mean", "M0_median", "M1")},
        "missing model",
    )
    for r in read(path, "baseline_scores"):
        if r["dimension"] != "pooled":
            continue
        xs = grouped.get((r["information"], r["model"]))
        if xs:
            require(
                len(xs) == len(validation) == int(r["n"])
                and isclose(
                    fsum(xs) / len(xs), float(r["mae"]), abs_tol=1e-12, rel_tol=0
                ),
                "pooled score mismatch",
            )
        else:
            require(
                r["status"] == "empty"
                and not r["mae"]
                and sum(
                    x["information"] == r["information"] and x["model"] == r["model"]
                    for x in excluded
                )
                == len(validation),
                "unexplained empty score",
            )


def generate(path: Path) -> None:
    from day1_decision import decision, figure
    from report_io import write

    audit = path / "audit"
    calendar = splits(audit)
    write("splits", calendar, path)
    locked = digest(path / "splits.csv")
    for f in ("evaluation_protocol.md", "day1_protocol.md"):
        (path / f).write_bytes((HERE / f).read_bytes())
    reports = output_tables(audit, calendar)
    for name, rows in reports.items():
        if name != "splits":
            write(name, rows, path)
    figure(reports, path)
    (path / "day1_decision.md").write_text(decision(reports))
    require(locked == digest(path / "splits.csv"), "split changed after freeze")
