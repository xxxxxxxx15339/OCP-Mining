# Day 1 decision

Proceed only with a conditional Axe01 shared-month association study. Verified operational training, simulator residuals and recipe comparison remain blocked. No verified release schedule, vintage, compatible assay mapping, client consumption ledger or planning recipe is available.

## Outcome and profile coverage
- strict.assay.S0 pairs 285 of 474 outcomes across 36 shared months. Unmatched 189.
- strict.assay.S1 pairs 277 of 474 outcomes across 35 shared months. Unmatched 197.
- strict.assay.S2 pairs 277 of 474 outcomes across 35 shared months. Unmatched 197.

## Illustrative expanding validation

L1 and L2 assume that unrevised historical values exist by the cutoff through t−1 or t−2. The reference for gain is the client mean. No planning score is established.

|Assumption|Model|Rows|MAE|RMSE|Bias|Gain|
|---|---|---:|---:|---:|---:|---:|
|L1|M0_mean|189|0.036082|0.045723|-0.031643|0.000000|
|L1|M0_median|189|0.038142|0.051451|-0.031994|-0.002060|
|L1|M1|189|0.015380|0.024975|0.000116|0.020702|
|L2|M0_mean|189|0.036859|0.046621|-0.032373|0.000000|
|L2|M0_median|189|0.039777|0.053159|-0.033620|-0.002918|
|L2|M1|189|0.018120|0.027832|0.001574|0.018739|

## Stability
- L1 persistence improves on the mean in 4 of 4 folds. Clients with worse MAE include Client07_Axe01, Client08_Axe01. Pooled R² -0.214.
- L1 persistence gain after omitting one client ranges from 0.016891 to 0.024073.
- L1 persistence gain after omitting one month ranges from 0.019883 to 0.021793.
- L2 persistence improves on the mean in 4 of 4 folds. Clients with worse MAE include Client01_Axe01, Client07_Axe01, Client08_Axe01. Pooled R² -0.507.
- L2 persistence gain after omitting one client ranges from 0.015011 to 0.022218.
- L2 persistence gain after omitting one month ranges from 0.018040 to 0.019635.

All available validation labels use the same candidate source. A source-change effect cannot be isolated. See residual_diagnostics.csv for fold changes and descriptive missingness strata. M2d lacks verified inputs. M3 lacks both verified chemistry and operating histories. No effective contribution was calculated.

## Readiness
Development KPI arithmetic and proxy panels passed verification. The two historical exercises are conditional. M0, M1, M2d and M3 have zero authorized prospective scores. No full simulator or recipe use. See task_ledger.csv and baseline_exclusions.csv.

## First Day 2 experiment
Freeze a small context comparator including persistence. Test whether a compact predeclared set of anonymous monthly means adds information on identical retrospective keys. Keep months together, fit only on earlier periods, preserve strict dates and evaluate timing assumptions separately. Do not claim material attribution. No reserved outcomes should be accessed during development.
