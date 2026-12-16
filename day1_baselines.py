"""Expanding, same-client, monthly retrospective comparisons under two label assumptions."""

import statistics as st
from collections import defaultdict
from datetime import datetime
from math import fsum, sqrt

from audit_config import development, number, require, role
from day1_panel import shift, unique

HISTORY = ("M0_mean", "M0_median", "M1")
BLOCKED = {
    "M2d": "benchmark definitions, feature mapping and release unverified",
    "M3_B": "unverified chemistry, consumption and operating inputs",
    "M3_C": "unverified chemistry including E3, consumption and operating inputs",
}
INFO = ("L1", "L2", "published")
KEY = ("axis", "client", "month")


def available(r: dict, origin: str) -> bool:
    """Require both release and the specific vintage before the exclusive cutoff."""
    try:
        return all(
            datetime.fromisoformat(r[f]) < datetime.fromisoformat(origin)
            for f in ("label_release", "revision_vintage")
        )
    except (TypeError, KeyError, ValueError):
        return False


def history(rows: list, target: dict, info: str) -> list:
    require(info in INFO, "unknown information set")
    t = target["month"]
    filtered = [
        r
        for r in rows
        if (r["axis"], r["client"]) == (target["axis"], target["client"])
        and development(r["month"])
        and r["month"] < t
        and (
            available(r, target["origin_exclusive"])
            if info == "published"
            else r["month"] <= shift(t, int(info[1]))
        )
    ]
    return sorted(filtered, key=lambda r: r["month"])


def age(t: str, last: str) -> int:
    return 12 * (int(t[:4]) - int(last[:4])) + int(t[5:]) - int(last[5:])


def evaluate(spine: list) -> tuple:
    unique(spine, KEY)
    require(
        all(
            development(r["month"])
            and number(r["actual"])
            and r["origin_exclusive"] == r["month"] + "-01"
            and r["block"] == role(r["month"])
            for r in spine
        ),
        "invalid outcome spine",
    )
    predictions = []
    exclusions = []
    for target in spine:
        if target["block"] == "warmup":
            continue
        for info in INFO:
            hist = history(spine, target, info)
            values = [r["actual"] for r in hist]
            last = hist[-1]["month"] if hist else None
            base = target | {
                "information": info,
                "alignment": "label history only",
                "prior_n": len(values),
                "latest": last,
                "age": age(target["month"], last) if last else None,
                "exact_previous": last == shift(target["month"], 1),
            }
            for model in HISTORY:
                if not values:
                    exclusions.append(
                        base
                        | {
                            "model": model,
                            "reason": "no verified prior releases and vintages"
                            if info == "published"
                            else "no prior history",
                        }
                    )
                    continue
                prediction = {
                    "M0_mean": st.mean,
                    "M0_median": st.median,
                    "M1": lambda v: v[-1],
                }[model](values)
                predictions.append(
                    base
                    | {
                        "model": model,
                        "prediction": prediction,
                        "error": prediction - target["actual"],
                    }
                )
        for info in ("published", "hindsight"):
            for model, reason in BLOCKED.items():
                exclusions.append(
                    target
                    | {
                        "information": info,
                        "alignment": "unavailable",
                        "model": model,
                        "prior_n": None,
                        "reason": reason,
                    }
                )
    return predictions, exclusions


def metrics(rows: list, equal_month: bool = False) -> dict:
    if not rows:
        return {
            "status": "empty",
            "n": 0,
            "clients": 0,
            "months": 0,
            "mae": None,
            "rmse": None,
            "bias": None,
            "r2": None,
        }
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["month"]].append(r)

    def avg(f):
        if equal_month:
            return st.mean(st.mean(f(x) for x in group) for group in grouped.values())
        return st.mean(f(x) for x in rows)

    center = avg(lambda r: r["actual"])
    variance = avg(lambda r: (r["actual"] - center) ** 2)
    mse = avg(lambda r: r["error"] ** 2)
    return {
        "status": "scored",
        "n": len(rows),
        "clients": len({(r["axis"], r["client"]) for r in rows}),
        "months": len(grouped),
        "mae": avg(lambda r: abs(r["error"])),
        "rmse": sqrt(mse),
        "bias": avg(lambda r: r["error"]),
        "r2": 1 - mse / variance if variance > 0 and len(rows) > 1 else None,
    }


def matched(rows: list, refs: list, equal: bool = False) -> dict:
    left = unique(rows, KEY)
    right = unique(refs, KEY)
    keys = sorted(left.keys() & right.keys())
    require(
        all(
            left[k]["actual"] == right[k]["actual"]
            and left[k]["information"] == right[k]["information"]
            for k in keys
        ),
        "incompatible comparison",
    )
    out = metrics([left[k] for k in keys], equal)
    base = metrics([right[k] for k in keys], equal)["mae"]
    return out | {
        "reference_mae": base,
        "mae_gain": base - out["mae"] if keys else None,
        "skill": 1 - out["mae"] / base if base else None,
    }


def score(pred: list, excluded: list) -> list:
    """Same-information, matched-key scoring plus unpaired coverage."""
    universe = pred + excluded
    unique(universe, (*KEY, "information", "model"))
    scores = []
    for info, model in sorted({(r["information"], r["model"]) for r in universe}):
        pop = [r for r in universe if r["information"] == info and r["model"] == model]
        candidates = [
            r for r in pred if r["information"] == info and r["model"] == model
        ]
        refs = [r for r in pred if r["information"] == info and r["model"] == "M0_mean"]
        for dim in ("pooled", "equal_month", "client", "block"):
            for label in sorted({r.get(dim, "all") for r in pop}):
                subset = [r for r in candidates if r.get(dim, "all") == label]
                total = sum(r.get(dim, "all") == label for r in pop)
                result = matched(subset, refs, dim == "equal_month")
                scores.append(
                    dict(
                        information=info,
                        model=model,
                        dimension=dim,
                        group=label,
                        population=total,
                        eligible=len(subset),
                        coverage=len(subset) / total if total else None,
                        reference="M0_mean",
                        r2_status="defined"
                        if result["r2"] is not None
                        else "empty or constant",
                        skill_status="defined"
                        if result["skill"] is not None
                        else "empty or zero reference",
                        **result,
                    )
                )
    return scores


def diagnose(pred: list, panel: list) -> tuple:
    index = unique(panel, KEY)
    diagnostics = []
    influence = []
    for r in pred:
        p = index[r["axis"], r["client"], r["month"]]
        r["quality_group"] = (
            "unmatched"
            if not p["hindsight"]
            else "missing >10%"
            if p["missing_fraction"] > 0.1
            else "missing <=10%"
        )
        r["source_group"] = p["source"] if p["hindsight"] else "none"
    for info, model in sorted({(r["information"], r["model"]) for r in pred}):
        rows = [r for r in pred if r["information"] == info and r["model"] == model]
        refs = unique(
            [r for r in pred if r["information"] == info and r["model"] == "M0_mean"],
            KEY,
        )
        denom = fsum(abs(r["error"]) for r in rows)
        for field in (
            "month",
            "client",
            "block",
            "quality_group",
            "source_group",
            "exact_previous",
        ):
            for label in sorted({r[field] for r in rows}):
                subset = [r for r in rows if r[field] == label]
                diagnostics.append(
                    dict(
                        information=info,
                        model=model,
                        dimension=field,
                        group=label,
                        absolute_error_share=fsum(abs(r["error"]) for r in subset)
                        / denom
                        if denom
                        else None,
                        **metrics(subset),
                    )
                )
                if field in ("client", "month") and model != "M0_mean":
                    keep = [r for r in rows if r[field] != label]
                    influence.append(
                        dict(
                            information=info,
                            model=model,
                            omit=field,
                            group=label,
                            **matched(keep, list(refs.values())),
                        )
                    )
    return diagnostics, influence


def baselines(spine: list, panel: list) -> dict:
    pred, exclusions = evaluate(spine)
    diagnostics, influence = diagnose(pred, panel)
    return {
        "baseline_predictions": pred,
        "baseline_scores": score(pred, exclusions),
        "baseline_exclusions": exclusions,
        "residual_diagnostics": diagnostics,
        "leave_one_out": influence,
    }
