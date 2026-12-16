# Day 3 change index and verification

The starting Git revision was 3ef84f6b376a59874117307a4acd8a262591fbf5. The change set is local. No original workbook, prior numerical result, frozen calendar or simulator equation implementation was edited.

## Code and project layout

| Paths | Change |
|---|---|
| audit_config.py, run_day1.py, run_day2.py | Resolve input files at the repository root and run the canonical tests and lint there. |
| mapping_registry.py | Restore the Day 2 PROXIES definition, lead evidence and separate free sulfate entry. Keep planning blocked. |
| development_book.py, data_audit.py, parity.py, test_integrity.py | Mask protected numerical payloads before target-sheet parsing. Use the immutable root audit fixtures for corruption tests. Keep all assertions. |
| day2_models.py | Order compact hypotheses independently of workbook order. Reuse the chronological implementation with an explicit calendar for the gated evaluator. Defaults remain development-only. |
| requirements.txt, ruff.toml, .gitignore | Pin installed scientific dependencies, exclude compatibility paths from duplicate lint and keep environment files, local inputs and reserved outputs out of Git. |
| private/data_audit.py, private/figures.py, private/parity.py, private/simulator.py, private/verify.py, private/requirements.txt, private/run_day2.py | Compatibility links to canonical root files. |
| private/test_audit.py, private/test_simulator.py | Preserve superseded copies with .legacy suffixes. The audit copy differed by whitespace. The root simulator tests include the older checks with explicit units and additional validation. |
| reports/day1_latest | Restore the link to the second reproduced Day 1 snapshot. |
| run_day3.py | Verify input and code hashes, reconstruct development panels, check against immutable Day 1 and Day 2 evidence, run analyses and compare independent output directories. |
| day3_mapping.py, day3_analysis.py | Inventory the four mapping sheets, audit units and scale, label the original matrices and compute focused diagnostic extensions. |
| day3_materials.py | Extract grade ranges and LS/LF coefficients and implement explicit physical eligibility gates. |
| day3_models.py, day3_registry.py | Implement chronological comparisons, weighted Ridge, paired uncertainty, feature decisions and diagnostic plots. |
| day3_final.py, day3_freeze.json | Restrict the final evaluation to the frozen specification and explicit project-lead decision. |
| test_day3.py | Add 17 tests including parametrized cases. |
| day3_before.sha256, day3_reproduction.json | Preserve starting fingerprints and independent-run comparison evidence. |

## Documentation and results

- Updated reproducibility.md, data_quality_audit.md, data_relationships.md, simulator_equation.md, simulator_feasibility.md, day2_protocol.md, day2_report.md and day2_review.ipynb for root commands, links, provenance and current selection behavior.
- Added README.md, day3_changes.md, day3_protocol.md, day3_report.md, scientific_assumptions.md, data_limitations.md, mapping_validation_report.md, chemical_analysis_report.md, transformation_semantics_report.md, optimization_readiness.md and alternative_model_review.md.
- Added reports/day3/ with 120 CSVs and four PNGs. The [manifest](reports/day3/manifest.json) lists every output path and SHA-256 digest. The strict and context folders preserve separate matrix and support tables. The archive remains outside the source tree tracked by Git. Three local copies of the original inputs were recovered from Downloads after verifying the exact approved fingerprints.

## Verification history

1. The default Python environment lacked pytest. After installing dependencies into an isolated Python 3.14.8 environment, the untouched suite had five collection errors from conflicting modules. Root-only collection failed on the missing PROXIES import. No pre-change passing count exists.
2. After import fixes, 156 passed and 54 failed due to workbook or report paths and dependent checks. An intermediate redaction layout assertion failed closed during development, leaving 192 passes and 18 failures. After resolving the source layout, all 210 original root tests passed. The final masking regression also covers the December column's whitespace cache.
3. The final suite passed all **227 tests**, with no failures or skips. Ruff lint, formatting of 37 Python files and Git diff whitespace checks passed. The 17 new cases cover frozen metrics, redaction, crosswalks, denominators and scale, material gates, training weights, selection, timing, development replay and rejected approval inputs.
4. In an isolated replay directory the audit and optimized verifier passed independent LibreOffice parity on isolated simulator cells. Day 1 rebuilt and validated, including the explicit optimized replay. Its baseline score file was byte-identical. The first Day 2 plotting invocation was terminated with exit 143. A separate retry completed 173 CSVs and 97 PNGs. Comparison against the original prediction file found changes only in A4 and C3. All notebook code cells ran with a headless backend, which logged expected noninteractive display warnings.
5. Two fresh Day 3 processes with Python hash seeds 11 and 203 produced [identical evidence](day3_reproduction.json). Every output, including fold choices, predictions, scores and plots, matched. No nondeterminism was observed in the tested environment. A separate check of the frozen specification passed. No approval or reserved evaluation was attempted.
