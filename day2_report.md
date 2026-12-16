# OCP Mining • Day 2 technical report

[Methods, assumptions and file guide](day2_protocol.md) · [Results](day2-d6f10e0cf6bd432bb1508d709f613059) · [Notebook](day2_review.ipynb) · [Frozen evaluation](evaluation_protocol.md)

## 1. Executive summary

**Retain historical context as the reference. Carry the three mapped means and their single simulator-inspired contrast forward for a prospective timing study.** No chemical representation demonstrated robust incremental prediction across the three release scenarios. All results are conditional development backtests. None establish a recipe response.

Strict same-month A_proxy tracked equal-client Cs closely (Pearson 0.722 over 36 months). Its previous-month value tracked the **level** of Cs (0.676 over 35 months) much more closely than the **unexpected change** after persistence (−0.060 over the same 35). Persistent levels, concurrent shocks and common trends can all produce this pattern. When historical Cs is current through last month, exponential smoothing achieves MAE 0.014536. Adding A_proxy to a more complex context regression gives 0.014832. The strongest timing-specific result is when a chemistry report is assumed to arrive one month ahead of the latest Cs label. That advantage is concentrated late in development and depends on unverified release timing.

|Strict scenario|Context E0|E0 plus A_proxy|MAE gain|Skill|Improved / worse months|Best historical B model|
|---|---:|---:|---:|---:|---:|---|
|L1-C1|0.015155|0.014832|0.000324|2.14%|13 / 11|B5 0.014536|
|L2-C1|0.017212|0.015796|0.001416|8.23%|16 / 8|B7 0.017212|
|L2-C2|0.017563|0.018793|−0.001230|−7.00%|9 / 15|B5 0.017549|

The calendar-only trend benchmark also deserves attention. Its L2-C2 MAE of 0.015329 beats every B model there. With t−2 chemistry the core-plus-trend model deteriorates to 0.015639. Compare assumptions separately.

![Paired timing comparison](day2-d6f10e0cf6bd432bb1508d709f613059/figures/robustness.png)

## 2. Data and feature inventory

The source audit recovered 474 verified development ratios on eight clients. Six zero-output slots are excluded. Of those verified observations, 285 overlap the 2021–23 common history. There are 36 distinct chemical profiles and 249 repeated client exposures beyond one per month. The 2022–23 evaluation has 189 eligible client-months across 24 time blocks, with 48, 47, 46 and 48 labels in the four half-years. Autocorrelation can reduce effective support further.

|Development scope|Strict|Contextual|
|---|---:|---:|
|Assays / measured days|777 / 758|1,085 / 1,066|
|Observed numeric field values|18,459|25,672|
|Assays retained at source-month cutoff|777|936|
|Original fields / present every month|28 / 17|28 / 17|
|Months with all 28 means|15|16|
|Matched P2O5, CaO and rock SO4 assay rows|771|1,071|
|Engineered monthly columns beyond raw means|82|82|

The retrospective context view adds 308 observations. Only 159 additional observations survive the independent cutoff reconstruction. The analysis does not assume a future anchor was available at month start. The 82 derived columns include diagnostics and alternative representations. Twelve additional history, client and calendar entries have separate registry records. No model consumes all columns.

Strict L1-C1 chemistry training expands from 11 to 34 distinct outcome months. The direct core model retains three inputs at every origin. The augmented core design retains 15–17 columns including indicators, versus 12–14 for context and 13–15 with A_proxy. Broad Ridge retains 11–27. Lasso has 4–9 nonzero coefficients and Elastic Net 6–13. See [fold-level designs](day2-d6f10e0cf6bd432bb1508d709f613059/fold_inventory.csv) and [support](day2-d6f10e0cf6bd432bb1508d709f613059/strict/assay_support.csv).

**Data quality.** Anonymous T has 234 measurements in 2021, 86 in 2022 and none in 2023. Its 15 monthly means cannot characterize the final period. K has eight values, zero assay IQR and nonzero SD. J and AA have sample skewness 24.5 and 20.9. AA has zeros in 69.7% of 468 observed assays. These patterns warrant instrument, censoring, rounding and sampling review. No geological extremes were removed. Among complete monthly fields, K and J have small maximum absolute annual mean shifts of 0.145 pooled SD each. Stable means can coexist with unusual tails. Assay count has Pearson 0.313 but Spearman 0.059 against same-month persistence residuals (36 pairs). Sample density stays diagnostic.

**Yield.** The candidate grid has 285 numeric development values at verified keys, spanning 88.535–94.203. Client means range from 91.70 to 93.63. A percentage interpretation is plausible. The denominator, vintages and overlap with Cs components are unknown. No historical value was converted to simulator recovery or used for prediction. Neither compatible aggregate quantity scope nor production weights for an economic loss function were established.

![Sampling](day2-d6f10e0cf6bd432bb1508d709f613059/strict/figures/missing.png)

## 3. Correlation analysis

[Complete matrices](day2-d6f10e0cf6bd432bb1508d709f613059/strict) · [Target definitions and pair dates](day2-d6f10e0cf6bd432bb1508d709f613059/strict/target_correlations.csv) · [Stability](day2-d6f10e0cf6bd432bb1508d709f613059/strict/correlation_stability.csv)

Equal-assay means, equal active clients and strict dates reproduce the reviewed same-month coefficients to rounding. Level and detrended columns use 36 monthly pairs. Differences use 35. Detrending removes a separate straight line from each series on common dates.

|Descriptor|Pearson|Spearman|Detrended Pearson|Difference Pearson|Difference Spearman|
|---|---:|---:|---:|---:|---:|
|P2O5 proxy|−.733|−.506|−.715|−.651|−.270|
|CaO proxy|−.722|−.575|−.723|−.628|−.461|
|Rock SO4 proxy|−.520|−.554|−.493|−.364|−.328|
|Anonymous F|.672|.542|.640|.639|.252|
|CaO/P2O5|.688|.467|.657|.579|.173|
|Rock SO4/P2O5|−.329|−.415|−.209|−.143|−.194|
|A_proxy|.722|.604|.703|.606|.258|

F and P2O5 are the strongest positive and negative raw Pearson associations. L is next positive at 0.423 (36). The large Pearson versus rank differences after differencing suggest that high-amplitude changes contribute disproportionately. Removing individual months leaves A_proxy at 0.681–0.744, removing half-years gives 0.521–0.777. Its block-bootstrap ranges widen from [0.481, 0.829] at length two to [0.109, 0.832] at six. Temporal dependence and exploratory multiplicity make nominal IID tests weak evidence.

A_proxy Pearson correlations with Cs at lags 0/1/2/3 are 0.722, 0.676, 0.314, 0.053 on 36/35/34/33 pairs. Contextual reconstruction gives 0.765, 0.659, 0.293, 0.057. The increase at lag zero disappears at lag one. On the 24 validation months, previous chemistry versus actual minus L1 persistence yields Spearman −0.099, 0.182, 0.076, 0.226 and 0.097 for P2O5, CaO, rock SO4, F and A_proxy. These reproduce the review. Including warmup gives −0.008 for the last comparison (35). Previous A_proxy versus B7 errors gives Pearson 0.345 and Spearman 0.304 (24), versus three-slot mean errors 0.303 and 0.062 (35). The baseline and window both matter.

**Client composition.** A_proxy has r = 0.723 with mean within-client centered Cs, 0.691 with the balanced six-client panel and 0.019 with the number of active clients (36 each). Composition alone is an unlikely explanation. Clients 01–08 have correlations 0.513, 0.480, 0.318, 0.522, 0.261, 0.478, 0.389, 0.500 with 36, 36, 34, 36, 36, 36, 36, 35 months. After subtracting the monthly mean, correlations range from −0.279 to 0.287. Client 04's leave-half-year range is −0.504 to 0.787. The apparent common signal provides limited evidence about differential responses.

**Redundancy.** Monthly Spearman correlations are −0.928 for P2O5 versus CaO/P2O5 and 0.946 for rock SO4 versus its ratio (36 each). Absolute correlations for W/X and U/V reach 0.979 and 0.977 on 25 months, H/AC 0.975 on 36. Shared missingness can strengthen apparent clusters. No deterministic derivation of anonymous fields follows. Strict monthly standardized PCA after the documented support screen has 27 fields, rank 27, condition number 737 and a VIF near 29,586 for U. The first three components explain 31.3%, 20.1% and 12.1%. The first assay component explains 20.3%. Across year prefixes monthly PC1 shares fall from 36.1% to 32.3% to 31.3%. Absolute PC1 cosine on common coordinates between 2021 and 2023 is about 0.66 monthly versus 0.88 for assays. Early centered monthly ranks are 11 and 23. The combined final design has rank 34 of 35. Ratios and products expand dimension much faster than support.

![Monthly ranks](day2-d6f10e0cf6bd432bb1508d709f613059/strict/figures/spearman_monthly.png)

## 4. Scientific feature engineering

[Registry](day2-d6f10e0cf6bd432bb1508d709f613059/feature_registry.csv) · [Eligibility](day2-d6f10e0cf6bd432bb1508d709f613059/optimization_eligibility.csv) · [Monthly calculations](day2-d6f10e0cf6bd432bb1508d709f613059/strict/engineered_features.csv)

O, D and S map to p2o5_proxy, cao_proxy and rock_so4_proxy. The first two identities have reported independent ratio corroboration. The last relies on the project lead. The strict assay P2O5 mean is 55.916 against simulator examples near 30. Scale, concentration units and mixing law remain unknown. No transformation was inferred. Reactor free_sulfate remains a separate unavailable input.

Let U = 1.699565 cao_proxy − (49/48) rock_so4_proxy and V = p2o5_proxy. Require finite positive V. A_proxy is the contrast of the two ratios of monthly field means, exactly in their linear span. Never treat it as a simulated Cs. In contrast, the matched-row experiment uses only valid triples. Write μ for matched means. The second-order expansion gives

$$E[U/V] \approx \mu_U/\mu_V - \operatorname{Cov}(U,V)/\mu_V^2 + \mu_U\operatorname{Var}(V)/\mu_V^3.$$

Population covariance and variance refer to the same empirical distribution. Strict mean gap is 0.00009463, maximum 0.00036094, with 15 or more complete rows per month. The largest one-assay deletion shift is 0.00023179. Maximum denominator CV is 2.19%. Mean absolute Taylor error is 0.000001224 and maximum 0.00001504. Summed absolute error is 1.29% of summed absolute gap. Contextual values are 0.00010679 mean gap and 0.90% relative error. This is accurate for summarizing observed proxy averages. Synthetic high variability defeats that approximation. The strict gap correlation with Cs is only 0.091 Pearson and −0.059 Spearman (36).

The three product correlations are −0.742, −0.632 and −0.562 (36). Their validation results below illustrate how little additional information may remain after original means. No physically interpretable log-ratio composition, mass mixing, threshold or supplied recipe is supported. A delivered distribution may differ from material consumed. Quality, client and lagged context features cannot specify hypothetical recipe chemistry.

## 5. Model comparison

Strict L1-C1, equal client-month weight. Values in workbook Cs units. A dash means no incremental skill definition. D and broad corrections use B2, W uses B5, remaining references are E0. An A model has no context inputs. The matched column for direct or benchmark rows is a comparison only. [All scores](day2-d6f10e0cf6bd432bb1508d709f613059/model_scores.csv) include both weighting conventions and coverage. [Predictions](day2-d6f10e0cf6bd432bb1508d709f613059/model_predictions.csv) preserve client keys.

|Model|Feature family|Months|Rows|MAE|RMSE|Bias|R²|Matched context MAE|Chemistry skill|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|A0|Intercept|24|189|0.016571|0.023238|0.007065|-0.051|0.015155|—|
|A1|Core|24|189|0.014569|0.021877|-0.002253|0.069|0.015155|—|
|A2|Two ratios|24|189|0.014756|0.021754|-0.000545|0.079|0.015155|—|
|A3|A_proxy|24|189|0.014705|0.021676|0.000615|0.086|0.015155|—|
|A4|Anonymous|24|189|0.016557|0.022860|0.002118|-0.017|0.015155|—|
|A5|Core and SD|24|189|0.015880|0.022927|-0.001419|-0.023|0.015155|—|
|A6|Core and gap terms|24|189|0.014815|0.022134|-0.001807|0.047|0.015155|—|
|B0|Mean|24|189|0.036082|0.045723|-0.031643|-3.068|0.015155|—|
|B1|Median|24|189|0.038142|0.051451|-0.031994|-4.151|0.015155|—|
|B2|Persistence|24|189|0.015380|0.024975|0.000116|-0.214|0.015155|—|
|B3|Two slots|24|189|0.014786|0.022925|0.000634|-0.023|0.015155|—|
|B4|Three slots|24|189|0.015575|0.023322|0.001296|-0.058|0.015155|—|
|B5|Exponential|24|189|0.014536|0.022012|0.001189|0.057|0.015155|—|
|B6|AR|24|189|0.016466|0.024311|-0.010137|-0.150|0.015155|—|
|B7|Context|24|189|0.015155|0.023209|0.001988|-0.048|0.015155|—|
|B7_full|Long context|24|189|0.014803|0.022968|-0.005008|-0.026|0.015155|—|
|T|Time|24|189|0.015912|0.022080|0.005463|0.051|0.015155|—|
|T_X|Time and core|24|189|0.015693|0.022134|0.002379|0.047|0.015155|—|
|C0|Context and core|24|189|0.015111|0.023120|0.001234|-0.040|0.015155|0.29%|
|C1|Context and ratios|24|189|0.015133|0.023074|0.001368|-0.036|0.015155|0.15%|
|C2|Context and A_proxy|24|189|0.014832|0.022817|0.000699|-0.013|0.015155|2.14%|
|C3|Context and anonymous|24|189|0.017697|0.024106|0.002104|-0.131|0.015155|-16.77%|
|C4|Context, core, SD|24|189|0.016833|0.024969|0.000056|-0.213|0.015155|-11.07%|
|C5|Context, core, gap terms|24|189|0.015545|0.023949|0.000155|-0.116|0.015155|-2.57%|
|C6|Context, core, products|24|189|0.015137|0.023139|0.001232|-0.042|0.015155|0.12%|
|D0|Constant correction|24|189|0.015729|0.025148|0.001587|-0.231|0.015380|—|
|D1|Shared core OLS|24|189|0.017770|0.025812|0.006604|-0.296|0.015380|-15.54%|
|D2|Shared core Ridge|24|189|0.016621|0.025419|0.004684|-0.257|0.015380|-8.07%|
|D3|Shared A_proxy|24|189|0.015896|0.025270|0.002375|-0.243|0.015380|-3.36%|
|D_row|Pooled A_proxy|24|189|0.016017|0.025336|0.002842|-0.249|0.015380|-4.15%|
|D_intercept|Client offsets|24|189|0.016173|0.025574|0.002848|-0.273|0.015380|-5.16%|
|D4|Shrunk client slopes|24|189|0.016076|0.025379|0.002844|-0.253|0.015380|-4.52%|
|W_core|B5 and core|24|189|0.015912|0.022431|0.005431|0.021|0.014536|-9.47%|
|W_A|B5 and A_proxy|24|189|0.015625|0.022201|0.004514|0.041|0.014536|-7.49%|
|Lasso|Broad correction|24|189|0.018419|0.025932|0.002367|-0.308|0.015380|-19.76%|
|ElasticNet|Broad correction|24|189|0.019377|0.027041|0.004218|-0.423|0.015380|-25.99%|
|PLS1|Broad correction|24|189|0.017279|0.025872|-0.005360|-0.302|0.015380|-12.35%|
|PLS2|Broad correction|24|189|0.019426|0.027055|0.003016|-0.424|0.015380|-26.31%|
|Ridge4|Broad correction|24|189|0.019056|0.027027|0.002875|-0.421|0.015380|-23.90%|
|Ridge16|Broad correction|24|189|0.016898|0.025377|0.001640|-0.253|0.015380|-9.87%|
|Ridge64|Broad correction|24|189|0.015717|0.024999|0.000722|-0.216|0.015380|-2.19%|

**B5 is the strongest historical L1 benchmark by MAE.** A1 trails by only 0.000033, wins two of four half-years against B5 and has slightly smaller RMSE. A3 has still smaller RMSE. B5 is simpler and avoids uncertain assay release. Under L2-C1 the chemistry-only A1 reaches MAE 0.014649 versus 0.017212 for B7 and beats B5 in all four half-years. Under L2-C2 A1 rises to 0.017514, barely below B5 and well behind the trend model. A1 predicts a common level for all clients. That performance warrants replication before choosing a client-specific predictor.

The shared Ridge correction D2 under L1-C1 loses 0.001241 to persistence. This agrees directionally with the preliminary review. Exact numbers depend on penalty scaling, averaging historical errors by month, label availability and the starting month. The client slope and intercept variants both lose to D_row. No robust gain from pooling extra client parameters appears. W_A and W_core are follow-up checks after observing B5 performance, with both increasing MAE.

![Predicted and observed monthly means](day2-d6f10e0cf6bd432bb1508d709f613059/figures/timeline.png)

## 6. Ablation study

Strict L1-C1 Ridge, same E0 offset, chronology, paired keys and preprocessing. The parent contrast isolates the specific addition. Skill always uses E0. Counts include client indicators. [Full results](day2-d6f10e0cf6bd432bb1508d709f613059/ablation_results.csv) · [Client](day2-d6f10e0cf6bd432bb1508d709f613059/client_model_comparison.csv) · [Half-year](day2-d6f10e0cf6bd432bb1508d709f613059/period_comparison.csv)

|Model|Addition|Parent|Candidates|Retained|MAE|RMSE|Bias|R²|Parent gain|Skill|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|E0|Context|E0|15|12–14|0.015155|0.023209|0.001988|-0.048|0.000000|—|
|E1|Core|E0|18|15–17|0.015111|0.023120|0.001234|-0.040|0.000044|0.29%|
|E2|Ratios|E0|17|14–16|0.015133|0.023074|0.001368|-0.036|0.000022|0.15%|
|E3|A_proxy|E0|16|13–15|0.014832|0.022817|0.000699|-0.013|0.000324|2.14%|
|E4|Three SDs|E1|21|18–20|0.016833|0.024969|0.000056|-0.213|-0.001722|-11.07%|
|E5|Gap and covariance|E4|23|20–22|0.017169|0.025392|-0.000126|-0.255|-0.000336|-13.28%|
|E6|Products|E5|26|22–25|0.017289|0.025592|-0.000281|-0.274|-0.000121|-14.08%|
|E7|A change and 3-slot mean|E5|25|22–24|0.017274|0.025337|0.001329|-0.249|-0.000106|-13.98%|
|E8|A_proxy and SDs|E0|19|16–18|0.015952|0.023669|0.001648|-0.090|-0.000797|-5.26%|

A_proxy is the smallest tested chemical addition and contributes the largest L1-C1 improvement over E0 among these ablations. Its two ratios retain more degrees of freedom with little extra support. E4–E7 all deteriorate relative to their parent. Testing the gap terms independently also hurts, with C5 at 0.015545 versus C0 at 0.015111. E8 loses to E3. Under L2-C1 E1–E3 are all favorable, while E4–E8 all trail E0. The failure of delivered dispersion to add repeatable information here cannot rule out effects of variability in consumed material.

## 7. Robustness

**Temporal and trend controls.** Strict T versus T_X MAEs are 0.015912 versus 0.015693, 0.016726 versus 0.016156 and 0.015329 versus 0.015639 in release order. Time alone cannot explain the full same-month association. It is a competitive predictive benchmark. The E3 gains against E0 by half-year are especially informative.

|Strict scenario|2022 H1|2022 H2|2023 H1|2023 H2|Clients improved|
|---|---:|---:|---:|---:|---:|
|L1-C1|.000101|−.000116|−.000019|.001306|5/8|
|L2-C1|.000030|.000061|.000495|.005012|7/8|
|L2-C2|−.000813|−.000733|−.000697|−.002644|0/8|

For E3 the equal-month gains are 0.000322, 0.001431 and −0.001240. Medians are 0.000055, 0.000406 and −0.000692. Equal-month weighting leaves the interpretation unchanged. Under L1-C1 E1 wins just 11 months and loses 13. Excluding one scoring month moves E1 gain between −0.000074 and 0.000116. Refitting without one client moves it between −0.000252 and 0.000098. E3 remains positive under both analyses, at 0.000217–0.000368 and 0.000191–0.000385 respectively. Under L2-C1 E3 stays positive after individual month omissions (0.001010–0.001561) and client refits (0.000648–0.001840). October 2023 had a 3.05 prior-SD maximum predictor shift and L1-C1 E3 gain 0.002727. April 2023 had a 2.40 SD shift but loss 0.000280. Retain both.

**Negative controls.** Each count below is the number of block permutations with gain at least as large as aligned chemistry, out of 24 for each block length. Controls refit the screen and model after moving shared profiles jointly. They measure sensitivity to correspondence under this particular disruption. They do not establish an exact significance level.

|Strict scenario|E1, 3 / 6 months|E3, 3 / 6 months|D2, 3 / 6 months|Ridge16, 3 / 6 months|
|---|---:|---:|---:|---:|
|L1-C1|0 / 0|0 / 0|14 / 8|2 / 0|
|L2-C1|0 / 0|0 / 0|2 / 0|1 / 0|
|L2-C2|15 / 9|20 / 19|21 / 23|2 / 1|

The [notebook](day2_review.ipynb) separately refits A1 versus the A0 intercept after reviewing the main scores. Aligned gains are 0.002002, 0.002137 and 0.000790 in scenario order. None of the 48 permutations match either C1 gain. Two match or exceed the C2 gain. This answers a weaker question than the comparison with current Cs history.

Real profiles can outperform disrupted profiles while both lose to a simple forecast. Ridge16 illustrates this clearly. A permutation can disrupt a common trend as well as a material link. Repetition, a short series and exploratory comparisons limit inference.

![Placebo comparison](day2-d6f10e0cf6bd432bb1508d709f613059/figures/placebo.png)

**Date and material sensitivity.** Cutoff-reconstructed E3 skills are 1.83%, 7.87% and −7.79%. The higher full-history contextual correlation did not improve forecast skill. Same-month S0 gives E3 MAE 0.014013 versus 0.015007 E0. Previous-month S1 gives 0.014832 versus 0.015155. Statistical S2 gives 0.014368 versus 0.015155. S0 can use an extra training month. S0 and S2 use current observations and are ineligible for a month-start forecast.

**Model stability.** E3 standardized A_proxy coefficients have means 0.00271, 0.00896 and −0.00562 with SDs 0.00065, 0.00094 and 0.00220. Each sign persists over all 24 fits within its scenario, but reverses with timing. Lasso selects G 24 times, F 14 times and T in all 15 eligible origins. The whole correction loses to persistence. On fixed-screen Ridge16, removing L raises monthly mean MAE by about 0.000189 over 24 origins. Removing AB reduces it by about 0.000377 across its 11 retained origins. These use different windows. P2O5 mutual information with L1 persistence errors spans 0.039–0.153 nats for three neighbors and 0–0.066 for five, with 11–34 months. Neither sparse selection nor this dependence estimator identifies a reliable new feature.

## 8. Uncertainty

Paired equal-month E3 gains have circular four-month bootstrap 95% percentile ranges of [−0.000070, 0.000879], [−0.000060, 0.003465] and [−0.002367, −0.000385]. L2-C1's lower endpoint changes from 0.000066 at two months to −0.000094 at six. The small number of effectively distinct blocks and the concentrated final-period gains prevent a strong claim.

Strict L1-C1 E3 empirical 90% intervals calibrated on six earlier months cover 88.65% of 141 rows over 18 months at mean width 0.05898. Twelve-month calibration covers 88.30% of 94 rows over 12 months at width 0.05651. These are different scoring windows. Six-month coverage spans 77.8–100% by client and falls from 91.5% to 89.1% to 85.4% across the three eligible half-years. There are too few time blocks for dependable tail estimates. The bands cannot be treated as optimizer safety margins.

![Forward intervals](day2-d6f10e0cf6bd432bb1508d709f613059/figures/intervals.png)

## 9. Software verification

Run from the repository root with the project Python environment.

```bash
.venv/bin/python run_day2.py
.venv/bin/python -m pytest -q
.venv/bin/ruff check --no-respect-gitignore .
```

* Created day2_features.py, day2_analysis.py, day2_models.py, day2_validation.py, day2_figures.py, run_day2.py, test_day2.py, day2_protocol.md, day2_report.md and day2_review.ipynb. Updated mapping_registry.py and requirements.txt. There was one local source tree, with several historical report snapshots. No competing root source files required removal. Git metadata was inaccessible. No commit or push. The workbook hashes and simulator were unchanged.
* PyPI DNS was unavailable. Compatible locally installed Python 3.14 packages were copied into the project virtual environment and verified. Recreate dependencies from requirements.txt in a connected environment. Matplotlib used a temporary writable cache. A standard LibreOffice headless conversion failed with exit 1. A temporary adapter invoked installed LibreOfficeKit 26.8.1.1 on isolated formula copies, including the version query on retry. The fresh [Day 1 audit](day1-eda4bf63917a4359bc3e48e14cbb22d1/audit/simulator_checks.csv) and optimized replay passed. No native Excel run. The adapter was local to this verification. Day 2 does not require it.
* The first complete suite had 209 passes and one failed test. The fixture expected a duplicate even after replacing one endpoint by a training median. The corrected test checks both imperfect and exact duplicates. Final suite **210 passed, 0 failed, 0 skipped** including an independent full numerical run. Explicit lint passed. The local ignore rules otherwise hide all Python files from default Ruff traversal.
* [Run one](day2-17b19d64285a493a8a14e3b214d78d1a/manifest.json) and [run two](day2-4c2ee87fe6df42f091f4247366ebaa96/manifest.json) have identical manifests, 173 identical CSV hashes and 97 byte-identical PNGs. Each figure decoded successfully. The notebook provides a separate diagnostic view. Run directories are independent and the latest link advances after success.

## 10. Scientific conclusion

|Question|Assessment|Evidence and implication|
|---|---|---|
|1. Retrospective information?|SUPPORTED|The raw P2O5 and A_proxy correlations have magnitudes above 0.72 across 36 shared months.|
|2. Beyond chronological trend?|PARTIALLY SUPPORTED|Detrended A_proxy remains at 0.703. Adding core chemistry to time helps only in the two C1 comparisons.|
|3. Incremental over strong context?|PARTIALLY SUPPORTED|L2-C1 E3 gains 8.23% over E0. L1-C1 E3 trails B5 and L2-C2 E3 loses to E0.|
|4. Are three identities sufficient?|INCONCLUSIVE|A1 is competitive and especially promising with delayed Cs. Its advantage over historical benchmarks varies with timing and period.|
|5. Does A_proxy outperform the components?|PARTIALLY SUPPORTED|E3 outperforms E1 and E2 at L1-C1, but direct A1 beats A3. A_proxy is a constrained contrast.|
|6. Does variability help?|NOT SUPPORTED|E4 raises primary MAE from 0.015111 to 0.016833.|
|7. Do nonlinear aggregation features help?|NOT SUPPORTED|Small, well-approximated proxy gaps add error in E5 and C5.|
|8. Are additional anonymous fields useful?|NOT SUPPORTED|F has strong historical association, but the compact anonymous model and broad corrections fail the main matched benchmark. Other representations remain untested.|
|9. Stable over time?|NOT SUPPORTED|The L1 gain changes sign by period. Most L2-C1 gain arises in 2023 H2.|
|10. Stable across clients?|PARTIALLY SUPPORTED|All eight same-month A_proxy correlations are positive, but only five clients improve with E3 under L1-C1 and client slopes do not help.|
|11. Suitable for hypothetical recipes?|BLOCKED BY MISSING INFORMATION|No validated mapping from controllable quantities to transformed assay profiles or attributed client consumption.|
|12. Evidence for optimization?|BLOCKED BY MISSING INFORMATION|Require verified physical scales and units, blend tests or a validated transform, client mass and residence-time ledgers, timestamped releases and revisions, aligned yield and operating records, plus independent intervention evidence.|

**Next experiment.** Record issue times for Cs and chemistry, as-received assay values, blend masses and client consumption dates. Compare the frozen smoothing, time, A1 and E3 candidates prospectively on new monthly blocks. Establish the minimum worthwhile Cs gain, validate the KPI denominator and any shared yield terms, measure free_sulfate, density and k, and assess experimentally varied feasible blends with operating conditions controlled. Until then, no coefficient sign supports a concentration change or allocation decision.
