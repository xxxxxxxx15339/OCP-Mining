"""Client requests page: the three "done when" points of the vision, then what can go wrong."""

import pytest
from streamlit.testing.v1 import AppTest

from tests.twin.test_webapp_more import APP, page_text
from twin import layout, store
from webapp import common
from webapp.common import BANNER

RUN = {"scenario": "normal", "policy": "Fixed recipe", "days": 30, "day": 15}


def open_page(**state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    for key, value in {**RUN, **state}.items():
        at.session_state[key] = value
    at.switch_page("views/client_requests.py").run()
    assert not at.exception
    return at


def click(at, label) -> AppTest:
    next(b for b in at.button if b.label.startswith(label)).click().run()
    assert not at.exception
    return at


def choose(at, client) -> AppTest:
    at.selectbox(key="pick.client").set_value(client).run()
    assert not at.exception
    return at


def ask(at, client, cs, **limits) -> AppTest:
    choose(at, client)
    at.number_input(key=f"ask.{client}.cs").set_value(cs)
    for name, value in limits.items():
        at.number_input(key=f"ask.{client}.{name.replace('_', '.')}").set_value(value)
    return click(at, "Get the answer")


def labels(at) -> list[str]:
    return [b.label for b in at.button]


def test_three_clients_three_answers_kept_after_a_restart():
    at = open_page()
    assert BANNER in page_text(at) and "No request from this client yet" in page_text(at)
    ask(at, "AB", 3.11)
    text = page_text(at)
    assert "We can deliver" in text and any(b.startswith("Accept: cheapest") for b in labels(at))
    ask(at, "JFC 1", 3.02)
    text = page_text(at)
    assert "to share" in text and "Why this counter-offer" in text and "Price cut for the client" in text
    ask(at, "E", 3.11, Cd_max=4.0)
    text = page_text(at)
    assert "What blocks: Cd" in text and "One of these changes is enough" in text
    assert not any(b.startswith("Accept") for b in labels(at))
    assert [e.status for id in ("AB", "JFC 1", "E") for e in store.of_client(id)] == ["yes", "counter-offer", "no"]

    again = open_page()  # another session, as after a restart
    for client, words in (("AB", "We can deliver"), ("JFC 1", "to share"), ("E", "What blocks: Cd")):
        choose(again, client)
        assert words in page_text(again), client
        assert any("Composition" in d.value.columns for d in again.dataframe), client  # the table of past requests


def test_the_smallest_change_can_be_asked_at_once():
    at = ask(open_page(), "E", 3.11, Cd_max=4.0)
    click(at, "Ask with this")
    first, second = store.of_client("E")
    assert second.request["limits"]["Cd"][1] == first.answer["changes"][0]["possible"] > 4
    assert second.status != "no"
    assert at.number_input(key="ask.E.Cd.max").value == second.request["limits"]["Cd"][1]  # the form follows


def test_an_accepted_request_is_reserved_and_can_be_cancelled():
    at = ask(open_page(), "AB", 3.11)
    ask(at, "JFC 1", 3.02)
    at.slider(key="answer.share").set_value(80).run()
    click(at, "Accept: counter-offer")
    kept = store.accepted()
    assert [e.client for e in kept] == ["JFC 1"]
    terms = kept[0].terms
    assert terms["request"]["cs"] == kept[0].answer["counter"]["cs_limit"] and terms["flows"]
    deal = kept[0].answer["deal"]
    assert terms["price_cut_usd"] == pytest.approx(deal["client_acid"] + 0.8 * deal["net"])
    assert "reserved before any later request" in page_text(at)
    # the answer of AB was given before: it must be asked again
    choose(at, "AB")
    assert "accepted or cancelled after this answer" in page_text(at) and not any(b.startswith("Accept") for b in labels(at))
    click(at, "Ask again")
    assert any(b.startswith("Accept") for b in labels(at))
    # two deliveries of the same client at once are refused, with the reason
    ask(at, "JFC 1", 3.08)
    assert "already has an accepted delivery" in page_text(at) and len(store.of_client("JFC 1")) == 1
    click(at, "Cancel this delivery")
    assert store.accepted() == [] and "Cancelled" in page_text(at)


def test_a_refusal_is_kept_and_decided_once():
    at = ask(open_page(), "AB", 3.11)
    click(at, "The client refuses")
    assert store.of_client("AB")[0].decision == store.REFUSED
    assert "Refused by the client" in page_text(at)
    assert not any(b.startswith(("Accept", "The client refuses")) for b in labels(at))


def test_an_answer_of_another_day_cannot_be_accepted():
    at = ask(open_page(), "AB", 3.11)
    at.slider(key="pick.day").set_value(20).run()
    assert "today is day 20" in page_text(at) and not any(b.startswith("Accept") for b in labels(at))


def test_a_wrong_request_is_explained_and_not_kept():
    at = open_page()
    choose(at, "AB")
    at.number_input(key="ask.AB.CaO.min").set_value(52.0)
    at.number_input(key="ask.AB.CaO.max").set_value(50.0)
    at.number_input(key="ask.AB.t").set_value(0.0)
    click(at, "Get the answer")
    text = page_text(at)
    assert "above the maximum" in text and "must be above 0" in text
    assert store.of_client("AB") == []


# ----- the clients -----
def test_add_rename_and_remove_a_client():
    at = open_page()
    at.text_input(key="new.name").set_value("New <b>plant</b> & Co")
    at.number_input(key="new.demand").set_value(200.0)
    click(at, "Add this client")
    id = at.session_state["client"]
    saved = layout.load_layout()[0].client(id)
    assert (saved.name, saved.demand_kt, saved.since) == ("New <b>plant</b> & Co", 200.0, 15)
    assert "not known yet" in [m.value for m in at.metric]  # no history: no usual gap
    ask(at, id, 3.11)
    assert len(store.of_client(id)) == 1
    at.text_input(key=f"edit.name.{id}").set_value("Renamed")
    click(at, "Save")
    assert at.session_state["client"] == id and layout.load_layout()[0].client(id).name == "Renamed"
    assert "We can deliver" in page_text(at)  # its request is still there
    click(at, "Accept: cheapest")
    click(at, "Remove this client")
    assert "has an accepted delivery until day" in page_text(at)
    click(at, "Cancel this delivery")
    click(at, "Remove this client")
    assert id not in {c.id for c in layout.load_layout()[0].clients}
    assert at.selectbox(key="removed").options == ["New <b>plant</b> & Co"]  # its name when it asked


def test_a_client_that_cannot_be_added_is_explained():
    at = open_page()
    at.text_input(key="new.name").set_value("AB")
    click(at, "Add this client")
    assert "two have the same name" in page_text(at)
    assert len(layout.load_layout()[0].clients) == 12


def test_an_accepted_request_is_delivered_by_the_run():
    """The run is made again with the delivery, and the question of the next client starts from it."""
    at = ask(open_page(policy="Coordinator"), "JFC 1", 3.08)
    offer = next(b.label for b in at.button if b.label.startswith("Accept"))
    click(at, offer)
    (kept,) = store.accepted()
    run = next(reversed(common._run_store().values()))
    assert [d.request.client for d in run.deliveries] == ["JFC 1"]
    during = run.weeks[(run.weeks.client == "JFC 1") & run.weeks.week.isin([3])]
    limit = kept.terms["request"]["cs"]
    assert (during.ceiling == limit).all() and (during.cs <= limit).all()
    assert "does not deliver" not in page_text(at)
    at.selectbox(key="pick.policy").set_value("Fixed recipe").run()
    assert "does not deliver the accepted requests" in page_text(at)
