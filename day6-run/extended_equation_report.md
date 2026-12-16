# Day 6 | Does measuring more chemistry improve monthly Cs estimates?

**Keep B2 as the reference. No extended equation qualified.** On 24 equally weighted strict months, adaptive Ridge had MAE **0.009675** versus **0.007769** for compact Ridge. Its error was 24.5% higher. With identical inner dates when available, compact MAE was 0.008165. Context also favors compact Ridge (0.008088 versus 0.010085). These data give no reason to collect the extra fields solely for this prediction.

Adaptive won 10 months, lost 10 and tied 4. The four-month block range for compact minus adaptive MAE was [-0.005094, 0.000479]. The largest contribution came from 2022-10 (-0.000845). Removing any one month left the gain between -0.002177 and -0.001108. On the 20 nonfallback months adaptive MAE was 0.009791 versus 0.007503. This small sample cannot rule out benefits in other populations.

**Availability matters.** The first four adaptive predictions used A because there were fewer than four common prior losses. Strict selection then used B 13 times, C and D once each and E five times. Four profiles passed, including two A fallbacks. Only **2/24** received a supported extended estimate (MAE 0.011941 versus 0.011409 for A). Context admitted three fallbacks and one wide estimate. A raw guard pass alone grants no service approval.

| Mandatory fields | Strict admitted | Context admitted |
|---|---:|---:|
| A · O D S | 12 | 13 |
| B · A + F L | 4 | 2 |
| C · A + E Q R | 0 | 0 |
| D · B + E Q R | 0 | 0 |
| E · D + J B M | 0 | 0 |

All other raw assessments were rejections, with zero indeterminate. C through E have no demonstrated in-domain accuracy. An accepted fallback belongs to A. Offline fits can use training medians. Admission always requires complete raw inputs, ranges, nearest-distance and hull checks on earlier complete profiles. See [raw checks](support_by_origin.csv) and [actual paths](extended_predictions.csv).

**Day 5 replay.** Rolling PCR_G9 remains the descriptive leader. It selected E (the Cd column) 15 times and R nine times. On six jointly accepted profiles, B2 MAE was 0.005691 versus G9 0.005766. On the other 18, B2 scored 0.012231 versus 0.008058. The overall advantage came outside common support. No retained or new challenger passed all research checks. No independent evaluation has taken place.

![Strict model comparisons](comparison.png)

## What changed the score

Expanding the penalty grid lowered A MAE from 0.008152 to 0.007769. A selected 1024 in 21 strict folds and 512 in three. The broader grid alone improved on the earlier compact fit. None of B through E beat expanded A on strict MAE. Adding F/L or the wider panel also worsened proxy MAE, as did widening the free ratios. See [selection counts](frequencies.csv) and [joint and matched gains](paired_model_comparisons.csv). Boundary flags and convergence are in [fold parameters](hyperparameter_selection.csv). Ridge uses a direct solve. All selected iterative fits converged.

## Equations for inspection

The strict snapshots fit 36 months. Their coefficients were unavailable at earlier origins. Rolling scores cannot be assigned to fixed snapshots.

* PCR_G9, 1 component, fixed E extra. Cs ≈ 4.39887088 -0.00597198534 × O -0.0210450214 × D -0.022745779 × S +0.0035913849 × E.
* Calibrated proxy, Ridge penalty 256. Cs ≈ 2.43900513 +0.564613651 × proxy.
* Proxy = (98/56 × 0.991 × 0.98) × D/O − (98/96) × S/O, with O positive. Free models use D/O and S/O independently. These ratios of means are nonlinear in worksheet values.

[Exact roles](candidate_equations.json) and [all snapshots](snapshots.json) use intercept plus slopes times features. For latent forms, standardize in preprocessing order, multiply by the directions matrix, then apply latent slopes and latent intercept. Preprocessing lists contain median, center, population SD and observed count. Fold parameters include the offline transformation and replay discrepancy.

## Chemistry and stability

[Legend](legend.csv) records worksheet codes. O is the P₂O₅ proxy with conflicting scale. D and S are CaO and rock SO₄ proxies with unresolved scales. Reactor free sulfate is distinct. Provisional identities include F CO₂, L MgO, E Cd, Q reactive silica, R total silica, J Fe₂O₃, B Al₂O₃ and M Na₂O. Keep specification checks such as Cd limits and separate silica assays when clients require them. Predictive performance cannot establish compliance. Obtain verified identities, units, assay timing, client limits, allocation and exposure, actual operating histories, intervention evidence and independent supported profiles before considering optimization. No recipe ranking or causal response is authorized.

Strict Q and R have 33 jointly observed months and differ in missingness. B and J have 36. Neither pair is interchangeable. The [Day 3 matrices](../reports/day3/chemical_correlation_matrix.csv) use chemical labels. Here each policy uses cutoff features and monthly Cs without lag restrictions. Day 4 lag-conditioned diagnostics can lose early months. Level and change matrices include pairwise counts. Changes require consecutive observations. [Partial correlations](field_diagnostics.csv) use common rows and exclude the tested field from controls. [Design diagnostics](multicollinearity_analysis.csv) use common complete rows per group. E starts with 12 parameters and zero strict residual degrees of freedom. [OLS](ols_diagnostics.csv) omits conventional standard errors there and coefficients for deficient designs.

Adaptive L slopes changed sign (14 positive, 5 negative). The largest L slope change on deleting a training half-year was 0.022767. [Stability](coefficient_stability.csv) separates zeros from absence. [Failures](failures.csv) records pruned attempts and unsupported deletion fits. Deletions hold selected settings fixed and repeat preprocessing. The matrix files show removed fields and reversed-order checks.

## Validation and limitations

The 285 eligible client ratios of ACS consumed to positive ACP produced give 36 monthly arithmetic means. Client composition can change. Each supplied 2022–23 profile uses only earlier labels, starting with 2021. Strict and contextual results stay separate. B4 and B5 use history alone. Day 5 defaults retain their archived meaning. New fallback counts identify replacements by compact fits. Empty strata have undefined error.

Adaptive 90% empirical bands were available for 15 strict months, covering 93.3% with mean width 0.049641. Each uses only earlier absolute validation errors. Conditional Bayesian SD is separate. Neither validates coverage for new materials. Circular blocks of 2, 4 and 6 months use 1,000 joint draws per length. Ranges condition on fitted paths and omit search uncertainty. The screen requires 5% lower strict MAE, three winning halves, positive four-month lower bounds and positive contextual gains against both B0 and B2. Secondary searches are exploratory. [Segments](prediction_domain_comparison.csv) and [paired months](extended_feature_ablation.csv) retain the breakdowns.

## All procedures

MAE is shown for each policy. Remaining columns use strict dates. Bias is prediction minus actual. See [full scores](extended_model_scores.csv) and [87-configuration audit](reference_replay.csv).

| Procedure | Strict MAE | Context MAE | RMSE | Bias | Median AE | R² | Passes /24 | Defaults |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PCR_G9 | 0.007485 | 0.008032 | 0.008638 | -0.002009 | 0.007012 | 0.482 | 6 | 1 |
| Ridge_A | 0.007769 | 0.008088 | 0.009580 | +0.001130 | 0.006884 | 0.363 | 12 | 0 |
| Ridge_F_G | 0.007795 | 0.008138 | 0.009542 | +0.000841 | 0.006938 | 0.368 | 6 | 0 |
| Ridge_B | 0.007953 | 0.008105 | 0.009800 | +0.001992 | 0.006995 | 0.333 | 4 | 0 |
| Ridge_F_C | 0.008023 | 0.008231 | 0.009912 | +0.001653 | 0.007051 | 0.318 | 8 | 0 |
| Ridge_G10 | 0.008076 | 0.008096 | 0.009998 | +0.000193 | 0.007028 | 0.306 | 12 | 0 |
| B5 | 0.008076 | 0.008076 | 0.010009 | +0.001284 | 0.006881 | 0.305 | — | 0 |
| Ridge_G2 | 0.008083 | 0.008000 | 0.009532 | -0.002923 | 0.007218 | 0.369 | 8 | 0 |
| Ridge_F_N | 0.008119 | 0.008155 | 0.009841 | +0.001161 | 0.007835 | 0.328 | 8 | 0 |
| Ridge_F_I | 0.008141 | 0.008254 | 0.009898 | +0.001216 | 0.007056 | 0.320 | 6 | 0 |
| PCR_C | 0.008151 | 0.008019 | 0.009516 | -0.001418 | 0.008821 | 0.371 | 1 | 1 |
| Old_A | 0.008152 | 0.008096 | 0.009702 | -0.002934 | 0.006198 | 0.347 | 12 | 0 |
| Ridge_G0 | 0.008152 | 0.008096 | 0.009702 | -0.002934 | 0.006198 | 0.347 | 12 | 0 |
| Matched_A | 0.008165 | 0.008057 | 0.009774 | +0.000835 | 0.008354 | 0.337 | 12 | 4 |
| B4 | 0.008240 | 0.008240 | 0.010884 | +0.000114 | 0.005860 | 0.178 | — | 0 |
| Ridge_C | 0.008291 | 0.008302 | 0.009884 | +0.002577 | 0.007268 | 0.322 | 0 | 0 |
| Ridge_F_P | 0.008309 | 0.008209 | 0.010069 | +0.002063 | 0.007783 | 0.296 | 9 | 0 |
| Old_B | 0.008321 | 0.008318 | 0.009696 | -0.002757 | 0.007540 | 0.348 | 4 | 0 |
| Ridge_G4 | 0.008321 | 0.008318 | 0.009696 | -0.002757 | 0.007540 | 0.348 | 4 | 0 |
| PCR_G7 | 0.008326 | 0.007784 | 0.010063 | -0.002664 | 0.006936 | 0.297 | 1 | 1 |
| Ridge_F_K | 0.008328 | 0.008161 | 0.010191 | +0.001423 | 0.007121 | 0.279 | 2 | 0 |
| Ridge_Free | 0.008345 | 0.008214 | 0.010319 | +0.002504 | 0.007928 | 0.261 | 12 | 0 |
| Old_C | 0.008493 | 0.008596 | 0.009578 | -0.000209 | 0.008918 | 0.363 | 0 | 0 |
| Ridge_D | 0.008697 | 0.009222 | 0.010348 | +0.003025 | 0.009264 | 0.257 | 0 | 0 |
| Ridge_Proxy | 0.008750 | 0.008503 | 0.010619 | +0.003000 | 0.008315 | 0.217 | 12 | 0 |
| Ridge_ProxyFL | 0.008913 | 0.008875 | 0.010630 | +0.003859 | 0.008382 | 0.216 | 4 | 0 |
| Old_D | 0.009041 | 0.009794 | 0.010326 | -0.000719 | 0.009621 | 0.260 | 0 | 0 |
| Ridge_FreeWide | 0.009249 | 0.009054 | 0.010767 | +0.004089 | 0.009794 | 0.195 | 0 | 0 |
| B3 | 0.009258 | 0.009333 | 0.011663 | -0.002024 | 0.009305 | 0.056 | 12 | 0 |
| Adaptive | 0.009675 | 0.010085 | 0.011811 | +0.001153 | 0.008208 | 0.032 | 4 | 4 |
| PCR_B | 0.009825 | 0.010078 | 0.012385 | -0.005716 | 0.010741 | -0.065 | 5 | 1 |
| Bayes_B | 0.009861 | 0.009727 | 0.012057 | -0.006995 | 0.008919 | -0.009 | 4 | 0 |
| B1 | 0.009911 | 0.009911 | 0.012056 | +0.005309 | 0.008491 | -0.009 | — | 0 |
| Ridge_ProxyWide | 0.010070 | 0.009385 | 0.011777 | +0.005518 | 0.009611 | 0.037 | 0 | 0 |
| PCR_A | 0.010163 | 0.010375 | 0.012011 | -0.007477 | 0.009970 | -0.001 | 12 | 1 |
| PCR_G0 | 0.010163 | 0.010375 | 0.012011 | -0.007477 | 0.009970 | -0.001 | 12 | 1 |
| Old_E | 0.010250 | 0.009770 | 0.011816 | -0.000901 | 0.010453 | 0.031 | 2 | 4 |
| B0 | 0.010259 | 0.010259 | 0.012596 | +0.005465 | 0.008221 | -0.101 | — | 0 |
| PCR_D | 0.010270 | 0.009508 | 0.012737 | -0.001225 | 0.009303 | -0.126 | 1 | 1 |
| PLS_B | 0.010342 | 0.010207 | 0.012488 | -0.005680 | 0.009505 | -0.082 | 5 | 1 |
| Bayes_A | 0.010380 | 0.010225 | 0.012556 | -0.007396 | 0.010033 | -0.094 | 12 | 0 |
| Elastic_A | 0.010446 | 0.010111 | 0.012726 | -0.007175 | 0.009747 | -0.124 | 12 | 0 |
| Bayes_E | 0.010495 | 0.012578 | 0.013175 | -0.001145 | 0.009598 | -0.205 | 0 | 0 |
| B2 | 0.010596 | 0.010367 | 0.012821 | -0.007773 | 0.010571 | -0.141 | 12 | 0 |
| Bayes_D | 0.010643 | 0.010325 | 0.013040 | -0.003239 | 0.009621 | -0.180 | 0 | 0 |
| Elastic_C | 0.010724 | 0.010933 | 0.012653 | -0.003180 | 0.010419 | -0.111 | 0 | 0 |
| PLS_A | 0.010851 | 0.010534 | 0.013342 | -0.008279 | 0.010448 | -0.235 | 12 | 1 |
| PLS_D | 0.010943 | 0.011436 | 0.013331 | -0.003429 | 0.010035 | -0.234 | 1 | 1 |
| Ridge_E | 0.011005 | 0.009512 | 0.012672 | +0.001849 | 0.011040 | -0.115 | 2 | 4 |
| Bayes_C | 0.011119 | 0.010877 | 0.013188 | -0.003495 | 0.009918 | -0.207 | 0 | 0 |
| Elastic_B | 0.011167 | 0.011186 | 0.013428 | -0.008392 | 0.009671 | -0.251 | 4 | 0 |
| Elastic_D | 0.011317 | 0.010368 | 0.012971 | -0.003075 | 0.010960 | -0.168 | 0 | 0 |
| PLS_C | 0.011535 | 0.009994 | 0.013612 | -0.004108 | 0.010676 | -0.286 | 1 | 1 |
| Elastic_E | 0.011705 | 0.012153 | 0.013918 | -0.002119 | 0.011361 | -0.345 | 2 | 4 |
| PCR_E | 0.011848 | 0.011834 | 0.013426 | -0.002399 | 0.011642 | -0.251 | 2 | 4 |
| PLS_E | 0.012123 | 0.012289 | 0.013319 | -0.003130 | 0.013806 | -0.231 | 2 | 4 |
