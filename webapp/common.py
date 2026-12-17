"""Shared state of the platform: run controls, parameter overrides and the cached runs.

Every page calls run_controls() and get_run(); the overrides and ceiling changes live in
st.session_state, so a change made on one page applies to every page.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace

import pandas as pd
import streamlit as st

from twin import desk, store
from twin.history import History, past_run
from twin.layout import USUAL_LIMIT, Layout, default_layout, forget_layout, load_layout, save_layout
from twin.params import Params, load
from twin.policies import ABOVE_THIS_WEEK, POLICIES, Plan
from twin.run import Run, simulate
from twin.scenarios import SCENARIOS

BANNER = "Synthetic data. Costs are assumptions, not OCP figures."
DEFAULTS = {"scenario": "mea_stop", "policy": "Coordinator with margin", "days": 30, "seed": 0, "day": 15}
DAY_CHOICES = (30, 60, 90)
KEEP_RUNS = 8
ORDER_POLICY = "Coordinator with margin"  # the policy the order buttons run: it keeps the ceiling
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
    st.session_state["ceiling_changes"] = []
    for key in [k for k in st.session_state if str(k).startswith("param.")]:
        del st.session_state[key]


def reset_all() -> None:
    """Back to the starting point of the demo: run settings, day, parameters, models and ceilings."""
    reset_overrides()
    for key, value in DEFAULTS.items():
        st.session_state[key] = value
    st.session_state["playing"] = False


def chosen_models() -> dict[str, str]:
    return st.session_state.setdefault("models", {})


def ceiling_changes() -> list[tuple[int, str, float]]:
    return st.session_state.setdefault("ceiling_changes", [])


# ----- run controls and the cached run -----
def kept(name: str) -> dict:
    """Widget arguments that keep its value in st.session_state[name], on every page.
    Streamlit forgets a widget's own key when another page is shown; `name` stays."""
    st.session_state[f"pick.{name}"] = st.session_state[name]
    return {"key": f"pick.{name}", "on_change": _keep, "args": (name,)}


def _keep(name: str) -> None:
    st.session_state[name] = st.session_state[f"pick.{name}"]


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
        changed = len(overrides()) + len(chosen_models()) + len(ceiling_changes())
        if changed:
            st.caption(f"{changed} parameter, model or ceiling change{'s' if changed > 1 else ''} in force.")
        if changed or any(st.session_state[key] != value for key, value in DEFAULTS.items()):
            st.button("Reset to defaults", key="reset.sidebar", on_click=reset_all, icon=":material/restart_alt:",
                      help="Back to the starting point: the default scenario, policy, days, seed and day, "
                           "with no parameter, model or ceiling change.")
    clamp_day(int(days))
    return scenario, policy, int(days), int(seed)


def clamp_day(days: int) -> int:
    day = min(max(int(st.session_state.get("day", DEFAULTS["day"])), 0), days - 1)
    st.session_state["day"] = day
    return day


@st.cache_resource
def _run_store() -> OrderedDict:
    """The last runs, shared by every page and session (oldest first)."""
    return OrderedDict()


def _engine_part(layout: Layout) -> Layout:
    """What the simulation reads of a configuration: a new name or a new usual limit needs no new run."""
    plain = (replace(c, name=c.id, cs_gap=0.0, cs_limit=USUAL_LIMIT, since=None) for c in layout.clients)
    return replace(layout, clients=tuple(plain))


def get_run(scenario: str, policy: str, days: int, seed: int) -> Run:
    """The run for these settings and the current overrides and ceiling changes, from the cache
    or simulated now with a progress bar."""
    params = current_params()
    applied = {id: params[id] for id in overrides()}
    layout = current_layout()
    key = (scenario, policy, days, seed, _engine_part(layout), tuple(sorted(applied.items())),
           tuple(sorted(ceiling_changes())), tuple(sorted(chosen_models().items())))
    runs = _run_store()
    if key in runs:
        runs.move_to_end(key)
        if runs[key].layout != layout:
            runs[key] = replace(runs[key], layout=layout)
        return runs[key]
    bar = st.progress(0.0, text="Simulating day 0")

    def on_day(day: int, total: int) -> None:
        bar.progress((day + 1) / total, text=f"Simulating day {day} of {total - 1}")

    try:
        run = simulate(scenario, policy, days, seed, applied, tuple(ceiling_changes()),
                       chosen_models() or None, on_day, layout)
    except (ValueError, RuntimeError, ArithmeticError) as error:
        bar.empty()
        st.error(f"The run stopped: {error}", icon=":material/error:")
        st.stop()
    bar.empty()
    runs[key] = run
    while len(runs) > KEEP_RUNS:
        runs.popitem(last=False)
    return run


def get_history(run: Run) -> History:
    """The 26 weeks before the run, then the run. Made once per run."""
    if "_history" not in run.__dict__:
        with st.spinner("Preparing the 26 weeks before this run"):
            run.__dict__["_history"] = History(run, past_run(run))
    return run.__dict__["_history"]


def usual_gaps(run: Run, day: int) -> dict[str, float]:
    """Each client's usual Cs gap, from the results known on this day."""
    known = run.__dict__.setdefault("_gaps", {})
    if day not in known:
        history = get_history(run)
        known[day] = {c.id: history.gap(c.name, day).value for c in run.layout.clients}
    return known[day]


# ----- accepted requests -----
def promised() -> dict[int, desk.Delivery]:
    """Accepted requests, by their number in the history. They hold whatever the run shown."""
    return {e.id: desk.delivery(e.terms) for e in store.accepted()}


def run_settings(run: Run) -> dict:
    """What an answer depends on, beside the request: written with it, so that an old answer is recognised."""
    return {
        "scenario": run.scenario, "policy": run.policy, "seed": run.seed,
        "changes": [[k, v] for k, v in sorted({**run.overrides, **(run.models or {})}.items())],
        "ceilings": [list(c) for c in sorted(ceiling_changes())], "reserved": sorted(promised()),
    }


# ----- what the pages read from a run -----
def plan_in_force(run: Run, day: int) -> Plan:
    """The last plan made on or before this day."""
    return [p for p in run.plans if p.day <= day][-1]


def recent_events(run: Run, day: int, span: int = 7) -> list[dict]:
    """Events of the last `span` days up to this day, newest first, without routine ones.
    A routine plan that declares the week above the ceiling is not routine."""
    events = [
        e for e in run.ledger.events
        if day - span < e["day"] <= day and e["kind"] not in HIDDEN_EVENTS
        and not (e["kind"] == "plan" and "(planning day)" in e["text"] and ABOVE_THIS_WEEK not in e["text"])
    ]
    return sorted(events, key=lambda e: -e["day"])


def accept_counter(day: int, days: int, ceiling: float) -> None:
    """The client accepts the counter-offer: the new ceiling applies from the next day."""
    when = min(day + 1, days - 1)
    changes = [c for c in ceiling_changes() if not (c[0] == when and c[1] == "A")]
    st.session_state["ceiling_changes"] = changes + [(when, "A", float(ceiling))]


def run_order(ceiling_a: float, ceiling_b: float, acid_price: float, phi: float) -> None:
    """Run limits chosen on the Cs model page: scenario `normal`, policy `Coordinator with margin`,
    both ceilings from day 0, the order's acid price and plant response as overrides, then open the
    Chain page."""
    st.session_state["scenario"] = "normal"
    st.session_state["policy"] = ORDER_POLICY
    st.session_state["ceiling_changes"] = [(0, "A", float(ceiling_a)), (0, "B", float(ceiling_b))]
    set_override("coordinator.acid_price", acid_price)
    set_override("client.phi", phi)
    st.session_state["playing"] = False
    st.switch_page("views/chain.py")


def remove_ceiling_change(change: tuple) -> None:
    st.session_state["ceiling_changes"] = [c for c in ceiling_changes() if c != change]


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
}


def plain_event(event: dict) -> str:
    """One event in plain words, on one line."""
    text = event["text"].splitlines()[0]
    if event["kind"] == "plan":
        reason = next((words for key, words in PLAN_REASONS.items() if f"({key})" in text), "")
        status = text.rsplit(", ", 1)[-1]
        return subscripts(f"New plan {reason}: {status}.".replace(" :", ":"))
    return subscripts(text if text.endswith(".") else text + ".")
