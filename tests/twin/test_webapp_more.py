import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from twin.run import simulate
from webapp.chain_map import chain_svg
from webapp.common import BANNER, DEFAULTS, recent_events

APP = str(Path(__file__).resolve().parents[2] / "webapp" / "app.py")
TIMEOUT = 180


def page_text(at: AppTest) -> str:
    parts = [e.value for kind in ("markdown", "caption", "title", "header", "subheader", "success", "info",
                                  "warning", "error")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def open_page(page: str, **state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    for key, value in state.items():
        at.session_state[key] = value
    at.switch_page(f"views/{page}.py").run()
    return at


def test_order_page_shows_plan_and_counter_offer():
    at = open_page("order")
    assert not at.exception
    text = page_text(at)
    assert "3.060" in text and "3.110" in text and "Counter-offer" in text
    assert BANNER in text


def test_order_page_impossible_ceiling():
    at = open_page("order")
    at.number_input(key="order.ceiling").set_value(2.95).run()
    assert not at.exception
    assert "cannot deliver" in page_text(at)
    assert not [b for b in at.button if b.label == "Run this plan"]


def click(at: AppTest, label: str) -> AppTest:
    next(b for b in at.button if b.label == label).click().run()
    return at


def test_order_page_without_a_counter_offer():
    at = open_page("order")
    at.number_input(key="order.ceiling").set_value(3.12).run()
    assert not at.exception
    text = page_text(at)
    assert "No counter-offer" in text and "would save less" in text
    assert [b.label for b in at.button if b.label in ("Run this plan", "Client accepts: run it")] == ["Run this plan"]


def test_order_page_with_neither_plan_nor_counter_offer():
    at = open_page("order")
    at.number_input(key="order.others").set_value(2.95).run()
    at.number_input(key="order.ceiling").set_value(2.95).run()
    assert not at.exception
    text = page_text(at)
    assert "We cannot deliver this ceiling" in text and "Nothing delivers every tonne" in text
    assert not [b for b in at.button if b.label in ("Run this plan", "Client accepts: run it")]


def test_run_this_plan_opens_the_chain_with_the_ceilings():
    at = click(open_page("order"), "Run this plan")
    assert not at.exception
    assert sorted(at.session_state["ceiling_changes"]) == [(0, "A", 3.06), (0, "B", 3.12)]
    assert BANNER in page_text(at) and len(at.metric) >= 5  # the Chain page


def test_client_accepts_then_the_sidebar_reset_brings_back_the_defaults():
    at = open_page("order")
    at.segmented_control(key="order.acid").set_value(210).run()
    click(at, "Client accepts: run it")
    assert not at.exception
    assert sorted(at.session_state["ceiling_changes"]) == [(0, "A", 3.11), (0, "B", 3.12)]
    assert at.session_state["scenario"] == "normal" and at.session_state["overrides"]
    assert BANNER in page_text(at) and len(at.metric) >= 5  # the Chain page
    at.button(key="reset.sidebar").click().run()
    assert not at.exception
    assert at.session_state["scenario"] == DEFAULTS["scenario"]
    assert at.session_state["ceiling_changes"] == [] and at.session_state["overrides"] == {}


def test_other_pages_render():
    for page in ("bench", "trace", "parameters"):
        at = open_page(page, days=30)
        assert not at.exception, page
        assert BANNER in page_text(at), page


def test_a_week_in_progress_is_never_broken_on_the_map():
    run = simulate("normal", "Fixed recipe", days=16)  # the fixed recipe runs above the ceiling
    end_of_week = " ".join(ET.fromstring(chain_svg(run.states[13])).itertext())
    in_progress = " ".join(ET.fromstring(chain_svg(run.states[15])).itertext())
    assert "> ceiling" in end_of_week
    assert "> ceiling" not in in_progress and "so far, ceiling" in in_progress


def test_a_routine_plan_above_the_ceiling_is_an_event():
    events = [
        {"day": 3, "kind": "plan", "text": "Coordinator: new plan (planning day), meets ceiling"},
        {"day": 5, "kind": "plan", "text": "Coordinator: new plan (planning day), above ceiling this week"},
    ]
    run = SimpleNamespace(ledger=SimpleNamespace(events=events))
    assert [e["day"] for e in recent_events(run, 6)] == [5]


def test_order_buttons_run_the_coordinator_with_margin():
    at = open_page("order", policy="Local rules")
    click(at, "Run this plan")
    assert not at.exception
    assert at.session_state["policy"] == "Coordinator with margin"


def test_a_chosen_model_reaches_the_order_page():
    totals = []
    for models in ({}, {"washing": "table with lower recovery"}):
        at = open_page("order", models=models)
        assert not at.exception
        totals.append([line for line in page_text(at).splitlines() if line.startswith("Total:")][0])
    assert totals[0] != totals[1], totals


def test_the_lowest_offer_proposes_room_for_the_margin():
    at = open_page("order")
    at.number_input(key="order.ceiling").set_value(2.95).run()
    assert not at.exception
    assert "accept **3.030** instead of 2.950" in page_text(at)
    click(at, "Client accepts: run it")
    assert sorted(at.session_state["ceiling_changes"]) == [(0, "A", 3.03), (0, "B", 3.12)]
