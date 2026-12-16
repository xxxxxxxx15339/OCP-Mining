# Day 6 · Test whether additional chemical measurements improve Cs estimation

Work in the existing OCP-Mining repository. Implement, run, audit and report a separate development study. Use Day 5 commit `90ce08cad10731fec858ea9cf25198e3ac1c72ef` as the reference. Inspect the actual checkout, read applicable repository instructions, preserve local changes and document drift. Do not reset the branch. Keep all new results local. Do not commit, push, upload, publish, modify access settings or change any prior frozen file, approval, service or model.

## 1. State the decision before fitting

For a supplied monthly Axe01 chemical profile, does a model using more than four measured fields improve the estimate of average Cs beyond a comparable compact model? Separately, how often could the model actually return an estimate under the existing support rule? Distinguish the value of a measurement for Cs prediction from its value as a client specification.

A defensible negative result completes the study. A wide model may be useful for investigating associations even when no historical validation profile is admissible. Do not activate recipe ranking, infer causal responses, invent operating inputs, or infer physical units from numeric values. A low-error prediction for an unsupported input is an offline diagnostic only.

## 2. Preserve the evidence and replay the reference

- Read README.md, day5_freeze.json, reports/day5/supplied_profile_validation_protocol.md, day5_report.md and profile_evaluation_proposal.md in that directory. Inspect day5/models.py, evaluation.py, domain.py, service.py, day4/data.py, forward.py, service.py, day2_features.py, tests/test_day5.py and tests/replay_day5.py. Inspect the chemical mapping registry and Day 3 and Day 4 diagnostics before recomputing anything.
- Use a separate package such as `day6/`, separate tests and a new untracked output directory outside previously hashed trees. Keep the approved 2024 evaluation design unchanged. Never access, load, reconstruct, score, use for imputation or unlock January–November 2024 outcomes. Use the verified development extracts via `day5.models.inputs(policy)`. Never read a full target worksheet and filter it afterward.
- Record the commit, dirty state, versions, input hashes and frozen hashes. Run the existing Day 5 tests and replay. Run the official check if all authorized local prerequisites are available. If full verification is blocked, distinguish that from the reproducible development-extract checks. Proceed with independent checks and clearly label any provisional result. Halt affected comparisons on unexplained data or reference mismatches.
- Independently verify keys, actuals and scores across 87 configurations × 2 policies × 24 months. Confirm strict MAEs near 0.010259 for B0, 0.010596 for B2, 0.008152 for Ridge_G0, 0.008083 for Ridge_G2, 0.008076 for Ridge_G10, 0.008326 for PCR_G7 and 0.007485 for PCR_G9. Compare full-precision archived rows within a declared numerical tolerance. Never write these reference numbers as generated results.
- Reproduce the distinction between the rolling PCR_G9 procedure and its frozen snapshot. The strict selection chose E in 15 months and R in nine. At the six strict origins accepted by both interfaces, B2 scored about 0.005691 and PCR_G9 about 0.005766. The latter’s all-month lead arose outside common support. No challenger met all Day 5 promotion tests. Preserve B2 as the reference.

## 3. Lock the protocol and experiment budget

Before evaluating new scores, save a dated, hashed protocol and machine-readable experiment registry. Declare each model, predictor order, mandatory raw inputs, parent, weighting, tuning grid, tie order, minimum history, missing-data policy, fallback, complexity measure, comparisons and exclusions. Distinguish the following scopes.

- The target at month t is the arithmetic mean across available, verified client ratios ACS consumed / positive ACP output in that month. Use the original exclusions. Check 285 ratios across 36 profiles. Do not use a median, sum-of-totals ratio, or eight copies of each input profile as independent observations.
- Use January–December 2021 to initialize the outer history. Predict each month in 2022–23 once using its supplied chemistry at t and targets through t−1. Score all 24 months equally. Separate primary strict dates from the contextual sensitivity, using the end-of-source-month cutoff data. Do not pool policies or substitute completed retrospective panels.
- Preserve Day 5 B0, B1, B2, B3, Ridge_G0, Ridge_G2, Ridge_G4, Ridge_G10, PCR_G0, PCR_G7 and rolling PCR_G9. B4 and B5 are history-only context. Reuse identical verified predictions. Record replays separately from new hypotheses. Do not mix in Day 4 lagged forecasts or client-level errors.
- Primary question: compare one adaptive extended procedure against its compact counterpart. Use Ridge with the same expanded penalty grid for both. The compact counterpart uses A. The extended procedure jointly selects a group from B, C, D and E and a penalty using earlier inner losses only. Also report each fixed group. Keep PCR, PLS and other families as prespecified secondary comparisons. A minimum selected after seeing all 24 outer errors is a descriptive leader. Never attach that score to a newly selected fixed model as independent evidence.
- In each inner and outer fit, use earlier data only for screening, imputation, scaling, dimension reduction, residualization, calibration and tuning. Reuse earlier out-of-fold losses only after the corresponding response was observed. Start inner fits after six months. Require at least four common past errors for each selection. For the primary contest require the intended active raw group in each eligible inner fit. Use the intersection of valid prior loss dates for the declared candidates. Log dropped or reduced fits. If fewer than four common dates are available, or the selected full group cannot be fitted at the outer origin, use tuned A as a named fallback. In an additional matched comparison, tune A on the identical inner dates whenever possible. Report how often a purportedly extended procedure used the fallback. Use deterministic group order B, C, D, E and then the stated grid order for ties. Preserve the separate legacy G9 rule unchanged.
- Include a matched-support sensitivity restricted to dates where the same methods had sufficient training support. Never allow missing predictions to make a model win. Keep a 24-row ledger per procedure, policy and model, with statuses and reasons. Score complete procedures including declared fallbacks, report standalone fit counts, and disqualify incomplete procedures from the primary ranking.

## 4. Map inputs and test support before fitting

Read the historical letters from the versioned registry. Keep the raw numerical basis of Axe01 Sheet_02. O, D and S denote the P₂O₅, CaO and rock SO₄ proxies. O has a conflicting scale. D and S have unresolved scales. The remaining identities are provisional. F is the CO₂ candidate, L MgO, E Cd, Q reactive silica, R total silica, J Fe₂O₃, B Al₂O₃ and M Na₂O. Column S differs from reactor free sulfate. Preserve Q and R separately. Label equations with column codes and provide a separate chemical legend.

| Group | Raw worksheet columns in order | Relation to the prior study |
|---|---|---|
| A | O D S | G0 |
| B | O D S F L | G4 |
| C | O D S E Q R | New fixed joint group |
| D | O D S F L E Q R | New fixed joint group |
| E | O D S F L E Q R J B M | Eleven simultaneous fields. G9 only selected one extra |
| F | Other eligible measurements | Exploratory only. Predefine eligibility and log exclusions |

Apply the Day 5 raw-input rule separately at each origin using only complete earlier profiles. Check completeness, marginal ranges, standardized distance to the nearest training point against the training leave-one-out maximum, and convex-hull membership. Keep the same tolerances. Use underlying raw fields for ratios and latent components. Preserve a separate check for the actual required inputs when a procedure changes its feature set. A reduced model or fallback cannot inherit the full group’s label.

Independently reproduce these preliminary counts when every listed raw field is required. Investigate differences and retain computed values.

| Group | Strict accepted / 24 | Contextual accepted / 24 |
|---|---:|---:|
| A | 12 | 13 |
| B | 4 | 2 |
| C | 0 | 0 |
| D | 0 | 0 |
| E | 0 | 0 |

Handle insufficient complete rows, deficient affine rank, nonfinite inputs and numerical hull failures explicitly. Mark the assessment indeterminate and withhold service on computation failure. Distinguish a computed rejection from an uncomputable test. Do not weaken the rule, impute serving inputs, silently drop a field, or replace the raw hull with a projected hull. Report accepted, rejected, indeterminate and joint-support counts and errors. Empty strata have undefined MAE, never zero. A six-month comparison is descriptive. Zero support precludes any claim of demonstrated in-domain performance.

## 5. Separate chemistry diagnostics from prediction

- For each date policy provide monthly field and target Pearson and Spearman matrices, pairwise n matrices, consecutive-month first differences, coverage, mean, SD, identity status, units, time stability and influence by year. Do not bridge a gap. Link to or reconcile the existing Day 3 matrices. Explain sample differences from Day 4, where some diagnostic frames also require lagged responses.
- For each extra field, partial out O, D and S with an intercept from that field and Cs on common months. For a core field control only for the other two. Report controls, n, rank, residual degrees of freedom and undefined cases. Never regress a variable on itself for a partial correlation.
- Use a common complete-case design for each group’s descriptive standardized singular values, rank, condition number, VIF and PCA spectrum. Report sample size and tolerance. Avoid deriving PCA or VIF from incompatible pairwise samples. Separately record the actual training matrix after preprocessing in each fold. Include missingness and redundancy tests for Q/R and B/J.
- Examine OLS for diagnosis. Use the rank of the design including the intercept. If rank is deficient, do not claim unique coefficients. If residual degrees of freedom are zero, do not calculate conventional standard errors or interpret exact fit. Group E starts with 12 months and 12 parameters including its intercept. Some inner histories are smaller still. Do not silently turn a reduced fit into a full equation.

## 6. Fit controlled comparisons

1. For a fair Ridge comparison, run the original grid and an expanded grid that retains every original candidate in its original tie order, for example `[16, 64, 256, 4, 1, 0.1, 512, 1024, 4096]`. Preserve Day 5 summed weighted loss, with equal weights N/M per month for tuned equal-month Ridge, N eligible client responses across M training months. Keep B2 count-weighted with alpha 16. Export sum of weights, alpha and alpha/sum(weights). Compare old versus new grid on the same fields and extended versus compact on the same grid. Report boundary selections and convergence.
2. Preserve the training-only preprocessing in day4/forward.py, including median fill for offline evaluation, scale checks and redundancy filtering. Record all fields removed, including the effect of column order. For each eligible group, compare PCR and PLS with one to three training-supported components under Day 5 limits. Record the actual transformations and component directions. Return latent equations and equivalent worksheet-coordinate equations. Include Bayesian Ridge with conditional uncertainty and Elastic Net with training-only penalty selection and selection frequencies. Use matched family-specific A parents. Treat the entire secondary search as exploratory.
3. Reuse `day2_features.physics` with positive O and the exact constants `98/56 * 0.991 * 0.98` and `98/96`. Use ratios of monthly field means as in Day 5. Compare calibrated proxy alone, proxy + F/L, proxy + F/L/E/Q/R, and two free ratios alone versus those ratios + F/L/E/Q/R. Use distinct names from Day 5 Correction_H3. Compare within the same family, weight convention and tuning budget. The proxy is an exact combination of the two ratios. Do not stack all three. Investigate other transformations only on compatible positive inputs with documented bases. Record why each rejected transformation was excluded. Export ratio equations as functions of raw inputs. Do not claim linearity in raw fields for a ratio model. No guessed BPL conversion, closure normalization, incompatible log ratios, or simulated operating history.
4. For each fold, preserve the training dates, chosen group, ordered active fields, exclusions, hyperparameters, imputation values, offsets, centers, scales, intercepts, standardized slopes and original-coordinate slopes. Check that the exported equation reconstructs predictions including transforms and medians. Summarize coefficient signs, range, dispersion, inclusion frequency and sensitivity to deleting one earlier month or half-year, refitting inside each window. Distinguish absent, pruned and fitted-zero coefficients. Report instability without causal labels. Refit the final snapshots on all 36 development months only after completing the rolling paths.

## 7. Score, stress-test and decide

Report monthly MAE, RMSE, mean signed error, median absolute error and R² across the full 24 predictions. R² is undefined for constant targets or a single origin. Break down by half-year, hardest months, and support. Show paired monthly gains and win/loss/tie counts using Day 5 tolerances. Compare against B0, B2, the same-family core, rolling PCR_G9, and the corresponding simpler parent. Retain both overall and commonly supported comparisons. Report the largest month’s contribution and deletion sensitivity.

Reuse the Day 5 paired circular block analysis using lengths 2, 4 and 6 with 1,000 joint draws per length. These ranges condition on fitted paths and omit search uncertainty. Report the original research screen against B2 and B0, including at least 5% lower strict MAE than each, gains in at least three half-years against each, positive lower four-month bounds against each, and positive contextual gains against each. Report separately whether adding fields improves on the same-family matched compact parent and whether it beats rolling PCR_G9. Never treat passing an error screen as service approval.

Provide empirical 90% prediction bands from earlier rolling errors only. Report calibration counts, prior-only availability, coverage and width. Separate Bayesian conditional uncertainty from empirical error bands. Do not claim validated uncertainty for new materials. Record failed fits and null results. Permit no qualifying extended equation, overlapping candidate roles or an inconclusive outcome.

## 8. Deliver and verify

Create a dedicated local run directory and save the study there.

- `extended_model_scores.csv`, `extended_feature_groups.csv`, `multicollinearity_analysis.csv`, full correlation matrices and pairwise counts.
- `extended_coefficients_by_fold.csv`, `coefficient_stability.csv`, `hyperparameter_selection.csv`, `extended_predictions.csv`, `extended_feature_ablation.csv`.
- `prediction_domain_comparison.csv`, `paired_model_comparisons.csv`, `support_by_origin.csv`, `failures.csv`, `protocol.md`, `manifest.json`.
- `candidate_equations.json` with separate roles for the predictive leader, extended equation and interpretable proxy. A role can be null with a reason. For each available snapshot export exact fitted values, units or status, transforms, model family, penalty, training dates, replay checks and links to the procedure’s results. Clearly distinguish each snapshot from the procedure that produced the reported performance.
- `extended_equation_report.md` with a one-page decision, candidate equations, all losses, coverage, coefficient stability, useful specification-only fields, optimization limits, data still needed and plots of complexity, variable count, error, R², penalty paths, incremental gains and domain coverage.

Add regression tests for future-label perturbations, preprocessing isolation, isolation of the two date policies, grouped dates, missing silica, zero denominators, high-dimensional rank failures, zero accepted profiles, missing predictions, fallback accounting, deterministic ties and equation replay. Validate identical scoring keys, rerun twice into fresh directories with different hash seeds and compare outputs. Verify previous freezes remain unchanged. Return actual commands, checks passed, limitations and paths. Do not release or overwrite any approval artifact.


## Method references

Use the [frozen Day 5 study plan](https://github.com/xxxxxxxx15339/OCP-Mining/blob/90ce08cad10731fec858ea9cf25198e3ac1c72ef/reports/day5/supplied_profile_validation_protocol.md) for the project-specific definitions. [Hyndman and Athanasopoulos, section 5.10](https://otexts.com/fpp3/tscv.html) explain chronological evaluation. [Cawley and Talbot, JMLR 2010](https://www.jmlr.org/papers/v11/cawley10a.html) discuss selection bias. Keep the earlier scores, the present exploratory search and any future independent evaluation clearly separated.
