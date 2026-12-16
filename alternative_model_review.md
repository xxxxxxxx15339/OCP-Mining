# Static review of cs_prediction.zip

[Archive inventory](reports/day3/alternative_inventory.csv) · [Unverified development-only columns](reports/day3/alternative_reported_development.csv)

No scripts, notebook code, model objects or installers were run or deserialized. The review used source text and the model names and MAE_2022H2_2023 column of two Axe01 tables only. The archive hash is pinned. Combined-year figures, trained objects, other outcome datasets and reserved-year results were excluded.

| Issue | Package evidence | Implication |
|---|---|---|
| Target | prep.py lines 103–126 reads eight rows of KPIs client from dataset_Axe_01_.xlsx and drops values ≤0 or more than 0.3 from a client median. | This differs from component reconciliation. Full-series target filtering can condition the validation population on future labels. |
| Inputs | prep.py expects named sheets in dataset_Axe_01_.xlsx and dataset_Axe_02_.xlsx. The data directory has a placeholder. | The hashed-header workbooks and some derived tables cannot establish identical versions, units or eligible keys. |
| Cleaning | prep.py lines 33–70 repairs dates, masks negatives, applies an eight-MAD rule subject to a frequency threshold and deletes conflicting silica pairs. | Full-period statistics precede splitting. Date repairs and silica compatibility need independent evidence. |
| Features | prep.py lines 73–89 forces E1 / 2.1853 and constructs ratios. Axe01 uses E6/E9 without E11. | The mine formula uses 2.1852. Neither factor is confirmed historically. E8 is CO₂, E11 is MO only on Axe02. E5 requires qualifiers and E20–E22 require axis scope. |
| Timing | axe1_full.py merges same-month Cs and chemistry smoothed with a 30-day half-life. evalkit.py lines 66–78 advances by month with at least 12 prior months. | The outer month split is useful. Current-month chemistry is hindsight for a month-start prediction. |
| Estimation | Client offsets using all or 12 recent months, median imputation, scaling, RidgeCV, shallow histogram boosting and a mean ensemble. | Training pipelines address missingness, but default inner RidgeCV does not respect chronology or group shared exposures. Recent offsets merit prospective study only. |
| Physics | evalkit.py lines 17–25 uses yield 0.94, density 1270, factor 0.25 and an E3 rule. | Simulator examples cannot establish historical operating values. |
| Inverse use | cs_tool.py clusters observations into eight sources. blend.py uses shares, a common basis and a linear prediction constraint. | A cluster is not a documented mining grade. Neither verified allocation nor washing recovery follows from those observations. |

## Reproduction decision

For July 2022–December 2023 the archive reports MAE 0.0102 for last month, 0.0119 for recent-offset Ridge and 0.0113 for its ensemble. The all-history Ridge and ensemble entries are 0.0144 and 0.0138. These are **reported only**. Even the archive's own recent ensemble value exceeds its persistence entry.

On our independently verified 141 client-month keys in the same calendar window, strict L1 persistence yields 0.011869. The archive computes last month after a chemistry inner join and filtering. The previous retained row may span gaps. Missing source files and different target, cleaning, eligibility and timing rules preclude an exact score replay. We can neither attribute the discrepancy to one specific operation nor compare model superiority across these tables. We retained the idea of shared residual correction and tested it with chronological B5 errors, verified development keys and forecast-vintage proxies.
