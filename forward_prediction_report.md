# Forward model card • D4.1

[Specification and coefficients](reports/day4/frozen_model_specification.json) · [Selection](model_selection_report.md) · [Intervals](uncertainty_report.md) · [Python API](day4/service.py)

## Decisions and scope

The historical chemistry reference remains **A1**, pooled Ridge with fixed penalty 16. A separate B5 service uses client history alone. A third fit, **Profile_core**, estimates a contemporaneous monthly association given a supplied profile. None estimates a change in consumption caused by a recipe change. All Cs values use the historical workbook ratio of reported ACS consumed to positive ACP produced. Absolute mass conversions, assay basis, release and production conditions remain unresolved.

A1 and Profile_core use exactly the following ordered means from Axe01 Sheet_02.

| Python key | Column | Interpretation | Snapshot training range |
|---|---|---|---|
| p2o5_proxy | O | P₂O₅ proxy, original scale | 53.1700–57.8076 |
| cao_proxy | D | CaO proxy, original scale | 43.0980–44.2507 |
| rock_so4_proxy | S | Rock sulfate proxy | 2.7965–3.2415 |

The API accepts the exact raw monthly representation only. A declared physical percent, BPL conversion, another axis, untreated rock grade or reactor free sulfate is unsupported. An operator cannot use this interface to infer the effect of changing free sulfate. Input order is reconstructed by key. Range checks use unrounded bounds. Missing or nonfinite entries block service. Additional quality fields do not override model inputs.

## Equations

For raw values P, Ca and S define ŷ = b + b₁P + b₂Ca + b₃S. The following rounded coefficients are for the development boundary. Use the JSON for computation. Label dates are response months, distinct from profile months.

| Use | Last training label | Months / rows | b | b₁ | b₂ | b₃ |
|---|---|---:|---:|---:|---:|---:|
| A1 L1-C1 | 2023-12 | 35 / 277 | 4.30239042 | −0.01234039 | −0.00899959 | −0.01889737 |
| A1 L2-C1 | 2023-11 | 34 / 269 | 4.26585579 | −0.01241908 | −0.00813838 | −0.01779338 |
| A1 L2-C2 | 2023-11 | 33 / 261 | 3.98482050 | −0.00041657 | −0.01651949 | −0.02470552 |
| Profile_core | 2023-12 | 36 / 285 | 4.74385351 | −0.01047650 | −0.02084129 | −0.02784577 |

Minimize summed squared client errors plus 16 times the squared norm of standardized slopes. The intercept is unpenalized. For repeated monthly inputs, use the monthly client mean with weight equal to its count. The training population mean and standard deviation use those same weights. The JSON stores each training median, center, scale and finite month count, in that order. All core inputs were present. Coefficients in this table have been transformed back to raw coordinates. The magnitude and timing sensitivity of a slope cannot identify a process constant.

## Expanding validation

Each earlier evaluation month has its own permissible fit. The frozen boundary equations were never applied backwards to calculate scores. A1 produces a shared forecast per month. B5 uses a client's available history from January 2019, calendar-spaced exponential smoothing with α = 0.5 and adjusted normalization. It requires the complete dated calendar, including explicit gaps. There is no learned client allocation of the shared chemistry.

| A1 strict | Client MAE | Equal-month MAE | Client RMSE | Bias | R² |
|---|---:|---:|---:|---:|---:|
| L1-C1 | 0.014569 | 0.014557 | 0.021877 | −0.002253 | 0.0687 |
| L2-C1 | 0.014649 | 0.014631 | 0.021953 | −0.002607 | 0.0623 |
| L2-C2 | 0.017514 | 0.017559 | 0.023619 | +0.008261 | −0.0854 |

Profile_core has [24 supplied-profile checks](reports/day4/profile_association.csv) on monthly means. MAE is 0.010596, RMSE 0.012821, bias −0.007773 and R² −0.1410. Squared error exceeds that of the evaluation-period mean. That mean is a descriptive denominator unavailable at forecast time. This experiment has a different response aggregation and current chemistry. Its lower absolute MAE cannot establish a better forecast.

## Access and abstention

From the repository root, check the build with `python -m day4 --check`. This example exercises the association API at a development observation.

~~~python
from day4.service import RAW, load_specification, predict

model = load_specification()["models"]["supplied"]
profile = dict(zip(model["features"], model["support"][0], strict=True))
result = predict(profile, basis=RAW)
print(result["model"], result["prediction"], result["uncertainty"])
print(result["support_status"], result["diagnostics"], result["warnings"])
~~~

For the A1 boundary snapshot pass `scenario`, `intent="forecast"` and the required `source_month` from the selected model. The December 2023 source is required under C1 and November 2023 under C2. For B5 call `historical(history, client=..., scenario=..., origin=...)` with a map of YYYY-MM to a positive value or None. The snapshot is restricted to the first post-development origin. Later refits belong to the controlled evaluation procedure. No client outcomes are bundled into these examples.

The service checks marginal ranges, convex hull membership and Euclidean nearest distance after standardizing by the unweighted training profiles. It uses the maximum leave-one-out nearest distance among those profiles as a conservative reference. The [rolling support audit](reports/day4/rolling_support.csv) accepts 11, 8 and 8 of 24 strict A1 inputs respectively, and 12 of 24 supplied inputs. A small convex hull is restrictive, especially early. The published comparisons retain all evaluation keys. They do not estimate accuracy conditional on acceptance. No response is returned outside support or for counterfactual intent. Empirical proximity alone cannot establish physical validity.

![Development forecasts, scatter, residuals and bands](reports/day4/forecasts.png)
