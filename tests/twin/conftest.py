"""No test reads or writes the chain configuration saved on this computer."""

import pytest

from twin import layout


@pytest.fixture(autouse=True)
def no_saved_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(layout, "SAVED", tmp_path / "layout.json")
