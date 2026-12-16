"""Use-specific feature decisions. These are separate from measured effects."""

import pandas as pd
from matplotlib import pyplot as plt

from day2_features import PRODUCTS, RATIOS
from day3_analysis import BASE, DERIVED, labels
from day3_mapping import D2
from day3_models import PLANS

HYPOTHESES = {
    "anon_F": "Carbonate indicator hypothesis. Check association after Ca and P adjustment. No carbonate species or stoichiometric yield identified.",
    "anon_L": "Possible mineral composition proxy. Do not transfer the simulator E3 threshold onto this scale.",
    "anon_J": "Iron oxide may mark impurity-rich rock. No reaction or recovery coefficient.",
    "anon_B": "Aluminium oxide may mark impurity-rich rock. No reaction or recovery coefficient.",
    "anon_Q": "Operationally reactive silica may distinguish reactivity from bulk silica. Method unknown.",
    "anon_R": "Bulk silica may mark gangue variation. Fraction shared with reactive silica unknown.",
    "anon_I": "Fluoride may track mineral composition. No speciation or process loss data.",
    "anon_H": "Density may reflect slurry concentration. Sample medium and relation to reactor unknown.",
    "anon_AC": "TS meaning unresolved. No solids interpretation assumed.",
    "p2o5_proxy": "Potential grade or denominator effect. Physical scale unresolved.",
    "cao_proxy": "Numerator of the workbook contrast. Neither the acid-consuming fraction nor mineral source is known.",
    "rock_so4_proxy": "Rock sulfate enters the workbook contrast with negative sign. Separate from free reactor sulfate.",
    "A_proxy": "Two terms from the simulator equation. Missing operating terms preclude a simulated Cs.",
}


def feature_tables(out, reg):
    names = labels(reg)
    old = pd.read_csv(D2 / "feature_registry.csv").set_index("feature_name")
    stable = pd.read_csv(out / "chemical_feature_stability.csv")
    stats = stable[stable.policy == "strict"].set_index("alias")
    rows = []
    science = []
    for k in [*old.index, *DERIVED]:
        label = names.get(k, k)
        raw = k in reg.index
        history = k in old.index and old.loc[k, "feature_family"] == "F7"
        potential = (raw and not label.startswith(("sup_", "TS", "Density"))) or k in [
            *BASE,
            *RATIOS,
            *PRODUCTS,
            *DERIVED,
            "inverse_p2o5",
            "inverse_p2o5_squared",
        ]
        plans = [m for m, v in PLANS.items() if k in v]
        category = (
            "potential recipe"
            if potential
            else "forecasting"
            if history or plans
            else "descriptive"
        )
        reason = (
            "historical control"
            if history
            else "reference proxy"
            if k in BASE
            else "compact hypothesis"
            if plans
            else "no targeted incremental test"
        )
        status = (
            "accepted"
            if history or k in BASE
            else "exploratory"
            if plans or potential
            else "blocked"
        )
        if k in ("anon_J", "anon_B"):
            reason = "tested as ratio only"
        if label.startswith("sup_"):
            reason = "sieve method and scale unverified"
        if k in ["anon_AC", "anon_H"]:
            reason = "measurement definition unresolved"
        formula = (
            old.loc[k, "mathematical_definition"]
            if k in old.index
            else DERIVED[k] + " / positive p2o5_proxy"
        )
        record = {
            "alias": k,
            "feature": label,
            "definition": formula,
            "category": category,
            "status": status,
            "reason": reason,
            "experiments": ",".join(plans),
            "verified_recipe": False,
            "basis": "historical context" if history else "unverified raw scale",
            "release": "assumed t-L"
            if history
            else "assumed t-C"
            if plans
            else "unverified",
        }
        if k in stats.index:
            record.update(
                stats.loc[
                    k,
                    [
                        "n",
                        "missing",
                        "max_abs_other_r",
                        "min_omit_month",
                        "max_omit_month",
                        "min_omit_half",
                        "max_omit_half",
                    ],
                ].to_dict()
            )
        rows.append(record)
        if k in stats.index:
            hypothesis = HYPOTHESES.get(
                k,
                "Sieve descriptor hypothesis only. Cumulative definition unconfirmed."
                if label.startswith("sup_")
                else "Normalize by raw grade for a statistical contrast only. No common mass basis verified."
                if k in DERIVED or k in RATIOS
                else "Possible compositional marker. No specific acid-demand mechanism assigned.",
            )
            science.append(
                {
                    "alias": k,
                    "feature": label,
                    "interpretation": hypothesis,
                    "evidence": "simulator structure"
                    if k in BASE
                    else "domain hypothesis only",
                    "association": "chemical_feature_stability.csv",
                    "prediction": "ablation_results.csv"
                    if plans
                    else "not tested in targeted models",
                    "causal_evidence": "none",
                }
            )
    for name, reason in [
        ("reactive/total", "incompatible or unconfirmed methods"),
        ("F6 granulometry", "undefined sieve protocol"),
        ("MO", "no corresponding Axe01 field"),
        ("M5 full simulator", "missing operating variables"),
        ("D10/D50/D90", "unsupported distribution and scale"),
        ("weighted impurities", "no validated weights"),
    ]:
        rows.append(
            {
                "feature": name,
                "category": "descriptive",
                "status": "rejected" if name == "weighted impurities" else "blocked",
                "reason": reason,
                "verified_recipe": False,
            }
        )
    pd.DataFrame(rows).to_csv(out / "feature_registry.csv", index=False)
    pd.DataFrame(science).to_csv(
        out / "feature_scientific_interpretation.csv", index=False
    )


def gain_plot(out):
    df = pd.read_csv(out / "paired_comparisons.csv")
    df = df[
        (df.policy == "strict")
        & (df.evaluation == "client_month")
        & (df.comparison == "reference")
    ]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5), sharey=True, layout="constrained")
    for ax, (scenario, g) in zip(axes, df.groupby("scenario"), strict=True):
        data = g.set_index("model").loc[
            [m + "_pooled" for m in ["F1", "F2", "F3", "F4", "F5", "F7", "M3", "M4"]]
        ]
        ax.axvline(0, c="0.4", ls="--")
        ax.hlines(data.index, 1000 * data.low, 1000 * data.high, color="#478a9b", lw=3)
        ax.scatter(1000 * data.gain, data.index, color="#163259")
        ax.set_title(scenario + "   /   vs " + g.comparator.iloc[0])
        ax.set_xlabel("MAE gain × 1,000")
    axes[0].invert_yaxis()
    fig.suptitle(
        "Strict forecasts   •   positive favors candidate   •   paired four-month blocks"
    )
    fig.savefig(out / "gains.png", dpi=140)
    plt.close(fig)
