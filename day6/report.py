import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .base import archive, data, dates, dump, json, mapping, np
from .fit import fit


def plots(out, s, h, r):
    fig, axes = plt.subplots(3, 2, figsize=(12, 11), layout="constrained")
    colors = ["#13756b", "#ac4827", "#40528e"]
    for ax, (x, y, title) in zip(
        axes.flat,
        [
            ("mean_fields", "mae", "Measured fields and error"),
            ("complexity", "mae", "Effective complexity and error"),
            ("mean_fields", "r2", "Explained variation"),
            ("mean_fields", "accepted", "Admitted profiles out of 24"),
        ],
    ):
        for i, (part, label) in enumerate(
            [
                (s[s.mean_fields > 0], "Profile paths"),
                (s.loc[["Adaptive"]], "Adaptive"),
                (s.loc[["Ridge_A"]], "Compact"),
            ]
        ):
            ax.scatter(
                part[x],
                part[y],
                label=label,
                color=colors[i],
                s=32 if i == 0 else 90,
                alpha=0.8,
            )
        ax.set(title=title, xlabel="Mean " + x.replace("_", " "), ylabel=y.upper())
    axes[0, 0].legend(fontsize=8)
    ax = axes[2, 0]
    for m, c in zip(["Old_A", "Adaptive", "Ridge_A"], colors):
        z = h[h.model == m]
        ax.step(np.arange(1, 25), z.alpha, where="mid", label=m, color=c)
    ax.set(
        yscale="log",
        xlabel="Validation month",
        ylabel="Alpha",
        title="Selected Ridge penalties",
    )
    ax.legend(fontsize=8)
    ax = axes[2, 1]
    t = r[
        (r.reference == "Ridge_A")
        & r.model.isin(["Adaptive", "Ridge_B", "Ridge_C", "Ridge_D", "Ridge_E"])
    ]
    ax.barh(t.model, t.gain, color=colors[1])
    ax.set(
        title="Gain over compact Ridge",
        xlabel="MAE reduction (positive favors extension)",
    )
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.18)
    fig.suptitle("Strict rolling validation   /   2022–23", fontsize=17)
    fig.savefig(out / "comparison.png", dpi=150)
    plt.close(fig)


def candidates(out, s):
    snapshots = json.loads((out / "snapshots.json").read_text())["strict"]
    frozen = json.loads((archive / "frozen_profile_model.json").read_text())["models"][
        "PCR_G9"
    ]
    assert s.mae.idxmin() == "PCR_G9" and not s.screen.any()
    a, y, _n = data("strict")
    cols = [{v: k for k, v in mapping.items()}[k] for k in frozen["features"]]
    x = {"G9": a[cols].to_numpy()}
    from day4.forward import preprocess

    u, z, stats = preprocess(x["G9"], x["G9"][-1], cols, np.ones(36))
    eq = fit(
        "PCR", int(frozen["parameter"]), (u, z, stats, np.ones(36), y.to_numpy()), True
    )
    pred = eq["intercept"] + x["G9"] @ np.array(list(eq["slopes"].values()))
    check = frozen["intercept"] + x["G9"] @ np.array(frozen["beta"])
    assert np.max(abs(pred - check)) < 1e-12
    leader = dict(
        model="PCR_G9",
        family="PCR",
        training=dates,
        parameter=frozen["parameter"],
        replay_error=max(abs(pred - check)),
        required="".join(cols),
        **eq,
    )
    proxy = snapshots["Ridge_Proxy"]
    dump(
        out / "candidate_equations.json",
        {
            "scope": "Strict development snapshots only. Scores belong to rolling procedures.",
            "scores": "extended_model_scores.csv",
            "paths": "extended_predictions.csv",
            "basis": "Axe01 Sheet_02 raw monthly means, units unverified. See legend.csv",
            "transform": "proxy = (98/56 * 0.991 * 0.98) D/O - (98/96) S/O for O > 0",
            "preprocessing": "median, center, population SD, finite n. Offline imputation only.",
            "predictive_leader": leader,
            "extended_equation": None,
            "reason": "Adaptive loses to both compact paths and rolling G9 and fails screen",
            "interpretable_proxy": proxy,
        },
    )
    return leader, proxy


def report(out, scores, pairs, df, stats, h):
    s = scores.query("policy=='strict'").set_index("model").sort_values("mae")
    c = scores.query("policy=='context'").set_index("model")
    r = pairs.query("policy=='strict'")
    h = h.query("policy=='strict'")
    plots(out, s, h, r)
    leader, proxy = candidates(out, s)
    a = s.loc["Adaptive"]
    q = r.query("model=='Adaptive' and reference=='Ridge_A'").iloc[0]
    g = r.query("model=='PCR_G9' and reference=='B2'").iloc[0]
    assert g.joint_n == 6 and g.other_gain > 0 and g.joint_gain < 0

    def formula(eq):
        return f"{eq['intercept']:.9g} " + " ".join(
            f"{v:+.9g} × {k}" for k, v in eq["slopes"].items()
        )

    rows = "\n".join(
        f"| {m} | {b.mae:.6f} | {c.loc[m].mae:.6f} | {b.rmse:.6f} | {b.bias:+.6f} | {b.median_ae:.6f} | {b.r2:.3f} | {b.accepted if b.mean_fields else '—'} | {b.fallbacks} |"
        for m, b in s.iterrows()
    )
    shifts = stats.query("policy=='strict' and model=='Adaptive'").set_index("field")
    report = f"""# Day 6 | Does measuring more chemistry improve monthly Cs estimates?

**Keep B2 as the reference. No extended equation qualified.** On 24 equally weighted strict months, adaptive Ridge had MAE **{a.mae:.6f}** versus **{s.loc["Ridge_A"].mae:.6f}** for compact Ridge. Its error was {-100 * q.relative:.1f}% higher. With identical inner dates when available, compact MAE was {s.loc["Matched_A"].mae:.6f}. Context also favors compact Ridge ({c.loc["Ridge_A"].mae:.6f} versus {c.loc["Adaptive"].mae:.6f}). These data give no reason to collect the extra fields solely for this prediction.

Adaptive won {q.wins} months, lost {q.losses} and tied {q.ties}. The four-month block range for compact minus adaptive MAE was [{q.low_4:.6f}, {q.high_4:.6f}]. The largest contribution came from {q.largest} ({q.contribution:+.6f}). Removing any one month left the gain between {q.drop1_min:.6f} and {q.drop1_max:.6f}. On the {q.matched_n} nonfallback months adaptive MAE was {q.matched_mae:.6f} versus {q.matched_ref:.6f}. This small sample cannot rule out benefits in other populations.

**Availability matters.** The first four adaptive predictions used A because there were fewer than four common prior losses. Strict selection then used B 13 times, C and D once each and E five times. Four profiles passed, including two A fallbacks. Only **{q.wide_joint_n}/24** received a supported extended estimate (MAE {q.wide_joint_mae:.6f} versus {q.wide_joint_ref:.6f} for A). Context admitted three fallbacks and one wide estimate. A raw guard pass alone grants no service approval.

| Mandatory fields | Strict admitted | Context admitted |
|---|---:|---:|
| A · O D S | 12 | 13 |
| B · A + F L | 4 | 2 |
| C · A + E Q R | 0 | 0 |
| D · B + E Q R | 0 | 0 |
| E · D + J B M | 0 | 0 |

All other raw assessments were rejections, with zero indeterminate. C through E have no demonstrated in-domain accuracy. An accepted fallback belongs to A. Offline fits can use training medians. Admission always requires complete raw inputs, ranges, nearest-distance and hull checks on earlier complete profiles. See [raw checks](support_by_origin.csv) and [actual paths](extended_predictions.csv).

**Day 5 replay.** Rolling PCR_G9 remains the descriptive leader. It selected E (the Cd column) 15 times and R nine times. On six jointly accepted profiles, B2 MAE was {g.joint_ref:.6f} versus G9 {g.joint_mae:.6f}. On the other 18, B2 scored {g.other_ref:.6f} versus {g.other_mae:.6f}. The overall advantage came outside common support. No retained or new challenger passed all research checks. No independent evaluation has taken place.

![Strict model comparisons](comparison.png)

## What changed the score

Expanding the penalty grid lowered A MAE from {s.loc["Old_A"].mae:.6f} to {s.loc["Ridge_A"].mae:.6f}. A selected 1024 in 21 strict folds and 512 in three. The broader grid alone improved on the earlier compact fit. None of B through E beat expanded A on strict MAE. Adding F/L or the wider panel also worsened proxy MAE, as did widening the free ratios. See [selection counts](frequencies.csv) and [joint and matched gains](paired_model_comparisons.csv). Boundary flags and convergence are in [fold parameters](hyperparameter_selection.csv). Ridge uses a direct solve. All selected iterative fits converged.

## Equations for inspection

The strict snapshots fit 36 months. Their coefficients were unavailable at earlier origins. Rolling scores cannot be assigned to fixed snapshots.

* PCR_G9, {leader["parameter"]} component, fixed E extra. Cs ≈ {formula(leader)}.
* Calibrated proxy, Ridge penalty {proxy["parameter"]}. Cs ≈ {formula(proxy)}.
* Proxy = (98/56 × 0.991 × 0.98) × D/O − (98/96) × S/O, with O positive. Free models use D/O and S/O independently. These ratios of means are nonlinear in worksheet values.

[Exact roles](candidate_equations.json) and [all snapshots](snapshots.json) use intercept plus slopes times features. For latent forms, standardize in preprocessing order, multiply by the directions matrix, then apply latent slopes and latent intercept. Preprocessing lists contain median, center, population SD and observed count. Fold parameters include the offline transformation and replay discrepancy.

## Chemistry and stability

[Legend](legend.csv) records worksheet codes. O is the P₂O₅ proxy with conflicting scale. D and S are CaO and rock SO₄ proxies with unresolved scales. Reactor free sulfate is distinct. Provisional identities include F CO₂, L MgO, E Cd, Q reactive silica, R total silica, J Fe₂O₃, B Al₂O₃ and M Na₂O. Keep specification checks such as Cd limits and separate silica assays when clients require them. Predictive performance cannot establish compliance. Obtain verified identities, units, assay timing, client limits, allocation and exposure, actual operating histories, intervention evidence and independent supported profiles before considering optimization. No recipe ranking or causal response is authorized.

Strict Q and R have 33 jointly observed months and differ in missingness. B and J have 36. Neither pair is interchangeable. The [Day 3 matrices](../reports/day3/chemical_correlation_matrix.csv) use chemical labels. Here each policy uses cutoff features and monthly Cs without lag restrictions. Day 4 lag-conditioned diagnostics can lose early months. Level and change matrices include pairwise counts. Changes require consecutive observations. [Partial correlations](field_diagnostics.csv) use common rows and exclude the tested field from controls. [Design diagnostics](multicollinearity_analysis.csv) use common complete rows per group. E starts with 12 parameters and zero strict residual degrees of freedom. [OLS](ols_diagnostics.csv) omits conventional standard errors there and coefficients for deficient designs.

Adaptive L slopes changed sign ({shifts.loc["L"].positive} positive, {shifts.loc["L"].negative} negative). The largest L slope change on deleting a training half-year was {shifts.loc["L"].max_shift_6:.5g}. [Stability](coefficient_stability.csv) separates zeros from absence. [Failures](failures.csv) records pruned attempts and unsupported deletion fits. Deletions hold selected settings fixed and repeat preprocessing. The matrix files show removed fields and reversed-order checks.

## Validation and limitations

The 285 eligible client ratios of ACS consumed to positive ACP produced give 36 monthly arithmetic means. Client composition can change. Each supplied 2022–23 profile uses only earlier labels, starting with 2021. Strict and contextual results stay separate. B4 and B5 use history alone. Day 5 defaults retain their archived meaning. New fallback counts identify replacements by compact fits. Empty strata have undefined error.

Adaptive 90% empirical bands were available for {a.available} strict months, covering {a.coverage:.1%} with mean width {a.width:.6f}. Each uses only earlier absolute validation errors. Conditional Bayesian SD is separate. Neither validates coverage for new materials. Circular blocks of 2, 4 and 6 months use 1,000 joint draws per length. Ranges condition on fitted paths and omit search uncertainty. The screen requires 5% lower strict MAE, three winning halves, positive four-month lower bounds and positive contextual gains against both B0 and B2. Secondary searches are exploratory. [Segments](prediction_domain_comparison.csv) and [paired months](extended_feature_ablation.csv) retain the breakdowns.

## All procedures

MAE is shown for each policy. Remaining columns use strict dates. Bias is prediction minus actual. See [full scores](extended_model_scores.csv) and [87-configuration audit](reference_replay.csv).

| Procedure | Strict MAE | Context MAE | RMSE | Bias | Median AE | R² | Passes /24 | Defaults |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{rows}
"""
    (out / "extended_equation_report.md").write_text(report)
