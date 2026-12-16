# Mining and washing evidence

[Grade inventory](reports/day3/mining_grades.csv) · [Plant inventory](reports/day3/washing_plant_transformations.csv) · [Quality flags](reports/day3/material_data_quality.csv) · [Eligibility](reports/day3/mixing_eligibility.csv)

Classeur6 contains one visible Feuil1. Column A uses six merged blocks, B names the 17 measurements per grade, C and D are Min and Max, E is Evolution, and F:G, H:I and J:K refer to Laverie BA, Laverie Daoui and Laverie MEA. The two columns per plant read LS and LF. No comments, defined names, nominal column, grade identifier beyond the grade text, operating mode definition or documented feed validity envelope were found.

| Grade | Rows | P₂O₅ bounds in sheet scale | Ni ppm |
|---|---|---|---|
| THT | 3–19 | 33.407–34.322 | 30–45 |
| HTN - HTM | 20–36 | 31.576–33.407 | 0.09–0.25 |
| MT | 37–53 | 30.661–31.576 | 35–40 |
| BTR | 54–70 | 29.288–30.661 | 25–45 |
| BT | 71–87 | 27.46–29.29 | 25–50 |
| TBT | 88–104 | unavailable–27.46 | 25–70 |

Use the inventory for exact values. HTN - HTM is one merged grade. Its C34:D34 Ni maximum is 100 times smaller than the smallest other minimum. Its neighboring Pb entry is 30–45 and F⁻ has equal bounds of 3. Review the source rows and scale with the data owner. No transposition, factor or replacement is established. C88 is blank. P₂O₅ and MgO labels omit a unit across all six blocks. Basis is unknown everywhere.

There are 306 grade-variable-plant pairs and 612 coefficients, with 41 literal LS zeros and no blank coefficients. All 18 P₂O₅ pairs use decimal formatting. The other 288 pairs use percentage display. LS never exceeds LF on the supplied magnitudes. That pattern is compatible with two ordered settings or magnitude limits. For decreasing variables, ordering magnitudes reverses the order of the transformed levels. The sheet supplies no paired inlet and outlet examples to identify either interpretation.

The sensitivity interface requires an explicit additive or relative hypothesis. For a dimensionless synthetic input 0.5 and positive k of 0.1, the results are 0.6 and 0.55. Percentage points would require confirming the scale and whether to change k by a factor of 100. A direct ratio, bound or mode would require a separate definition. No production path is enabled. Presence of a coefficient indicates a tabulated combination, without evidence of physical routing.

No linked feed or recovered masses, yields, moisture reconciliation, client allocations or component mass balance are available for these grade and plant combinations. The separate Axe02 H₂O labels and historical industrial yield series cannot provide a washing recovery. The mixing function requires explicit verified common basis and recovered mass evidence, and checks finite matched arrays and positive total mass. It implements a synthetic weighted average only. Concentration changes alone cannot supply those weights.
