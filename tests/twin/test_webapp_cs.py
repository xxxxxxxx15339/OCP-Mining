import re

from tests.twin.test_webapp_more import click, open_page, page_text
from webapp.common import BANNER


def cs_shown(at) -> float:
    return float(next(m.value for m in at.metric if m.label.startswith("Predicted Cs")))


def charts(at, key: str) -> int:
    return sum(key in str(c.proto.id) for c in at.get("plotly_chart"))


def test_page_opens_with_both_directions():
    at = open_page("cs_model")
    assert not at.exception
    text = page_text(at)
    assert BANNER in text and "3.060" in text
    assert [t.label for t in at.tabs] == ["Elements → Cs", "Cs → profiles"]
    for card in ("Cheapest", "Lowest Cs", "Closest to today"):
        assert f"#### {card}" in text
    assert charts(at, "cs.profiles") == 1


def test_more_cao_raises_the_cs_shown():
    at = open_page("cs_model")
    before = cs_shown(at)
    at.number_input(key="cs.CaO").set_value(at.number_input(key="cs.CaO").value + 1).run()
    assert not at.exception
    assert cs_shown(at) > before


def test_simulated_rocks_are_counted_against_the_limit():
    at = open_page("cs_model")
    for spread in ("cs.spread.main", "cs.spread.minor"):
        at.slider(key=spread).set_value(0.0).run()
    assert "**0** of them respect the limit" in page_text(at)
    at.number_input(key="cs.CaO").set_value(at.number_input(key="cs.CaO").value - 5).run()
    assert not at.exception
    assert "**2,000** of them respect the limit" in page_text(at)


def test_a_family_fills_the_elements():
    at = open_page("cs_model")
    today = at.number_input(key="cs.P2O5").value
    at.selectbox(key="cs.start").set_value("THT").run()
    assert not at.exception
    assert at.number_input(key="cs.P2O5").value > today


def test_no_p2o5_gives_a_sentence():
    at = open_page("cs_model")
    at.number_input(key="cs.P2O5").set_value(0.0).run()
    assert not at.exception
    assert "needs some P₂O₅" in page_text(at)


def test_a_demand_out_of_reach_gives_the_lowest_cs():
    at = open_page("cs_model")
    at.number_input(key="cs.demand").set_value(2.95).run()
    assert not at.exception
    assert "3.012" in page_text(at) and charts(at, "cs.profiles") == 0
    click(at, "Use 3.02 instead")
    assert not at.exception
    assert at.number_input(key="cs.demand").value == 3.02 and charts(at, "cs.profiles") == 1


def test_a_loose_demand_opens():
    at = open_page("cs_model")
    at.number_input(key="cs.demand").set_value(3.30).run()
    assert not at.exception and charts(at, "cs.profiles") == 1
    at.segmented_control(key="cs.mode").set_value("close to").run()
    assert not at.exception and charts(at, "cs.profiles") == 0
    assert re.search(r"Use 3\.\d\d instead", " ".join(b.label for b in at.button))


def test_nothing_delivers_when_the_others_ask_too_much():
    at = open_page("cs_model")
    at.number_input(key="cs.others").set_value(2.95).run()
    assert not at.exception
    assert "Nothing delivers every tonne" in page_text(at)


def test_run_the_cheapest_profile_opens_the_chain():
    at = click(open_page("cs_model"), "Run the cheapest profile in the chain")
    assert not at.exception
    assert (0, "A", 3.06) in at.session_state["ceiling_changes"]
    assert BANNER in page_text(at) and len(at.metric) >= 5  # the Chain page
