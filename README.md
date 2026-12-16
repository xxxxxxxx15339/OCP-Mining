# OCP Mining • Specific sulfuric acid consumption

[Day 3 findings](day3_report.md) · [Reproduction protocol](day3_protocol.md) · [Change index and tests](day3_changes.md) · [Forecast scores](reports/day3/model_scores.csv) · [Optimization readiness](optimization_readiness.md)

This repository studies monthly Axe01 ACS consumption per unit of ACP produced. The model comparison uses development outcomes through December 2023 only. The 2024 block is reserved. No historical model is authorized for industrial recipe optimization.

## Day 4 • Forward model and constrained inverse research

Start with the [main report](day4_report.md), [development protocol](master_pipeline_protocol.md), [full comparison](model_selection_report.md), [prediction API](forward_prediction_report.md) and [synthetic solver](optimization_readiness.md#synthetic-verification). Read the [approval procedure](final_evaluation_protocol.md) before considering any reserved evaluation. The archived A1 reference is retained. Only the dimensionless synthetic optimizer can return candidates.

Use the same root checkout, six private inputs and pinned environment described below. Keep data, outputs and approvals in approved storage. No installation change is needed. Validate the archived Day 4 run or supply two unused paths for independent builds.

~~~bash
python day3_final.py --check
python -m day4 --check
python -m pytest -q
PYTHONHASHSEED=11 python -m day4 --out /tmp/ocp-d4-a
PYTHONHASHSEED=203 python -m day4 --out /tmp/ocp-d4-b
python -m day4 --compare /tmp/ocp-d4-a /tmp/ocp-d4-b
~~~

The [manifest](reports/day4/manifest.json) records source and implementation hashes. Comparison verifies all output bytes against the registered build, including PNGs. Version, BLAS, font or platform differences can change bytes. The Python package lives in day4/ to preserve all hash-pinned root modules from earlier work. The six local source files are required for fingerprint validation. The new pipeline reads verified development extracts and checks future assay presence without opening the outcome sheet.

## Reproduce Day 3

Use the root checkout with Git symlinks intact and the six authorized local inputs listed in [the protocol](day3_protocol.md). Raw workbooks and the alternative archive stay local. With uv available, run the following from the repository root.

~~~bash
uv venv --python 3.14.8 .venv
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
python -m pytest -q
python run_day3.py --out reports/my-run
python run_day3.py --compare reports/day3 reports/my-run
python day3_final.py --check
~~~

Use a new directory each time. The comparison requires byte identity, including plots, and is sensitive to Python, libraries, fonts and platform. The final check verifies frozen files only. It never grants approval.

The original [Day 1 audit](reproducibility.md) and [Day 2 study](day2_report.md) remain available. The independent Day 1 spreadsheet check also requires LibreOffice. The [chemical registry](reports/day3/chemical_mapping_registry.csv) separates official labels from provisional historical joins. See [mapping evidence](mapping_validation_report.md), [chemical diagnostics](chemical_analysis_report.md) and [plant semantics](transformation_semantics_report.md) before interpreting any numerical feature.
