import numpy as np
import pandas as pd

from day6.base import data
from final_features import CORE, engineer, evaluate


def test_transforms():
    x, _, _ = data("strict")
    f = engineer(x)
    np.testing.assert_allclose(f.net_proxy, x.proxy)
    np.testing.assert_allclose(f[CORE], x[list("ODS")])
    assert "Cs" not in f
    x.loc[x.index[0], ["O", "R"]] = 0
    row = engineer(x).iloc[0]
    assert row[["log_P", "net_proxy", "reactive_share", "Cd_per_P"]].isna().all()
    assert not np.isinf(row).any()


def test_prediction_uses_prior_outcomes_only():
    x, y, n = data("strict")
    a = evaluate(x.iloc[:13], y, n)
    y.iloc[12:] += 100
    x.iloc[13:] = 0
    b = evaluate(x.iloc[:14], y, n)
    pd.testing.assert_frame_equal(
        a[["group", "alpha", "prediction"]],
        b.iloc[::2][["group", "alpha", "prediction"]].reset_index(drop=True),
    )
