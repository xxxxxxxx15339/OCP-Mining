"""Summarize conditional evidence without choosing an industrial policy."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def routes() -> list:
    return [
        {
            "axis": axis,
            "scope": scope,
            "intended_use": use,
            "route": route,
            "status": status,
            "evidence": reason,
        }
        for axis, scope, use, route, status, reason in [
            (
                "01",
                "eight client series",
                "retrospective label baselines",
                "context",
                "illustrative only",
                "verified arithmetic, assumed vintage and lag",
            ),
            (
                "01",
                "2.2 shared-month proxy",
                "retrospective anonymous association",
                "C",
                "conditional research only",
                "calendar-supported aggregate, no client-specific material claim",
            ),
            (
                "01",
                "client-specific consumed material",
                "industrial attribution",
                "D",
                "blocked",
                "no inventory or consumption crosswalk",
            ),
            (
                "01",
                "all clients",
                "prospective forecast",
                "D",
                "blocked",
                "label publication, vintage and feature timing unknown",
            ),
            (
                "01",
                "all clients",
                "recipe assessment",
                "D",
                "blocked",
                "no compatible source blends, mappings or linked operating conditions",
            ),
            (
                "02?",
                "three train streams",
                "retrospective association",
                "D",
                "blocked",
                "no verified measured Cs or scope crosswalk",
            ),
            (
                "02?",
                "three train streams",
                "prospective forecast",
                "D",
                "blocked",
                "specification grid lacks verified actuals and releases",
            ),
            (
                "02?",
                "three train streams",
                "recipe assessment",
                "D",
                "blocked",
                "missing target, attribution and recipe inputs",
            ),
        ]
    ]


def figure(results: dict, path: Path) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.7), layout="constrained", sharex=True)
    for ax, info in zip(axes, ["L1", "L2"], strict=True):
        for model, color in [
            ("M0_mean", "#16445d"),
            ("M0_median", "#75978a"),
            ("M1", "#bf5220"),
        ]:
            seq = [
                r
                for r in results["residual_diagnostics"]
                if r["model"] == model
                and r["dimension"] == "month"
                and r["information"] == info
            ]
            ax.plot(
                [r["group"] for r in seq],
                [r["mae"] for r in seq],
                marker=".",
                color=color,
                label=model,
            )
        ax.set_ylim(bottom=0)
        ax.set_ylabel("MAE • Cs ratio units")
        ax.set_title(f"{info}   /   assumed labels through t − {info[-1]}", loc="left")
        ax.grid(axis="y", alpha=0.2)
        for i in range(6, len(seq), 6):
            ax.axvline(i - 0.5, color="grey", lw=0.7, ls="--")
    axes[0].legend(ncols=3)
    axes[-1].set_xticks(range(0, len(seq), 2))
    fig.suptitle(
        "Development errors by target month   •   retrospective assumptions only"
    )
    fig.savefig(path / "development_errors.png", dpi=150)
    plt.close(fig)


def decision(reports: dict) -> str:
    text = [
        "# Day 1 decision",
        "",
        "Proceed only with a conditional Axe01 shared-month association study. Verified operational training, simulator residuals and recipe comparison remain blocked. No verified release schedule, vintage, compatible assay mapping, client consumption ledger or planning recipe is available.",
        "",
        "## Outcome and profile coverage",
    ]
    for r in reports["join_audit"][:3]:
        text.append(
            f"- {r['view']} pairs {r['matched']} of {r['spine']} outcomes across {r['distinct_aligned']} shared months. Unmatched {r['unmatched']}."
        )
    text += [
        "",
        "## Illustrative expanding validation",
        "",
        "L1 and L2 assume that unrevised historical values exist by the cutoff through t−1 or t−2. The reference for gain is the client mean. No planning score is established.",
        "",
        "|Assumption|Model|Rows|MAE|RMSE|Bias|Gain|",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in reports["baseline_scores"]:
        if r["dimension"] == "pooled" and r["n"]:
            text.append(
                "|{information}|{model}|{n}|{mae:.6f}|{rmse:.6f}|{bias:.6f}|{mae_gain:.6f}|".format(
                    **r
                )
            )
    text += ["", "## Stability"]
    for info in ("L1", "L2"):
        series = [
            r
            for r in reports["baseline_scores"]
            if r["model"] == "M1" and r["information"] == info
        ]
        worse = [
            r["group"]
            for r in series
            if r["dimension"] == "client" and r["mae_gain"] < 0
        ]
        folds = [r for r in series if r["dimension"] == "block"]
        pooled = next(r for r in series if r["dimension"] == "pooled")
        text.append(
            f"- {info} persistence improves on the mean in {sum(r['mae_gain'] > 0 for r in folds)} of {len(folds)} folds. Clients with worse MAE include {', '.join(worse) or 'none'}. Pooled R² {pooled['r2']:.3f}."
        )
        for field in ("client", "month"):
            gain = [
                r["mae_gain"]
                for r in reports["leave_one_out"]
                if r["omit"] == field
                and r["model"] == "M1"
                and r["information"] == info
            ]
            text.append(
                f"- {info} persistence gain after omitting one {field} ranges from {min(gain):.6f} to {max(gain):.6f}."
            )
    text += [
        "",
        "All available validation labels use the same candidate source. A source-change effect cannot be isolated. See residual_diagnostics.csv for fold changes and descriptive missingness strata. M2d lacks verified inputs. M3 lacks both verified chemistry and operating histories. No effective contribution was calculated.",
        "",
        "## Readiness",
        "Development KPI arithmetic and proxy panels passed verification. The two historical exercises are conditional. M0, M1, M2d and M3 have zero authorized prospective scores. No full simulator or recipe use. See task_ledger.csv and baseline_exclusions.csv.",
        "",
        "## First Day 2 experiment",
        "Freeze a small context comparator including persistence. Test whether a compact predeclared set of anonymous monthly means adds information on identical retrospective keys. Keep months together, fit only on earlier periods, preserve strict dates and evaluate timing assumptions separately. Do not claim material attribution. No reserved outcomes should be accessed during development.",
    ]
    return "\n".join(text) + "\n"


def ledger() -> list:
    return [
        {
            "task": "D1." + str(i),
            "status": status,
            "evidence": evidence,
            "blocker": reason,
        }
        for i, (status, evidence, reason) in enumerate(
            [
                ("verified calendar", "splits.csv", "unknown release and vintage"),
                (
                    "verified inventory",
                    "audit/coverage_funnel.csv",
                    "physical crosswalk missing",
                ),
                (
                    "Calc verified",
                    "audit/simulator_checks.csv",
                    "native Excel unavailable",
                ),
                (
                    "verified development",
                    "cleaning_log.csv and audit/target_audit.csv",
                    "unresolved records quarantined",
                ),
                (
                    "proxy panels complete",
                    "join_audit.csv",
                    "no consumption attribution",
                ),
                (
                    "illustrative comparisons complete",
                    "baseline_scores.csv",
                    "published and M2d/M3 blocked",
                ),
                (
                    "conditional C or D",
                    "route_decision.csv",
                    "no causal or deployment support",
                ),
            ]
        )
    ]
