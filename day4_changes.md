# Day 4 change index

The starting commit was 6c0acbd555ccff0c89e9a612374cf7a23cb2172f. The package is separate from the hash-pinned root Python modules. No existing dependency, earlier output or reserved gate changed. All source workbooks and the archive remain local and ignored.

## Execution record

- Before changes, 227 tests passed in 93.86 seconds. The final suite passed 247 in 96.71 seconds, including 20 new tests. Ruff checks and formatting passed.
- Two Python processes with hash seeds 11 and 203 independently regenerated the same manifest and 36 output files. A third execution with seed 47 in an isolated export of the base commit plus these changes and local input links matched again. All 20 new tests passed there as well. These checks use one pinned software environment. See the [machine-readable reproduction record](day4_reproduction.json).
- Both freeze checks passed. No reserved execution or external communication took place. The legacy command requires a separate decision by the project lead.

## Files

### Documentation and freeze records

- [README.md](README.md) · Updated
- [day4_changes.md](day4_changes.md) · New
- [day4_freeze.json](day4_freeze.json) · New
- [day4_report.md](day4_report.md) · New
- [day4_reproduction.json](day4_reproduction.json) · New
- [final_evaluation_protocol.md](final_evaluation_protocol.md) · New
- [forward_prediction_report.md](forward_prediction_report.md) · New
- [inverse_optimization_design.md](inverse_optimization_design.md) · New
- [master_pipeline_protocol.md](master_pipeline_protocol.md) · New
- [model_selection_report.md](model_selection_report.md) · New
- [optimization_readiness.md](optimization_readiness.md) · Updated
- [scientific_feature_assessment.md](scientific_feature_assessment.md) · New
- [uncertainty_report.md](uncertainty_report.md) · New

### Python package and tests

- [day4/__init__.py](day4/__init__.py) · New
- [day4/__main__.py](day4/__main__.py) · New
- [day4/assessment.py](day4/assessment.py) · New
- [day4/data.py](day4/data.py) · New
- [day4/evaluate.py](day4/evaluate.py) · New
- [day4/features.py](day4/features.py) · New
- [day4/figures.py](day4/figures.py) · New
- [day4/forward.py](day4/forward.py) · New
- [day4/inverse.py](day4/inverse.py) · New
- [day4/requirements.py](day4/requirements.py) · New
- [day4/service.py](day4/service.py) · New
- [tests/test_day4.py](tests/test_day4.py) · New

### Generated evidence

- [reports/day4/benchmark_cases.json](reports/day4/benchmark_cases.json) · New
- [reports/day4/candidate_verification.json](reports/day4/candidate_verification.json) · New
- [reports/day4/carbonates.png](reports/day4/carbonates.png) · New
- [reports/day4/chemical_feature_assessment.csv](reports/day4/chemical_feature_assessment.csv) · New
- [reports/day4/chemical_registry_extension.csv](reports/day4/chemical_registry_extension.csv) · New
- [reports/day4/chemistry.png](reports/day4/chemistry.png) · New
- [reports/day4/client_specifications_registry.csv](reports/day4/client_specifications_registry.csv) · New
- [reports/day4/coefficients_by_fold.csv](reports/day4/coefficients_by_fold.csv) · New
- [reports/day4/comparisons.png](reports/day4/comparisons.png) · New
- [reports/day4/component_stability.csv](reports/day4/component_stability.csv) · New
- [reports/day4/data_quality_report.csv](reports/day4/data_quality_report.csv) · New
- [reports/day4/economic_cost_registry.csv](reports/day4/economic_cost_registry.csv) · New
- [reports/day4/economic_header_audit.csv](reports/day4/economic_header_audit.csv) · New
- [reports/day4/experiment_registry.csv](reports/day4/experiment_registry.csv) · New
- [reports/day4/feature_ablation_results.csv](reports/day4/feature_ablation_results.csv) · New
- [reports/day4/feature_stability.csv](reports/day4/feature_stability.csv) · New
- [reports/day4/forecasts.png](reports/day4/forecasts.png) · New
- [reports/day4/forward_model_scores.csv](reports/day4/forward_model_scores.csv) · New
- [reports/day4/forward_predictions.csv](reports/day4/forward_predictions.csv) · New
- [reports/day4/frozen_model_specification.json](reports/day4/frozen_model_specification.json) · New
- [reports/day4/hyperparameter_selection_by_fold.csv](reports/day4/hyperparameter_selection_by_fold.csv) · New
- [reports/day4/interval_coverage.csv](reports/day4/interval_coverage.csv) · New
- [reports/day4/manifest.json](reports/day4/manifest.json) · New
- [reports/day4/material_registry.csv](reports/day4/material_registry.csv) · New
- [reports/day4/optimization_eligibility.csv](reports/day4/optimization_eligibility.csv) · New
- [reports/day4/paired.png](reports/day4/paired.png) · New
- [reports/day4/paired_model_comparisons.csv](reports/day4/paired_model_comparisons.csv) · New
- [reports/day4/prediction_uncertainty.csv](reports/day4/prediction_uncertainty.csv) · New
- [reports/day4/predictor_coverage.csv](reports/day4/predictor_coverage.csv) · New
- [reports/day4/profile_association.csv](reports/day4/profile_association.csv) · New
- [reports/day4/recipe_computability_registry.csv](reports/day4/recipe_computability_registry.csv) · New
- [reports/day4/rolling_support.csv](reports/day4/rolling_support.csv) · New
- [reports/day4/segment_scores.csv](reports/day4/segment_scores.csv) · New
- [reports/day4/solver_results.json](reports/day4/solver_results.json) · New
- [reports/day4/stability.png](reports/day4/stability.png) · New
- [reports/day4/synthetic.png](reports/day4/synthetic.png) · New
- [reports/day4/synthetic_tradeoff.csv](reports/day4/synthetic_tradeoff.csv) · New

