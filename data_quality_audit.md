# D1 corrected audit • local evidence

Use [reproduction instructions](reproducibility.md) and the [frozen calendar](evaluation_protocol.md). All conclusions here refer to the source hashes pinned in audit_config.py. No input has been resaved.

## Outcome ledger
Hist Cs_ uses eight explicitly matched client IDs in rows 3–10 (ACP produced), 11–18 (ACS consummed) and 21–28 (Cs ACS). The stored ratio is a calculation on monthly quantities. Their upstream aggregation, acid basis and industrial signoff are unknown. If a daily ledger becomes available, reconcile total acid including downtime against matched total production before dividing. Averaging daily ratios changes weights.

[Target checks](reports/target_audit.csv) include 880 structural positions through February 2028. Of these, 312 fall beyond the authorized calendar and are quarantined. Of 568 in-calendar slots, 480 are development slots. Six have zero production. Four also have zero acid, two have positive acid. All six returned IFERROR spaces. None was assigned a ratio. Blank December 2024 formula results and 51 later standalone entries are outside the calendar, including cells spanning clients. No interpretation as realized, planned or contractual is justified.

[Reconciliation](reports/target_reconciliation_summary.csv) verifies 474 development cases. Warmup has 285, followed by 48, 47, 46 and 48 in validation. All eight clients share month assignments. The 88 reserved keys have only structural verification. No protected values or numerical errors enter development reports. Publication and vintage remain unknown, blocking operational training. Backtest exposure predates the protocol.

Binary64 division reproduces the cached development values exactly. An independent XML pass at 40 decimal digits yields a maximum absolute difference of 3.577688522967871e−16 ([precision check](reports/precision_check.csv)). The previously reported approximate 4e−15 was not reproduced on these source bytes. Precision changes can affect the statistic. No rounding or tolerance adjustment was applied. Display precision alone does not establish value rounding.

![Development diagnostics](reports/development.png)

## Dates and granularity
Sheet 2.2 has 1,839 raw rows. Strict development dates support 777 numeric rows on 758 days. The retrospective policy supports 1,085 rows on 1,066 days (+39.64%). Of 308 ambiguous development strings all admit DMY only between neighboring original anchor days. Three reversals in the anchor sequence weaken confidence. In particular a February 2022 text date sits between February 2023 dates. It remains unchanged. Strict remains primary. Sheet 2.1 retains 497 development rows under both policies. Of 228 ambiguous entries, 227 fail the order check and one lacks an anchor. See [decisions](reports/date_resolution_audit.csv) and [policy counts](reports/date_policy_comparison.csv).

In 31 affected months across 28 visible fields, 738 variable-month comparisons have defined relative changes. Median absolute relative change in means is 0.690%. The largest is 124.73% in March 2022, from 0.05918 to 0.13300 on an anonymous scale with a zero strict median. The small reference magnifies the percentage. Use the [paired summaries](reports/monthly_date_sensitivity.csv) for absolute shifts, support, missing fractions, sample SD and inclusive IQR. These differences show sensitivity to date assignment, with no evidence about predictive value.

The 285 overlapping development client-months represent 36 shared calendar histories under both policies. Calendar matching leaves 249 repeated client exposures beyond one per month. Neither these repetitions nor additional daily rows establish independent experiments. Confirm material paths and client attribution before interpreting profile effects.

## Other diagnostics
The structural inventory spans all dates and includes 6,000 train records, one without numeric attributes. Excess train/timestamp keys are 2, 13 and 3 by source. Sheet 1.1 has 14 unsupported unload strings and eight earlier calendar days. Sheet 2.4 includes 7,074 monthly entries and 12 merged periods. Rows 113–120 have labels without observations. Dates, scales and missed measurements require provenance before repair. Structural availability and projection checks are separate from development summaries. Consult [issues](reports/issues.csv), [dictionary](reports/data_dictionary.csv) and [annual diagnostics](reports/annual_diagnostics.csv).

![Calendar inventory](reports/coverage.png)
![Development missingness](reports/missing.png)
