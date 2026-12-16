"""Self-contained development panel, chronology and corruption tests."""

import subprocess
import sys

import pytest

from audit_config import CASES, HERE, VerificationError, role
from day1_baselines import evaluate, history, matched, metrics
from day1_panel import aggregate, align, mass_grade, panels, ratio, shift
from report_io import write
from simulator import sensitivities


def label(m: str, value: float, client: str = "a", release: str = "unknown") -> dict:
    return {
        "axis": "s",
        "client": client,
        "month": m,
        "origin_exclusive": m + "-01",
        "block": role(m),
        "actual": value,
        "label_release": release,
        "revision_vintage": release,
    }


def test_arithmetic():
    assert ratio([2, 12], [1, 3]) == 3.5
    assert ratio([2, 12], [0, 4]) == 3.5
    assert mass_grade([("x", 100, 0.02), ("y", 900, 0.06)]) == pytest.approx(0.056)
    with pytest.raises(VerificationError):
        ratio([1], [0])
    with pytest.raises(VerificationError):
        ratio([1], [2, 3])


@pytest.mark.parametrize(
    "rows",
    [
        [("x", 0, 0.03)],
        [("x", 1, 0.02), ("x", 1, 0.04)],
        [("x", -1, 0.05)],
        [("x", None, 0.04)],
    ],
)
def test_mass(rows):
    with pytest.raises(VerificationError):
        mass_grade(rows)


def test_gap_and_scope():
    a = {
        ("x", "2021-12"): {"means": [2]},
        ("x", "2022-02"): {"means": [5]},
        ("y", "2022-01"): {"means": [8]},
    }
    assert shift("2022-01", 1) == "2021-12"
    for s in ("S1", "S2"):
        assert align(a, "x", "2022-02", s)[2] == "missing 2022-01"
    a["x", "2022-01"] = {"means": [1]}
    assert align(a, "x", "2022-02", "S2")[1] == [4]


def test_repeats():
    rows = [
        (1, "2021-01-01", [1, 2]),
        (2, "2021-01-01", [3, None]),
        (3, "2021-01-02", [8, None]),
    ]
    avg, details, meta = aggregate(rows, ["a", "b"], "assay")
    assert avg == [4, 2] and meta["days"] == 2 and details[1]["sd"] is None
    assert aggregate(rows, ["a", "b"], "day")[0] == [5, 2]


def test_shared_panel():
    a = label("2022-01", 1)
    b = label("2022-01", 5, "b")
    pool = {("strict", "2022-01"): [(2, "2022-01-02", [2.0])]}
    before = panels([a, b], pool, ["x"])
    rows = before["monthly_panel"]
    assert len(rows) == 2 and rows[0]["aligned_id"] == rows[1]["aligned_id"]
    assert all(not r["historical_forecast"] for r in rows)
    pool["strict", "2022-02"] = [(3, "2022-02-05", [100000])]
    assert panels([a, b], pool, ["x"])["monthly_panel"] == rows
    with pytest.raises(VerificationError):
        panels([a, a], pool, ["x"])
    with pytest.raises(VerificationError):
        panels([label("2024-01", 5)], pool, ["x"])


def test_no_future():
    rows = [
        label("2021-10", 1, release="2021-11-08"),
        label("2021-11", 3, release="2022-01-01"),
        label("2022-01", 10),
        label("2022-02", 2),
        label("2021-12", 18, "b"),
    ]

    def current():
        return [r for r in evaluate(rows)[0] if r["month"] == "2022-01"]

    old = current()
    assert all(
        r["prediction"] == 1 and r["prior_n"] == 1
        for r in old
        if r["information"] == "published"
    )
    assert {r["age"] for r in old if r["information"] == "L1"} == {2}
    rows[3]["actual"] = -1e7
    rows[4]["actual"] = 1e8
    assert old == current()
    rows[1]["actual"] = 9e6
    assert [r for r in old if r["information"] == "published"] == [
        r for r in current() if r["information"] == "published"
    ]
    rows[0]["revision_vintage"] = "2022-01-02"
    assert not history(rows, rows[2], "published")


def test_metrics():
    a = label("2022-01", 2) | {"error": 1, "information": "L1"}
    b = label("2022-02", 3) | {"error": -2, "information": "L1"}
    c = b | {"client": "c"}
    assert metrics([a, b])["bias"] == -0.5
    assert metrics([a, b, c], True)["mae"] == 1.5
    assert metrics([a])["r2"] is None
    assert matched([a, b], [a | {"error": 3}])["mae_gain"] == 2
    assert matched([a], [b])["status"] == "empty"
    assert matched([a], [a | {"error": 0}])["skill"] is None
    with pytest.raises(VerificationError):
        matched([a], [a | {"information": "L2"}])


@pytest.mark.parametrize("mode", [[], ["-O"]])
def test_both_modes(tmp_path, mode):
    """Invoke runtime guards in both interpreter modes with synthetic CSVs."""
    checks = [
        {
            "test": k,
            "scenario": k[-1],
            "inputs": "synthetic",
            "unit": "fraction",
            "sulfate_python": 32,
            "sulfate_calc": 32,
            "calc": 2,
            "python": 2,
            "absolute": 0,
            "relative": 0,
            "tolerance": 1e-12,
            "passed": True,
            "reference": "LibreOffice independent recalculation",
        }
        for k in CASES
    ]
    for name in ["empty1", "empty2", "both", "duplicate", "forged", "nonfinite"]:
        folder = tmp_path / name
        rows = [dict(x) for x in checks]
        if name == "duplicate":
            rows[0] = rows[1]
        if name == "forged":
            rows[0]["python"] = 4
        if name == "nonfinite":
            rows[0]["calc"] = "nan"
        write("simulator_checks", rows, folder)
        write("sensitivities", sensitivities(), folder)
        if name in ("empty1", "both"):
            (folder / "simulator_checks.csv").write_text("")
        if name in ("empty2", "both"):
            (folder / "sensitivities.csv").write_text("")
    script = """
from verify import verify_numerics,VerificationError,Path
import sys
for folder in Path(sys.argv[1]).iterdir():
    try: verify_numerics(folder)
    except VerificationError as e:
        if not any(s in str(e) for s in ('empty file','duplicate identity','inconsistent error','nonfinite')):raise
    else:raise RuntimeError('accepted '+folder.name)
"""
    subprocess.run(
        [sys.executable, *mode, "-c", script, str(tmp_path)], cwd=HERE, check=True
    )
