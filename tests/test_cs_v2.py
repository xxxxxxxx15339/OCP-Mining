import numpy as np
import pandas as pd
import pytest

from day7.assay import NAMES, engineer, evaluate, path, summarize


def sample():
    rng = np.random.default_rng(56)
    x = pd.DataFrame(
        rng.uniform(0.9, 1.1, (20, 7)) * [30, 50, 0.3, 0.8, 0.4, 6, 2],
        columns=list(NAMES.values()),
    )
    return engineer(x), rng.normal(3.16, 0.01, 20), np.full(20, 8)


def test_chronology_and_selection():
    frame, y, n = sample()
    original, _ = evaluate(frame, y, n)
    y[13:] += 0.2
    frame.iloc[14:] *= 1.1
    changed, _ = evaluate(frame.iloc[:15], y[:15], n[:15])
    cols = ["month", "model", "choice", "prediction"]
    pd.testing.assert_frame_equal(
        original.loc[original.month.isin(["12", "13"]), cols],
        changed.loc[changed.month.isin(["12", "13"]), cols],
    )
    df, scores, _ = summarize(original)
    assert df.groupby("model").extreme.sum().eq(6).all()
    for row in df[df.model == "V2"].itertuples():
        assert (
            row.prediction
            == df[(df.month == row.month) & (df.model == row.choice)].prediction.item()
        )
    assert np.isfinite(scores.to_numpy()).all()


def test_chemistry_and_scale():
    x, y, n = sample()
    assert x.MER.iloc[0] == pytest.approx(
        (x.MgO + x.Fe2O3 + x.Al2O3).iloc[0] / x.P2O5.iloc[0]
    )
    scaled = x.copy()
    scaled["ratio"] *= 2
    scaled["MgO"] *= 0.75
    assert path(x, y[:-1], n[:-1], "V1") == pytest.approx(
        path(scaled, y[:-1], n[:-1], "V1")
    )
    assert path(x, y[:-1], n[:-1], "Physics")[0] == x.physics.iloc[-1]
