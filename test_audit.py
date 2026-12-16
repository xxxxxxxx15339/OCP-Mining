"""Calendar and coverage tests without industrial inputs."""

from datetime import datetime

import pytest

from data_audit import overlap, parse, present, role, stats


@pytest.mark.parametrize(
    "value,status",
    [
        (" 01/02/2022", "ambiguous"),
        ("31/02/2023", "invalid"),
        ("31/12/2023", "text"),
        (None, "missing"),
        (44197, "serial"),
        (datetime(2021, 1, 1), "native"),
    ],
)
def test_dates(value, status):
    assert parse(value)[1] == status


def test_dates_serial():
    assert parse(44197)[0][:10] == "2021-01-01"


def test_calendar():
    assert [
        role(x) for x in ["2021-12", "2022-06", "2022-07", "2024-01", "2024-12", ""]
    ] == ["warmup", "2022H1", "2022H2", "reserved", "quarantine", "quarantine"]


def test_overlap():
    out = overlap([1, 1, 2], [1, 1, 3])
    assert (
        out["matched"] == out["many_many"] == out["left_only"] == out["right_only"] == 1
    )


def test_blank():
    assert not present(" ") and present(0)
    assert stats([None, "0", 0, -1])["mean"] == -0.5


def test_reserved_value_does_not_affect_summary():
    from data_audit import describe_field

    meta = {"id": "0.3", "file": "synthetic", "sheet": "monthly", "header": 2}
    rows = []
    for future in [3, 999999]:
        describe_field(
            meta,
            "unknown",
            rows,
            [],
            "Cs",
            "D2:E2",
            [2, future],
            "example",
            "Cs",
            ["2023-12", "2024-01"],
            set(),
        )
    assert rows[0] == rows[1]
    assert rows[0]["mean"] == 2 and rows[0]["development_slots"] == 1


def test_cache_reader_does_not_evaluate(tmp_path):
    import openpyxl

    path = tmp_path / "test.xlsx"
    book = openpyxl.Workbook()
    book.active["C2"] = "=1+2"
    book.save(path)
    assert openpyxl.load_workbook(path).active["C2"].value == "=1+2"
    assert openpyxl.load_workbook(path, data_only=True).active["C2"].value is None
