# Reference calculation • Data_to_Complete_hackathon.xlsx
Cs ACS SIMULATOR, A1:C10. Exact expressions from formula mode, with their number formats in [formula_inventory.csv](formula_inventory.csv).

~~~text
B10 =(98/56*0.991*0.98*B2/B3-98/96*B4/B3+1/B8/B7*B6*98/96)/B9
C10 =(98/56*0.991*0.98*C2/C3-98/96*C4/C3+1/C8/C7*C6*98/96)/C9
C6  =IF(C5<0.6,32,IF(C5<=0.8,35,38))
~~~

Rows 2, 3, 4 and 5 are Element 4, 1, 15 and 3 on worksheet scales. Element identities, physical bases and units remain unknown. Row 6 is free sulfate S, row 7 density d in g/L, row 8 unnamed k and row 9 recovery η. Row 10 is Performance_client in the Cs simulator. The link to historical KPI units remains provisional.

$$
α=(98/56)(0.991)(0.98)=1.699565,\quad β=98/96=49/48.
$$
$$
A=(αE_4-βE_{15})/E_1,\qquad B=βS/(dk),\qquad g=(A+B)/η.
$$

Distributing the common denominator and commuting the factors in 1/k/d × S × 98/96 recovers the source. No algebraic discrepancy. The decomposition is numerical and makes no independence claim. Both ratios and both adjustment factors are fixed literals. Physical provenance and whether 0.991 or 0.98 were estimated are undocumented. The workbook displays k as 25% in both columns and stores 0.25. It is an editable input with no evidence of historical constancy. Stored yields are 0.925 and 0.94, already fractions. Pass points only explicitly. Density is 1270 in both examples. Contractuelle takes B6 directly (32) and ignores B5. Case 1 returns 32 below 0.6, 35 throughout [0.6,0.8], then 38. No other correction, ROUND, circular dependency, external source, named input, error trap or hidden intermediate occurs. Output format 0.000 only affects display.

Mathematically nonzero denominators suffice. The API additionally requires positive E1, d, k and η and finite real inputs as a conservative guard. No further industrial bounds are certified. All inputs must use worksheet scales. Dimensionless A requires compatible elemental bases, B requires S and dk to have compatible units for a dimensionless sum. This cannot be certified. Never pass anonymous columns as these inputs without a verified mapping.

For independent changes the derivatives in order E4, E15, E1, S and η are α/(ηE1), −β/(ηE1), −A/(ηE1), β/(ηdk) and −g/η. Central differences use h = 1e−5 times absolute input to balance cancellation and second-order error, relative tolerance 1e−7 plus absolute 1e−9 near zero. Linked E3 has zero slope inside each branch and jumps at the boundaries. Use branch checks there. These partials do not measure causal effects.

## Input contract clarification
The public simulator and derivative entry points require unit explicitly. The conventional bounded recovery contract accepts finite fractions in (0,1] and percentage points in (0,100]. The shared interval (0,1] is ambiguous for point inputs and is rejected in this ingestion path pending documented source evidence. This is a scale guard, not an industrial minimum. Explicit fractions including small positive fractions remain supported. A whole mixed vector fails on any invalid element. Internal η is always fractional. Derivatives are with respect to canonical coordinates, including η as a fraction. The workbook expression and numerical order for valid inputs are unchanged.

B9 and C9 have 0.0% formatting. The stored values display as 92.5% and 94.0%. A second division by 100 would be incorrect. The recovery grid uses general or numeric formatting and contains entries such as E3 = 92.29660940331512. A point-scale interpretation is plausible but unverified. There is no formula lineage in that sheet to rule out shared production terms. No historical value is admitted as verified η.
