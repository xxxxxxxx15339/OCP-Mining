import sqlite3

import pytest

from twin import store

RUN = {"scenario": "normal", "policy": "Fixed recipe", "seed": 0}


def ask(client="AB", name="AB", status="yes"):
    return store.add(client, name, 15, RUN, {"cs": 3.08}, status, {"cost": 400.5, "note": "<é>"})


def test_every_answer_is_kept_by_client():
    first, other = ask(), ask("CD", "CD", "no")
    ask(status="counter-offer")
    assert [e.status for e in store.of_client("AB")] == ["yes", "counter-offer"]
    entry = store.get(first)
    assert (entry.request, entry.answer, entry.run, entry.day) == ({"cs": 3.08}, {"cost": 400.5, "note": "<é>"}, RUN, 15)
    assert entry.decision == store.WAITING and entry.decided_at is None
    assert store.get(other).name == "CD"
    assert store.get(999) is None


def test_a_decision_is_taken_once_and_only_accepted_ones_are_reserved():
    a, b = ask(), ask()
    store.decide(a, store.ACCEPTED, {"cs": 3.08, "flows": [1, 2]})
    store.decide(b, store.REFUSED)
    assert [e.id for e in store.accepted()] == [a]
    assert store.get(a).terms == {"cs": 3.08, "flows": [1, 2]}
    for id, again in ((a, store.ACCEPTED), (b, store.ACCEPTED), (b, store.CANCELLED), (999, store.ACCEPTED)):
        with pytest.raises(ValueError):
            store.decide(id, again)
    store.decide(a, store.CANCELLED)
    assert store.accepted() == []
    assert store.get(a).terms is not None  # the history keeps what had been accepted


def test_a_new_name_keeps_the_history_and_a_removed_client_stays_readable():
    ask("id1", "Old name")
    ask("id1", "New name")
    ask("id2", "Gone")
    assert [e.name for e in store.of_client("id1")] == ["Old name", "New name"]
    assert store.past_clients({"id1"}) == {"id2": "Gone"}


def test_a_damaged_file_is_set_aside_and_said():
    assert store.check() is None
    ask()
    assert store.check() is None
    store.path().write_bytes(b"not a database at all" * 100)
    assert "set aside" in store.check()
    assert len(list(store.path().parent.glob("history-damaged-*.db"))) == 1
    assert store.check() is None and store.of_client("AB") == []


def test_a_locked_file_is_said_and_never_moved(monkeypatch):
    ask()

    def locked():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store, "_connect", locked)
    assert "locked" in store.check()
    assert store.path().exists()
