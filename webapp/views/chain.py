"""Chain page (spec 10.1): indicators, the map, the day's events and the run's charts."""

import time

import plotly.graph_objects as go
import streamlit as st

from twin.constants import SITE_NAMES
from twin.scenarios import SCENARIOS
from webapp.chain_map import STOP, chain_svg
from webapp.common import (
    accept_counter,
    ceiling_changes,
    get_run,
    kept,
    page_header,
    plain_event,
    plan_in_force,
    recent_events,
    remove_ceiling_change,
    run_controls,
    stocks_by_day,
    subscripts,
)

SERIES = ("#257de0", "#f47230", "#00a888")  # categorical slots 1 to 3, fixed order
EVENT_ICONS = {"outage": ":material/report:", "plan": ":material/edit_calendar:",
               "alert": ":material/notifications_active:", "correction": ":material/tune:"}
COLOUR_BY = {"ratio": "CaO/P₂O₅", "P2O5": "P₂O₅"}
STEP_SECONDS = 1.0

scenario, policy, days, seed = run_controls()
page_header("Mine-to-Chemistry twin",
            f"From the mines of Khouribga to the clients at Jorf Lasfar. **{SCENARIOS[scenario].title}**, "
            f"planned by **{policy}**, {days} days.")
run = get_run(scenario, policy, days, seed)
last_day = days - 1
st.session_state.setdefault("playing", False)


def _play() -> None:
    if st.session_state["day"] >= last_day:
        st.session_state["day"] = 0
    st.session_state["playing"], st.session_state["play_at"] = True, time.monotonic()


def _pause() -> None:
    st.session_state["playing"] = False


def metrics(state: dict) -> None:
    totals, a = state["totals"], state["jorf"]["A"]
    cs, ceiling = a["cs_week"], a["ceiling"]
    p2o5 = totals["acid_p2o5_t"]
    cols = st.columns(6)
    week_done = state["day"] % 7 == 6  # the ceiling is judged on the whole week
    above = cs is not None and cs > ceiling + 5e-4
    if cs is None:
        cols[0].metric("Cs this week, Client A", "none yet", help="No rock delivered to Client A this week yet.")
    else:
        cols[0].metric("Cs this week, Client A", f"{cs:.3f}", f"{cs - ceiling:+.3f} to ceiling",
                       delta_color="inverse" if week_done or not above else "off", delta_arrow="off",
                       help="t of sulfuric acid per t of P₂O₅, for the rock delivered since the week began.")
    if week_done:
        status, tone = ("broken", "inverse") if above else ("kept", "normal")
    else:
        status, tone = ("week in progress", "off") if above else ("kept so far", "normal")
    cols[1].metric("Ceiling, Client A", f"{ceiling:.3f}", status, delta_color=tone, delta_arrow="off",
                   help="The highest Cs the client accepts, judged on the whole week: it is kept or broken "
                        "on the last day of each week. The two coordinators never plan to ship above it; "
                        "the fixed recipe and local rules can.")
    cols[2].metric("Total cost, $/t P₂O₅", f"${totals['cost_usd'] / p2o5:,.0f}" if p2o5 > 0 else "none",
                   help="Rock, washing, transport, holding and sulfuric acid for the day, per t of P₂O₅ "
                        "delivered to the acid plants.")
    cols[3].metric("Missing, t P₂O₅", f"{totals['missing_p2o5_t']:,.0f}",
                   help="P₂O₅ the clients needed today and did not get.")
    cols[4].metric("Sulfuric acid, kt/day", f"{totals['acid_t'] / 1000:,.1f}",
                   help="Acid the clients' plants need to attack the rock delivered today.")
    cols[5].metric("Water, m³/day", f"{totals['water_m3']:,.0f}", help="Water used to move the rock.")


def counter_offer(day: int) -> None:
    plan = plan_in_force(run, day)
    if plan.counter:
        when = min(day + 1, last_day)
        with st.container(border=True):
            st.markdown(f"**Counter-offer to propose to Client A** (plan of day {plan.day})")
            st.markdown(subscripts(plan.counter["text"]))
            st.caption(f"A proposal, not applied. If Client A accepts, the ceiling becomes "
                       f"{plan.counter['ceiling']:.3f} from day {when} and the run is made again.")
            if st.button("Client accepts", key="accept", type="primary", icon=":material/handshake:"):
                accept_counter(day, days, plan.counter["ceiling"])
                st.session_state["playing"] = False
                st.rerun()  # the whole page: the run changes, not only the live part
    for change in ceiling_changes():
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(f":material/check_circle: {SITE_NAMES[change[1]]}: ceiling **{change[2]:.3f}** "
                      f"from day {change[0]}.")
        if right.button("Remove", key=f"remove.{change}", width="stretch"):
            remove_ceiling_change(change)
            st.rerun()  # the whole page: the run changes, not only the live part


def events(day: int) -> None:
    st.markdown(f"**What happened, days {max(day - 6, 0)} to {day}**")
    shown = recent_events(run, day)
    if not shown:
        st.caption("Nothing unusual. The chain ran as planned.")
    for e in shown:
        st.markdown(f"{EVENT_ICONS.get(e['kind'], ':material/info:')} **Day {e['day']}** {plain_event(e)}")


ticking = st.session_state["playing"]


@st.fragment(run_every=STEP_SECONDS if ticking else None)
def live() -> None:
    if st.session_state["playing"] != ticking:  # Play or Pause pressed: restart with the new timer
        st.rerun()
    if ticking and time.monotonic() - st.session_state.get("play_at", 0.0) >= 0.9 * STEP_SECONDS:
        st.session_state["day"] = min(st.session_state["day"] + 1, last_day)
        st.session_state["play_at"] = time.monotonic()
        if st.session_state["day"] >= last_day:
            st.session_state["playing"] = False
    play, slider, colour = st.columns([1, 6, 2], vertical_alignment="bottom")
    if ticking:
        play.button("Pause", key="pause", on_click=_pause, icon=":material/pause:", width="stretch")
    else:
        play.button("Play", key="play", on_click=_play, icon=":material/play_arrow:", width="stretch")
    day = slider.slider(f"Day, 0 to {last_day}", 0, last_day, disabled=ticking, **kept("day"))
    colour_by = colour.segmented_control("Line colour", list(COLOUR_BY), format_func=COLOUR_BY.get,
                                         key="colour_by", default="ratio", required=True)
    state = run.states[day]
    metrics(state)
    # st.html drops SVG (its sanitiser keeps HTML only); Markdown keeps it inline, so it follows the theme.
    st.markdown(chain_svg(state, colour_by), unsafe_allow_html=True)
    left, right = st.columns([1, 1], gap="large")
    with left:
        events(day)
    with right:
        counter_offer(day)


live()

st.divider()
left, right = st.columns(2)
with left:
    st.markdown("**Weekly Cs against the ceiling**")
    st.caption("Filled dots: Cs computed from the rock delivered. Open circles: Cs the plants measured. "
               "A gap that stays shows a change the twin does not know about.")
    fig = go.Figure()
    for (client, name), color in zip((("A", "Client A"), ("B", "Other clients")), SERIES):
        week = run.weeks[run.weeks.client == client]
        x = week.week * 7 + 6
        fig.add_scatter(x=x, y=week.cs, name=name, mode="lines+markers", line={"color": color, "width": 2},
                        marker={"size": 8}, hovertemplate="Day %{x}: Cs %{y:.3f}<extra>" + name + "</extra>")
        # The plants' measurement: quieter, same colour. A gap that persists is a hidden change.
        fig.add_scatter(x=x, y=week.measured, name=f"{name}, measured", mode="markers",
                        marker={"color": color, "size": 8, "symbol": "circle-open", "line": {"width": 2}},
                        opacity=0.7, hovertemplate="Day %{x}: measured Cs %{y:.3f}<extra>" + name + "</extra>")
        if client == "A":
            fig.add_scatter(x=x, y=week.ceiling, name="Ceiling, Client A", mode="lines", line_shape="hv",
                            line={"color": "gray", "width": 2, "dash": "dash"},
                            hovertemplate="Day %{x}: ceiling %{y:.3f}<extra></extra>")
        above = week[week.above]
        if len(above):
            fig.add_scatter(x=above.week * 7 + 6, y=above.cs, name=f"{name} above its ceiling", mode="markers",
                            marker={"color": STOP, "size": 12, "symbol": "x"})
    fig.update_layout(height=300, margin={"l": 10, "r": 10, "t": 10, "b": 10}, yaxis_title="t acid per t P₂O₅",
                      xaxis_title="Day (end of week)", legend={"orientation": "h", "y": -0.3},
                      xaxis={"range": [-1, days]}, yaxis={"tickformat": ".3f"})
    st.plotly_chart(fig, theme="streamlit", width="stretch")
with right:
    st.markdown("**Stocks by day**")
    stocks = stocks_by_day(run)
    fig = go.Figure()
    for (name, rows), color in zip(stocks.groupby("stock", sort=False), SERIES):
        fig.add_scatter(x=rows.day, y=rows.kt, name=name, mode="lines", line={"color": color, "width": 2},
                        hovertemplate="Day %{x}: %{y:,.0f} kt<extra>" + name + "</extra>")
    fig.update_layout(height=300, margin={"l": 10, "r": 10, "t": 10, "b": 10}, yaxis_title="kt (dry)",
                      xaxis_title="Day", legend={"orientation": "h", "y": -0.3}, xaxis={"range": [-1, days]},
                      hovermode="x unified")
    st.plotly_chart(fig, theme="streamlit", width="stretch")
