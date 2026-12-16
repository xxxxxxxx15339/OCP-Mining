# Day 5 supplied-profile validation protocol

This plan was written before inspecting new direct model scores. Day 4 findings were already known. The baseline is commit 7c0f3ffb03b0603af036ecff8117e9c7369b5f11. This is a separate development study. It grants no approval to access outcomes.

## Estimand and calendar

A forecast (A) uses earlier data under a release scenario. Here the model (B) is given the contemporaneous monthly Axe01 chemical means from Sheet_02 and estimates the associated average across clients. A response to changing a recipe (C) remains unidentified. Material exposure and allocation are unknown. No client-specific profile is created.

The target is the arithmetic mean of the available verified client ratios of ACS consumed to positive ACP produced. Preserve the Day 1 eligibility rules and missing clients. This average gives equal weight to available clients, with possible changes in composition. It cannot be interpreted as a production-weighted plant ratio. Use 36 monthly observations with chemistry from 2021–23. The first 12 months initialize expanding development validation. Score each of the next 24 months once per model. No earlier response-only months in this comparison. Every outer fit, including calibration and preprocessing, ends at t−1. Supply chemistry at t without any claim of month-start availability. Strict dates are primary. The separate contextual sensitivity uses the conservative end-of-source-month cutoff reconstruction, excluding later anchor evidence. No cross-axis or retrospective feature pooling.

## Registered matrix

B0 and B1 use expanding monthly mean and median. B2 reproduces Profile_core on G0. B3 calibrates G1. Both use client-count weights and training-standardized Ridge 16. B4 and B5 are historical-only benchmarks on the monthly series, using last response and adjusted exponential smoothing with alpha .5. They cannot rank new compositions.

| Group | Representation on original worksheet scale |
|---|---|
| G0 | O, D, S, representing raw P, Ca and rock sulfate proxies |
| G1 | A_proxy = 1.699565 Ca/P − (98/96) S/P, using the existing full precision constants |
| G2 / G3 / G4 | Core plus F, L or both, candidate CO₂ and MgO |
| G5 / G6 / G7 | Core plus Q, R or both, candidate reactive and total silica |
| G8 | Core plus B and J, candidate aluminium and iron oxides |
| G9 | Core plus one training-selected extra, or core alone |
| G10 | Ca/P and S/P separately, testing the proxy coefficient restriction |
| Na / Cd | Core plus M or E individually, candidate Na₂O and Cd |
| H2 | Calibrated proxy plus F and L |
| RF / RL | Core plus training-orthogonalized F or L |
| H3 | B2 plus rolling error correction using F and L |
| Curve | Calibrated proxy plus its standardized squared term |

G10 frees two relative terms from the same partial simulator contrast. Never stack them with their exact linear combination. No physical unit conversion or invented reactor input. Ratios require positive P. Candidate identities retain the evidence in the [Day 4 registry](../day4/chemical_registry_extension.csv). Include Na and Cd as single impurity screens. No sieve percentile, reactive-to-total contrast, unrestricted polynomial or sign assumption. One quadratic proxy term tests curvature of calibration only.

- Fixed count Ridge 16 tests G0–G8, G10, Na, Cd and H2. Fixed equal-month checks G0 and G4. Tuned equal-month Ridge tests all groups G0–G10, Na, Cd, H2, RF and RL. Also tune count-weighted G0 and G4. For equal-month Ridge assign N/M to each month where N is the number of training client observations and M is the number of training months. Count weights reconstruct the historical pooled squared loss up to an additive constant and do not shift the scoring target. No precision benefit is assumed.
- Direct Bayesian Ridge, PLS, PCR and Elastic Net use one observation per month on G0–G10 and H2. Bayesian precision estimates use only training data. PLS and PCR project after preprocessing. Record standardized slopes and the fraction of input variation reconstructed by latent methods. These do not measure causal importance.
- RF and RL remove the least-squares projection of the training-standardized candidate on the standardized core with intercept. Apply that projection and training residual scale to the new profile. This changes the shrinkage geometry without adding evidence. H3 uses chronological B2 errors from earlier origins with at least six prior training months. Require six such errors or return B2. Use equal-month Ridge 16 normalized as above. Curve uses the same count-weighted Ridge 16 as B3.
- In G9 evaluate fixed equal-month Ridge 16 OOF losses for the core and each single addition in priority order core, F, L, Q, R, B, J, M, E. Require at least four prior common losses and at least 80% finite training support for a candidate. Select minimum past mean absolute loss with that tie order. Repeat selection at each inner and outer date. This is deliberately a small adaptive screen.

## Chronology

Begin inner prediction after six months. A cached loss is from the fit made before its own target and becomes eligible only at the next month. Minimize earlier monthly MAE on common dates. Require four inner dates, otherwise use the first available grid entry. Ties follow declared order. Ridge grid 16, 64, 256, 4, 1, .1 on summed weighted squared loss. Elastic Net grid (.002,.5), (.002,.2), (.0005,.5), (.0005,.2) for penalty and L1 fraction on mean loss. PLS/PCR components 1, 2, 3 capped by rank and one per three months. Use the Day 4 train-only median, minimum half and at least three finite months, training population scaling, constant and rank screen, absolute correlation threshold .995 in group order. Median fill allows all-month research scores. Serving requires all selected measurements.

## Comparisons and decision

Score all months equally. Report MAE, RMSE, conventional R², bias (predicted minus actual), median absolute error, training support, complexity, half-year results and monthly wins, losses and ties (tolerance 1e−12). The validation mean is only the R² denominator. Compute paired gains as reference MAE minus model MAE, relative gain divided by reference MAE. Require identical calendar keys. Resample whole dates jointly in 1,000 circular block draws each at lengths 2, 4 and 6. Use descriptive 2.5% and 97.5% percentiles. These intervals condition on fitted paths. Many comparisons, serial dependence and the prior research limit inference.

For promotion require at least 5% lower strict MAE than both B2 and B0, gains in at least three strict half-years against each, positive lower four-month paired bounds against each and positive gains against each under the contextual policy. Five percent is a research screening convention, without economic significance. Rank qualifying direct fits by strict MAE, then mean complexity and name. Otherwise keep B2. Disclose the numerical leader separately. Evaluate B4/B5 as historical context only. Preserve the original forecast selection and all previous approval scopes.

## Support and uncertainty

Apply the original geometric checks on the required raw input vector. Require finite raw data, compatible declared worksheet representation, marginal ranges, convex hull membership and standardized distance no greater than the training maximum leave-one-out nearest distance. Use complete historical profiles for geometry. Physical units remain unverified for all profiles. Compare integrity alone, marginal alone, distance alone, marginal plus distance, hull alone and the full rule as diagnostics, with no threshold optimization. Score every origin even when the service would abstain. Only the full rule can permit a research estimate.

For nominal 90% bands use the previous validation absolute errors in ascending order at rank ceil(.9 × (n+1)) after at least nine dates. Compare a temporal variant on nonoverlapping two-month maxima anchored at January 2022, using only completed prior blocks and the same order formula after nine blocks. The radius updates at block starts. Report both monthly hits and joint block hits. Compare Gaussian Bayesian 90% bands for monthly responses. Report missing early bands explicitly. No exchangeability or intervention coverage guarantee.

## Follow-up after the first score inspection

The difference in acceptance rates prompted an additional paired check on the strict and contextual months jointly accepted by B2 and the numerical leader, and on the complementary months. These strata are descriptive. They do not change ranking, admission thresholds, the final-test population or the promotion rule. The archived release proposal fixes both boundary equations for a future independent check. No adaptive feature selection will run on that test.
