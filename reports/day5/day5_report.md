# Day 5 • Predicting Cs from a supplied profile

[Study design](supplied_profile_validation_protocol.md) · [All scores](supplied_profile_model_scores.csv) · [Equations](frozen_profile_model.json) · [Questions for OCP](ocp_questions.md) · [Separate evaluation proposal](profile_evaluation_proposal.md)

## Decision

**PCR_G9 was the best direct development procedure by strict monthly MAE. Keep Profile_core (B2) as the reference.** PCR_G9 cut MAE by 29.36% versus B2 and 27.04% versus the expanding training mean B0. It improved R² from −0.141 to +0.482. The four-month paired uncertainty range included zero against B0, and the stricter geometric check admitted just six PCR profiles. No model met all the predeclared promotion criteria. B2 itself lost to B0 by 0.000337 MAE. Retention preserves the reference while the evidence remains insufficient for a production predictor.

The most useful result for a decision maker is where the advantage occurred. **On the six months both interfaces accepted, B2 scored 0.005691 and PCR_G9 scored 0.005766.** On the other 18, B2 scored 0.012231 and PCR_G9 scored 0.008058. This [follow-up on matched support](paired_support.csv) is descriptive and too small to rank models confidently. The lower overall error came from cases the challenger would decline to serve.

## What is being predicted

Each record is one supplied Axe01 monthly assay profile paired with the equal-client mean of verified individual Cs ratios (ACS consumed divided by positive ACP output). There were 285 eligible client-month ratios across 36 profiles from January 2021 through December 2023. Two months had seven and six clients respectively. The other 34 had eight. Client-count training reconstructs the earlier pooled squared loss. All scoring gives one vote per month. Neither client counts nor the monthly mean establish a production mass balance.

The first 12 profiles start the training history. Each of the following 24 origins uses all earlier months and the current supplied profile. No label from that month enters fitting or calibration. There are 87 configurations and two policies, giving 4,176 outer predictions with 24 distinct evaluation dates. Inner fits start after six months. Supervised selection, missing-value treatment, scaling, redundancy checks, PCA and PLS are repeated inside the relevant training window. Context uses only the earlier project's cutoff reconstruction. The 2024 target workbook was never decoded for this study.

A supplied month is distinct from an advance forecast. Rescoring Day 4 A1 on exactly the same 24 monthly means gives MAE 0.008259, 0.008203 and 0.011790 for L1-C1, L2-C1 and L2-C2. The corresponding current-profile B2 error is 0.010596. Fixed Ridge CO₂ gains were 0.000122 at L1-C1 and 0.000124 with the current profile. MgO losses were 0.001142 and 0.000062 respectively. Changing timing changes both the predictors and fitted history. These [matched-target comparisons](historical_vs_supplied.csv) do not establish a physical delay. Day 4 client-level MAEs use a different error aggregation.

## Direct model comparison

Strict results are shown below. Bias is prediction minus observation. B4 and B5 require historical Cs and are included for context only. The [score table](supplied_profile_model_scores.csv) covers every model, including losses, training counts, features, parameters and both weighting designs. The [registry](experiment_registry.csv) defines the names. The numerical leader under contextual dates was PCR_G7 at 0.007784, while PCR_G9 scored 0.008032 and B2 scored 0.010367.

| Model | MAE | RMSE | R² | Bias | Median absolute error |
|---|---:|---:|---:|---:|---:|
| B0 | 0.010259 | 0.012596 | -0.101268 | 0.005465 | 0.008221 |
| B1 | 0.009911 | 0.012056 | -0.008895 | 0.005309 | 0.008491 |
| B2 | 0.010596 | 0.012821 | -0.140962 | -0.007773 | 0.010571 |
| B3 | 0.009258 | 0.011663 | 0.055923 | -0.002024 | 0.009305 |
| B4 | 0.008240 | 0.010884 | 0.177729 | 0.000114 | 0.005860 |
| B5 | 0.008076 | 0.010009 | 0.304669 | 0.001284 | 0.006881 |
| Equal_G0 | 0.010589 | 0.012818 | -0.140306 | -0.007765 | 0.010545 |
| Count_G0 | 0.008145 | 0.009701 | 0.346830 | -0.002922 | 0.006153 |
| Ridge_G0 | 0.008152 | 0.009702 | 0.346714 | -0.002934 | 0.006198 |
| Ridge_G2 | 0.008083 | 0.009532 | 0.369302 | -0.002923 | 0.007218 |
| Ridge_G3 | 0.008546 | 0.009952 | 0.312595 | -0.002701 | 0.006502 |
| Ridge_G7 | 0.008369 | 0.009390 | 0.388011 | -0.000082 | 0.009032 |
| Ridge_G10 | 0.008076 | 0.009998 | 0.306263 | 0.000193 | 0.007028 |
| Bayes_G0 | 0.010380 | 0.012556 | -0.094216 | -0.007396 | 0.010033 |
| Bayes_H2 | 0.009201 | 0.012137 | -0.022504 | -0.001678 | 0.007720 |
| Elastic_G0 | 0.010446 | 0.012726 | -0.124052 | -0.007175 | 0.009747 |
| Elastic_G1 | 0.009400 | 0.011865 | 0.022839 | -0.002129 | 0.009386 |
| PLS_G0 | 0.010851 | 0.013342 | -0.235467 | -0.008279 | 0.010448 |
| PLS_G9 | 0.009300 | 0.010694 | 0.206199 | -0.003470 | 0.008297 |
| PCR_G0 | 0.010163 | 0.012011 | -0.001373 | -0.007477 | 0.009970 |
| PCR_G7 | 0.008326 | 0.010063 | 0.297088 | -0.002664 | 0.006936 |
| PCR_G9 | 0.007485 | 0.008638 | 0.482149 | -0.002009 | 0.007012 |
| Fixed_H2 | 0.008946 | 0.011801 | 0.033446 | -0.001774 | 0.007613 |
| Correction_H3 | 0.010062 | 0.013224 | -0.213790 | 0.001841 | 0.007924 |
| Curve | 0.010556 | 0.013442 | -0.254086 | -0.002365 | 0.008520 |

![Direct prediction agreement, errors and monthly paths](direct_predictions.png)

### Does the challenger improve reliably?

PCR_G9 beat B2 in 16 months and all four half-years. It beat B0 in 15 months and three half-years. The strict gain versus B2 was 0.003111 with a four-month 95% paired block range of [0.000615, 0.005367]. Against B0 the gain was 0.002774 with range [−0.000446, 0.006785]. The latter lower endpoint changed from −0.000519 to +0.000196 when the block length changed from two to six. Under contextual dates even the four-month range against B2 crossed zero [−0.000291, 0.005150]. None of the 87 strict rows had a positive lower four-month bound against B0. These descriptive intervals omit model-search uncertainty.

| Strict MAE | 2022 H1 | 2022 H2 | 2023 H1 | 2023 H2 |
|---|---:|---:|---:|---:|
| B0 expanding mean | .009314 | .007867 | .006616 | .017239 |
| B2 Profile_core | .013508 | .010699 | .007660 | .010517 |
| Tuned Ridge core | .010988 | .006659 | .005395 | .009565 |
| PCR_G9 | .009637 | .006659 | .003714 | .009928 |

The large late B0 loss contributes disproportionately to the comparison. The R² denominator uses the validation mean and is descriptive. B0 uses each origin's earlier training mean and is deployable. [Monthly predictions](supplied_profile_predictions.csv), [half-year scores](half_year_scores.csv) and [paired comparisons](paired_profile_comparisons.csv) retain every date.

![Algorithms, features, complexity and matched historical comparison](model_comparison.png)

## Which properties add information?

The comparison against a matched core model separates changing the inputs from changing regularization. P, Ca and rock sulfate are the three historical joins with confirmed identities. Their original numerical scale is retained. The following additions have provisional identities. Every gain below uses equal-month tuned Ridge against the same algorithm on G0, with positive values favoring the addition.

| Added candidate | Strict MAE | Gain | Monthly wins | Four-month paired 95% range |
|---|---:|---:|---:|---|
| F, CO₂ | .008083 | +.000068 | 14 | [−.000578, .000633] |
| L, MgO | .008546 | −.000394 | 9 | [−.000881, .000030] |
| Q, reactive silica | .008271 | −.000119 | 11 | [−.000712, .000331] |
| R, total silica | .008177 | −.000025 | 12 | [−.001814, .001921] |
| Both silica fields | .008369 | −.000217 | 12 | [−.002009, .001626] |
| M, Na₂O | .008087 | +.000065 | 14 | [−.000741, .000844] |
| E, Cd | .008261 | −.000109 | 11 | [−.000430, .000200] |

- CO₂ gave a small point gain. It shares substantial variation with the core. After projecting F on the core inside each training set, the residual representation lost 0.000176 against the direct F addition. Orthogonalization changes the penalty geometry.
- MgO lost in all four Ridge half-years. Residualizing L recovered 0.000373 versus the unadjusted addition, still short of core Ridge. The combined F and L model scored 0.008321. The aluminium and iron oxide pair scored 0.008504.
- Silica helped some latent models. PCR_G7 gained 0.001838 against PCR_G0 with a range of [−0.000203, 0.004184]. Missing Q and R affected three and one strict months. No reactive-to-total ratio was assumed.
- G9 selected candidate Cd in 15 strict validation fits and total silica in nine. Contextual selection changed to six Cd, 15 total silica and three aluminium oxide fits. Strict PCR_G9 gained 0.002678 over PCR_G0 with a four-month lower endpoint of 0.000037. The contextual lower endpoint was negative. That is evidence for studying the adaptive procedure. It cannot assign a reliable unique contribution to Cd or silica. **No additional property is accepted as independently validated.**

![Marginal and partial associations with paired predictive evidence](feature_evidence.png)

### Model mechanisms

Tuned Ridge on the core selected the maximum grid penalty 256 in all 24 strict origins. Count-weighted tuning scored 0.008145 versus equal-month 0.008152. At fixed 16, the two scores were 0.010596 and 0.010589. Regularization had a larger effect here than most individual additions. The grid was left unchanged after score inspection. G10 lets Ca/P and rock sulfate/P have separate slopes. Its tuned MAE was 0.008076. No ratio was assigned industrial units.

PCR_G9 used one component in 21 strict origins and two in three. PLS_G9 used one in 23 and two in one. They reconstructed on average 68.3% and 65.4% of standardized input variation respectively. PLS_G0 captured 83.0% but scored 0.010851. Explained chemical variation alone is insufficient for prediction. Bayesian core slopes on standardized P, Ca and S averaged −0.007299, −0.004871 and −0.006499. Adding F and L changed the first two to −0.005326 and −0.003559. Candidate Cd's standardized slope was positive in all 15 PCR_G9 fits using it and negative in all 15 corresponding Elastic Net fits. Neither sign establishes an intervention effect.

The proxy is the existing raw simulator contrast, with rock sulfate distinct from reactor free sulfate. H2 added F and L to calibrated G1. Gains versus the corresponding single-proxy model were +0.000311 for fixed Ridge, −0.000210 for tuned Ridge, +0.000246 for Bayesian Ridge and +0.000213 for PLS. Each paired range crossed zero. The chronological H3 correction gained 0.000534 against B2 with range [−0.004800, 0.005144]. The single quadratic calibration lost against B3. No operating or recovery values were filled in.

[Fold selections and preprocessing](supplied_profile_hyperparameters.csv) · [Standardized coefficients](supplied_profile_coefficients.csv) · [Coefficient stability](coefficient_stability.csv) · [Parent contrasts](supplied_profile_ablation.csv)

![Coefficient paths across strict fits](coefficient_stability.png)

## Frozen direct prediction interface

Let P, Ca and S denote raw monthly means from columns O, D and S. E is the raw column E mean, provisionally Cd. All coefficients below are rounded. The [full-precision model](frozen_profile_model.json) includes numerical ranges, complete reference profiles, feature ordering, training dates, mean and scale, penalties, selection scores and empirical radii.

**B2 reference.** Count-weighted Ridge 16 on the three standardized raw inputs, expressed back on the original coordinates.

ŷ = 4.74385351 − 0.01047650 P − 0.02084129 Ca − 0.02784577 S

**PCR_G9 exploratory snapshot.** On all 36 development months the procedure chose E and one principal component. Expressing that fitted component regression on the original coordinates gives

ŷ = 4.39887088 − 0.00597199 P − 0.02104502 Ca − 0.02274578 S + 0.00359138 E

The 0.007485 score describes the changing G9 procedure. It is not a measured performance estimate for this particular fixed Cd equation. No BPL assumption, percent conversion or substitution of a plant profile is supported.

~~~python
from day5.service import RAW, load_model, predict

model = load_model()["models"]["B2"]
q = dict(zip(model["features"], model["support"][0], strict=True))
result = predict(q, basis=RAW)
print(result["prediction"], result["uncertainty"], result["support_status"])
~~~

This exercises the service on a development point. For the exploratory snapshot pass `model="PCR_G9"` and its four named fields. Both interfaces require the original numerical representation. They withhold predictions when inputs are missing, unsupported or outside the declared domain.

## Support and uncertainty

All strict B2 inputs were complete. Four failed marginal ranges, two exceeded the distance threshold and 12 were outside the hull. Failure counts overlap. Eight profiles passed every marginal range but fell outside the joint hull. No physical concentration basis was verified for any month.

| B2 diagnostic | Accepted / rejected | Accepted MAE | Rejected MAE |
|---|---:|---:|---:|
| Complete raw values | 24 / 0 | .010596 | — |
| Marginal only | 20 / 4 | .009070 | .018228 |
| Distance only | 22 / 2 | .009350 | .024307 |
| Marginal and distance | 20 / 4 | .009070 | .018228 |
| Hull only | 12 / 12 | .008198 | .012994 |
| Full serving rule | 12 / 12 | .008198 | .012994 |

For PCR_G9, one input was missing in July 2023. Of the 23 complete inputs, seven failed ranges, three failed distance and 17 failed the hull. Only six met all criteria. The [domain table](prediction_domain_analysis.csv) and [origin diagnostics](domain_by_month.csv) cover each direct model. The less restrictive checks are diagnostic only. The overall comparison retains difficult and imputed cases.

For nominal 90% empirical intervals B2 covered 14/15 months at mean width 0.05999. Earlier calibration counts ranged from 9 to 23. No band existed for 2022 H1. Hits in the next three halves were 2/3, 6/6 and 6/6. The two-month maximum method covered 6/6 months at width 0.06758 using 9–11 earlier blocks. This represents just three assessed blocks. PCR_G9 empirical bands covered 15/15 at width 0.02887. Bayesian G0 Gaussian predictive bands covered 22/24 at width 0.04708 under linear Gaussian noise and coefficient assumptions. These methods have different warm-up periods. Frozen radii use all development validation errors. They do not guarantee future coverage on a supported subset, under drift or for recipe interventions.

[Prediction bands](supplied_profile_uncertainty.csv) · [Period coverage](interval_coverage.csv)

![Prediction bands and support-specific errors](uncertainty_support.png)

## Test readiness and inverse decisions

**Prepared for separate approval, still locked.** The [strict assay counts](predictor_coverage.csv) show O, D, S and E in all 11 January–November 2024 months, with 18–27 readings per month for each. Presence does not guarantee release or statistical support. The [proposal](profile_evaluation_proposal.md) freezes the calendar and both boundary equations. Neither a previous forecast authorization nor a successful development run grants access. The protected study would require independent custody and an authorized outcome join.

The [integration interface](../../day5/service.py) combines the raw profile check with separate client-rule, target-mode, cost and evidence checks. It never uses an association as a validated response to changing materials. Nine existing [artificial cases](synthetic_integration.json) retained their original statuses and objectives. The nominal 2.30 and robust 2.48 artificial minima passed independent verification. No real objective or recipe is returned. Outstanding evidence covers units, actual client exposure, paired outcomes, LS/LF definitions, grade bounds, dry mass recovery, routes, capacity, signed specifications, costs and independent controlled validation. The [OCP questionnaire](ocp_questions.md) prioritizes these requests.
