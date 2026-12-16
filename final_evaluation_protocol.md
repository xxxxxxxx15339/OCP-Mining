# Protected evaluation • project-lead decision pending

The [development freeze](day4_freeze.json) binds the [fitted specification](reports/day4/frozen_model_specification.json), [build manifest](reports/day4/manifest.json) and existing [Day 3 evaluation freeze](day3_freeze.json). Day 4 has no outcome-release command. The only executable reserved protocol remains [day3_final.py](day3_final.py). No approval was supplied or inferred. No reserved outcome or alternative combined-year score was used during development.

## Scope of the requested decision

Authorize at most one rolling reserved backtest and disclosure for **January–November 2024**, subject to the [calendar and quarantine policy](evaluation_protocol.md). December and later positions remain outside the evaluation. Prior team exposure is unknown, so describe this as a reserved backtest. The [predictor-only audit](reports/day4/predictor_coverage.csv) found positive support for all three strictly dated core fields in all 33 scenario-month combinations. It does not prove publication or historical revision timing. Approval should explicitly acknowledge that forecast timing is conditional.

- Primary contrast is strict A1 against B5 at L1-C1 on client-month MAE. Secondary comparisons include B2, T and E3 and the L2-C1 and L2-C2 timings. Only the original five frozen models are eligible. No new family, supplied-profile fit or synthetic case enters the test.
- Refit chronologically using the locked Day 2 preparation, pooled training and Ridge 16 where applicable. Keep clients together. Permit labels through t−1 or t−2 and strict chemistry through t−1 or t−2 according to scenario. Earlier test dates can enter subsequent fits only once released. No tuning, feature changes or interval recalibration decisions using withheld outcomes.
- Require component reconciliation and all eligible keys. The existing exclusions and assertions apply. Report MAE, RMSE, bias, R², paired gain against B5, monthly wins and losses and four-month block sensitivity with both weighting policies. Disclose all outcomes of the frozen comparison, including losses.
- Do not reuse these results to select a new model and claim independent validation on the same calendar. Separate prospectively tracked industrial evidence is required for composition interventions.

## Safe checks before release

~~~bash
python -m day4 --check
python day3_final.py --check
~~~

Both commands verify evidence and return without releasing outcomes. Stop on any source, environment, protocol, implementation or fitted-model drift. Review the [reproduction record](day4_reproduction.json). Keep all raw sources and any authorization or reserved output outside version control.

## Explicit approval only

The project lead must supply an independently recorded JSON decision kept outside this repository. The existing gate requires the exact decision string `approve one reserved 2024 evaluation and disclosure`, role `project lead`, a nonempty name, ISO date, traceable approval_record and freeze_sha256 equal to the SHA-256 of day3_freeze.json, currently `ab67d98c25ce473c733a624b581a249924e50aac08ea8642b21d33ee9161aedf`. Include the Day 4 review in that record. The legacy gate checks the original freeze. A JSON field check cannot authenticate a signatory, so the custodian must verify the approval record independently.

Only following that authorization may the project custodian run `python day3_final.py --lead-approval /secure/path/to/approval.json`. The gate validates the freeze, checks approval and creates a new ignored reports/reserved_2024 directory before loading outcomes. The existing directory blocks overwriting a run. Keep an external custody record because a new checkout cannot establish whether a run already took place elsewhere. In the event of a failure preserve the evidence and return to the lead before any retry. This procedure has only been checked in its locked state here.
