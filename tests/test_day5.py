import json

import numpy as np
import pandas as pd
import pytest

from audit_config import HERE, VerificationError, digest
from day4 import inverse
from day4.service import BLOCKED, OUTSIDE, RAW, SPEC
from day5 import domain, evaluation, models, service


def table(name):
    return pd.read_csv(service.OUT / (name + ".csv"))


def test_monthly_target_replays_exact_reference():
    x, y, n = models.inputs("strict")
    assert list(x.index) == list(y.index) == list(n.index) == list(models.DATES)
    assert (
        len(y) == 36
        and n.sum() == 285
        and n.value_counts().to_dict() == {8: 34, 6: 1, 7: 1}
    )
    prior = pd.read_csv(SPEC.parent / "profile_association.csv")
    current = table("supplied_profile_predictions").query(
        'policy=="strict" and model=="B2"'
    )
    assert len(current) == 24 and current.month.tolist() == prior.month.tolist()
    np.testing.assert_allclose(
        current.prediction, prior.Profile_core, rtol=0, atol=1e-12
    )
    np.testing.assert_allclose(current.actual, y.iloc[12:], rtol=0, atol=1e-12)
    np.testing.assert_allclose(current.actual, prior.actual, rtol=0, atol=1e-12)
    assert current.error.abs().mean() == pytest.approx(0.0105960999398557)


def test_validation_inputs_isolated_and_grouped():
    x, y, n = models.inputs("strict")
    plans = [
        p
        for p in models.matrix()
        if p.model
        in [
            "B0",
            "B1",
            "B2",
            "B4",
            "B5",
            "Ridge_RF",
            "Ridge_RL",
            "PCR_G9",
            "PLS_G7",
            "Bayes_G4",
            "Elastic_G9",
            "Correction_H3",
            "Curve",
        ]
    ]
    before = models.path("strict", x, y, n, plans)
    # Remove the label at and after the pivot from any possible agreement.
    k = 17
    cut = str(y.index[k])
    y.iloc[k:] += 0.013
    n.iloc[k:] = 2
    x.loc[x.index[k + 1] :, "anon_F"] += 10
    x.loc[x.index[k + 1] :, "anon_Q"] = np.nan
    after = models.path("strict", x, y, n, plans)
    for j in range(3):
        first, second = before[j], after[j]
        if j == 0:
            first = first.drop(columns=["actual", "error"])
            second = second.drop(columns=["actual", "error"])
        pd.testing.assert_frame_equal(
            first[first.month <= cut], second[second.month <= cut]
        )
    # A change to the current *profile* can change the point estimate but never the fitted state.
    x.loc[x.index[k], "p2o5_proxy"] += 2
    again = models.path("strict", x, y, n, plans)
    for j in (1, 2):
        pd.testing.assert_frame_equal(
            again[j].query("month==@cut"), after[j].query("month==@cut")
        )
    key = 'month==@cut and model=="B2"'
    assert (
        again[0].query(key).prediction.item() != after[0].query(key).prediction.item()
    )


def test_chronological_tuning_and_residual_history():
    log = table("supplied_profile_hyperparameters")
    assert len(log) == 87 * 24 * 2
    assert (log.train_end < log.month).all()
    assert log.train_months.between(12, 35).all()
    for k in ["inner_dates", "G9_dates"]:
        assert all(
            all(d < end for d in json.loads(z))
            for z, end in zip(log[k], log.month, strict=True)
        )
    t = log.query('model=="Correction_H3"')
    assert (t.train_months - t.fit_months == 6).all() and t.fit_months.min() == 6
    assert len(t) == 48 and not t.fallback.any()
    assert set(log.query('model=="PCR_G9" and policy=="strict"').G9_choice) == {
        "anon_E",
        "anon_R",
    }
    assert log.query(
        'model=="PCR_G9" and policy=="strict"'
    ).G9_choice.value_counts().to_dict() == {"anon_E": 15, "anon_R": 9}
    for _, g in log.groupby(["policy", "month"]):
        check = g.set_index("model")
        assert check.loc["B2", "weight_sum"] == pytest.approx(
            check.loc["Equal_G0", "weight_sum"]
        )


def test_residualization_is_training_only():
    a = np.random.default_rng(27).normal(size=(15, 4))
    a[:, 3] += 3 * a[:, 0]
    u, v, meta = models.residualize(a, np.ones(4))
    other, z, info = models.residualize(a, np.zeros(4))
    np.testing.assert_allclose(u, other)
    assert meta == info and v[-1] != z[-1]
    np.testing.assert_allclose(u[:, :3].T @ u[:, 3], 0, atol=1e-10)
    assert u[:, 3].std() == pytest.approx(1.0)
    assert u[:, 3].mean() == pytest.approx(0.0, abs=1e-12)


def test_no_reserved_calendar_or_off_grid_labels():
    x, y, n = models.inputs("strict")
    with pytest.raises(VerificationError):
        models.path(
            "strict", x, y.reindex(pd.period_range("2021-01", "2024-01", freq="M")), n
        )
    with pytest.raises(VerificationError):
        models.path("strict", x, y.iloc[::-1], n)


def test_predictors_only(monkeypatch):
    original = domain.openpyxl.load_workbook

    def guard(path, **kwargs):
        assert path.name == "dataset_02.xlsx"
        assert kwargs == {"data_only": True, "read_only": True}
        return original(path, **kwargs)

    monkeypatch.setattr(domain.openpyxl, "load_workbook", guard)
    d = domain.predictor_coverage()
    assert d.month.tolist() == list(
        pd.period_range("2024-01", "2024-11", freq="M").astype(str)
    )
    assert set(d.columns) == {
        "month",
        "core_present",
        "publication",
        *models.CORE,
        *models.PRIORITY,
    }
    assert d.core_present.all() and d.anon_E.gt(0).all()


def test_identical_keys_and_selection():
    pred = table("supplied_profile_predictions").query('policy=="strict"')
    assert len(pred) == 24 * 87 and not pred.duplicated(["model", "month"]).any()
    assert pred.month.max() == "2023-12"
    with pytest.raises(VerificationError):
        evaluation.paired(pred.iloc[:-1], models.registry().set_index("model"))
    scores = table("supplied_profile_model_scores")
    assert evaluation.decide(scores.sample(frac=1, random_state=0)) == ("B2", [])
    best = scores.query('policy=="strict"').nsmallest(1, "mae").iloc[0]
    assert best.model == "PCR_G9" and best.mae == pytest.approx(0.007484738633592114)
    assert best.low_4_vs_core > 0 and best.low_4_vs_mean < 0
    # A passing case should be promoted, independently of score file order.
    scores.loc[
        (scores.model == "PCR_G9") & (scores.policy == "strict"), "low_4_vs_mean"
    ] = 0.0001
    assert evaluation.decide(scores.sample(frac=1, random_state=17)) == (
        "PCR_G9",
        ["PCR_G9"],
    )


def test_only_completed_earlier_errors_calibrate():
    p = (
        table("supplied_profile_predictions")
        .query('policy=="strict" and model=="B2"')
        .copy()
    )
    u, _ = evaluation.intervals(p)
    assert u.query('available and method=="empirical"').shape[0] == 15
    assert u.query('available and method=="paired_month_max"').shape[0] == 6
    p.loc[p.month >= "2023-07", "error"] = 500.0
    later, _ = evaluation.intervals(p)
    for method, end in [("empirical", "2023-07"), ("paired_month_max", "2023-08")]:
        key = "method==@method and month<=@end"
        np.testing.assert_allclose(
            u.query(key).width, later.query(key).width, equal_nan=True
        )


def test_domain_keeps_rejections_and_missingness():
    d = table("prediction_domain_analysis").query('policy=="strict"')
    assert (d.accepted + d.rejected).eq(24).all()
    r = d.query('model=="B2"').set_index("rule")
    assert list(
        r.loc[["complete", "marginal", "near", "hull", "full"], "accepted"]
    ) == [24, 20, 22, 12, 12]
    assert r.mae_all.nunique() == 1
    leader = d.query('model=="PCR_G9" and rule=="full"').iloc[0]
    assert leader.missing_inputs == 1 and leader.accepted == 6
    common = (
        table("paired_support").query('policy=="strict" and stratum=="common"').iloc[0]
    )
    assert common.n == 6 and common.gain < 0


@pytest.mark.parametrize("key", ["B2", "PCR_G9"])
def test_model_api(key):
    spec = service.load_model()
    assert not spec["reserved_authorization"] and not spec["approved_for_interventions"]
    model = spec["models"][key]
    q = dict(zip(model["features"], model["support"][0], strict=True))

    def predict(a, unit=RAW):
        return service.predict(a, basis=unit, model=key)

    result = predict(q)
    assert result["prediction"] == pytest.approx(
        model["intercept"] + np.dot(model["beta"], list(q.values()))
    )
    assert predict(dict(reversed(list(q.items())))) == result
    assert result["uncertainty"][0] < result["prediction"] < result["uncertainty"][1]
    assert not result["eligible_for_ranking"]
    assert predict(q, "percent")["support_status"] == BLOCKED
    assert predict({**q, "cao_proxy": float("nan")})["prediction"] is None
    assert predict({**q, "cao_proxy": 100})["support_status"] == OUTSIDE
    assert (
        service.predict(q, basis=RAW, model=key, intent="recipe")["prediction"] is None
    )
    q.pop(model["features"][-1])
    assert predict(q)["prediction"] is None


def test_separate_freeze_guard(monkeypatch, tmp_path):
    import day3_final

    pin = json.loads(service.PIN.read_text())
    assert not pin["reserved_authorization"]
    with pytest.raises(VerificationError):
        day3_final.authorize(pin, digest(day3_final.FROZEN))
    (tmp_path / service.MODEL).write_text("{}")
    monkeypatch.setattr(service, "OUT", tmp_path)
    with pytest.raises(VerificationError):
        service.load_model()
    assert (
        digest(HERE / "day4_freeze.json")
        == "0a06c97100511695fcbb0a80be037ccff12a43abb4d94bddce2e63f65fa76b74"
    )


def test_no_industrial_response_even_with_flags():
    model = service.load_model()["models"]["B2"]
    profile = {
        k: (v, "raw", RAW)
        for k, v in zip(model["features"], model["support"][0], strict=True)
    }
    result = service.review(
        profile,
        basis=RAW,
        client="demo",
        period="2023-01",
        rules=[],
        records=[],
        routes=["x"],
        components=["source"],
        currency="UNKNOWN",
        quantity_basis="UNKNOWN",
        target={"mode": "unknown"},
        evidence={},
    )
    assert result["forward"]["prediction"] is not None
    assert (
        result["quality"]["status"]
        == result["cost_status"]
        == result["status"]
        == BLOCKED
    )
    assert result["objective"] is None and not result["eligible_for_ranking"]
    assert "intervention_validation" in result["missing"]


def test_independent_artificial_integration():
    case = inverse.example(scale=1)
    result = service.synthetic_review(case)
    assert result["checked_again"] and result["objective"] == pytest.approx(2.48)
    assert service.synthetic_review(inverse.example(0.22, 1))["reason"] == "uncertainty"
    assert (
        service.synthetic_review({**case, "scope": "industrial"})["status"] == BLOCKED
    )
