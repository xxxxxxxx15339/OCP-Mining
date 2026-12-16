# Reproducing the local D1 audit

Use the project root with the three authorized xlsx files and unchanged private/evaluation_protocol.md. The tested environment is Python 3.14.8 with LibreOffice 26.8.1.1 on PATH. Use the existing environment or create one with uv venv --python 3.14 .venv and uv pip install -r private/requirements.txt. No new library is required. No remote compute, external workbook refresh or native Excel is used.

~~~bash
source .venv/bin/activate
python private/run_audit.py
python -O private/verify.py
python -m pytest -q private/
ruff check private/
ruff format --check private/*.py
~~~

Equivalent individual stages, in order, from the same root

~~~bash
python private/data_audit.py
python private/parity.py
python private/figures.py
python private/verify.py
~~~

Use one writer per directory. Each stage invalidates the prior success manifest before generating results. The hidden .execution.json file records the start time, run ID and stage receipts. Failed stages cannot reuse old success receipts. An interrupted run may leave old files on disk. Only a successful fresh verifier run establishes current validity. run_manifest.json is written atomically after verification. It records versions, approved and observed hashes, test identities, code and artifact hashes. Git fields are null if metadata is unavailable. The manifest is local provenance, not a cryptographic signature.

For another reproducibility check save the sorted SHA-256 output for private/reports/*.csv and private/reports/*.png, rerun run_audit.py and compare. Exclude the timestamped manifest and execution receipt. The parity generator and verifier each launch an isolated Calc process on temporary copies of just the allowed formula cells. Missing Calc fails the mandatory check.

## Expected artifacts under private/reports
Names in the next table omit .csv. The first 13 reports retain the existing names.

|Contents|Reports|
|---|---|
|Sources|workbook_inventory, formula_inventory, data_dictionary, input_map|
|Structure|data_coverage, splits, joins, issues, annual_diagnostics, monthly_counts|
|Numerics|simulator_input_availability, simulator_checks, sensitivities|
|Targets|target_audit, target_reconciliation_summary, precision_check|
|Dates|date_resolution_audit, date_policy_comparison, monthly_date_sensitivity, date_sensitivity_summary|
|Evidence|mapping_registry, coverage_funnel, simulator_eligibility, missing_dependency_analysis|
|Distinct units|sample_size_audit, shared_exposure_audit|

Figures are coverage.png, missing.png, development.png and dependencies.png. Scientific outputs are confidential. CSV parsing requires UTF-8, exact regenerated schemas, multiplicities and field values. A header-only issues file is valid only when source replay also produces zero issues. The verifier reruns calculation and checks intersections, temporal keys, protections, exact numerical IDs and stage receipts. A missing file, nonfinite result, stale receipt, drift or failed comparison must exit nonzero. The integrity suite uses temporary copies of local inputs and reports. Run the stages before those tests.

## Protocol and intentional changes
- The fixed SHA-256 values in audit_config.py were captured from the baseline before implementation. Check with sha256sum *.xlsx. Never regenerate them automatically from changed inputs. Require a separate source review for changed files, including the six zero-production cell exceptions and the historical XML sheet location.
- Calendar v1 is unchanged. Whole-inventory diagnostics are limited to structure, availability, key collisions and identity overlap. Development is Jan 2019–Dec 2023 including warmup. Reserved Jan–Nov 2024 is structural only. Subsequent target positions are quarantined. Labels have unknown vintage. Splits are prospective calendar assignments, not training authorization.
- Dictionary missingness, type and value summaries, annual sample statistics and distinct profile vectors are development-only except for explicit scenario and structural metadata. Blank rates mean unavailable. The legacy coverage report distinguishes development_distinct_vectors from full inventory counts and only reports verified eligibility for the evaluated visible source. Simulator availability uses verified development outcomes as denominator. Separate candidate presence from verified coverage. The reserved cache fields are deferred.
- Strict accepts Excel native timestamps, valid workbook-epoch serials and trimmed unambiguous D/M/YYYY strings, retaining equal day/month interpretations. Invalid, missing and ambiguous entries remain separate. Context evaluates a DMY/MDY pair at day resolution between nearest original development anchors. No sorting or recursive reconstruction. A diagnostic order gate allows at most 1% opposing transitions among non-ties, with at least one directional transition and compatible local order. This analyst choice is provisional. Requiring perfect monotonicity would block 2.2. Unknown release prevents operational use even when an as_of cutoff is supplied. Date comparisons with unknown year remain in inventory only. The inventory context column resolves only development ambiguities. The monthly comparison uses numeric values, sample SD and inclusive quartiles. Relative mean shift is absolute change divided by absolute strict mean, undefined for zero or missing references.
- Absolute tolerance 1e−12 for Cs and spreadsheet comparisons, without display rounding. Relative error undefined for zero reference. The source formula requires exactly matched cell references. The derivative step is 1e−5 times absolute canonical input, with absolute tolerance 1e−9 and relative tolerance 1e−7 against the finite difference. Original keys e4, e15, e1, s and eta remain. Added d and k bring the total to 21. The eight case IDs and derivative variables are versioned in audit_config.py. E3 uses discrete threshold tests.
- No label imputation, lag selection, fitted transformation, model, calibration or optimization was performed. See critical_fixes_report.md for remaining risks.

## Methodological basis
The supplied Wilson et al. scientific computing guidance informs provenance and reproducible checks. Hyndman and Athanasopoulos chapter 5 and Cawley and Talbot motivate chronological isolation and avoiding outcome-driven selection. The provided Python assertion and all() references motivate explicit runtime checks. NumPy comparison semantics inform the finite-difference rule. The supplied openpyxl references distinguish date systems and caches from recalculation. None provides evidence of industrial mapping.

## Complete Day 1 through D1.6
From the project root with .venv active, run the following.

~~~bash
python private/run_day1.py
python -O private/run_day1.py --validate private/reports/day1_latest
~~~

The first command runs the tests and Ruff, creates a new reports/day1-<id> directory, runs the original audit and independent Calc comparisons there, freezes the augmented calendar, writes the panel and development reports and replays them under optimized Python. The day1_latest link advances after success. Previous audit reports at the root are preserved as baseline fixtures for integration tests. The run-specific audit/ directory holds the regenerated earlier evidence. The second command optionally repeats verification. Use the same environment and one writer. The project directory has no Git metadata, so the manifest captures source code hashes and leaves Git fields null.

Run twice and compare scientific_hashes in both run manifests. Include all nested audit CSVs and figures plus the new tables, figures, frozen documents and decision. Exclude stage receipts, UUIDs, timestamps and runtime metadata. The two-run comparison for this handoff is in reports/day1_reproduction.json.

### Reading the panels
- monthly_panel.csv is strict.assay.S0. alternative_panels.csv has eleven other views. Use axis, client and month inside one view. Never concatenate views as extra outcomes.
- mean_ columns hold anonymous proxy means. aligned_id points to aligned_chemistry.csv. history_ids contains one or two space-separated links to history_catalog.csv. The latter records original rows in visible Sheet_02, distinct days, calendar coverage, gaps between sampled days and source observation spans. monthly_fields.csv joins by history_id and variable. SD and IQR are blank with fewer than two observations. Equal-day statistics summarize the daily means. Missingness per field uses the selected sampling unit. The panel's missing_fraction is the largest component month fraction of missing or nonnumeric assay cells.
- cleaning_log.csv is keyed by source sheet token and original row. resolution_evidence_day identifies the following anchor for a retrospective repair. Actual earliest release is unknown. Date strings, both alternatives and anchor diagnostics are retained in audit/date_resolution_audit.csv. Only visible 2.2 contributes chemistry. The other streams are documented independently. Source dispositions for summary rows and merged periods are in the audit inventory and target ledger.
- In dependency_counts.csv candidate, verified, unknown, incompatible, missing and unevaluated are overlapping evidence diagnostics. A missing count is undefined where no field identity is known. Availability cannot be inferred from numerical presence.
- L1 and L2 are different assumed information sets. The label-only predictions do not use the proxy fields. Errors are prediction minus actual. Bias is the mean error. R² uses the evaluation-group mean in the denominator, which is not available as an operational forecast. A gain over a historical expanding mean can coexist with negative R².
- Quality strata use the primary proxy's missing-cell rate above or below 10% for descriptive inspection only. The cutoff was chosen for reporting, not fitted or used to exclude rows. leave_one_out.csv repeats matched scoring without each month or client, with fixed predictions. No uncertainty interval is implied.
- The Day 1 supplement fixes the assumptions separately from the unchanged calendar v1. Unknown timing blocks operational scoring. All numerical target reports outside audit/ stay inside development. The audit ledger alone retains structural entries for reserved and quarantined slots. No protected numerical outcomes are exported.
