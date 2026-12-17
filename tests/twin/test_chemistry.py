import numpy as np
import pytest

from twin.chemistry import (
    acid_coefficients,
    ceiling_on_formula,
    cs_formula,
    max_ratio,
    predict_cs,
    to_sulfur,
)
from twin.params import load


def test_contractual_point():
    chem = [30.2, 50.5, 0.4, 1.7, 0, 0, 0]
    assert cs_formula(chem, load()) == pytest.approx(3.12152523, abs=1e-8)


def test_case_1():
    p = load().with_overrides({"client.eta": 0.94})
    assert cs_formula([30, 45, 0.8, 1.7, 0, 0, 0], p) == pytest.approx(
        2.77024796, abs=1e-8
    )


def test_prediction_at_reference():
    p = load()
    for chem in ([30.2, 50.5, 0.4, 1.7, 0, 0, 0], [28, 49, 1.0, 2.0, 5, 7, 20]):
        expected = 3.155 + 0.42 * (cs_formula(chem, p) - 3.141)
        assert predict_cs(chem, p) == pytest.approx(expected)


@pytest.mark.parametrize(
    "ceiling, ratio", [(3.12, 1.6412), (3.08, 1.5893), (3.06, 1.5634)]
)
def test_ceiling_to_ratio(ceiling, ratio):
    assert max_ratio(ceiling, load()) == pytest.approx(ratio, abs=1e-4)


def test_ceiling_on_formula_uses_margin():
    p = load()
    assert ceiling_on_formula(3.155, p) == pytest.approx(3.141)
    assert ceiling_on_formula(3.155, p, margin=0.042) == pytest.approx(3.141 - 0.1)


def test_acid_coefficients():
    a, b, h = acid_coefficients(load())
    assert a == pytest.approx(1.699565, abs=1e-6)
    assert b == pytest.approx(1.020833, abs=1e-6)
    assert h == pytest.approx((0.102887, 0.112533, 0.122178), abs=1e-6)


def test_to_sulfur():
    assert to_sulfur(3.0625) == pytest.approx(1.0)


def test_zero_p2o5_is_refused():
    with pytest.raises(ValueError):
        cs_formula(np.array([0, 50, 0.4, 1.7, 0, 0, 0]), load())
