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


def click(at: AppTest, label: str) -> AppTest:
    next(b for b in at.button if b.label == label).click().run()
    return at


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


