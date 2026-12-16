# Interpreting the historical correlations

[Matrix and support](reports/day3/chemical_correlation_matrix.csv) · [Partial correlations](reports/day3/partial_correlations.csv) · [Stability](reports/day3/chemical_feature_stability.csv) · [Interpretations](reports/day3/feature_scientific_interpretation.csv)

The response below is the monthly average of available verified Axe01 client ratios. The 36 shared chemistry months are the maximum number of time units, with less independent information under serial dependence. Question marks mark provisional joins to hashed headers. Variables remain on their original worksheet scales. The [strict tables](reports/day3/strict) and [context tables](reports/day3/context) retain the Day 2 pair dates and count matrices. Annual stability, VIF and PCA remain in the [archived analysis](day2-d6f10e0cf6bd432bb1508d709f613059/strict).

| Strict predictor | n | Pearson | Spearman | Detrended | Differences | Lag 1 | Partial given core |
|---|---:|---:|---:|---:|---:|---:|---:|
| P₂O₅ raw |36|−.733|−.506|−.715|−.651|−.679|—|
| CaO raw |36|−.722|−.575|−.723|−.628|−.633|—|
| Rock sulfate raw |36|−.520|−.554|−.493|−.364|−.421|—|
| A_proxy |36|.722|.604|.703|.606|.676|—|
| CO₂? |36|.672|.542|.640|.639|.641|.116|
| MgO? |36|.423|.292|.376|.424|.560|−.147|
| Al₂O₃? |36|.248|.106|.187|.270|.392|−.244|
| Fe₂O₃? |36|.071|.172|.051|.229|.388|−.228|
| Fluoride? |36|.233|.196|.165|−.042|.271|.163|
| Reactive silica? |33|−.242|−.305|.046|−.069|−.281|.366|
| Total silica? |35|−.012|−.158|.258|.176|−.155|.247|

n refers to levels. Differences require consecutive paired months. Lag 1 relates chemistry in t−1 to Cs in t. Different support can change the estimand. A partial coefficient controls the three raw means simultaneously, using the same complete dates for each side. Linear adjustment cannot identify the effect of an intervention.

![Monthly strict association map](reports/day3/strict/chemical_heatmap.png)

## Carbonate and impurity hypotheses

F co-moves with O (−.898), D (−.805) and L (+.728). The unconditional F association survives detrending and differences. Its four-month bootstrap range is [.251, .818]. Deleting one month gives [.599, .701] and deleting one half-year gives [.458, .739]. Yet adjustment for P and Ca leaves r=.066. Adding sulfate gives .116, or .103 after centering clients. Adding trend and lagged mean Cs to the core gives .195. These controls address different hypotheses. Strong collinearity and 36 dates limit separation.

The correlations of available F with out-of-fold actual minus A1 predictions are .149, .181 and .409 across L1-C1, L2-C1 and L2-C2. With B7 errors they are .368, .551 and .377. These pairs use the forecast vintage. Directional association alone does not imply a stable useful correction. The [parent comparisons](reports/day3/ablation_results.csv) show small positive gains for F at C1 and deterioration at C2.

Magnesium's core partial changes to −.079 with history and trend. Both MgO level and impurity-ratio additions increased strict pooled MAE across all three delays. Aluminium and iron ratios also failed to improve on F1. Fluoride and the remaining trace fields are exploratory only. There is no Axe01 MO series to test.

## Silica and sieve hypotheses

On the 33 dates with both silica series, adjusting for the core and the other silica field gives .254 for reactive and .050 for total. Using core, trend and history instead yields −.080 and −.202 on their respective supports. This sensitivity and one contextual assay with Q above R warrant method confirmation. F5 worsens forecasts. Total silica alone improves the L2-C2 equal-month-trained F1 by .000434 under client-month scoring, with a paired range of [−.001561, .002320]. The resulting .017042 is still above T at .015329.

The candidate 125 µm series has a core partial of −.736 on only 25 dates. Its level Pearson is −.583 versus Spearman −.192. Its four-month interval spans −.828 to .307 and lag two reverses sign to +.598. One assay exceeds 600 in nominal percentage units. Keep the observation, investigate the record and withhold size-based predictors.

![Deletion and block uncertainty diagnostics](reports/day3/stability.png)

Results are exploratory. The data do not isolate geology, sampling, plant operation, assignment, availability or client mix. No coefficient or partial association estimates a recipe response.
