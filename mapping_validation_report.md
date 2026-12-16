# What the official mapping verifies

[Complete inventory](reports/day3/chemical_mapping_registry.csv) · [Axe01 dictionary with strict assay ranges](reports/day3/chemical_feature_dictionary.csv) · [Conflicts](reports/day3/mapping_conflicts.csv) · [Checks](reports/day3/chemical_quality.csv)

The new workbook has four visible two-column sheets with no header row. Each row pairs the literal measurement name in A with its element description in B. There are no defined names or cell comments clarifying preparation, scale, release or measurement protocol. All 76 pairs are transcribed. The registry distinguishes the verified official pair from confidence in the historical join. It retains the literal mapped unit separately from the unknown unit of a hashed historical field. Timestamps are assay record fields, never proof of availability.

| Mapping sheet | Rows | Candidate historical scope | Chemical columns |
|---|---:|---|---|
| Axe_01 | 28 | dataset_02, Sheet_02, shared | B–AC |
| Axe_02_client01 | 14 | dataset_01, Sheet_01 | E–R |
| Axe_02_Client02 | 14 | dataset_01, Sheet_02 | C–P |
| Axe_02_Client03 | 20 | dataset_01, Sheet_03 | C–V |

Header widths and ordering match after skipping the nonchemical keys. Client assignments follow sheet numbering and ordered signatures. The author did not include the hash strings in the mapping workbook. Twelve of the 28 proposed Axe01 fields have matching hashed headers at independently ordered positions in other scopes. The F header feature_43da2bf11a8c, for example, occupies the candidate CO₂ position in all four lists. This strongly corroborates the order. Only the earlier lead-confirmed O, D and S joins are marked VERIFIED. The others retain a question mark in figures. The same text in two lists gives no guarantee of comparable assay methods.

| Axe01 columns | Official sequence in corresponding rows |
|---|---|
| B–G | Al₂O₃ E6, As E16, CaO E4, Cd E2, CO₂ E8, Cr E17 |
| H–M | Density g/L without an E number, F⁻ E9, Fe₂O₃ E7, K₂O E12, MgO E3, Na₂O E13 |
| N–S | Ni E18, P₂O₅ E1, Pb E19, reactive silica E5, total silica E5, SO₄ E15 |
| T–X | sup 10, 125, 160, 250, 315 µm, respectively E20–E24 |
| Y–AC | sup 40, 400, 500, 80 µm, respectively E26–E29, then TS E30 |

E25 is absent. H says density only, with no confirmation of pulp or reactor medium. TS is unexpanded. E11 reads MO on the three Axe02 sheets only. Expanding MO to organic matter would require confirmation. Axe02 Client03 E20, E21 and E22 mean chloride, barium and strontium in ppm. Its SO₃ E14 is distinct from rock sulfate. Keep E5 qualifiers, Cd per kg P₂O₅, direct Cd ppm and CaO/P₂O₅ separate. No second axis supplies a training row.

## Scale test

The simulator's B3 and C3 values are 30.2 and 30. Its CaO/P₂O₅ ratios are 1.6722 and 1.5000. The grade sheet has eight checked C/D formulas on rows 3, 20, 37 and 54 dividing constants by 2.1852, producing 29.29–34.32. BT uses 27.46–29.29 directly and TBT lacks a minimum. The numerator cells contain no BPL label. This establishes a calculation for those eight cells alone.

| Strict assay check | Raw | Hypothesis P = O / 2.1852 |
|---|---:|---:|
| P mean, 777 assays | 55.9163 | 25.5886 |
| P range | 51.6256–59.1918 | 23.6251–27.0876 |
| Mean paired CaO/P, 775 assays | 0.7841 | 1.7134 |
| P plus CaO above 100, 775 assays | 316 | 0 |

Interpreting both raw numbers as mass percentages on a common oxide basis would already exceed 100 on 316 pairs. Conversion makes this check plausible and moves the ratio closer to examples. It puts every historical P value below the lowest supplied finite grade minimum. Lower grades, different material stages and anonymization could affect scales. No outcome fit resolves physical units.

[Stored ratio checks](reports/day3/stored_ratio_checks.csv) independently test the other sheets with ratio fields. For CaO/O and 100×Cd/O, each formula agrees to 1e−9 on 849, 778 and 497 strict development pairs in dataset_01 sheets 1 and 2 and dataset_02 sheet 1, respectively. Dataset_01 sheet 3 has zero strict development pairs. Using the converted denominator alone matches none. These are internal worksheet ratios on other sheets, not simulator outputs or direct ratio observations on the shared assay sheet. A common rescaling could preserve identities. Keep [raw and hypothetical series](reports/day3/strict_scale_hypotheses.csv) separate. The [conversion registry](reports/day3/unit_conversion_registry.csv) authorizes only raw values in forecasting.

## Particle sizes

[Complete-case checks](reports/day3/granulometry_checks.csv) in ascending threshold order find 317 of 320 strict and 420 of 423 contextual profiles nonincreasing. None are nondecreasing or have a sum at most 100. The sup notation and direction favor cumulative oversize. An individual partition or cumulative passing interpretation is inconsistent with those checks on the proposed scale. One strict 125 µm value reaches 624.96, and 54 of 769 strict TS values exceed 100. No silent correction or exclusion was made. Obtain the laboratory definition, denominator, wet or dry basis and a reconciled sieve series before deriving size fractions or quantiles.
