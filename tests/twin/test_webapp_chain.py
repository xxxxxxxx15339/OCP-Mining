import copy
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from twin.run import simulate
from webapp.chain_map import chain_svg
from webapp.common import BANNER

APP = str(Path(__file__).resolve().parents[2] / "webapp" / "app.py")
TIMEOUT = 180


@pytest.fixture(scope="module")
def stop_state():
    return simulate("mea_stop", "Fixed recipe", days=16).states[15]


@pytest.fixture(scope="module")
def normal_state():
    return simulate("normal", "Fixed recipe", days=16).states[15]


def svg_text(svg: str) -> str:
    return " ".join(ET.fromstring(svg).itertext())


def page_text(at: AppTest) -> str:
    parts = [e.value for kind in ("markdown", "caption", "title", "header", "subheader", "success", "info")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def test_svg_contains_every_site_and_marks_the_stop(stop_state, normal_state):
    svg = chain_svg(stop_state)
    text = svg_text(svg)
    for site in ("Sidi Chennane", "Beni Amir", "MEA", "Daoui"):
        assert site in text
    assert text.count("Sidi Chennane") >= 1 and text.count("Beni Amir") >= 2  # mine and plant
    assert text.count("MEA") >= 2
    assert text.count("STOPPED") == 1
    assert "STOPPED" not in svg_text(chain_svg(normal_state))
    assert "STOPPED" not in svg_text(chain_svg(normal_state, colour_by="P2O5"))


def test_svg_accepts_missing_chemistry(stop_state):
    state = copy.deepcopy(stop_state)

    def blank(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("ratio", "P2O5", "P2O5_in", "P2O5_out", "cs_week", "days"):
                    node[key] = None
                elif key in ("t", "reject_t", "missing_t"):
                    node[key] = 0.0
                else:
                    blank(value)

    blank(state)
    for colour_by in ("ratio", "P2O5"):
        svg = chain_svg(state, colour_by=colour_by)
        ET.fromstring(svg)
        assert not re.search(r"\bnan\b", svg, re.IGNORECASE)  # a word: "Chennane" contains "nan"
        assert not re.search(r"\bNone\b", svg)


def test_chain_page_renders():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    assert not at.exception
    assert BANNER in page_text(at)
    assert len(at.metric) >= 5


def test_day_is_clamped_when_the_run_gets_shorter():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["day"] = 85
    at.session_state["days"] = 30
    at.run()
    assert not at.exception
    assert at.session_state["day"] <= 29


def open_component(at: AppTest, agent: str) -> AppTest:
    at.switch_page("views/component.py").run()
    at.selectbox(key="pick.agent").select(agent).run()
    return at


def test_component_page_try_alone():
    at = open_component(AppTest.from_file(APP, default_timeout=TIMEOUT).run(), "washing")
    assert not at.exception
    at.selectbox(key="try.washing.family").select("BT")
    at.selectbox(key="try.washing.route").select("LS")
    at.number_input(key="try.washing.tonnes").set_value(10000)
    at.button(key="try.run").click().run()
    assert not at.exception
    assert "Balance closed" in page_text(at)


def test_bad_slider_value_shows_a_message():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    at.session_state["overrides"] = {"washing.recovery.LS": 5.0}  # allowed range is far below 5
    at.switch_page("views/component.py").run()
    assert not at.exception
    assert any("washing.recovery.LS" in e.value for e in at.error)
    assert BANNER in page_text(at)
    at.selectbox(key="pick.agent").select("washing").run()  # the page goes on working without the value
    assert not at.exception
    assert len(at.slider) > 0


@pytest.mark.parametrize("override, agents", [
    ("extraction.capacity.BA", ("extraction", "screening", "raw_stock")),
    ("drying.capacity", ("drying",)),
])
def test_component_page_with_a_capacity_at_zero(override, agents):
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["overrides"] = {override: 0.0}
    at.session_state["policy"] = "Fixed recipe"  # quick: the page, not the planner, is tested here
    at.run()
    for agent in agents:
        open_component(at, agent)
        assert not at.exception, (agent, at.exception)
        assert not at.error, (agent, [e.value for e in at.error])
        assert BANNER in page_text(at)
        assert any("0%" in str(frame.value.values) for frame in at.dataframe), agent


def test_no_balance_line_where_no_balance_is_checked():
    at = open_component(AppTest.from_file(APP, default_timeout=TIMEOUT).run(), "deposit")
    at.button(key="try.run").click().run()
    assert not at.exception
    assert "Balance closed" not in page_text(at)
