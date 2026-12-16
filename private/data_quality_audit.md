# D1 audit • private reproducible report
Run from the workspace root with Python 3.14.8 and LibreOffice 26.8.1.1 on PATH. The environment already exists. For a fresh local environment use uv venv --python 3.14 .venv then uv pip install -r private/requirements.txt.

~~~bash
source .venv/bin/activate
python private/data_audit.py
python private/parity.py
python private/figures.py
python private/verify.py
python -m pytest -q private/test*.py
ruff check private/*.py
~~~

The scripts overwrite only their generated report names. The workbook layout is version-specific. Check fingerprints against reports/workbook_inventory.csv before interpreting this memo on other inputs. Workbook row and column counts are Excel maximum indices, extent gives the original used range. Header dates may extend beyond data. Record counts are scenarios, nonempty sample rows or populated KPI cells. Coverage uses numeric attribute rows with accepted timestamps. Dictionary statistics are sample SD and development-only values for dated variables. Structural missing counts cover full grids including empty future columns and space-valued caches. Blank statistics indicate inapplicable or unsupported quantities. VERIFIED for field names means literal source semantics only. No claim of verified anonymous physics.

![Calendar coverage](reports/coverage.png)
![Missing slots](reports/missing.png)

## Findings and disposition
* 0.3 rows 3–10 ACP produced and 11–18 ACS consummed each have 568 entries. Rows 21–28 use IFERROR on monthly division through Dec 2024. Jan 2019 C11/C3 = 518845/163450 = 3.1743346589171, matching C21. This is one reconciliation only. No cumulative sum in the formula. Verify whether inputs are period totals with the owner. If daily data exist later, sum all matched acid including downtime before dividing by total production. An arithmetic mean of daily ratios changes weights. Preserve failures separately.
* 568 possible keys Jan 2019–Nov 2024 minus six zero-output months give 562 calculated outcomes. Two zero-output cases have nonzero acid. December formulas return spaces with missing inputs. Header extends to Feb 2028. There are 51 unbacked populated Cs cells in 2026 including merged client ranges. Their actual, planned or aggregate status is unknown. No allocation to individual clients. Keep outside evaluation. No outcome summaries for reserved periods.
* 0.2 has two empty yield cells and one development zero. Source looks point-scaled versus fractional simulator. Require documented conversion and shared production-term audit before use. No verified publication dates. A numeric match does not imply usable yield.
* 1.1–1.3 contain 6,000 records with 5,999 containing numeric attributes. No exact duplicate profile rows in any stream. Excess candidate keys 2, 13 and 3 require shipment and assay lineage. One repeated attribute vector in 1.2. Preserve repeats. 1.1 has 14 unload strings outside the strict parser and eight earlier calendar days. Some strings look recoverable, so parser failures are review flags. Monthly positive counts range 9–59, 3–68 and 5–77. Five 1.3 columns have 459–462 missing slots. Do not weight by assay counts by default.
* 2.1 and 2.2 have 482 and 562 ambiguous record dates plus seven unsupported strings each. No guessing locale or repairing. Native or unambiguous dates support 990 and 1,270 observations with 1 and 2 timestamp collisions. Monthly positive counts range 7–31 and 7–32. Rates reflect both source coverage and parsing. Column T of 2.2 lacks 1,416 values. Several adjacent columns lack 679 each. Inspect collection changes before any missingness treatment. Two inequality strings in P require detection-limit metadata. Development numeric diagnostics find no negatives, comma-decimal strings or purely numeric text under the implemented checks. No scale change can be identified confidently from annual summaries alone.
* 2.4 contains 7,074 monthly entries and 12 merged period entries in rows 127–128. No spreading across months. Rows 113–120 have identifiers but no measurements. Seventeen anonymous KPI series have only one distinct observed development value. Check constants, short series and derived fields with owners. 2.5 has 51 group entries and 11 objective entries. No anonymous KPI was designated Cs. No other worksheet formulas outside 0.1 and 0.3. Imported values could still be calculated upstream.
* The split manifest contains candidate keys only. Warmup 285, validation 48/47/46/48, reserved 88. Team history and initial schema inspection preclude claiming a pristine test. Training remains blocked. No empirical scores, effective sample-size inference, complete target replacement or model-ready dataset.
