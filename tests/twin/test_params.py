import shutil
from pathlib import Path

import pandas as pd
import pytest

from twin.params import load

LABELS = {"Provided", "Measured", "Published", "Science", "Assumed"}
DATA = Path(__file__).resolve().parents[2] / "twin" / "data"


def test_defaults_load():
    p = load()
    assert p["client.phi"] == 0.42
    assert p["washing.recovery.LS"] == 0.902


def test_every_row_is_documented():
    t = load().table
    assert t[["unit", "label", "source"]].notna().all().all()
    assert set(t["label"]) <= LABELS


def test_mixes_sum_to_one():
    assert all(abs(m.sum() - 1) < 1e-12 for m in load().mixes.values())


def test_override_returns_a_new_object():
    p = load()
    q = p.with_overrides({"client.phi": 1.0})
    assert (p["client.phi"], q["client.phi"]) == (0.42, 1.0)


@pytest.mark.parametrize(
    "changes, name",
    [({"client.ph": 1}, "client.ph"), ({"client.phi": 3}, "client.phi")],
)
def test_override_refuses_unknown_and_out_of_range(changes, name):
    with pytest.raises(ValueError, match=name):
        load().with_overrides(changes)


def test_missing_source_is_refused(tmp_path):
    folder = tmp_path / "data"
    shutil.copytree(DATA, folder)
    path = folder / "parameters.csv"
    table = pd.read_csv(path)
    table.loc[0, "source"] = None
    table.to_csv(path, index=False)
    with pytest.raises(ValueError, match="deposit.variation"):
        load(folder)
