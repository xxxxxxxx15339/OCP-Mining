"""Synthetic tests only."""

import numpy as np
import pytest
from simulator import ALPHA, BETA, sensitivities, simulate, sulfate_rule

P = {"e1": 2, "e4": 4, "e15": 1, "s": 1, "d": 2, "k": 1, "eta": 0.8, "scenario": "B"}


def test_reference():
    assert ALPHA == pytest.approx(1.699565)
    assert BETA == pytest.approx(49 / 48)
    assert simulate(**P).cs == pytest.approx(4.2489125)


@pytest.mark.parametrize(
    "s,expected", [(3, 5.524954166666667), (0, 3.6108916666666664)]
)
def test_asymmetric(s, expected):
    assert simulate(**(P | {"s": s})).cs == pytest.approx(expected)


def test_negative():
    assert simulate(**(P | {"e15": 10})).chemical < 0


@pytest.mark.parametrize("key", ["e1", "eta", "k", "d"])
@pytest.mark.parametrize("value", [0, -1])
def test_domain(key, value):
    with pytest.raises(ValueError):
        simulate(**(P | {key: value}))


@pytest.mark.parametrize("key", list(P)[:-1])
@pytest.mark.parametrize("value", [None, np.inf, np.nan])
def test_missing(key, value):
    with pytest.raises(ValueError):
        simulate(**(P | {key: value}))


def test_required():
    with pytest.raises(TypeError):
        simulate(scenario="B")


def test_units():
    assert simulate(**(P | {"eta": 80, "unit": "points"})).cs == simulate(**P).cs
    with pytest.raises(ValueError):
        simulate(**P, unit="auto")


def test_vector():
    xs = np.array([2, 3, 4])
    results = simulate(**(P | {"e1": xs}))
    np.testing.assert_allclose(results.cs, [simulate(**(P | {"e1": x})).cs for x in xs])
    np.testing.assert_allclose(results.cs, ((ALPHA * 4 - BETA) / xs + BETA / 2) / 0.8)


@pytest.mark.parametrize(
    "x,s",
    [(0.59999, 32), (0.6, 35), (0.60001, 35), (0.79999, 35), (0.8, 35), (0.80001, 38)],
)
def test_piecewise(x, s):
    assert sulfate_rule("C", None, x) == s


def test_link():
    with pytest.raises(ValueError):
        simulate(**P, e3=0.6)
    with pytest.raises(ValueError):
        simulate(**(P | {"scenario": "C"}))
    assert simulate(**(P | {"scenario": "C", "s": None, "e3": 0.8})).sulfate == 35


def test_partials():
    assert all(x["passed"] for x in sensitivities())
