# Scientific assessment of shared Axe01 chemistry

[All 28 fields and both policies](reports/day4/chemical_feature_assessment.csv) · [Extended registry](reports/day4/chemical_registry_extension.csv) · [Mapping evidence](mapping_validation_report.md) · [Original named matrices](reports/day3/chemical_correlation_matrix.csv)

## What can be identified

All 76 official pairs retain their workbook evidence. Only three Axe01 historical joins are verified, O → P₂O₅, D → CaO and S → rock sulfate. The historical numerical scale remains unchanged. The factor 2.1852 occurs in grade formulas and does not settle the historical scale. The registry separates original unit, mapped unit, raw scale and unknown measurement basis. Columns F and L plausibly match E8 CO₂ and E3 MgO. E5 needs its reactive or total qualifier. E11 MO has no verified shared Axe01 column. No cross-axis pooling, assumed organic matter, reactor sulfate substitution or grade conversion enters the model.

## Conditional information

For each candidate, take the exact same complete months for the monthly mean response, the candidate, the controls, the time index and both lagged responses. Include an intercept and correlate the two least-squares residual series. The core control set is P, Ca and rock sulfate, dropping the tested variable itself for a core row. The sensitivity columns add linear trend and the mean Cs at t−1 or t−2. Separate trend plus history controls alone are available in the CSV. These regressions use current chemistry for explanation. Their partial coefficients have no month-start interpretation.

| Candidate | Strict months | Pearson | Spearman | Core partial | Omit one half-year, min to max | Core + trend + L1 | Core + trend + L2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| F, CO₂ | 36 | .672 | .542 | .116 | −.132 to .263 | .195 | .234 |
| L, MgO | 36 | .423 | .292 | −.147 | −.247 to −.081 | −.079 | −.165 |
| B, Al₂O₃ | 36 | .248 | .106 | −.244 | −.347 to −.123 | −.150 | −.242 |
| J, Fe₂O₃ | 36 | .071 | .172 | −.228 | −.343 to −.174 | −.208 | −.275 |
| Q, reactive silica | 33 | −.242 | −.305 | .366 | −.057 to .637 | −.080 | −.059 |
| R, total silica | 35 | −.012 | −.158 | .247 | −.118 to .463 | −.202 | −.145 |
| E, Cd | 36 | .348 | .250 | −.384 | −.558 to −.120 | −.192 | −.253 |

F correlates −.898 with P, −.805 with Ca and +.728 with L. Its core partial spans .015 to .259 when deleting one month and changes sign when deleting a half-year. The contextual partial is .092. L remains weakly negative conditionally despite its positive marginal correlation. Q and R switch sign with additional controls. Their missing months differ, so a difference between their coefficients is not a test of a measurement contrast. The two oxides and Cd show conditional associations worth checking against independent assay and process records. They do not support a causal change or a generally better predictor.

Three-neighbour mutual information is descriptive and unadjusted. For example, the strict estimates are .079 nats for F, .095 for Q and .149 for R. Small samples, dependence and estimator truncation make those estimates unstable. Zero estimates do not establish independence. The controlled nonlinear check added one standardized quadratic proxy term. Its errors increased at every strict timing. No nonlinear term was retained.

![Named matrix and redundancy clustering](reports/day4/chemistry.png)
![Carbonate candidate relationships](reports/day4/carbonates.png)

## Forecast additions and client relevance

Every available trace or composition candidate has a matched fixed-Ridge addition against A1. Gains in the assessment are parent MAE minus challenger MAE. F gains 0.00000016 and 0.000034 under C1, then loses 0.000386 under C2. L loses 0.000923, 0.001156 and 0.001047. E gains 0.000972 only under L2-C2, where the time-only comparator still wins. Q loses at all timings despite its relatively large core partial. The model comparison also tests groups, where the parent and regularization are matched by family. See the [ablation results](reports/day4/feature_ablation_results.csv).

Among 28 strict fields, three are accepted as prediction references. Five are exploratory because a single addition reduced error in at least one scenario. Nine additions are unsupported across all three. Eleven fields are blocked by unresolved definitions, comprising density, nine sieve fields and TS. Large apparent sieve associations rely on just 15 or 25 months. No size percentile or reactive-to-total ratio is justified. No unique redundancy or quality acceptance label was assigned without sufficient evidence. The raw ratios and their exact simulator contrast are deliberately separated.

[Feature stability](reports/day4/feature_stability.csv) reports standardized coefficient variability, selection frequencies and latent directions. A blank indicates no applicable experiment or unavailable estimate. The PLS summary averages absolute first-axis weights over included PLS representations and timings. It depends on the chosen representation. Overlapping training windows make adjacent fits similar. These summaries provide neither unique variable importance nor evidence that a component can be controlled independently.

All candidate properties remain in the [client registry](reports/day4/client_specifications_registry.csv), including those with poor forecast performance. No signed bound is available. Hypotheses about carbonate burden, mineral composition, impurities and preparation remain those in the [assumption register](scientific_assumptions.md). They motivate tests without assigning reaction coefficients. Confirm the actual assay method and link processed batches to client exposure before inferring a mechanism.

![Missing support, adjustment and temporal sensitivity](reports/day4/stability.png)
