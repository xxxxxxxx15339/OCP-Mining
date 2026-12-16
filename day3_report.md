# Day 3 • Chemical identity, forecasting and material readiness

**Decision.** Keep the Day 2 forecasting references. F, the candidate CO₂ field, contains information about simultaneous Cs variation. Its incremental forecast value depends on the age of the chemistry. No new family consistently improves on the strongest comparable reference. The reserved evaluation specification is frozen for lead review. The holdout remains sealed. Verified recipe optimization is blocked.

[Execution and final gate](day3_protocol.md) · [Scientific assumptions](scientific_assumptions.md) · [Limitations](data_limitations.md) · [Day 2 benchmark](day2_report.md) · [Run manifest](reports/day3/manifest.json)

## What changed

The root implementation now has one import path, the missing proxy registry, complete direct dependencies, blinded target reads and regression checks. Original reports are preserved. The expanded work uses 474 verified development outcomes, 777 strict assays and 1,085 retrospective contextual assays. Only 936 contextual assays qualify under the conservative forecast date rule. These produce 36 distinct chemistry months, 285 overlapping client-months and 189 scoring keys in 24 validation months. The new workbooks supply metadata and material ranges. They add no independent forecast dates.

The [mapping audit](mapping_validation_report.md) verifies 76 official name and element pairs across four worksheets. It confirms the sequence E1 P₂O₅, E4 CaO and E15 rock sulfate at the three established historical anchors. E8 is CO₂, E3 is MgO, E6 is Al₂O₃, E7 is Fe₂O₃ and E5 has distinct reactive and total silica qualifiers. E11 is MO on Axe02 only. Identifiers E20–E22 collide across axes. The historical F hash agrees with the CO₂ position in all four signatures. Its exact crosswalk remains provisional because the official file omits hashed keys.

Strict O averages 55.916. Treating O as BPL would give 25.589 and a more plausible oxide sum. Yet only raw O reproduces the observed companion ratios, and the mine formulas do not establish a historical basis. No scale correction enters a fit. The [chemical analysis](chemical_analysis_report.md) separates descriptive statistics, physical hypotheses and prediction. The CO₂ candidate's Pearson correlation of +.672 falls to +.066 controlling P and Ca and +.116 with rock sulfate added. The 36 dates and strong dependence among fields prevent a unique interpretation.

## Chronological forecasts

Strict dates, equal client-month evaluation, pooled training for new regressions. Entries are MAE in source Cs units. Bold entries identify the strongest retained Day 2 comparator for each timing. Some rows are numerical replications rather than independent models.

| Family | L1-C1 | L2-C1 | L2-C2 |
|---|---:|---:|---:|
| B2 persistence | .015380 | .018120 | .018120 |
| B5 smoothing | **.014536** | .017549 | .017549 |
| T time only | .015912 | .016726 | **.015329** |
| A1 three raw means | .014569 | **.014649** | .017514 |
| E3 historical context plus A_proxy | .014832 | .015796 | .018793 |
| F0 historical context | .015155 | .017212 | .017563 |
| F1 core plus A_proxy | .014633 | .014761 | .017530 |
| F2 add CO₂? to F1 | .014631 | .014729 | .017939 |
| F3 add CO₂?/P to F2 | .014625 | .014721 | .017967 |
| F4 impurity ratios with F1 | .015819 | .016318 | .019363 |
| F5 silica pair with F1 | .015771 | .016831 | .019091 |
| F7 CO₂? and MgO? with F1 | .015493 | .015790 | .018909 |
| M3 F7 with context | .015791 | .017603 | .019790 |
| M4 F7 correcting B5 | .019625 | .024549 | .028988 |

[All scores and training ranges](reports/day3/model_scores.csv) · [Predictions](reports/day3/model_predictions.csv) · [Parent ablations](reports/day3/ablation_results.csv) · [Paired uncertainty](reports/day3/paired_comparisons.csv) · [Client, month and half-year results](reports/day3/temporal_robustness.csv)

**What improved.** Adding F to F1 reduced strict MAE by .0000014 and .0000319 at the two C1 timings. Both paired four-month ranges span zero. With two-month-old chemistry the addition cost .0004095. The further F/P addition yielded .0000061 and .0000083 at C1 and lost .0000283 at C2. Total silica alone modestly improved the stale-chemistry parent, still trailing T. F4, F5, F7 and hybrid extensions fail to justify promotion. F6 and the full simulator remain unscored for lack of evidence.

**Why the comparator matters.** Under strict L2-C1, F3 beats historical T by .002005 but trails three-variable A1 by .000072. F3 wins 14 months against A1, loses eight and ties two. The larger losses offset more frequent small gains. In 2022H2 its MAE is .013862 versus A1's .012433. The gain over A1 has a paired 95% range of [−.000775, .000454]. These are descriptive resampling ranges, conditional on the observed forecasts.

**Sensitivity.** Contextual F3 scores .014548, .014676 and .018166. At L2-C1 it improves on contextual A1 (.014773) by .0000965, with 13 wins, eight losses, three ties and a range of [−.000626, .000636]. This small advantage does not hold under strict dates. Equal-month scoring preserves the strict reference winners with MAEs .014489, .014631 and .015305. Under equal-month training and client-month scoring strict F3 gives .014625, .014718 and .017918. Shared M4 residual aggregation agrees with equal-month M4 within 1e−12 and gives .019617, .024530 and .028871. No additional evidence comes from replicating the same profile across clients.

![Strict forecast gains relative to the strongest retained comparator](reports/day3/gains.png)

## Material data and next decision

[Material audit](transformation_semantics_report.md) · [Eligibility](optimization_readiness.md) · [Alternative implementation](alternative_model_review.md)

The grade inventory has 102 grade-variable records, with one missing TBT lower bound. Review HTN - HTM nickel at 0.09–0.25 ppm. The 306 grade-variable-plant pairs lack defined LS/LF semantics, compatible bases, recovered masses and allocation evidence. No recipe features qualify. The archive uses different targets, filters, prediction timing and source workbooks. Its reported scores remain unverified.

The immediate measurement priorities are a signed header and unit crosswalk, laboratory method definitions, availability logs, paired mass balances and client-specific material consumption records. The [frozen specification](day3_freeze.json) is ready for approval review as a conditional historical backtest. The primary contrast is strict L1-C1 A1 versus smoothing, with persistence, time and E3 references and all three delays retained. No final evaluation or industrial intervention has been authorized or performed.

## Reproducibility

All 227 tests passed. Two independent processes with different hash seeds reproduced all 120 CSV files and four plots byte for byte. The original Day 1 score file and the five named Day 2 reference prediction series matched their archives exactly. Only A4 and C3 changed in the full Day 2 replay following the revised feature ordering. See [changes and verification history](day3_changes.md), [comparison evidence](day3_reproduction.json) and [execution commands](day3_protocol.md).
