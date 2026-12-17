# Same-month Cs feature selection

Use strict_selected.csv for compact Ridge development. Each row is a monthly Axe01 profile on the original worksheet scale. Join by month to the equal-client Cs series returned by day6.base.data. Keep context_selected.csv separate as a date sensitivity check. The two files cover the same 36 months.

Compact Ridge won on mean absolute error under both date policies among eight Ridge variants. Its strict MAE was 0.007769 versus 0.008117 for the closest alternative, which added reactive silica divided by total silica. Only 1 of 24 strict silica profiles passed the historical support checks, compared with 12 for compact. The archived PCR_G9 had lower overall strict MAE (0.007485) with six supported profiles. Keep B2 as the project reference. These exploratory comparisons do not establish a production winner or justify changing recipes.

## Reproduce

Run `python final_features.py` from the repository root with the project dependencies and Day 6 inputs. The command checks both compact prediction series against day6-run and regenerates the CSV files. Run `python -m pytest -q tests/test_final_features.py` for transform and chronology tests.

Each variant uses the same expanding Ridge procedure. Training starts in January 2021. Inner prediction errors start after six months. Only earlier errors select the penalty. Training medians and scaling are fitted separately for every origin. The 24 scored months cover January 2022 through December 2023. No 2024 outcomes enter selection. The supplied profile must be available for the month being estimated.

## Reading the files

The features files contain all candidates for ablation. Use only the columns listed for each group in scores.csv. P in suffixes denotes P2O5. Ratios use raw worksheet values and logs are natural. The net proxy is (98/56 × 0.991 × 0.98 × CaO − 98/96 × Rock_SO4) / P2O5. These are empirical descriptors with unconfirmed units. Invalid denominators yield missing values.

Wins count months with lower absolute error than compact. Worst_loo_gain is the smallest average reduction in absolute error after excluding any one scored month without refitting. Accepted counts use Day 6 raw support checks. Overall errors include rejected months for offline comparison. Accepted MAEs use different subsets and should not be ranked directly.
