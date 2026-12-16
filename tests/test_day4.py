import numpy as np
import pandas as pd
import pytest

from audit_config import VerificationError
from day4.data import chemistry, coverage, development
from day4.features import mapping
from day4.forward import fit_path, matrix, preprocess, registry, select


def test_audit():
    assert coverage().strict_presence.all()
    m = mapping()
    assert m.loc["anon_F", "confidence_status"] == "PROVISIONAL"
    assert len(m) == 28 and m.loc["anon_L", "chemical_identifier"] == "E3"
    assert registry().model.is_unique


def test_nested_selection():
    scores = {k: {16: 1, 1: 0} for k in range(5)}
    scores[4][1] = 999
    assert select(scores, 2, [16, 1])[0] == 16
    assert select(scores, 3, [16, 1])[0] == 1
    assert select(scores, 4, [16, 1])[0] == 16


def test_scaling():
    a = np.array([[1, 1], [2, 2], [np.nan, np.nan], [3, 3], [4, 4], [5, 5]])
    x, _, stats = preprocess(a, [0, 0], ["a", "b"], np.ones(6))
    other, _, nextstats = preprocess(a, [1e6, np.nan], ["a", "b"], np.ones(6))
    assert stats == nextstats and stats["a"][0] == 3 and list(stats) == ["a"]
    np.testing.assert_allclose(x, other)
    np.testing.assert_allclose([x.mean(), x.std()], [0, 1], atol=1e-12)


@pytest.mark.parametrize("timing", ["L1-C1", "L2-C1", "L2-C2"])
def test_boundaries(timing):
    y, b = development()
    x = chemistry("strict")
    subset = [p for p in matrix() if p.group in ["E0", "H3", "H4"]]
    before = fit_path(y, x, timing, "strict", subset)
    pivot = pd.Period("2022-03")
    cut = pivot - int(timing[1])
    y.loc[cut + 1 :] += 123
    x.loc[pivot - int(timing[-1]) + 1 :] += 321
    after = fit_path(y, x, timing, "strict", subset)
    for d, e in zip(before, after, strict=True):
        pd.testing.assert_frame_equal(
            d[d.month <= str(pivot)], e[e.month <= str(pivot)]
        )
    f, log, _ = before
    assert log.groupby("model").size().eq(24).all()
    for row in log.itertuples():
        assert all(m <= row.label_cutoff for m in row.inner_dates.split())
    old = b[(b.policy == "strict") & (b.scenario == timing)].groupby("month").A1.first()
    np.testing.assert_allclose(
        f.query("model=='Fixed_E0'").prediction, old, rtol=0, atol=1e-12
    )
    with pytest.raises(VerificationError):
        fit_path(y, x, "retro-S0", "strict", subset)


def test_fitted_interface():
    from day4.service import BLOCKED, OUTSIDE, RAW, fitted, historical, predict

    y, _ = development()
    x = chemistry("strict")
    d = fitted(x, y, 0, 1, "supplied")
    assert d == fitted(x, y, 0, 1, "supplied")
    d["radius"] = {"Profile_core": 0.02, "B5": 0.05}
    spec = {
        "version": "test",
        "models": {"supplied": d, "L1-C1": {**d, "label_delay": 1}},
    }
    q = dict(
        zip(
            d["features"],
            np.average(d["support"], axis=0, weights=y.loc["2021":].count(axis=1)),
            strict=True,
        )
    )
    r = predict(q, basis=RAW, spec=spec)
    assert r["prediction"] == pytest.approx(y.loc["2021":].stack().mean(), abs=1e-12)
    assert predict(dict(reversed(list(q.items()))), basis=RAW, spec=spec) == r
    assert predict(q, basis="%", spec=spec)["support_status"] == BLOCKED
    assert predict({}, basis=RAW, spec=spec)["prediction"] is None
    assert predict(q, basis=RAW, intent="recipe", spec=spec)["prediction"] is None
    edge = dict(zip(d["features"], d["maximum"], strict=True))
    assert predict(edge, basis=RAW, spec=spec)["support_status"] == OUTSIDE
    assert (
        predict({**q, "p2o5_proxy": 1000}, basis=RAW, spec=spec)["support_status"]
        == OUTSIDE
    )
    h = {str(m): 2.0 for m in y.index}
    assert (
        historical(
            h, client="Client01_Axe01", origin="2024-01", scenario="L1-C1", spec=spec
        )["prediction"]
        == 2.0
    )
    with pytest.raises(VerificationError):
        historical(
            {**h, "2024-01": 9},
            client="Client01_Axe01",
            origin="2024-01",
            scenario="L1-C1",
            spec=spec,
        )


def test_constraints_and_costs():
    from dataclasses import replace

    from day4.requirements import Cost, Rule, costs, quality, readiness, target_bounds

    s = Rule(
        "x",
        "independent",
        2.0,
        3.0,
        "u",
        "b",
        "hard",
        "2000-01",
        "2000-12",
        "doc",
        "VERIFIED",
    )

    def check(p, r=s):
        return quality(p, [r], "x", "2000-01")

    assert check({})["status"] == "BLOCKED BY DATA"
    assert check({"independent": (2.5, "u", "b")})["status"] == "COMPLIANT"
    assert (
        check({"independent": (2.5, "ppm", "b")})["unknown"][0]["status"]
        == "UNSUPPORTED UNIT"
    )
    assert check({"independent": (1, "u", "b")})["violations"][0]["lower_margin"] == -1
    assert (
        check({"independent": (1, "u", "b")}, replace(s, hardness="soft"))["status"]
        == "SOFT DEVIATIONS"
    )
    assert (
        check({"independent": (2.5, "u", "b")}, replace(s, status="UNKNOWN"))["status"]
        == "BLOCKED BY DATA"
    )
    c = Cost("a", "source", 1.0, "k", "b", "x", "2000-01", "2000-12", "doc", "VERIFIED")
    for bad in [[], [c, c], [replace(c, currency="other")], [replace(c, amount=None)]]:
        with pytest.raises(ValueError):
            costs(bad, ["a"], ["source"], "x", "2000-01", "k", "b")
    for t in [
        {},
        {"mode": "target", "value": 0.1},
        {"mode": "interval", "minimum": 1, "maximum": 0},
        {"mode": "maximum", "maximum": np.nan},
    ]:
        with pytest.raises(ValueError):
            target_bounds(t)
    assert readiness({})["status"] == "BLOCKED BY DATA"


@pytest.mark.parametrize("scale,expected", [(0, 2.3), (1, 2.48)])
def test_synthetic_lp(scale, expected):
    from day4.inverse import FEASIBLE, enumerate_example, example, solve, verify

    data = example(0.6, scale)
    result = solve(data)
    assert result["status"] == FEASIBLE
    assert result["objective"] == pytest.approx(expected)
    assert enumerate_example(0.6, scale) == pytest.approx(expected)
    assert verify(data, result["shares"], expected)["valid"]
    assert not verify(data, result["shares"], expected + 0.1)["valid"]
    assert not verify(data, [0, 0, 0])["valid"]
    assert not verify(data, [1, 0, 0])["valid"]


def test_infeasibility():
    from day4.inverse import BLOCKED, FEASIBLE, INFEASIBLE, OUTSIDE, example, solve

    bad = solve(example(0.1))
    assert bad["status"] == INFEASIBLE and "response max" in bad["conflict"]
    assert solve(example(0.22))["status"] == FEASIBLE
    assert solve(example(0.22, 1))["reason"] == "uncertainty"
    data = example()
    data["rules"][0]["minimum"] = 0.75
    assert solve(data)["status"] == OUTSIDE
    for field in ["costs", "rules", "target", "uncertainty"]:
        data = example()
        del data[field]
        assert solve(data)["status"] == BLOCKED
    data = example()
    data["scope"] = "OCP"
    assert solve(data)["status"] == BLOCKED


def test_multiple_candidates_and_modes():
    from day4.inverse import example, solve, verify

    data = example()
    a, b = verify(data, [0.5, 0.2, 0.3]), verify(data, [0.4, 0.4, 0.2])
    assert a["forward"]["prediction"] == pytest.approx(b["forward"]["prediction"])
    assert a["objective"] < b["objective"]
    data["target"] = {"mode": "target", "value": 0.5, "tolerance": 0.02}
    assert solve(data)["objective"] == pytest.approx(2.54)
    data["target"] = {"mode": "interval", "minimum": 0.45, "maximum": 0.55}
    assert solve(data)["objective"] == pytest.approx(2.45)


def test_empirical_intervals_use_released_month_blocks():
    from day4.evaluate import intervals, radius

    calendar = pd.period_range("2022-01", periods=12, freq="M").astype(str)
    g = pd.DataFrame(
        {
            "month": calendar.repeat(2),
            "scenario": "L2-C1",
            "actual": np.arange(1, 25, dtype=float),
            "pred": 0.0,
        }
    )
    out = intervals(g, ["pred"], None)
    assert list(out.month) == ["2022-11", "2022-12"]
    assert list(out.radius) == [18, 20]
    assert list(out.calibration_months) == [9, 10]
    g.loc[g.month >= "2022-10", "actual"] *= 1000
    assert intervals(g, ["pred"], None).radius.iloc[0] == 18
    assert np.isnan(radius(np.arange(8)))


def test_equal_month_training_normalization():
    from day4.forward import estimate

    x = np.array([[0.0], [2.0], [1.0], [4.0]])
    y = np.array([2.0, 1.0, 2.0, 0.0])
    n = np.array([1, 4, 3, 2])
    for weights in [n, np.full(4, n.mean())]:
        u, v, _ = preprocess(x, [1.0], ["x"], weights)
        pred = estimate("Fixed", 16, u, v, y, weights)
        # Direct optimization over rows, with one total weight per month in the second case.
        z = u[:, 0].repeat(n)
        w = (weights / n).repeat(n)
        mean = np.average(y.repeat(n), weights=w)
        expected = mean + v[0] * np.sum(w * z * (y.repeat(n) - mean)) / (
            np.sum(w * z * z) + 16
        )
        assert w.sum() == pytest.approx(n.sum())
        assert pred["prediction"] == pytest.approx(expected)


def test_blind_data_path(monkeypatch):
    from day4 import data

    original = data.openpyxl.load_workbook

    def guarded(path, **kw):
        assert path.name == "dataset_02.xlsx"
        assert kw == {"read_only": True, "data_only": True}
        return original(path, **kw)

    monkeypatch.setattr(data.openpyxl, "load_workbook", guarded)
    y, bench = development()
    assert y.index.max() == pd.Period("2023-12") and bench.month.max() == "2023-12"
    counts = coverage()
    assert len(counts) == 33 and counts.publication.eq("UNVERIFIED").all()
    assert set(counts.columns).isdisjoint({"actual", "Cs", "response", "target"})
    with pytest.raises(VerificationError):
        fit_path(
            y.reindex(pd.period_range("2019-01", "2024-01", freq="M")),
            chemistry("strict"),
            "L1-C1",
            "strict",
        )


def test_prevent_synthetic_relaxation():
    from day4.inverse import BLOCKED, INFEASIBLE, example, solve

    data = example()
    data["available"] = [1, 0, 1]
    assert solve(data)["status"] == INFEASIBLE
    data = example()
    data["rules"][0]["hardness"] = "soft"
    assert solve(data)["status"] == BLOCKED
    data = example()
    data["uncertainty"]["measurement"][1] = -1
    assert solve(data)["status"] == BLOCKED
    data = example()
    data["capacity"] = 0.2
    assert solve(data)["status"] == INFEASIBLE


def test_frozen_model_hash(tmp_path, monkeypatch):
    from day4 import service

    saved = service.load_specification()
    assert not saved["approved_for_interventions"]
    assert saved["historical"] == "A1"
    assert all(d["cutoff"] < "2024-01" for d in saved["models"].values())
    file = tmp_path / "model.json"
    file.write_bytes(service.SPEC.read_bytes() + b" ")
    monkeypatch.setattr(service, "SPEC", file)
    with pytest.raises(VerificationError, match="unregistered"):
        service.load_specification()


def test_archived_keys_and_no_drop():
    from day4.service import SPEC

    pred = pd.read_csv(SPEC.parent / "forward_predictions.csv")
    assert len(pred) == 1134 and pred.month.max() == "2023-12"
    assert not pred.duplicated(["policy", "scenario", "month", "client"]).any()
    assert len(registry()) == 79
    assert pred[registry().model].notna().all().all()
    assert pred.groupby(["policy", "scenario"]).month.nunique().eq(24).all()
    for base, refit in [("A1", "Fixed_E0"), ("A3", "Fixed_E1")]:
        np.testing.assert_allclose(pred[base], pred[refit], atol=1e-12, rtol=0)
    stats = pd.read_csv(SPEC.parent / "forward_model_scores.csv")
    strict = stats.query(
        "policy=='strict' and weighting=='client_month' and model=='A1'"
    ).sort_values("scenario")
    np.testing.assert_allclose(
        strict.mae, [0.014569, 0.014649, 0.017514], atol=5e-7, rtol=0
    )


def test_frozen_forecast_vintage():
    from day4.service import RAW, load_specification, predict

    model = load_specification()["models"]["L2-C2"]
    profile = dict(zip(model["features"], model["support"][0], strict=True))
    kwargs = {"basis": RAW, "intent": "forecast", "scenario": "L2-C2"}
    assert predict(profile, source_month="2023-12", **kwargs)["prediction"] is None
    p = predict(profile, source_month="2023-11", **kwargs)
    assert p["uncertainty"][0] < p["prediction"] < p["uncertainty"][1]


def test_pinned_approval_is_separate():
    import json

    import day3_final
    from audit_config import HERE, digest

    # A development freeze never serves as a project lead authorization.
    pins = json.loads((HERE / "day4_freeze.json").read_text())
    assert pins["day3_freeze_sha256"] == digest(day3_final.FROZEN)
    assert not pins["reserved_authorization"]
    with pytest.raises(VerificationError):
        day3_final.authorize(pins, digest(day3_final.FROZEN))
