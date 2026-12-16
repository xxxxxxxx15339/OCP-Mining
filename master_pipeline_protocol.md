# Day 4 development protocol

This extension starts at Git 6c0acbd555ccff0c89e9a612374cf7a23cb2172f. The [calendar](evaluation_protocol.md), [Day 3 protocol](day3_protocol.md) and [freeze](day3_freeze.json) remain in force. No new experiment is authorized for the reserved test. This plan precedes inspection of Day 4 scores. Earlier development findings are known.

## Data boundary

Verify the frozen Day 3 evidence and original fingerprints. Use the verified Day 1 development panel through December 2023 and the pinned Day 2 strict and as-of contextual cutoff features. No new target workbook parsing, alternative package scoring or cross-axis pooling. The only forward-looking audit counts finite approved chemical predictors in dataset_02 Sheet_02 by strict dates, excluding duplicate rows. Calendar presence does not prove release. Jan–Nov 2024 labels remain sealed. Later outcomes remain quarantined.

Separate four uses.

1. Same-month correlations and partials are retrospective on equal-client means. Complete-case sets are fixed within each comparison. Leave one half-year and one month out to assess influence.
2. Month-start forecasts use L1-C1, L2-C1 and L2-C2 independently. Label history starts in 2019. Link chemistry from 2021 at t−C to the entire client block in t. Use only training labels through origin−L, even when rebuilding past features. Validate the 24 origins in 2022–23.
3. A supplied Axe01 profile in the original raw representation can receive a separate contemporaneous monthly association estimate. Backtest fixed core Ridge on prior months with the current profile supplied. Never rank it with forecasts. No verified conversion to industrial units.
4. Counterfactual inference is blocked. Only the dimensionless artificial benchmark has a defined intervention response.

## Predeclared experiments

Preserve all named references including B2, B5, T, A1, A3, E3, F1–F5 and F7. E0–E9 below are Day 4 representation IDs, distinct from archived model names. P, Ca and rock sulfate denote raw proxies. F and L are candidate CO₂ and MgO.

| ID | Representation |
|---|---|
| E0 | P, Ca, rock sulfate |
| E1 / H1 | A_proxy alone |
| E2, E3 | E0 plus F or L respectively |
| E4 | E0 plus F and L |
| E5 | E0 plus Q and R silica candidates |
| E6 | E0 plus J and B iron and aluminium oxide candidates |
| E7 | E4 plus Q, J and B |
| E8 | Ca/P and rock sulfate/P on worksheet scale, without their dependent A_proxy |
| E9 / H2 | A_proxy plus F and L |
| E10 | E4 plus A_proxy |
| E11 | E4 plus F/P and L/P |

All groups get pooled tuned Ridge. Fixed Ridge 16 is included for parent contrasts. Compare equal-month and pooled Ridge on E0 and E4. Test direct PLS and PCR on E0, E4–E7 and PLS on E9. Elastic Net on E0, E4 and E7. Bayesian Ridge on E0, E4, E7 and E9. Test one-at-a-time fixed Ridge additions for every other assayed composition field, including traces, as exploratory screens. Exclude density, TS and granulometry from predictive additions because definitions are unresolved. No reactive/total ratio. H3 uses fixed A1 chemistry forecasts and Ridge 16 corrections from F,L fitted only to earlier rolling out-of-fold errors, with at least six residual months. Otherwise return the core prediction explicitly. After linear fits, H4 tests one quadratic curvature term in the training-standardized proxy with fixed Ridge 16. No sign restriction or unbounded search.

## Nested chronology and complexity

For each outer origin, consider earlier inner origins with at least six training chemistry months, requiring their held-out labels to be available by the outer label cutoff. Each inner fit reconstructs its own earlier calendar and uses its own t−L cutoff. Cache predictions by origin and configuration, never fitted values from later origins. Minimize average monthly mean absolute client loss on common inner dates. Require at least four such dates or use the fallback. Deterministic grids in tie preference order:

- Ridge summed loss with alpha 16, 64, 256, 4, 1, 0.1. Weight total equals client rows for both pooled and equal-month variants.
- Elastic Net mean loss on monthly means with (alpha, L1 fraction) pairs (0.002, 0.5), (0.002, 0.2), (0.0005, 0.5), (0.0005, 0.2).
- PLS and PCR use one through three components, capped by fold rank and one per three training months. The first option in each grid is the conservative fallback.

For shared regressors, aggregate to one response mean per date. Quadratic loss on client rows has the same slopes as loss on means weighted by row count. Equal-month Ridge uses N/M weight per mean. PLS, PCR, Elastic Net and Bayesian Ridge use one observation per month. Training-only medians require half the months and at least three finite observations. Standardize with training population moments, then remove constants, rank redundancies and absolute correlations ≥0.995 in declared order. Fit projections after screening. Store coefficients in standardized predictor coordinates and first-component directions with sign alignment. No full-sample diagnostic enters the training loop.

## Comparisons and decisions

Use identical keys within each timing and policy. Report client-month and equal-month metrics, period and client breakdowns, monthly wins/losses, signed prediction bias, RMSE and R², paired absolute and relative MAE gain against A1, the strongest historical-only reference, the parent, and the simplest model within 1% MAE if available. The 1% band is a descriptive parsimony convention without an economic interpretation. Use 1,000 circular paired resamples of two, four and six consecutive months. Report median monthly gains separately. Baseline ranking and comparisons are descriptive after multiple trials.

Promote extended chemistry only if it improves over A1 at all timings under both policies and weighting summaries, improves in at least three strict half-years per scenario and has a positive lower four-month block bound versus A1 at strict L1-C1. Otherwise retain the documented A1. B5 is the simple historical service with available client history. Keep the existing five-model reserved gate unchanged. Profile estimates stay exploratory and restricted to original-scale evidence.

For nominal 90% empirical bands use only past released validation dates. Take the finite-sample higher absolute-error order statistic at ceil(0.90 × (m+1)) after at least nine dates. Use one maximum client absolute error per date for client forecasts and one absolute monthly mean error for supplied-profile association. Bayesian Gaussian bands are for the monthly mean, evaluated separately. Measure width and coverage. Neither stationarity nor calibration under interventions is assumed.

Before reading pilot scores, two matched single-proxy parents were added (PLS and Bayesian E1) so each H2 contrast has the same estimator as H1. A pilot convergence warning prompted increasing the Elastic Net iteration limit to 200,000, with the same tolerance and a hard convergence check. No grid value changed. The final matrix contains 60 new configurations and 19 references.

## Additional diagnostics and freeze

After the pilot, add a rolling audit of support for the strict core models. Each assessed point must pass the training marginal ranges, the joint convex hull and the largest training leave-one-out nearest-neighbour distance in standardized coordinates. These tests are geometric warnings, without a physical validation claim. They govern the separate prediction interface. They never remove observations from the predeclared MAE comparisons or change the promotion rule. The reference model card records deployment snapshots at the development boundary. The approved future evaluation would use the existing rolling refit design.

Run `python -m day4 --out NEW_DIRECTORY` twice with separate output paths and compare with `python -m day4 --compare FIRST SECOND`. The builds validate the Day 3 freeze and record the Day 4 code, protocol and evidence hashes before and after fitting. Use `python -m day4 --check` for the archived build. None of these commands can evaluate the reserved block.
