"""Chain page (spec 10.1): indicators, the map, the day's events and the run's charts."""

import time

import plotly.graph_objects as go
import streamlit as st

from twin import store
from twin.desk import Answer
from twin.physical import view
from twin.scenarios import SCENARIOS
from webapp import panels
from webapp.answers import offers
from webapp.chain_map import STOP, Path, chain_svg, node_names, recipe_path
from webapp.common import (
    above_limit, get_run, kept, last_results, page_header, pick_client, plain_event, promised, recent_events,
    run_controls, stocks_by_day, warn_promises,
)
from webapp.map_click import chain_map

SERIES = ("#257de0", "#f47230", "#00a888")  # categorical slots 1 to 3, fixed order
GRAY = "#8c8c8c"
EVENT_ICONS = {"outage": ":material/report:", "plan": ":material/edit_calendar:",
               "alert": ":material/notifications_active:", "correction": ":material/tune:",
               "request": ":material/request_quote:", "late": ":material/schedule:"}
COLOUR_BY = {"ratio": "CaO/P₂O₅", "P2O5": "P₂O₅"}
STEP_SECONDS = 1.0

scenario, policy, days, seed = run_controls()
page_header("Mine-to-Chemistry twin",
            f"From the mines of Khouribga to the clients at Jorf Lasfar. **{SCENARIOS[scenario].title}**, "
            f"planned by **{policy}**, {days} days.")
warn_promises(policy)
run = get_run(scenario, policy, days, seed)
last_day = days - 1
st.session_state.setdefault("playing", False)


def _play() -> None:
    if st.session_state["day"] >= last_day:
        st.session_state["day"] = 0
    st.session_state["playing"], st.session_state["play_at"] = True, time.monotonic()


def _pause() -> None:
    st.session_state["playing"] = False


def metrics(day: int) -> None:
    state = run.states[day]
    totals, clients = state["totals"], [(c, state["jorf"][c.id]) for c in run.layout.clients]
    p2o5 = totals["acid_p2o5_t"]
    cols = st.columns(6)
    over = above_limit(run, day)
    done = (day + 1) // 7
    cols[0].metric("Clients above limit", f"{len(over)} of {len(clients)}" if done else "none yet",
                   f"week ended on day {done * 7 - 1}" if done else "first week in progress",
                   delta_color="inverse" if over else "off", delta_arrow="off",
                   help="Each client has its own Cs limit, judged on the whole week's rock. The two coordinators never plan "
                        "to ship above it; the fixed recipe and local rules can.")
    cs = [(v["cs_week"], c.demand_kt) for c, v in clients if v["cs_week"] is not None]
    cols[1].metric("Mean Cs this week", f"{sum(a * b for a, b in cs) / sum(b for _, b in cs):.3f}" if cs else "none yet",
                   f"{min(a for a, _ in cs):.3f} to {max(a for a, _ in cs):.3f}" if cs else None,
                   delta_color="off", delta_arrow="off",
                   help="t of sulfuric acid per t of P₂O₅, for the rock delivered since the week began. Under it, the "
                        "lowest and the highest client.")
    cols[2].metric("Total cost, $/t P₂O₅", f"${totals['cost_usd'] / p2o5:,.0f}" if p2o5 > 0 else "none",
                   help="Rock, washing, transport, holding and sulfuric acid for the day, per t of P₂O₅ "
                        "delivered to the acid plants.")
    cols[3].metric("Missing, t P₂O₅", f"{totals['missing_p2o5_t']:,.0f}",
                   help="P₂O₅ the clients needed today and did not get.")
    cols[4].metric("Sulfuric acid, kt/day", f"{totals['acid_t'] / 1000:,.1f}",
                   help="Acid the clients' plants need to attack the rock delivered today.")
    cols[5].metric("Water, m³/day", f"{totals['water_m3']:,.0f}", help="Water used to move the rock.")


def recipes() -> dict[int, store.Entry]:
    """Requests with a rock to show: the accepted ones first, then the latest."""
    entries = [e for e in store.every() if e.client in run.params.acid and (e.terms or e.answer.get("plan"))]
    return {e.id: e for e in sorted(entries, key=lambda e: (e.decision != store.ACCEPTED, -e.id))}


def recipe_label(e: store.Entry) -> str:
    cs = (e.terms or e.answer)["request"]["cs"]
    return f"{run.params.name(e.client)}, request {e.id}, Cs {cs:.3f}, {e.decision}"


def chosen_recipe(entries: dict[int, store.Entry]) -> tuple[Path, str] | None:
    """The way of the request chosen, and its rock in words."""
    e = entries.get(st.session_state.get("map.request"))
    if e is None:
        return None
    rocks = offers(Answer.from_dict(e.answer))
    seen = st.session_state.get("map.rock", (None, None))
    name = e.terms["rock"] if e.terms else seen[1] if seen[0] == e.id else None
    name = name if name in rocks else next(iter(rocks))
    rock = rocks[name]
    words = (f"**{name}** rock of request {e.id}: {rock.rock_t:,.0f} t, Cs {rock.cs:.3f}, "
             f"${sum(rock.per_t):,.0f} per t of P₂O₅, acid included.")
    return recipe_path(rock.recipe, e.client, run.layout), words


def deliveries(day: int) -> None:
    """Accepted requests that the run serves, around this day."""
    st.markdown("**Accepted requests**")
    names = {c.id: c.name for c in run.layout.clients}
    shown = [d.request for d in promised().values() if d.request.client in names and d.request.days[1] >= day
             and d.agreed <= day]
    if not shown:
        st.caption("None on this day: every client gets its usual consumption.")
    for r in shown:
        first, last = r.days
        when = f"until day {last}" if first <= day else f"from day {first} to day {last}"
        st.markdown(f":material/request_quote: **{names[r.client]}**: {r.p2o5_t:,.0f} t of P₂O₅, {when}, "
                    f"Cs up to {r.cs:.3f}.")
    st.page_link("views/client_requests.py", label="Client requests", icon=":material/arrow_forward:")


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
    metrics(day)
    entries = recipes()
    if st.session_state.get("map.request") not in entries:
        st.session_state["map.request"] = None
    shown = None
    if entries:
        pick, words = st.columns([2, 3], vertical_alignment="bottom")
        pick.selectbox("Recipe shown on the map", [None, *entries], **kept("map.request"),
                       format_func=lambda i: "None: today's flows" if i is None else recipe_label(entries[i]))
        shown = chosen_recipe(entries)
        if shown:
            words.markdown(shown[1])
    names = node_names(run.layout)
    if st.session_state.get("node") not in names:
        st.session_state["node"] = "plant.Daoui"
    chain_map(chain_svg(view(run), day, colour_by, st.session_state["node"], last_results(run, day), above_limit(run, day),
                        shown and shown[0]))
    st.caption("Click a part of the map to open its details.")
    with st.container(border=True):
        panels.show(run, day, names)
    left, right = st.columns([1, 1], gap="large")
    with left:
        events(day)
    with right:
        deliveries(day)


live()

st.divider()
left, right = st.columns(2)
with left:
    st.markdown("**Weekly Cs of a client against its limit**")
    id = pick_client()
    name = run.params.name(id)
    fig = go.Figure()
    for other in run.params.acid:  # the others stay behind, without a name
        if other != id:
            week = run.weeks[run.weeks.client == other]
            fig.add_scatter(x=week.week * 7 + 6, y=week.cs, mode="lines", line={"color": GRAY, "width": 1}, opacity=0.35,
                            hovertemplate=f"{run.params.name(other)}: %{{y:.3f}}<extra></extra>", showlegend=False)
    week = run.weeks[run.weeks.client == id]
    x = week.week * 7 + 6
    fig.add_scatter(x=x, y=week.ceiling, name="Limit", mode="lines", line_shape="hv",
                    line={"color": GRAY, "width": 2, "dash": "dash"}, hovertemplate="Limit %{y:.3f}<extra></extra>")
    fig.add_scatter(x=x, y=week.cs, name="From the rock delivered", mode="lines+markers", marker={"size": 8},
                    line={"color": SERIES[0], "width": 2}, hovertemplate="Day %{x}: Cs %{y:.3f}<extra></extra>")
    fig.add_scatter(x=x, y=week.measured, name="Measured", mode="markers",
                    marker={"color": SERIES[1], "size": 8, "symbol": "circle-open", "line": {"width": 2}},
                    hovertemplate="Day %{x}: measured %{y:.3f}<extra></extra>")
    above = week[week.above]
    if len(above):
        fig.add_scatter(x=above.week * 7 + 6, y=above.cs, name="Above its limit", mode="markers",
                        marker={"color": STOP, "size": 12, "symbol": "x"})
    fig.update_layout(height=300, margin={"l": 10, "r": 10, "t": 10, "b": 10}, yaxis_title="t acid per t P₂O₅",
                      xaxis_title="Day (end of week)", legend={"orientation": "h", "y": -0.3},
                      xaxis={"range": [-1, days]}, yaxis={"tickformat": ".3f"})
    st.plotly_chart(fig, theme="streamlit", width="stretch")
    st.caption(f"In colour {name}, in grey the other clients. A gap between the two colours that grows shows a change the "
               "twin does not know about.")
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
