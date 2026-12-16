"""Boundary, evidence and isolation tests with synthetic data."""

from datetime import date, datetime

import pytest
from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH

from audit_config import role
from data_audit import describe_field
from date_resolution import diagnostics, parse, resolve
from mapping_registry import NAMES, UNITS, coverage, eligibility


@pytest.mark.parametrize(
    "s,result",
    [
        ("29/02/2024", "text"),
        ("29/02/2023", "invalid"),
        ("12/13/2022", "invalid"),
        (" 02/02/2022 ", "text"),
        ("02/03/2023", "ambiguous"),
        ("2023-01-01", "unsupported_format"),
        (date(2023, 1, 3), "native"),
        (True, "unsupported_format"),
        (60, "invalid"),
        (-2, "invalid"),
        (None, "missing"),
    ],
)
def test_parser(s, result):
    assert parse(s)[1] == result


def test_epochs():
    assert parse(1, WINDOWS_EPOCH)[0][:10] == "1900-01-01"
    assert parse(1, MAC_EPOCH)[0][:10] == "1904-01-02"
    assert parse(datetime(2022, 3, 1, 10, 5))[0].endswith("10:05:00")


@pytest.mark.parametrize(
    "dates,idx,status",
    [
        (["01/02/2022", "15/02/2022"], 0, "insufficient_anchors"),
        (["31/01/2022", "01/02/2022"], 1, "insufficient_anchors"),
        (["31/01/2022", "01/02/2022", "02/01/2022", "15/02/2022"], 1, "resolved_dmy"),
        (["15/02/2022", "02/01/2022", "31/01/2022"], 1, "resolved_mdy"),
        (
            ["31/01/2022", "01/02/2022", "15/02/2022", "13/02/2022"],
            1,
            "unreliable_source_order",
        ),
        (["31/12/2021", "01/02/2022", "15/02/2022"], 1, "both_candidates_consistent"),
        (["13/03/2022", "01/02/2022", "15/03/2022"], 1, "neither_candidate_consistent"),
        (["31/12/2022", "03/01/2023", "13/01/2023"], 1, "resolved_dmy"),
        (["30/12/2023", "01/12/2023", "13/01/2024"], 1, "insufficient_anchors"),
        (["31/01/2022", "01/02/2022", "31/01/2022"], 1, "unreliable_source_order"),
    ],
)
def test_context(dates, idx, status):
    rows = resolve(dates)
    assert rows[idx]["status"] == status
    if len(dates) == 4 and dates[2] == "02/01/2022":
        assert rows[2]["previous"] == "2022-01-31"


def test_conflict():
    from datetime import timedelta

    days = [date(2021, 1, 1) + timedelta(days=i) for i in range(150)]
    days[110:112] = [days[111], "01/02/2021", days[110]]
    assert resolve(days)[111]["status"] == "conflicting_evidence"


def test_asof():
    assert not resolve(["31/01/2023", "03/02/2023", "13/02/2023"], as_of="2023-02-10")[
        1
    ]["selected"]


KEY = ("x", "2023-04")


def full():
    return {
        n: {
            "mapping_status": "VERIFIED",
            "key": KEY,
            "evidence": "synthetic",
            "basis_verified": True,
            "meaning_verified": True,
            "aligned": True,
            "unit": UNITS.get(n, "worksheet scale"),
            "value": 0.9,
            "consumed": True,
            "planning_availability": "known",
            "target_dependency": False,
            "availability_timestamp": "2023-03-01",
            "recipe_computable": True,
        }
        for n in NAMES
    }


@pytest.mark.parametrize(
    "update",
    [
        {"unit": "wrong"},
        {"aligned": False},
        {"mapping_status": "UNKNOWN"},
        {"mapping_status": "INCOMPATIBLE"},
        {"key": ("y", KEY[1])},
        {"consumed": False},
        {"value": None},
        {"meaning_verified": False},
    ],
)
def test_mapping(update):
    data = full()
    assert eligibility(KEY, "B", data, True, True, True)[
        "has_complete_simulator_inputs"
    ]
    data["e1"].update(update)
    assert not eligibility(KEY, "B", data, True, True, True)[
        "has_complete_simulator_inputs"
    ]


@pytest.mark.parametrize(
    "update",
    [
        {"target_dependency": True},
        {"availability_timestamp": None},
        {"availability_timestamp": "2023-04-01"},
        {"planning_availability": "post-production"},
    ],
)
def test_release(update):
    data = full()
    data["eta"].update(update)
    r = eligibility(KEY, "C", data, True, True, True)
    assert r["has_complete_simulator_inputs"] and not r["has_planning_time_inputs"]


def test_funnel():
    def counts(evidence):
        r = coverage(
            [
                {
                    "client": KEY[0],
                    "month": KEY[1],
                    "eligibility_status": "candidate",
                    "verification_status": "VERIFIED",
                }
            ],
            {("2.2", p): {KEY[1]: [[1]]} for p in ["strict", "context"]},
            {"2.2": []},
            {},
            {p: {KEY[1]} for p in ["strict", "context"]},
            {KEY: evidence},
        )
        return [
            x["count"]
            for x in r["coverage_funnel"]
            if x["stage"] == "has_complete_simulator_inputs" and x["policy"] == "strict"
        ]

    assert counts({}) == [0, 0]
    data = full()
    assert counts(data) == [1, 1]
    data.pop("e3")
    assert counts(data) == [1, 0]
    data.pop("s")
    assert counts(data) == [0, 0]


def test_reserved_isolation():
    def run(future):
        vals = [1, 2, 3, future]
        dates = ["31/01/2023", "01/02/2023", "15/02/2023", "15/02/2024"]
        rows = list(enumerate(zip(dates, vals, strict=True), 2))
        reports, groups = diagnostics(
            {"2.2": ("file", "sheet", WINDOWS_EPOCH, ["record_day", "x"], rows, 1, 0)}
        )
        annual = []
        dictionary = []
        describe_field(
            {"id": "2.2", "file": "file", "sheet": "sheet", "header": 1},
            "unknown",
            dictionary,
            annual,
            "x",
            "B",
            vals,
            "synthetic",
            "anonymous",
            ["2023-01", "2023-02", "2023-02", "2024-02"],
            set(),
        )
        decisions = reports["date_resolution_audit"][:-1]
        cal = {p: set(groups["2.2", p]) for p in ["strict", "context"]}
        cov = coverage(
            [
                {
                    "client": "x",
                    "month": "2023-02",
                    "eligibility_status": "candidate",
                    "verification_status": "VERIFIED",
                }
            ],
            groups,
            {"2.2": decisions},
            {},
            cal,
        )
        return (
            annual,
            dictionary,
            decisions,
            reports["monthly_date_sensitivity"],
            cov,
            [role(m) for m in cal["strict"]],
        )

    assert run(7) == run(None) == run(-1e18)


def test_calendar_limits():
    assert [
        role(x) for x in ("2018-12", "2019-01", "2023-12", "2024-11", "2024-12")
    ] == ["quarantine", "warmup", "2023H2", "reserved", "quarantine"]
