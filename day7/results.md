# Cs V2 evaluation

Keep the app unchanged. The adaptive model tracked more variation but its small average gain over the five-input estimator reversed under the alternate date policy. The strongest average result in this experiment came from the three-input reference. The fixed sulfate ratio model is worth independent testing if rock sulfate measurements become available to the estimator.

| Monthly estimator | Strict MAE | Strict RMSE | Strict extreme MAE | Strict spread | Context MAE | Context extreme MAE |
|---|---:|---:|---:|---:|---:|---:|
| App V1 | .009577 | .011826 | .019482 | .260 | .009547 | .019351 |
| Adaptive V2 | .009237 | .011159 | .015124 | .585 | .009876 | .016674 |
| Compact Ridge | .007769 | .009580 | .015639 | .349 | .008088 | .016626 |
| Sulfate ratios | .008052 | .009959 | .014809 | .439 | .008399 | .015927 |
| Fixed physics plus fitted residual | .012665 | .016512 | .021712 | 1.205 | .012390 | .022344 |

The two date policies describe the same study period. Each row covers 24 expanding-window predictions of monthly average Cs. Extreme MAE uses six months per policy with the largest departures from prior averages. The two 2021 extremes seen in the interface were part of the initial training year. This evaluation cannot establish performance at those endpoints. Spread is the ratio of predicted to recorded standard deviations. Higher spread alone can reflect noise.

V2 beat V1 in 11 of 24 strict months. Removing one influential month reversed the average gain. Strict correlation stayed near 0.47, while calibration slope moved from 1.80 to 0.80. The broader Ridge grid made no improvement. Its strict monthly choices were 4096 on 21 occasions and 1024 on three. Weakening regularization alone had no support from this tuning procedure.

During strict evaluation V2 used sulfate ratios 13 times, PCR seven times, quadratic twice and two other methods once each. After all 36 months it selected Ridge on CaO/P₂O₅, SO₄/P₂O₅ and CO₂/P₂O₅. The fixed sulfate row evaluates that family retrospectively. Its selection used development results, so independent confirmation remains necessary. Compact uses P₂O₅, CaO and rock SO₄. Neither sulfate model can be substituted directly into the five-field app.

## Local use

Follow [the protocol](protocol.md) to regenerate the local files. The lookup is required for generation. Each policy has a scores table, predictions with monthly choices, paired comparisons, recovered profiles and the final selection. Keep those files private. The research helper below refits the strict selection locally using the saved training profiles. A new sample must supply the same seven physical percentage fields and lie within individual historical ranges. These checks cannot establish joint feasibility or authorize a delivery.

```python
import pandas as pd
from day7.assay import OUT, predict
profiles = pd.read_csv(OUT / "strict_profiles.csv", index_col=0)
example = predict(profiles.iloc[0])  # in-sample smoke test only
```

Run `python -m pytest -q tests/test_cs_v2.py tests/test_final_features.py`. The build separately checks both compact prediction series, strict V1 MAE, recovered target means and client counts. The 2024 outcomes remain reserved.
