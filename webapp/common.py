"""Shared state of the platform: run controls, parameter overrides and the cached runs.

Every page calls run_controls() and get_run(); the overrides live in st.session_state, so a change made on
one page applies to every page. Accepted requests come from the history of requests: the run delivers them.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections import OrderedDict
from dataclasses import replace

import pandas as pd
import streamlit as st

from twin import store
from twin.agents.client import usual_gap
from twin.history import History, past_misses, past_run
from twin.layout import Layout, default_layout, forget_layout, load_layout, save_layout
from twin.params import Params, load
from twin.policies import ABOVE_THIS_WEEK, POLICIES, Plan
from twin.request import WEEK, Delivery, delivery
from twin.run import Run, simulate
from twin.scenarios import SCENARIOS

BANNER = "Synthetic data. Costs are assumptions, not OCP figures."
DEFAULTS = {"scenario": "mea_stop", "policy": "Coordinator with margin", "days": 30, "seed": 0, "day": 15}
DAY_CHOICES = (30, 60, 90)
KEEP_RUNS = 8
HIDDEN_EVENTS = {"washed"}
SUBSCRIPTS = {"P2O5": "P₂O₅", "H2SO4": "H₂SO₄", "SO4": "SO₄", "SiO2": "SiO₂", "CO2": "CO₂"}  # H2SO4 before SO4


# ----- page frame -----
def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(subtitle)
    st.caption(f":material/science: {BANNER}")


def subscripts(text: str) -> str:
    """Engine texts write P2O5; the pages show P₂O₅."""
    for plain, chemical in SUBSCRIPTS.items():
        text = text.replace(plain, chemical)
    return text


# ----- parameters -----
@st.cache_resource
def default_params() -> Params:
    return load()


def overrides() -> dict[str, float]:
    return st.session_state.setdefault("overrides", {})


def current_layout() -> Layout:
    """Sources, lines, tanks and clients in use: the saved configuration, or the starting one."""
    if "layout" not in st.session_state:
        st.session_state["layout"], problem = load_layout()
        if problem:
            st.warning(problem, icon=":material/settings_backup_restore:")
    return st.session_state["layout"]


def use_layout(layout: Layout) -> None:
    """Use this configuration on every page, and keep it for the next start of the platform."""
    if layout == default_layout():
        forget_layout()
    else:
        save_layout(layout)
    st.session_state["layout"] = layout


def current_params() -> Params:
    """Defaults, the configuration of the chain, then the overrides. A value the engine refuses is
    shown, then dropped."""
    params = current_layout().apply(default_params())
    for id, value in list(overrides().items()):
        try:
            params = params.with_overrides({id: value})
        except ValueError as error:
            st.error(f"{error}. This value was not applied.", icon=":material/block:")
            del st.session_state["overrides"][id]
    return params


def set_override(id: str, value: float) -> None:
    if abs(value - default_params()[id]) < 1e-12:
        overrides().pop(id, None)
    else:
        overrides()[id] = float(value)


def reset_overrides() -> None:
    st.session_state["overrides"] = {}
    st.session_state["models"] = {}
    for key in [k for k in st.session_state if str(k).startswith("param.")]:
        del st.session_state[key]


def reset_all() -> None:
    """Back to the starting point of the demo: run settings, day, parameters and models."""
    reset_overrides()
    for key, value in DEFAULTS.items():
        st.session_state[key] = value
    st.session_state["playing"] = False


def chosen_models() -> dict[str, str]:
    return st.session_state.setdefault("models", {})


# ----- run controls and the cached run -----
def kept(name: str) -> dict:
    """Widget arguments that keep its value in st.session_state[name], on every page.
    Streamlit forgets a widget's own key when another page is shown; `name` stays."""
    st.session_state[f"pick.{name}"] = st.session_state[name]
    return {"key": f"pick.{name}", "on_change": _keep, "args": (name,)}


def _keep(name: str) -> None:
    st.session_state[name] = st.session_state[f"pick.{name}"]


def pick_client(where=st) -> str:
    """The client followed on every page. Returns its identity."""
    layout = current_layout()
    ids = [c.id for c in layout.clients]
    if st.session_state.get("client") not in ids:
        st.session_state["client"] = ids[0]
    return where.selectbox("Client", ids, format_func=lambda id: layout.client(id).name, **kept("client"))


def run_controls() -> tuple[str, str, int, int]:
    """Sidebar shared by all pages: scenario, policy, days, seed."""
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)
    with st.sidebar:
        st.subheader("Run")
        scenario = st.selectbox("Scenario", list(SCENARIOS), **kept("scenario"),
                                format_func=lambda k: SCENARIOS[k].title,
                                help="What happens to the chain during the run.")
        st.caption(subscripts(SCENARIOS[scenario].shows))
        policy = st.selectbox("Policy", list(POLICIES), **kept("policy"),
                              help="Who decides each day's orders.")
        days = st.segmented_control("Days", DAY_CHOICES, required=True, **kept("days"))
        seed = st.number_input("Seed", min_value=0, max_value=9999, step=1, **kept("seed"),
                               help="Same seed and same parameters give the same run.")
        changed = len(overrides()) + len(chosen_models())
        if changed:
            st.caption(f"{changed} parameter or model change{'s' if changed > 1 else ''} in force.")
        if changed or any(st.session_state[key] != value for key, value in DEFAULTS.items()):
            st.button("Reset to defaults", key="reset.sidebar", on_click=reset_all, icon=":material/restart_alt:",
                      help="Back to the starting point: the default scenario, policy, days, seed and day, "
                           "with no parameter or model change. Clients and requests stay.")
    clamp_day(int(days))
    problem = store.check()
    if problem:
        st.warning(problem, icon=":material/database:")
    return scenario, policy, int(days), int(seed)


def clamp_day(days: int) -> int:
    day = min(max(int(st.session_state.get("day", DEFAULTS["day"])), 0), days - 1)
    st.session_state["day"] = day
    return day


@st.cache_resource
def _run_store() -> OrderedDict:
    """The last runs, shared by every page and session (oldest first)."""
    return OrderedDict()


@st.cache_resource
def _past_store() -> OrderedDict:
    return OrderedDict()


def _cached(store: OrderedDict, key: tuple, make):
    """The result kept for this key, or made now. The store keeps the last KEEP_RUNS."""
    if key not in store:
        store[key] = make()
    store.move_to_end(key)
    while len(store) > KEEP_RUNS:
        store.popitem(last=False)
    return store[key]


def _changes() -> tuple[dict[str, float], dict[str, str] | None]:
    """Overridden parameters and chosen models, as the engine takes them."""
    params = current_params()
    return {id: params[id] for id in overrides()}, dict(chosen_models()) or None


def get_past(seed: int) -> Run:
    """The 26 weeks before day 0, for this seed and the current configuration, parameters and models."""
    applied, models = _changes()
    layout = current_layout()

    def make() -> Run:
        with st.spinner("Preparing the 26 weeks before the run"):
            return past_run(layout, seed, applied, models)

    return _cached(_past_store(), (seed, layout, repr(sorted(applied.items())), repr(models)), make)


def get_run(scenario: str, policy: str, days: int, seed: int) -> Run:
    """The run for these settings, the current configuration and the accepted requests: from the cache,
    or simulated now with a progress bar."""
    applied, models = _changes()
    layout = current_layout()
    present = {c.id for c in layout.clients}
    served = tuple(d for d in promised().values() if POLICIES[policy].keeps_promises
                   and d.request.client in present and d.agreed + 1 < days)

    def make() -> Run:
        past = get_past(seed)
        bar = st.progress(0.0, text="Simulating day 0")

        def on_day(day: int, total: int) -> None:
            bar.progress((day + 1) / total, text=f"Simulating day {day} of {total - 1}")

        try:
            run = simulate(scenario, policy, days, seed, applied, models, on_day, layout, past=past_misses(past),
                           deliveries=served)
        finally:
            bar.empty()
        run.__dict__["_past"] = past
        return run

    key = (scenario, policy, days, seed, layout, repr(sorted(applied.items())), repr(models), repr(served))
    try:
        return _cached(_run_store(), key, make)
    except (ValueError, RuntimeError, ArithmeticError) as error:
        st.error(f"The run stopped: {error}", icon=":material/error:")
        st.stop()


def usual_gaps(seed: int) -> dict[str, float]:
    """Each client's usual Cs gap, as the 26 weeks before day 0 show it."""
    return {id: usual_gap(misses).value for id, misses in past_misses(get_past(seed)).items()}


def get_history(run: Run) -> History:
    """The 26 weeks before the run, then the run. Made once per run."""
    if "_history" not in run.__dict__:
        run.__dict__["_history"] = History(run, run.__dict__["_past"])
    return run.__dict__["_history"]


# ----- accepted requests -----
def promised() -> dict[int, Delivery]:
    """Accepted requests, by their number in the history. They hold whatever the scenario shown.
    None when the history cannot be read: run_controls() has said so."""
    try:
        return {e.id: delivery(e.terms, e.day) for e in store.accepted()}
    except sqlite3.Error:
        return {}


def run_settings(scenario: str, policy: str, seed: int) -> dict:
    """What an answer depends on, beside the request: written with it, so that an old answer is recognised."""
    applied, models = _changes()
    layout = current_layout()
    unnamed = replace(layout, clients=tuple(replace(c, name=c.id) for c in layout.clients))
    return {
        "scenario": scenario, "policy": policy, "seed": seed,
        "changes": [[k, v] for k, v in sorted({**applied, **(models or {})}.items())],
        "chain": hashlib.sha1(repr(unnamed).encode()).hexdigest()[:12], "reserved": sorted(promised()),
    }


def warn_promises(policy: str) -> None:
    """Two of the policies only know the usual needs: say it when a request was accepted."""
    if promised() and not POLICIES[policy].keeps_promises:
        st.warning(f"The policy {policy} does not deliver the accepted requests: every client gets its usual rock in "
                   "this run. Choose a coordinator in the sidebar to see them delivered.", icon=":material/warning:")


# ----- what the pages read from a run -----
def plan_in_force(run: Run, day: int) -> Plan:
    """The last plan made on or before this day."""
    return [p for p in run.plans if p.day <= day][-1]


def last_results(run: Run, day: int) -> dict[str, float]:
    """The last Cs measured at each client's plant, as known on this day."""
    history, out = get_history(run), {}
    for c in run.layout.clients:
        results = history.cs_results(c.name, day)
        if len(results):
            out[c.id] = float(results.cs.iloc[-1])
    return out


def above_limit(run: Run, day: int) -> list[str]:
    """Clients whose last whole week was above their Cs limit."""
    done = run.weeks[run.weeks.week == (day + 1) // WEEK - 1]
    return list(done.client[done.above])


def recent_events(run: Run, day: int, span: int = 7) -> list[dict]:
    """Events of the last `span` days up to this day, newest first, without routine ones.
    A routine plan that declares the week above the ceiling is not routine."""
    events = [
        e for e in run.ledger.events
        if day - span < e["day"] <= day and e["kind"] not in HIDDEN_EVENTS
        and not (e["kind"] == "plan" and "(planning day)" in e["text"] and ABOVE_THIS_WEEK not in e["text"])
    ]
    return sorted(events, key=lambda e: -e["day"])


def stocks_by_day(run: Run) -> pd.DataFrame:
    """Raw, treated and Jorf stocks in kt, one row per day and stock."""
    names = {"raw_stock_t": "Raw stock at the mines", "treated_stock_t": "Head tanks",
             "jorf_stock_t": "Stock at Jorf Lasfar"}
    frame = run.days.melt(id_vars="day", value_vars=list(names), var_name="stock", value_name="t")
    frame["stock"] = frame["stock"].map(names)
    frame["kt"] = frame["t"] / 1000
    return frame


PLAN_REASONS = {
    "outage": "after a stop or a restart", "ceiling": "after a ceiling change", "price": "after the acid price change",
    "demand": "after the demand change", "correction": "after the Cs correction",
    "request": "after an accepted request",
}


def plain_event(event: dict) -> str:
    """One event in plain words, on one line."""
    text = event["text"].splitlines()[0]
    if event["kind"] == "plan":
        reason = next((words for key, words in PLAN_REASONS.items() if f"({key})" in text), "")
        status = text.rsplit(", ", 1)[-1].replace("meets ceiling", "every Cs limit kept").replace("above ceiling", "above a Cs limit")
        return subscripts(f"New plan {reason}: {status}.".replace(" :", ":"))
    return subscripts(text if text.endswith(".") else text + ".")
