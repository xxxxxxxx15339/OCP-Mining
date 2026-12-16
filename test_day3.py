"""Day 3 regression contracts on immutable, development-only snapshots."""

import numpy as np
import openpyxl
import pandas as pd
import pytest

from audit_config import HERE, VerificationError, digest
from day2_features import CORE, P
from day2_models import prepare
from day3_analysis import CARB, MG, extend
from day3_final import SPEC, authorize, locked_predictions
from day3_mapping import D1, D2, divide, registry, stored_ratios, validate_registry
from day3_materials import GATES, inventory, mix, require_recipe, sensitivity
from day3_models import TIMING, forecast, paired, screen, weights
from development_book import development_book


def test_archives():
    day1 = HERE / "day1-f4f91aa50068453eb3ff92f43ca66711/baseline_scores.csv"
    assert (
        digest(day1)
        == "75c67a35889c975b2bc14365e3016410ee13238391bf1504e0fbf1d8b60142c6"
    )
    ref = pd.read_csv(day1).query(
        "information=='L1' and dimension=='pooled' and model=='M1'"
    )
    assert ref.mae.item() == pytest.approx(0.015379904385370926)
    day2 = HERE / "day2-d6f10e0cf6bd432bb1508d709f613059/model_predictions.csv"
    assert (
        digest(day2)
        == "38151a1a9383bd3f358aec8a8984dd55ccc3f80cf301a0a4427b2a89eacf7dd4"
    )
    data = pd.read_csv(day2).query("policy=='strict'")
    for scenario, expected in zip(
        ["L1-C1", "L2-C1", "L2-C2"],
        [
            [0.015380, 0.014536, 0.014569, 0.014832, 0.015912],
            [0.018120, 0.017549, 0.014649, 0.015796, 0.016726],
            [0.018120, 0.017549, 0.017514, 0.018793, 0.015329],
        ],
        strict=True,
    ):
        g = data[data.scenario == scenario]
        assert len(g) == 189 and g.month.nunique() == 24
        np.testing.assert_allclose(
            g[["B2", "B5", "A1", "E3", "T"]].sub(g.actual, axis=0).abs().mean(),
            expected,
            atol=5e-7,
            rtol=0,
        )


def test_blinding():
    w = openpyxl.load_workbook(development_book(), data_only=True)
    s = w["Hist Cs_"]
    assert s["BK2"].value.year == 2024
    for row in s.iter_rows(min_col=63, max_col=74, min_row=3, max_row=28):
        for c in row:
            assert c.value in (None, "WITHHELD")


@pytest.fixture(scope="module")
def development():
    y = pd.read_csv(D1 / "monthly_panel.csv").pivot(
        index="month", columns="client", values="actual"
    )
    y.index = pd.PeriodIndex(y.index, freq="M")
    x = pd.read_csv(D2 / "strict/cutoff_features.csv", index_col=0)
    x.index = pd.PeriodIndex(x.index, freq="M")
    return y, x


def test_mapping(tmp_path):
    reg = registry(tmp_path)
    assert reg.loc[CORE, "source_column"].tolist() == ["O", "D", "S"]
    assert reg.loc[CARB, "canonical_name"] == "CO2"
    assert reg.loc[CARB, "chemical_identifier"] == "E8"
    assert reg.loc[CARB, "confidence_status"] == "PROVISIONAL"
    assert reg.loc[MG, "chemical_identifier"] == "E3"
    data = pd.read_csv(tmp_path / "chemical_mapping_registry.csv")
    assert len(data) == 76
    assert set(data.query("chemical_identifier=='E11'").axis) == {"Axe02"}
    assert set(data.query("chemical_identifier=='E20'").canonical_name) == {
        "sup_10",
        "Cl",
    }
    assert set(reg[reg.chemical_identifier == "E5"].canonical_name) == {
        "Si_total",
        "Si_reactive",
    }
    changed = data.copy()
    changed.loc[0, "chemical_identifier"] = "E1"
    with pytest.raises(VerificationError, match="duplicate chemical identifier"):
        validate_registry(changed)
    with pytest.raises(VerificationError):
        validate_registry(pd.concat([data, data.iloc[:1]]))


def test_denominator_and_scale(development):
    np.testing.assert_allclose(
        divide(pd.Series([4] * 5), pd.Series([2, 0, -1, np.nan, np.inf])),
        [2, np.nan, np.nan, np.nan, np.nan],
    )
    x = development[1]
    z = extend(x)
    assert z[P].equals(x[P])
    np.testing.assert_allclose(z[CARB + "_over_raw_P"], x[CARB] / x[P])
    r = stored_ratios()
    assert r.loc[r.denominator == "raw", "within_1e-9"].sum() == 2 * (849 + 778 + 497)
    assert r.loc[r.denominator != "raw", "within_1e-9"].sum() == 0


def test_grade_inventory(tmp_path):
    g = inventory(tmp_path)
    assert g.minimum.isna().sum() == 1
    assert g[g.minimum.isna()].source_cells.item() == "C88:D88"
    assert g.iloc[0].minimum == pytest.approx(73 / 2.1852)
    assert g.iloc[0].min_formula == "=73/2.1852"
    assert g[g.source_cells == "C34:D34"].minimum.item() == 0.09
    p = pd.read_csv(tmp_path / "washing_plant_transformations.csv")
    assert len(p) == 306 and p[p.LS_cell == "F5"].LS.item() == 0
    assert p.LS_missing.sum() == 0 and not p.production_eligible.any()


def test_material_gates():
    with pytest.raises(ValueError):
        sensitivity(0.5, 0.1, "+")
    with pytest.raises(ValueError):
        sensitivity(0.5, 0.1, "+", hypothesis="relative", production=True)
    assert sensitivity(0.5, 0.1, "+", hypothesis="relative") == pytest.approx(0.55)
    assert sensitivity(0.5, 0.1, "+", hypothesis="additive") == pytest.approx(0.6)
    with pytest.raises(ValueError):
        mix([0.1, 0.5], [1, 3])
    assert mix(
        [0.1, 0.5], [1, 3], common_basis=True, verified_masses=True
    ) == pytest.approx(0.4)
    for w in ([0, 0], [-1, 2], [1, np.nan], [1]):
        with pytest.raises(ValueError):
            mix([0.1, 0.5], w, common_basis=True, verified_masses=True)
    for missing in GATES:
        with pytest.raises(ValueError):
            require_recipe({gate: True for gate in GATES if gate != missing})


def test_screen_isolation_and_priority():
    days = np.arange(8)
    data = np.column_stack([days, days**2, days, np.full(8, np.nan)])
    cols = [MG, "anon_Z", CARB, "missing"]
    x1, _, s1 = screen(data, np.zeros((1, 4)), cols, days, weights(days, "month"))
    x2, _, s2 = screen(
        data[:, ::-1], np.full((1, 4), 1e15), cols[::-1], days, weights(days, "month")
    )
    assert s1 == s2 and list(s1) == [CARB, "anon_Z"]
    np.testing.assert_array_equal(x1, x2)
    for idx in [slice(None), slice(None, None, -1)]:
        assert prepare(data[:, idx], data[:1, idx], cols[idx], True)[2] == [
            CARB,
            "anon_Z",
        ]


def test_weight_normalization_and_paired_gain():
    m = np.array([0, 0, 0, 1])
    w = weights(m, "month")
    assert w.sum() == pytest.approx(4) and w[:3].sum() == pytest.approx(w[-1])
    assert paired(m, [1, 1, 1, -1], True)["gain"] == 0
    assert paired(m, [1, 1, 1, -1], False)["gain"] == 0.5


@pytest.mark.parametrize("scenario", TIMING)
def test_timing(development, scenario):
    y, x = development
    lag, c = int(scenario[1]), int(scenario[-1])
    before, folds = forecast(y, x, scenario)
    now = pd.Period("2022-06")
    late = y.copy()
    late.loc[now - lag + 1 :] += 1e3
    changed = x.copy()
    changed.loc[now - c + 1 :, CARB] += 1e4
    after, newfolds = forecast(late, changed, scenario)

    def early(d):
        return d[d.month <= str(now)].drop(columns="actual", errors="ignore")

    pd.testing.assert_frame_equal(early(before), early(after))
    pd.testing.assert_frame_equal(early(folds), early(newfolds))
    np.testing.assert_allclose(before.M4_shared, before.M4_month, atol=1e-12, rtol=0)
    assert len(before) == 189 and before.groupby("month").F7_pooled.nunique().max() == 1
    assert (
        pd.PeriodIndex(folds.month, freq="M") - c
        == pd.PeriodIndex(folds.source_month, freq="M")
    ).all()
    assert (
        pd.PeriodIndex(folds.month, freq="M") - lag
        == pd.PeriodIndex(folds.cutoff, freq="M")
    ).all()
    with pytest.raises(VerificationError):
        forecast(y, x, "retro-S0")


@pytest.mark.parametrize("scenario", TIMING)
def test_locked_development_replay(development, scenario):
    test = locked_predictions(*development, scenario, "2022-01")
    orig = pd.read_csv(D2 / "model_predictions.csv")
    ref = orig[(orig.scenario == scenario) & (orig.policy == "strict")]
    assert list(test.month) == list(ref.month)
    np.testing.assert_allclose(
        test[SPEC["models"]], ref[SPEC["models"]], atol=1e-12, rtol=0
    )


@pytest.mark.parametrize(
    "request_data",
    [
        {},
        {"decision": "approve"},
        {"decision": SPEC["action"], "freeze_sha256": "wrong", "role": "project lead"},
    ],
)
def test_approval_blocked(request_data):
    with pytest.raises(VerificationError):
        authorize(request_data, "frozen")
