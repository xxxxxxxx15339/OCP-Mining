# Day 4 • Chemical prediction and constrained profile search

[Reproduction and commands](README.md) · [Protocol](master_pipeline_protocol.md) · [Complete model comparison](model_selection_report.md) · [Prediction interface](forward_prediction_report.md) · [Optimization readiness](optimization_readiness.md) · [Protected evaluation](final_evaluation_protocol.md)

## 1. Executive conclusion

**Keep A1 as the chemical forecasting reference. No additional chemical variable improved forecasts reliably across timing and data policies.** Bayesian Ridge on the original three measurements had the lowest strict development MAE with one-month-old chemistry. With two-month-old chemistry the time-only model won. The apparent gains depend on the period and timing. No challenger passed the predefined promotion rule.

The most informative next measurement work concerns the provisional mappings, the release and exposure history, and the response to controlled composition changes. Reactive silica and Cd show conditional associations, but neither produced a general forecasting gain. The apparent CO₂ association weakens substantially after accounting for the core chemistry.

**The reserved January–November 2024 outcomes remain sealed.** The five-model evaluation is technically prepared for project-lead review. **Industrial optimization is blocked.** A dimensionless linear and robust optimization prototype passed independent checks. The system has no verified client limits, cost schedule or validated response to a change in composition.

## 2. Data and mapping

Work started at Git 6c0acbd555ccff0c89e9a612374cf7a23cb2172f. Day 4 adds a Python package around the hash-verified Day 1–3 archives. It retains the original results, protocols, tests, dependencies and release guard. The [six sources](day3_protocol.md) are fingerprinted. The alternative archive supplies no performance evidence and no code or estimator was loaded from it.

The response is reconstructed monthly ACS consumption divided by positive ACP output. From 2019–23 there are 474 verified client-month outcomes. Shared chemistry starts in 2021, with 285 overlapping client-months and 36 profiles. Strict dating includes 777 assays. Retrospective contextual dating includes 1,085 and its forecast reconstruction includes 936. At each of 24 origins in 2022–23 all clients move together. The resulting 189 scored rows per setting have only 24 shared monthly exposures, potentially fewer independent observations under serial dependence.

L1-C1 permits responses and chemistry through t−1. L2-C1 restricts responses to t−2. L2-C2 uses t−2 for both. These release assumptions are unverified. The [predictor coverage audit](reports/day4/predictor_coverage.csv) uses only strictly dated assay counts for the reserved calendar. It found the three core fields for all 33 timing-month combinations. It cannot establish arrival, revisions or actual material allocation.

The [extended registry](reports/day4/chemical_registry_extension.csv) preserves 76 official pairs over four sheets. Of the 28 shared Axe01 fields, O, D and S have confirmed historical identities as P₂O₅, CaO and rock sulfate proxies. No additional historical join was promoted. F and L remain candidate CO₂ and MgO. No 2.1852 conversion was applied to the historical proxy. No Axe02 measurements entered training.

## 3. Scientific feature analysis

The [assessment](scientific_feature_assessment.md) distinguishes marginal association, residual association conditional on controls, added forecast value and causal evidence. Strict monthly Pearson correlations with Cs were −.733 for P, −.722 for Ca, −.520 for rock sulfate and +.672 for F. Correlation of F with P was −.898. Conditional on the three core properties the F partial was +.116, ranging from −.132 to +.263 when excluding one half-year. L gave −.147, the two oxide candidates −.244 and −.228, and reactive and total silica +.366 and +.247. Adding trend and lag-one Cs to the controls changed the silica partials to −.080 and −.202.

These results motivate follow-up measurements. Collinearity, small support, time and unobserved processing prevent causal interpretation. [Scores for every field](reports/day4/chemical_feature_assessment.csv) keep client relevance independent from forecast usefulness. Unsupported sieve definitions, density, TS and incompatible silica ratios were withheld from the predictive search.

## 4. Controlled model comparison

The [full matrix](model_selection_report.md#complete-matrix) shows all 19 earlier references and 60 new configurations under both date policies. The [experiment registry](reports/day4/experiment_registry.csv) includes the groups, grids and parents. In each expanding training window inner chronological origins choose regularization or latent dimension on common earlier dates. Each inner fit uses only its own permitted history. A deterministic fallback applies with fewer than four eligible inner dates. Training-only support, median fill, scaling, redundancy checks and projections are [logged by fold](reports/day4/hyperparameter_selection_by_fold.csv).

The following are strict client-month MAEs. The full [score table](reports/day4/forward_model_scores.csv) also gives equal-month performance.

| Model | L1-C1 | L2-C1 | L2-C2 |
|---|---:|---:|---:|
| Persistence B2 | .015380 | .018120 | .018120 |
| Smoothing B5 | .014536 | .017549 | .017549 |
| Time T | .015912 | .016726 | **.015329** |
| A1 chemistry | .014569 | .014649 | .017514 |
| A3 calibrated proxy | .014705 | .014833 | .017883 |
| E3 hybrid | .014832 | .015796 | .018793 |
| Tuned Ridge core | .014479 | .014690 | .017632 |
| Tuned Ridge core + F | .014432 | .014562 | .017699 |
| Elastic Net core | .014492 | .014624 | .017456 |
| Direct PLS core | .014637 | .014718 | .017133 |
| Direct PLS core + F + L | .014648 | .014729 | .017487 |
| PCR core | .014657 | .014748 | .017151 |
| Bayesian Ridge core | **.014393** | **.014469** | .017637 |
| H3 rolling residual correction | .015462 | .015441 | .015615 |
| H4 quadratic calibration | .014866 | .014919 | .019421 |

The strict Bayesian core gain over A1 was .000176 for L1-C1, with 15 monthly wins and a four-month paired block range of −.000018 to .000353. At L2-C1 it gained .000181 and at L2-C2 it lost .000124. The contextual winners changed to Ridge with F (.014359), PCR with F and L (.014443) and T (.015329). Only the core Elastic Net showed a numerical gain beyond roundoff in all 12 timing, policy and weighting combinations. Its half-year and uncertainty checks failed.

Adding F to matched tuned Ridge gained .000048 and .000128 at C1 but lost .000067 at C2. H3 reduced A1 error by .001899 under L2-C2, with a four-month range of −.000968 to .004984, yet trailed T. No physical sign constraint was imposed. The proxy 1.699565 Ca/P − 1.020833 S/P is a partial contrast. Operating conditions, recovery and reactor free sulfate remain unavailable.

## 5. Frozen forward products

The [model card](forward_prediction_report.md) gives training dates, feature order, coefficients, numerical ranges, example calls and caveats. The [machine-readable freeze](reports/day4/frozen_model_specification.json) stores all snapshots. The L1-C1 A1 boundary equation is approximately 4.30239042 − .01234039 P − .00899959 Ca − .01889737 S. It is a pooled Ridge 16 forecast with lagged shared measurements. B5 is the separate history-only comparator.

For a supplied raw monthly profile the contemporaneous association is 4.74385351 − .01047650 P − .02084129 Ca − .02784577 S. Its chronological monthly mean MAE is .010596 and R² is −.141. The API abstains outside marginal, joint or distance support. Only 12 of 24 current profiles and 11, 8 and 8 lagged profiles would have passed the rolling strict checks. All original validation rows remain scored. Industrial units and intervention requests are unsupported.

Nominal 90% empirical intervals covered 14/15 supplied monthly means with mean width .0600. Client forecast bands covered all clients over only 14–15 assessable months and were wide. [Calibration results](uncertainty_report.md) separate Bayesian monthly-mean uncertainty from client prediction uncertainty. There is no calibrated counterfactual interval.

## 6. Inverse optimization

The [formulation](inverse_optimization_design.md) minimizes verified cost over feasible profile proportions subject to quality bounds, explicit Cs criterion, availability, capacity, support and uncertainty. The [specification and cost checks](day4/requirements.py) block unknown constraints and incompatible bases. An upper ceiling, target with tolerance and interval have distinct semantics. The ambiguous CS Spec grid cannot serve as a contract or realized target. The six grades and three washing plants retain their source ranges. Neither the HTN - HTM Ni anomaly nor the missing TBT minimum has been imputed. LS/LF, routing, recovery and allocation remain unresolved. All 306 combinations remain blocked.

Only the [artificial solver](day4/inverse.py) can return a candidate. Its artificial affine response and proportional costs permit exact LP constraints with box uncertainty. The nominal and robust optimum costs of 2.30 and 2.48 matched lower bounds and separate enumeration. A ceiling of .22 was nominally feasible and infeasible with unit uncertainty. The [nine cases](reports/day4/solver_results.json) distinguish mathematical infeasibility, missing costs and domain conflicts. Two profiles have the same response .60 at different costs, illustrating why a single inverse regression is inadequate. See the [verification and trade-off plot](optimization_readiness.md#synthetic-verification). These numbers have no OCP economic or operational interpretation.

## 7. Evaluation preparation and reproducibility

The [registered build](day4_freeze.json) binds the fitted equations, code and source hashes through the [manifest](reports/day4/manifest.json). The original 227 tests passed before extension. The expanded suite passed 247 tests. Two independent builds with hash seeds 11 and 203 reproduced the same 36 output files and manifest byte for byte, including all predictions, selected configurations, numerical results and figures. No nondeterminism was observed in this environment. See the [execution record](day4_reproduction.json) and [file index](day4_changes.md).

The [release protocol](final_evaluation_protocol.md) retains the original five-model gate, primary strict L1-C1 A1 versus B5 comparison, calendar exclusions and scoring rules. Only locked checks ran. Project-lead approval for one reserved evaluation and disclosure is outstanding. Neither a development fit nor the presence of assay dates grants authorization.

## 8. Scientific limits and priorities

- **Established in development.** The archives agree on common keys, fixed core and proxy predictions reproduce, and the artificial solver satisfies the tested mathematical checks.
- **Partially supported.** Some chemistry helps under specific release assumptions. Mapping evidence is strongest for O, D and S. Forecast comparisons depend on timing and available clients.
- **Exploratory.** Additional chemical identities, conditional associations, temporal bands and the supplied-profile regression require independent confirmation. Multiple comparisons and serial correlation limit precision.
- **Unsupported.** A reliable response to a new recipe, binding client compliance, real cost minimization and industrial savings require new evidence. Prioritize timestamped assay and client exposure records, signed specification and cost schedules, matched mass balances, operating measurements and independent controlled outcome validation. No observational coefficient should be used to recommend a composition change.
