# Uncertainty and support

[Date-level calibration](reports/day4/prediction_uncertainty.csv) · [Coverage by method](reports/day4/interval_coverage.csv) · [Paired gains](reports/day4/paired_model_comparisons.csv) · [Input support](reports/day4/rolling_support.csv)

## Prediction bands

At each validation date, use only validation errors whose target is released by t−L. Each released date contributes one maximum absolute client error to the forecast calibration. Use the ordered value at rank ceil(0.90 × (m+1)) among m such dates, starting at nine dates. Add and subtract this radius from each point forecast. The table stores lower and upper around the mean prediction for plotting. For client-specific methods such as B5 use each client's [own prediction](reports/day4/forward_predictions.csv) with that shared radius. Coverage is calculated on those individual predictions. For the supplied-profile model, the score is absolute error of the monthly mean.

| Strict method and target | L1-C1 hits / count, width | L2-C1 | L2-C2 |
|---|---:|---:|---:|
| A1 client empirical | 117/117, .2356 | 109/109, .2373 | 109/109, .2044 |
| B5 client empirical | 117/117, .2305 | 109/109, .2522 | 109/109, .2522 |
| Bayesian E0 empirical client | 117/117, .2331 | 109/109, .2345 | 109/109, .2088 |
| Bayesian E0 Gaussian monthly mean | 24/24, .0584 | 24/24, .0596 | 23/24, .0592 |

The empirical client bands cover all clients in just 15, 14 and 14 evaluable months. Their widths are large relative to point error. Early small-sample quantiles are governed by extreme observations. Keeping those observations makes the limitation visible. The supplied-profile band covers 14/15 monthly means, with mean width .0600. The final fitted radius .02430 uses all eligible development errors and need not equal half the historical mean width.

Bayesian Ridge assumes a linear conditional mean, Gaussian observation noise and isotropic Gaussian coefficient regularization with precisions estimated on training months. Its nominal 90% interval is prediction ± 1.64485 posterior predictive standard deviations for a monthly mean. It omits between-client spread and structural changes. Comparing that narrower width directly to the client bands would conflate targets. Neither method establishes nominal future coverage under serial dependence, changed assays, operating shifts or interventions.

## Paired sampling uncertainty

Subtract model absolute loss from reference absolute loss on the same client-month keys. Resample whole months jointly, retaining clients and recomputing the chosen weight denominator. Each of 1,000 circular draws joins two-, four- or six-month runs until it reaches 24 months. These are descriptive percentile ranges with overlapping development comparisons. They condition on the realized forecasting paths and omit uncertainty from repeating selection on a new history.

Strict L1-C1 Bayesian E0 gains .000176 against A1. The four-month 95% range spans −.000018 to .000353. The lower endpoints using two and six months are −.000008 and −.000017. Under L2-C2, PLS E0 gains .000381 with a four-month range of −.000032 to .000889. Changing block length from two to six shifts that lower endpoint from −.000029 to +.000012. This is too sensitive to call a reliable improvement. The analysis has only four validation half-years. Multiple comparisons further weaken any isolated positive result.

## Inverse uncertainty

Material variation, assay error, transformation error, response error and cost error are distinct fields in the [artificial cases](reports/day4/benchmark_cases.json). The robust LP protects every constraint against the specified independent box. At a .22 ceiling, the nominal benchmark is feasible and the unit-scale box is infeasible. Unknown LS/LF meaning or absent recovery is a missing model, which cannot be repaired by a wider confidence band. No historical interval is a validated error set for a changed recipe.
