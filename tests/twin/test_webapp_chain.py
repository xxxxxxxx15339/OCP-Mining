import copy
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from twin.physical import Physical, view
from twin.run import simulate
from webapp.chain_map import STOP, chain_svg
from webapp.common import BANNER

APP = str(Path(__file__).resolve().parents[2] / "webapp" / "app.py")
TIMEOUT = 180


DAY = 15


@pytest.fixture(scope="module")
def stopped():
    return view(simulate("mea_stop", "Fixed recipe", days=16))


@pytest.fixture(scope="module")
def normal():
    return view(simulate("normal", "Fixed recipe", days=16))


def svg_text(svg: str) -> str:
    return " ".join(ET.fromstring(svg).itertext())


def page_text(at: AppTest) -> str:
    parts = [e.value for kind in ("markdown", "caption", "title", "header", "subheader", "success", "info")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def test_svg_contains_every_site_and_marks_the_stop(stopped, normal):
    text = svg_text(chain_svg(stopped, DAY))
    for site in ("Sidi Chennane", "Beni Amir", "MEA", "Daoui", "Head station", "Terminal station", "Drying and port"):
        assert site in text
    for c in stopped.layout.clients:
        assert c.name in text
    assert text.count("STOPPED") == 1
    for colour_by in ("ratio", "P2O5"):
        assert "STOPPED" not in svg_text(chain_svg(normal, DAY, colour_by))


def test_the_map_is_one_mix_after_the_head_station(normal):
    """The user's choice: no tank number, no label in the pipe, every client under the same name."""
    text = svg_text(chain_svg(normal, DAY))
    for word in ("Client A", "negotiation", "Other clients", "Tank 1"):
        assert word not in text
    pipe = next(g for g in ET.fromstring(chain_svg(normal, DAY)).iter() if g.get("data-node") == "pipe")
    assert not any(line.label in " ".join(pipe.itertext()) for line in normal.layout.lines)


def test_a_client_above_its_limit_is_red(normal):
    svg = chain_svg(normal, DAY, last_cs={"AB": 3.131, "CD": 3.099}, above=["AB"])
    shown = {t.text: t.get("fill") for t in ET.fromstring(svg).iter() if t.text and t.text.startswith("Cs ")}
    assert shown["Cs 3.131"] == STOP and shown["Cs 3.099"] != STOP


def test_svg_accepts_missing_chemistry(stopped):
    """Nothing in the mines, the stocks or the pipe: no tonnes, and no chemistry."""
    run = copy.copy(stopped.run)
    run.states = copy.deepcopy(run.states)

    def blank(node):
        for key, value in node.items():
            if key in ("ratio", "P2O5", "P2O5_in", "P2O5_out", "cs_week", "days"):
                node[key] = None
            elif key in ("t", "reject_t", "missing_t"):
                node[key] = 0.0
            elif isinstance(value, dict) and key != "detail":
                blank(value)

    blank(run.states[DAY])
    for colour_by in ("ratio", "P2O5"):
        svg = chain_svg(Physical(run), DAY, colour_by)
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
