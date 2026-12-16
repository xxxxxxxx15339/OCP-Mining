# Day 3 development and reserved backtest protocol

[Results](day3_report.md) · [Calendar](evaluation_protocol.md) · [Day 2 methods](day2_protocol.md) · [Assumptions](scientific_assumptions.md)

## Installation and entry points

The repository root is canonical. The old private entry points are compatibility links. Use a filesystem that preserves Git symlinks. Place these six authorized local inputs in the root, without renaming them. They are excluded from version control.

- Data_to_Complete_hackathon.xlsx
- dataset_01.xlsx and dataset_02.xlsx
- Real_mapping_data_hackathon.xlsx and Classeur6.xlsx
- cs_prediction.zip

Use Python 3.14.8 and the installed versions pinned in [requirements.txt](requirements.txt). These commands use uv. A Python virtual environment with pip and the same requirements also works. A headless LibreOffice installation is required for the independent Day 1 parity command. Day 3 requires no office application.

~~~bash
uv venv --python 3.14.8 .venv
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
python -m pytest -q
ruff check .
ruff format --check *.py
PYTHONHASHSEED=11 python run_day3.py --out reports/replay-a
PYTHONHASHSEED=203 python run_day3.py --out reports/replay-b
python run_day3.py --compare reports/replay-a reports/replay-b
python day3_final.py --check
~~~

Use new output directories for each execution. The comparison reads both manifests and rehashes every generated file. It requires byte identity, including figure metadata. Run [earlier commands](reproducibility.md) separately if regeneration of those archives is needed. The Day 3 run independently rebuilds the development target, strict and contextual assays, calendar aggregates and cutoff views from source. It verifies them against the fixed [Day 1 panel](day1-f4f91aa50068453eb3ff92f43ca66711/monthly_panel.csv) and [Day 2 snapshot](day2-d6f10e0cf6bd432bb1508d709f613059/manifest.json), regardless of later changes to latest links. The Day 2 manifest pins every numerical CSV. The original three workbook hashes are in audit_config.py and the additional hashes and initial source hashes in [day3_before.sha256](day3_before.sha256).

## Outcome boundary and samples

The approved target workbook has Jan–Dec 2024 in BK–BV. Development uses a fingerprint-specific in-memory copy for the target sheet, preserving structural formulas, discarding formula caches and replacing present consumption and production values by a withheld marker before spreadsheet decoding. Hashing and blind XML copying do not evaluate these outcomes. Jan–Nov 2024 are reserved, December and later positions outside the calendar stay quarantined. Only approved workbook fingerprints are accepted. Only the two named development columns from archive score tables are reviewed. No archive script, estimator, notebook output, combined-year score or reserved score enters analysis.

The response is ACS consumed divided by positive ACP produced at verified client-month keys. Preserve all Day 1 exclusions. Use 2019–23 labels, 2021–23 chemistry and one expanding origin per month in 2022–23. All clients at a date move together. Descriptive statistics use one equal-client target mean per month and the strict or retrospectively resolved monthly assay means. Forecasting uses the separate as-of resolutions. In L1-C1 the latest permissible label and chemistry are both t−1. L2-C1 uses t−2 labels and t−1 chemistry. L2-C2 uses t−2 for both. Each training row obeys its own vintage. Issue dates are assumptions. No same-month explanatory score enters forecast ranking.

For interpretation, re-label the Day 2 matrices without changing numerical fields. The new long matrix appends ratios and Cs. Pairwise Pearson, Spearman and Kendall require at least three pairs. Partial Pearson uses complete common dates, an intercept, at most five controls and residuals on both sides. Skip singular designs. Centering each client over development before averaging is a descriptive composition check. Leave-month and leave-half-year ranges delete calendar groups. Circular paired four-month blocks use 1,000 draws and the archived Day 2 seed schedule. Use block intervals on levels with at least 24 pairs. Compare out-of-fold residuals to the lagged chemistry actually available at that origin.

## Frozen development experiments

| Label | Inputs or offset | Incremental comparator |
|---|---|---|
| B0–B6, B7_full, T | Existing full history controls and calendar benchmark | Report all |
| Core, A1 | Three raw means of P, Ca, rock sulfate | Day 2 A1 reproduction for pooled Core |
| A3, E1, E3 | Day 2 direct proxy, context plus core, context plus proxy | Retained references |
| F0 | Day 2 E0 context with client indicators and persistence offset | B2 |
| F1 / M1 | Core plus A_proxy | Core |
| F2 | F1 plus candidate CO₂ | F1 |
| F3 / M2 | F2 plus candidate CO₂ divided by raw P | F2 |
| F4 | F1 plus candidate MgO, Fe₂O₃ and Al₂O₃ divided separately by raw P | F1 |
| F5 | F1 plus candidate reactive and total silica | F1 |
| F6 | Blocked until size definition and scale are verified | No score |
| F7 | F2 plus candidate MgO level | F2 |
| Mg, SiR, SiT, only_* | One level or impurity ratio at a time | F1 |
| M3_core, M3 | F0 plus F1 or F7 | F0, then M3_core |
| M4_core, M4 | Ridge correction to causal B5 errors using F1 or F7 | B5, then M4_core |
| M5 | Unavailable full simulator | A_proxy retained as a partial contrast |

F7 is a fixed challenge to the carbonate and magnesium hypotheses, without any claim of optimal subset selection. Each numerical ratio uses positive finite denominators and raw monthly means. Training support must be at least three and half the training sample, counted in distinct months for shared chemistry. Median-fill using training values, then center and scale by weighted training population moments. Drop near constants, absolute correlation at least 0.995 and exact rank redundancies. Prioritize context, the three core fields, contrast, CO₂, MgO, silica and individual ratios in declared order. Remaining ties use greater training support and lexical alias. Client indicators have one omitted reference, enter unscaled and are penalized. Archived Day 2 comparators keep their own preprocessing. The updated A4/C3 order is separate from the frozen references.

Ridge uses weighted summed squared errors plus 16 times squared slopes with an unpenalized intercept. The same eligible training rows have total weight N under each convention. A pooled row weighs one. Each equal-month row weighs N/(M nₘ) for M training months with nₘ clients. M4 shared fits one average residual per month weighted N/M. Its equality to the corresponding row fit is tested, not counted as independent corroboration. No supervised selection, PCA or tuning. Training size and selected designs are in [fold metadata](reports/day3/feature_selection_by_fold.csv). For B0–B5 training months denote available history, even for short summaries.

Report client-month and equal-month MAE, RMSE, signed prediction minus actual bias and R² about the weighted evaluation mean. Omit R² on constant outcomes. Paired gains equal comparator MAE minus model MAE. Enforce unique identical keys and finite predictions. Wins use each month's mean absolute loss difference with a 1e−12 tie tolerance. Resample paired monthly loss sums and counts together. Reference ranking uses the lowest development MAE within the same policy, delay and evaluation weighting among the retained 14 baselines. This is a descriptive benchmark, selected after observation. Intervals condition on it and fixed predictions, without a multiplicity adjustment or seasonal guarantee.

## Reserved evaluation gate

The [freeze](day3_freeze.json) binds the accepted models and this protocol to the [manifest](reports/day3/manifest.json), including code, versions, inputs and output hashes. Use only the strict monthly policy. The primary contrast is A1 versus B5 in L1-C1 with client-month MAE. Also report B2, time-only T and hybrid E3, all three timings and both evaluation weights. No new chemical family was promoted. Keep the published Day 2 pooled preprocessing and alpha values. At each origin only released history through the declared cutoff enters the expanding fit. If strict inputs are incomplete, targets fail reconciliation, or keys disagree, halt and document the exception before any reconsideration. No post-release tuning.

The check command above validates provenance without opening outcome values. **Project-lead approval is outstanding.** After independent verification of the lead's decision, an authorized custodian can run the following once, from the same environment.

~~~bash
python day3_final.py --lead-approval /path/to/lead-decision.json
~~~

The JSON decision must include the lead's name, role equal to `project lead`, ISO date, an approval_record reference, freeze_sha256 printed by the check command and the exact decision text stored in spec.action. This is a procedural attestation. Verify the issuer independently because a JSON file alone cannot authenticate identity. No approval is generated here. A new private reports/reserved_2024 directory records the authorization and results. The command refuses an existing destination. The final domain is Jan–Nov 2024. Positive output with reconciled cached Cs is required, zero-output exclusions follow the Day 1 rule, and no unsupported or conflicting outcome may be substituted. The four-month sensitivity interval over eleven months is descriptive only.
