import pytest

from tests.twin.test_webapp_more import click, open_page
from webapp import cs_v2

pytestmark = pytest.mark.skipif(
    not all((cs_v2.ROOT / f).is_file() for f in cs_v2.FILES),
    reason="Local V2 build unavailable",
)


def test_replay():
    h, c, _ = cs_v2.load_cases()
    for month, r in c.iterrows():
        x = h.loc[month, list(cs_v2.FIELDS)]
        assert cs_v2.estimate(
            h.iloc[: h.index.get_loc(month)], x, float(r.choice)
        ) == pytest.approx(r.prediction, abs=1e-10)


def test_demo(monkeypatch):
    monkeypatch.setattr(cs_v2, "available", lambda: True)
    at = open_page("cs_model", **{"cs.direction": "Elements → Cs"})
    _h, c, _ = cs_v2.load_cases()
    for month in c.nsmallest(4, "loss").index:
        at.selectbox(key="v2.month").select(month).run()
        assert not at.exception
        assert float(at.metric[0].value) == pytest.approx(
            c.at[month, "prediction"], abs=0.0000051
        )
    at.radio(key="v2.mode").set_value("Full fit · editable").run()
    at.number_input(key=f"v2.{month}.P2O5").set_value(0.0).run()
    assert at.warning and not at.metric
    click(at, "Restore measurements")
    assert not at.exception and at.metric
