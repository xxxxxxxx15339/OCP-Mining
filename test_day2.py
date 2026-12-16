"""Mathematical examples and frozen-origin regression tests."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import kendalltau, spearmanr

import day2_models
from day2_analysis import matrix, paired
from day2_features import ALPHA, BETA, CAL, CORE, P, engineer, nonlinear, physics
from day2_models import align, context, evaluate, fit, prepare
from day2_validation import blocks, intervals, metrics, scores
from mapping_registry import registry
from run_day2 import run


def test_canonical_mapping():
    assert (
        Path(day2_models.__file__).resolve().parent == Path(__file__).resolve().parent
    )
    d = {r["canonical_name"]: r for r in registry({})}
    assert d["e15"]["evidence"] == "project lead"
    assert d["e1"]["excel_column"] == "O" and d["e4"]["excel_column"] == "D"
    assert d["s"]["physical_meaning"] == "free_sulfate"
    assert all(d[k]["eligibility_status"] == "blocked" for k in d)


def test_ratios():
    assert ALPHA == pytest.approx(1.699565)
    assert BETA == pytest.approx(49 / 48)
    z = physics(
        pd.DataFrame(
            [[2, 4, 1], [0, 1, 2], [-1, 1, 1], [np.nan, 1, 0], [np.inf, 1, 2]],
            columns=CORE,
        )
    )
    assert z.iloc[0, :5].to_list() == pytest.approx(
        [2, 0.5, 0.5, 0.25, 2 * ALPHA - BETA / 2]
    )
    assert z.iloc[1:, :5].isna().all().all()


@pytest.mark.parametrize(
    "v,u,sign",
    [
        ([2, 2, 2], [1, 2, 3], 0),
        ([1, 2, 3], [4, 4, 4], 0),
        ([1, 2, 3], [2, 1, 2], 0),
        ([1, 2, 3], [1, 2, 3], 1),
        ([1, 2, 3], [3, 2, 1], -1),
        ([0.01, 1, 100], [1, 3, 5], 1),
    ],
)
def test_taylor(v, u, sign):
    a = pd.DataFrame({CORE[0]: v, CORE[1]: np.array(u) / ALPHA, CORE[2]: 0})
    r = nonlinear(a)
    m = np.mean(v)
    cov = np.cov(v, u, ddof=0)[0, 1]
    assert r["F_cov"] == pytest.approx(-cov / m**2)
    assert r["F_var"] == pytest.approx(np.mean(u) * np.var(v) / m**3)
    assert np.sign(round(-r["F_cov"], 10)) == sign
    assert r["mean_ratio"] == pytest.approx(np.mean(np.array(u) / v))
    assert r["F_taylor"] + r["F_approximation_error"] == pytest.approx(r["mean_ratio"])
    if np.ptp(v) == 0:
        assert abs(r["aggregation_gap"]) < 1e-12
    if min(v) < 0.1:
        assert abs(r["F_approximation_error"]) > 1


def test_pair_support():
    a = pd.DataFrame(
        [[1, 4, 1], [0, 5, 1], [2, np.nan, 1], [1, 2, np.nan]], columns=CORE
    )
    r = nonlinear(a)
    assert r["pairs"] == 1 and "F_cov" not in r
    assert r["mean_ratio"] == pytest.approx(4 * ALPHA - BETA)
    assert nonlinear(a.iloc[1:]) == {"pairs": 0}


def test_calendar_gap_stats():
    a = pd.DataFrame(
        [[1, 2, 3], [3, 4, 5], [6, 7, 8]],
        columns=CORE,
        index=pd.to_datetime(["2021-01-01", "2021-01-02", "2021-03-01"]),
    )
    x, meta, count = engineer(a)
    assert set(meta.index) == set(x.columns)
    assert x.iloc[0][P] == 2 and x.iloc[0][P + "_variance"] == 2
    assert x.iloc[0][P + "_q10"] == pytest.approx(1.2)
    assert np.isnan(x.iloc[-1][P + "_sd"])
    assert count.iloc[1][P] == 0
    assert np.isnan(x.iloc[-1][P + "_lag1"])
    assert x.iloc[-1][P + "_lag2"] == 2
    assert np.isnan(align(x.dropna(subset=[P]), "retro-S2").loc["2021-03", P])


@pytest.mark.parametrize("method", ["pearson", "spearman", "kendall"])
def test_pairwise(method):
    a = pd.DataFrame({"x": [0, 1, 1, 2, 3], "y": [4, 3, 2, 1, np.nan], "z": 1})
    c, n = matrix(a, method)
    assert n.loc["x", "y"] == 4 and n.loc["x", "z"] == 5
    assert c.z.isna().all()
    x, y = a.x.values[:4], a.y.values[:4]
    expect = {
        "pearson": np.corrcoef(x, y)[0, 1],
        "spearman": spearmanr(x, y).statistic,
        "kendall": kendalltau(x, y).statistic,
    }
    assert c.loc["x", "y"] == pytest.approx(expect[method])
    if method != "kendall":
        assert paired(a.x.values, a.y.values, method == "spearman") == pytest.approx(
            expect[method]
        )


def test_context_isolation():
    a = pd.DataFrame({"x": [1, np.nan, 3, 4], "b": [10, 20, 30, 40]}, index=CAL[:4])
    h = context(a, 1)
    assert np.isnan(h["exact"].iloc[2, 0])
    assert h["age"].iloc[2, 0] == 2 and h["latest"].iloc[2, 0] == 1
    assert context(a, 2)["latest"].iloc[3, 1] == 20
    assert h["mean2"].iloc[3, 0] == 3


def test_preprocessing():
    a = np.arange(12, dtype=float)
    u = np.column_stack(
        [a, a**2, a + a**2, np.ones_like(a), a.copy(), np.full_like(a, np.nan)]
    )
    u[0, 4] = np.nan
    left = prepare(u, np.zeros((1, 6)), list("abcdef"))
    right = prepare(u, np.full((1, 6), 1e10), list("abcdef"))
    np.testing.assert_equal(left[0], right[0])
    assert left[2:] == right[2:]
    # The missing first entry breaks the duplicate after median imputation.
    assert left[2] == ["a", "b", "e"]
    assert left[3]["e"][0] == 6
    u[0, 4] = 0
    assert prepare(u, u[:1], list("abcdef"))[2] == ["a", "b"]
    assert left[3]["a"][0] == 5.5
    assert prepare(u[:, 3:4], u[:1, 3:4], ["x"])[2] == []


def test_irrelevant_lasso():
    x = np.array([[-1, -1], [1, -1], [-1, 1], [1, 1]], float)
    assert fit(x, x, x[:, 0], "Lasso")[1][1] == 0


@pytest.mark.parametrize(
    "scenario,l,c", [("L1-C1", 1, 1), ("L2-C1", 2, 1), ("L2-C2", 2, 2)]
)
def test_future_invariance(scenario, l, c):
    rng = np.random.default_rng(4)
    y = pd.DataFrame(rng.normal(size=(len(CAL), 2)), index=CAL, columns=["a", "b"])
    x = pd.DataFrame(rng.random((len(CAL), 3)), index=CAL, columns=CORE)
    m = pd.Period("2022-06")
    plans = ["E0", "E1", "D2", "D1", "W_core", "A1", "B6"]
    before = evaluate(y, x, scenario, plans)[0]
    assert align(x, scenario).loc[m, P] == x.loc[m - c, P]
    y.loc[m - l + 1 :] = 10000
    y.loc[pd.Period("2024-01")] = 9999
    x.loc[m - c + 1 :] = 1e6
    after = evaluate(y, x, scenario, plans)[0]
    pd.testing.assert_frame_equal(
        before.loc[before.month <= str(m), plans],
        after.loc[after.month <= str(m), plans],
    )
    assert after.month.max() < "2024-01"


def test_scores(tmp_path):
    y = np.array([0.0, 0.0, 2.0])
    p = np.array([1.0, 1.0, 0.0])
    m = np.array(["a", "a", "b"])
    r = metrics(y, p, m)
    assert r["mae"] == pytest.approx(4 / 3)
    assert r["bias"] == 0 and r["rmse"] == pytest.approx(np.sqrt(2))
    assert r["r2"] == pytest.approx(-1.25)
    assert metrics(y, p, m, True)["mae"] == 1.5
    assert np.isnan(metrics(y[:2], p[:2], m[:2])["r2"])
    a = pd.DataFrame(
        {
            "policy": "strict",
            "scenario": "L1-C1",
            "client": ["x", "y", "x"],
            "period": "a",
            "month": m,
            "actual": y,
            "E0": p,
            "E1": [0.5, 0, np.nan],
        }
    )
    rows = scores(a, tmp_path)
    q = rows[(rows.model == "E1") & (rows.dimension == "all")].iloc[0]
    assert q.rows == 2 and q.available == 2 and q.skill == 0.75 and q.gain == 0.75
    with pytest.raises(ValueError, match="duplicate"):
        scores(pd.concat([a, a]), tmp_path)


def test_intervals(tmp_path):
    m = CAL[-24:].astype(str)
    y = np.arange(24, dtype=float)
    a = pd.DataFrame(
        {
            "policy": "strict",
            "scenario": "L2-C1",
            "client": "x",
            "period": "p",
            "month": m,
            "actual": y,
            "B2": 0,
            "B5": 0,
            "E0": 0,
            "E1": 0,
            "E3": 0,
        }
    )
    intervals(a, tmp_path)
    tab = pd.read_csv(tmp_path / "prediction_uncertainty.csv")
    assert tab.iloc[0].upper == 5 and tab.iloc[0].month == m[7]
    np.testing.assert_equal(blocks(24, 4), blocks(24, 4))


def test_existing_destination_rejected(tmp_path):
    with pytest.raises(FileExistsError):
        run(tmp_path)


def test_full_numerical_run(tmp_path):
    out = tmp_path / "fresh"
    run(out, plots=False)
    p = pd.read_csv(out / "model_predictions.csv")
    assert not p.duplicated(["policy", "scenario", "month", "client"]).any()
    assert p.month.max() < "2024-01"
    a = p[(p.policy == "strict") & (p.scenario == "L1-C1")]
    assert abs(a.actual - a.B2).mean() == pytest.approx(0.015380, abs=5e-7)
    assert a.groupby("month").A1.nunique().max() == 1
    for policy in ["strict", "context"]:
        folder = out / policy
        for name in [
            "pearson_assay",
            "spearman_monthly",
            "kendall_monthly",
            "pearson_clients",
        ]:
            assert (
                pd.read_csv(folder / (name + ".csv")).shape
                == pd.read_csv(folder / (name + "_counts.csv")).shape
            )
        sh = pd.read_csv(folder / "L1-C1/placebo_results.csv")
        assert sh[(sh.block == 0) & (sh.model == "E1")].mae.item() == pytest.approx(
            abs(
                p[(p.policy == policy) & (p.scenario == "L1-C1")].eval("actual-E1")
            ).mean()
        )
