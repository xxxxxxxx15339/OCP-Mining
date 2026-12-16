import numpy as np
import pandas as pd
import pytest

from day2_features import CORE, physics
from day6.base import data, dates, guard, legacy, plans, raw
from day6.diagnostics import ols
from day6.fit import choose, replay, run
from day6.score import metrics, validate


@pytest.fixture(scope="module")
def first():
    a, y, n = data("strict")
    return run(a, y, n, False, 12)[0]


def test_future_and_policy_isolation(first):
    a, y, n = data("strict")
    context = data("context")[0]
    assert not context.equals(a)
    context.iloc[:] = 0
    y.iloc[12:] += 5
    a.iloc[13:] = 0
    again = run(a, y, n, False, 12)[0]
    for r, t in zip(first, again, strict=True):
        assert (
            r["prediction"] == t["prediction"]
            and r["preprocessing"] == t["preprocessing"]
        )
        assert max(r["training"]) < r["month"] and all(
            x < r["month"] for x in r["common"]
        )


def test_preprocessing(first):
    a, y, n = data("strict")
    a.loc[a.index[12], "D"] = 10000
    a["D/O"] = a.D / a.O
    a["proxy"] = 98 / 56 * 0.991 * 0.98 * a["D/O"] - 98 / 96 * a["S/O"]
    again = run(a, y, n, False, 12)[0]
    assert again[0]["preprocessing"] == first[0]["preprocessing"]
    assert again[0]["prediction"] != first[0]["prediction"]


def test_grouped_calendar():
    a, y, n = data("strict")
    assert n.sum() == 285 and len(y) == 36
    with pytest.raises(AssertionError):
        run(pd.concat([a, a]), y, n, False, 12)


def test_missing_and_zero():
    a, _, _ = data("strict")
    a.loc[a.index[12], "Q"] = np.nan
    assert guard(a, 12, raw["C"])["status"] == "rejected"
    frame = pd.DataFrame([[0, 2, 3]], columns=CORE)
    assert np.isnan(physics(frame).A_proxy.iloc[0])


def test_rank_and_empty():
    a, _, _ = data("strict")
    assert guard(a, 10, raw["E"])["status"] == "indeterminate"
    a["S"] = a.D
    assert guard(a, 15, "ODS")["reason"] == "rank"
    assert np.isnan(metrics(np.array([]), np.array([]))["mae"])
    assert "coefficients" not in ols(np.ones((4, 3)), np.arange(4))
    assert "se" not in ols(np.eye(4)[:, :3], np.arange(4))


def test_zero_acceptances():
    a, _, _ = data("strict")
    assert all(guard(a, i, raw["C"])["status"] == "rejected" for i in range(12, 36))


def test_missing_prediction():
    df = (
        pd.MultiIndex.from_product(
            [["strict", "context"], legacy + list(plans), dates[12:]],
            names=["policy", "model", "month"],
        )
        .to_frame(index=False)
        .assign(actual=1.0, prediction=1.0)
    )
    validate(df)
    with pytest.raises(AssertionError):
        validate(df.iloc[:-1])
    df.loc[0, "prediction"] = np.nan
    with pytest.raises(AssertionError):
        validate(df)


def test_fallback(first):
    by_name = {r["model"]: r for r in first}
    r = by_name["Adaptive"]
    assert (
        r["fallback"]
        and r["required"] == "ODS"
        and r["prediction"] == by_name["Ridge_A"]["prediction"]
    )


def test_ties():
    hist = {i: {"C": 1, "B": 1} for i in range(4)}
    hist[4] = {"C": 0}
    key, common, _ = choose(hist, ["B", "C"])
    assert key == "B" and common == list(range(4))


def test_equations(first):
    a = data("strict")[0]
    for r in first:
        assert abs(replay(r, a.iloc[12]) - r["prediction"]) < 1e-12
