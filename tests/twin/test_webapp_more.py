from pathlib import Path

from streamlit.testing.v1 import AppTest

from webapp.common import BANNER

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


def test_order_buttons_open_the_chain_with_the_ceilings():
    at = open_page("order")
    next(b for b in at.button if b.label == "Client accepts: run it").click().run()
    assert not at.exception
    assert sorted(at.session_state["ceiling_changes"]) == [(0, "A", 3.11), (0, "B", 3.12)]
    assert at.session_state["scenario"] == "normal"
    assert BANNER in page_text(at) and len(at.metric) >= 5  # the Chain page


def test_other_pages_render():
    for page in ("bench", "trace", "parameters"):
        at = open_page(page, days=30)
        assert not at.exception, page
        assert BANNER in page_text(at), page
