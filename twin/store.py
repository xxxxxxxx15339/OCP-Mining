"""What must survive a restart: the clients' requests, our answers and their decisions (SQLite, one file)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from twin import layout

WAITING, ACCEPTED, REFUSED, CANCELLED = "waiting", "accepted", "refused", "cancelled"
MOVES = {WAITING: (ACCEPTED, REFUSED), ACCEPTED: (CANCELLED,)}  # a decision is taken once; an accepted one can be cancelled
TABLE = """create table if not exists requests (
    id integer primary key, client text not null, name text not null, asked_at text not null, day integer not null,
    run text not null, request text not null, status text not null, answer text not null,
    decision text not null, terms text, decided_at text)"""


@dataclass(frozen=True)
class Entry:
    """One request of one client, with its answer."""

    id: int
    client: str  # identity of the client, which a new name does not change
    name: str  # its name when it asked
    asked_at: str
    day: int  # day of the chain it was asked on
    run: dict  # scenario, policy, seed
    request: dict
    status: str  # "yes", "no" or "counter-offer"
    answer: dict
    decision: str
    terms: dict | None  # what was accepted: the request, or the counter-offer; with its recipe
    decided_at: str | None


def path() -> Path:
    return layout.SAVED.parent / "history.db"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    path().parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path(), timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute(TABLE)
    except sqlite3.DatabaseError:
        db.close()
        raise
    return db


def check() -> str | None:
    """None when the file can be used. A damaged one is set aside, never deleted, and a sentence says so."""
    try:
        with closing(_connect()) as db:
            db.execute("select * from requests limit 1").fetchall()
        return None
    except sqlite3.OperationalError as error:  # locked, no right to write...
        return f"The history of requests cannot be used now ({error})."
    except sqlite3.DatabaseError:
        aside = path().with_name(f"history-damaged-{datetime.now():%Y%m%d-%H%M%S}.db")
        path().rename(aside)
        return f"The history of requests could not be read. It was set aside as {aside.name} and a new one was started."


def _entry(row: sqlite3.Row) -> Entry:
    values = dict(row)
    for key in ("run", "request", "answer", "terms"):
        values[key] = json.loads(values[key]) if values[key] else None
    return Entry(**values)


def add(client: str, name: str, day: int, run: dict, request: dict, status: str, answer: dict) -> int:
    """Every answer is kept, whatever the client decides afterwards."""
    with closing(_connect()) as db, db:
        return db.execute(
            "insert into requests (client, name, asked_at, day, run, request, status, answer, decision) "
            "values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (client, name, _now(), day, json.dumps(run), json.dumps(request), status, json.dumps(answer), WAITING),
        ).lastrowid


def decide(id: int, decision: str, terms: dict | None = None) -> None:
    """ValueError when this request was already decided."""
    before = [old for old, new in MOVES.items() if decision in new]
    with closing(_connect()) as db, db:
        done = db.execute(
            f"update requests set decision = ?, decided_at = ?, terms = coalesce(?, terms) "
            f"where id = ? and decision in ({', '.join('?' * len(before))})",
            (decision, _now(), json.dumps(terms) if terms else None, id, *before),
        ).rowcount
    if not done:
        raise ValueError("This request already has its decision.")


def _read(where: str = "", values: tuple = ()) -> list[Entry]:
    with closing(_connect()) as db:
        return [_entry(row) for row in db.execute(f"select * from requests {where} order by id", values)]


def of_client(client: str) -> list[Entry]:
    """Oldest first."""
    return _read("where client = ?", (client,))


def every() -> list[Entry]:
    """Oldest first."""
    return _read()


def accepted() -> list[Entry]:
    return _read("where decision = ?", (ACCEPTED,))


def get(id: int) -> Entry | None:
    return next(iter(_read("where id = ?", (id,))), None)


def past_clients(present: set[str]) -> dict[str, str]:
    """Clients no longer in the chain that have a history: identity -> last known name."""
    return {e.client: e.name for e in _read() if e.client not in present}
