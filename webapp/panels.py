"""Details of one part of the chain: today, its history, its statistics, and how each number is obtained.

Tonnes, flows and levels would come from the sensors (PI) in real time, the chemistry from the laboratory (LIMS),
known the next day. Here both are simulated, as if stored daily.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin import store
from twin.constants import ELEMENTS, EXPORT, SITE_NAMES
from twin.history import ALL, REJECTS, RECEIVED, WHOLE_MINE, History, known, statistics
from twin.physical import PIPE_KM, Physical, Rock, view
from twin.request import Request
from webapp.common import get_history, kept, subscripts

LINE = "#257de0"
GRAY = "#8c8c8c"
ROUTES = {"bypass": "Not washed", "LS": "Light wash", "LF": "Full wash"}
WINDOWS = {30: "30 days", 90: "90 days", 400: "All"}
RATIO = "CaO/P2O5"
HOW = {
    "mine": "Each loading point gives its part of the mine's tonnes: its weight times its mix of the six ore qualities, "
            "with a small daily variation. The points always add up to the mine. In real life the weights and the quality "
            "would come from the mine's software.",
    "raw": "Yesterday's level, plus the ore mined, minus the ore taken by the washing plants. The quality is the mix of what "
           "is in the stock.",
    "plant": "Read from the real lots of the run: each washed lot knows the ore it came from. P2O5 out = P2O5 in + gain of "
             "the wash. Product = ore × P2O5 recovery × P2O5 in ÷ P2O5 out. Rejects = ore − product, for the tonnes and for "
             "each element.",
    "head": "The washed stock of each product, shared between the plant and the head station by capacity. Each product has its "
            "own tanks, which fill one after the other.",
    "pipe": "All the products leave the head station as one mix. Slurry m³ = dry tonnes ÷ 0.951. The pipe is always full: "
            "what is not slurry is water. Meters: dry tonnes = flow × density × solids, with a small reading error.",
    "terminal": "The mix that arrived and that the clients have not used yet, shared between the station and the clients' own "
                "tanks by capacity.",
    "client": "Rock used = what its plant needs in P2O5 ÷ the grade of its rock. Its Cs is measured on each week's rock. "
              "Usual gap = mean of measured − predicted over its last 26 weeks, which is counted when its rock is chosen.",
    "export": "Yesterday's stock, plus the rock received, minus the rock shipped.",
    "dryers": "Rock dried for the train: ore of the MEA mine and washed rock.",
}


def unit(element: str) -> str:
    return "ppm" if element == "Cd" else "" if element == RATIO else "%"


def named(element: str) -> str:
    return f"{subscripts(element)}, {unit(element)}".rstrip(", ")


def quality(rock: Rock) -> dict[str, str]:
    if rock.chem is None:
        return {named(e): "" for e in (*ELEMENTS, RATIO)}
    return {**{named(e): f"{x:.{1 if e == 'Cd' else 2}f}" for e, x in zip(ELEMENTS, rock.chem)},
            named(RATIO): f"{rock.ratio:.3f}"}


def table(rows: list[tuple[dict, Rock]], tonnes: str = "Tonnes") -> None:
    st.dataframe(pd.DataFrame([{**first, tonnes: f"{rock.t:,.0f}", **quality(rock)} for first, rock in rows]),
                 hide_index=True, width="stretch")


def metrics(*items: tuple) -> None:
    for col, (label, value, *more) in zip(st.columns(max(len(items), 4)), items):
        col.metric(label, value, *more, delta_color="off", delta_arrow="off")


def sum_rocks(rocks) -> Rock:
    rocks = [r for r in rocks if r.t > 0]
    t = sum(r.t for r in rocks)
    return Rock(t, sum(r.t * r.chem for r in rocks) / t if t > 0 else None)


# ----- today, one function per kind of part -----
def mine(v: Physical, day: int, name: str) -> None:
    state, points = v.run.states[day]["mines"][name], v.sources(day, name)
    whole = v.mined(day, name)
    metrics(("Mined today", f"{whole.t / 1000:,.1f} kt"), ("Capacity", f"{state['capacity'] / 1000:,.1f} kt/day"),
            ("Loading points", str(len(points))))
    table([*(({"Loading point": s.name, "Weight": f"{s.share:.0%}"}, s.rock) for s in points),
           ({"Loading point": WHOLE_MINE, "Weight": "100%" if whole.t > 0 else ""}, whole)])


def raw(v: Physical, day: int, name: str) -> None:
    state, held = v.run.states[day]["raw"][name], v.raw(day, name)
    metrics(("In stock", f"{state['t'] / 1000:,.0f} kt"), ("Full", f"{state['t'] / state['capacity']:.0%}" if state["capacity"] else "0%"),
            ("Ore qualities", str(sum(r.t > 0 for r in held.values()))))
    table([*(({"Ore quality": f}, r) for f, r in held.items() if r.t > 0), ({"Ore quality": ALL}, sum_rocks(held.values()))])
    with st.popover("Open in the stock system (example)", icon=":material/open_in_new:"):
        st.markdown(f"**Example only, not connected.** This link would open the real stock card of {SITE_NAMES[name]} in OCP's "
                    "stock system: level, last survey, movements of the day.")
        st.code(f"https://stock.example/khouribga/{SITE_NAMES[name].lower().replace(' ', '-')}", language=None)


def plant(v: Physical, day: int, name: str) -> None:
    w = v.washing(day, name)
    if w.feed.t <= 0:
        st.info("Nothing washed on this day.", icon=":material/pause_circle:")
        return
    p_in, p_out = w.feed.t * w.feed.chem[0], w.product.t * w.product.chem[0]
    metrics(("Ore received", f"{w.feed.t / 1000:,.1f} kt"), ("Product", f"{w.product.t / 1000:,.1f} kt", f"{w.yield_:.0%} of the ore"),
            ("Rejects", f"{w.reject.t / 1000:,.1f} kt"), ("P₂O₅ kept", f"{p_out / p_in:.1%}"),
            ("P₂O₅ out, %", f"{w.product.chem[0]:.1f}", f"{w.feed.chem[0]:.1f} in the ore"))
    rows = [({"Step": "1. Ore received", "Detail": f"from {SITE_NAMES[m]}"}, r) for m, r in w.received.items()]
    rows += [({"Step": "2. Ore quality", "Detail": f}, r) for f, r in w.qualities.items()]
    for route, x in w.routes.items():
        rows.append(({"Step": f"3. {ROUTES[route]}", "Detail": "ore in"}, x.feed))
        rows.append(({"Step": f"3. {ROUTES[route]}", "Detail": "product"}, x.product))
        if x.reject.t > 0:
            rows.append(({"Step": f"3. {ROUTES[route]}", "Detail": "rejects"}, x.reject))
    rows += [({"Step": "4. To the head station", "Detail": label}, r) for label, r in w.lines.items()]
    table(rows)
    slurry = w.product.t / v.dry_density
    off = abs(p_in - p_out - (w.reject.t * w.reject.chem[0] if w.reject.t > 0 else 0.0)) / p_in
    st.caption(f"Slurry pumped to the head station: {slurry:,.0f} m³. Balance: {w.feed.t:,.0f} t of ore = {w.product.t:,.0f} t of "
               f"product + {w.reject.t:,.0f} t of rejects; P₂O₅ {'closes' if off < 1e-6 else f'is off by {off:.2%}'}.")


def head(v: Physical, day: int, _: str) -> None:
    tanks, waiting = v.head_tanks(day), v.plant_stock(day)
    metrics(("In the tanks", f"{sum(t.rock.t for t in tanks) / 1000:,.1f} kt"), ("Tanks", str(len(tanks))),
            ("Still at the plants", f"{sum(r.t for r in waiting.values()) / 1000:,.1f} kt"))
    rows = []
    for line in v.layout.lines:
        own = [t for t in tanks if t.line == line.label]
        rows.append(({"Product": line.label, "Tanks": len(own), "Full": f"{sum(t.rock.t for t in own) / sum(t.capacity_t for t in own):.0%}"},
                     sum_rocks(t.rock for t in own)))
    table(rows)


def pipe(v: Physical, day: int, _: str) -> None:
    state, mix = v.run.states[day]["pipeline"], v.mixed(day)
    meter, pumped = v.meter("pipe", day, mix.t), v.pumped(day)
    inside = sum(s.t for s in v.pipe(day))
    load = f"{state['t'] / state['capacity']:.0%} of capacity" if state["capacity"] else None
    metrics(("Rock pumped today", f"{mix.t / 1000:,.1f} kt", load), ("Flow meter", f"{meter.flow:,.0f} m³/h"),
            ("Density meter", f"{meter.density:,.0f} g/L" if meter.flow else "no slurry"),
            ("Tonnes by the meters", f"{meter.tonnes / 1000:,.1f} kt"), ("Rock on its way", f"{inside / 1000:,.0f} kt", f"{PIPE_KM:.0f} km"))
    total = sum(s.t for s in pumped if s.kind == "slurry")
    table([({"Pumped today": "The mix", "Slurry, m³": f"{sum(s.m3 for s in pumped if s.kind == 'slurry'):,.0f}",
             "Water, m³": f"{sum(s.m3 for s in pumped if s.kind == 'water'):,.0f}"}, mix)])
    if total > 0:
        st.caption("Fed today by: " + ", ".join(f"{s.line} {s.t / total:.0%}" for s in pumped if s.kind == "slurry") + ".")


def terminal(v: Physical, day: int, _: str) -> None:
    tanks = v.terminal_tanks(day)
    held = sum_rocks(t.rock for t in tanks)
    metrics(("In the tanks", f"{held.t / 1000:,.1f} kt"), ("Full", f"{held.t / sum(t.capacity_t for t in tanks):.0%}"),
            ("Tanks", str(len(tanks))))
    table([({"Stock": "The mix"}, held)])


def client(v: Physical, day: int, name: str) -> None:
    c = next(x for x in v.clients(day) if x.name == name)
    results, gap = get_history(v.run).cs_results(name, day), get_history(v.run).gap(name, day)
    limit = v.run.states[day]["jorf"][c.id]["ceiling"]
    metrics(("Rock used today", f"{c.rock.t / 1000:,.1f} kt", f"{c.by_train_t / 1000:,.1f} kt by train" if c.by_train_t > 1 else None),
            ("Cs limit today", f"{limit:.3f}"),
            ("Last measured Cs", f"{results.cs.iloc[-1]:.3f}" if len(results) else "none yet", f"usual gap {gap.value:+.3f}"),
            ("Flow meter", f"{c.meter.flow:,.0f} m³/h"), ("Density meter", f"{c.meter.density:,.0f} g/L" if c.meter.flow else "no slurry"),
            ("Tonnes by the meters", f"{c.meter.tonnes / 1000:,.1f} kt"))
    table([({"Rock": "Used today"}, c.rock)])
    asked = store.of_client(c.id)
    if asked:
        last = asked[-1]
        r = Request(**last.request)
        st.caption(f"{len(asked)} request{'s' if len(asked) > 1 else ''}. The last, on day {last.day}: {r.p2o5_t:,.0f} t of P₂O₅ with "
                   f"a Cs up to {r.cs:.3f}. Answer: {last.status}; decision: {last.decision}.")

    def open_requests() -> None:
        st.session_state["client"] = c.id

    if st.button("Its requests and answers", key="panel.requests", icon=":material/request_quote:", on_click=open_requests):
        st.switch_page("views/client_requests.py")


def export(v: Physical, day: int, _: str) -> None:
    state = v.run.states[day]["jorf"][EXPORT]
    metrics(("In stock", f"{state['t'] / 1000:,.1f} kt"), ("Used today", f"{state['used_t'] / 1000:,.1f} kt"),
            ("Days held", "" if state["days"] is None else f"{state['days']:.1f}"))
    table([({"Stock": "Export rock"}, sum_rocks(v.jorf(day)[EXPORT].values()))])


def dryers(v: Physical, day: int, _: str) -> None:
    state = v.run.states[day]["dryers"]
    metrics(("Dried today", f"{state['t'] / 1000:,.1f} kt"), ("Capacity", f"{state['capacity'] / 1000:,.1f} kt/day"))


TODAY = {"mine": mine, "raw": raw, "plant": plant, "head": head, "pipe": pipe, "terminal": terminal, "client": client,
         "export": export, "dryers": dryers}


# ----- the past -----
def past(history: History, node: str, day: int) -> None:
    frame = history.of(node)
    items = list(dict.fromkeys(frame.item))
    first = next((i for i in (WHOLE_MINE, ALL, RECEIVED) if i in items), items[0])
    items = [first, *(i for i in items if i != first and i != REJECTS), *([REJECTS] if REJECTS in items else [])]
    cols = st.columns([2, 2, 2], vertical_alignment="bottom")
    item = cols[0].selectbox("Of", items, key=f"past.item.{node}") if len(items) > 1 else first
    tags = list(dict.fromkeys(frame[frame.item == item].tag))
    tag = cols[1].selectbox("History of", tags, key=f"past.tag.{node}.{item}", format_func=subscripts)
    window = cols[2].segmented_control("Period", list(WINDOWS), format_func=WINDOWS.get, default=90, required=True,
                                       key="past.window")
    part = known(frame, day)
    part = part[(part.item == item) & (part.tag == tag) & (part.day > day - window)]
    if part.empty:
        st.caption("No value yet.")
    else:
        source, measure = part.source.iloc[-1], part.unit.iloc[-1]
        fig = go.Figure(go.Scatter(x=part.day, y=part.value, mode="lines", line={"color": LINE, "width": 2},
                                   hovertemplate="Day %{x}: %{y:,.4~g} " + measure + "<extra></extra>"))
        if part.day.min() < 0:
            fig.add_vline(x=-0.5, line={"color": GRAY, "width": 1, "dash": "dot"}, annotation_text="the run starts",
                          annotation_position="top left")
        fig.update_layout(height=240, margin={"l": 10, "r": 10, "t": 20, "b": 10}, xaxis_title="Day",
                          yaxis={"title": f"{subscripts(tag)}, {measure}".rstrip(", "), "tickformat": "~g"})
        st.plotly_chart(fig, theme="streamlit", width="stretch", key=f"past.chart.{node}")
        st.caption(f"Simulated, as if stored daily. Source in real life: {'sensors (PI), in real time' if source == 'PI' else 'laboratory (LIMS), results the next day'}.")
    stats = statistics(frame, item, day, window)
    if len(stats):
        st.markdown(f"**Statistics of the chemistry, {WINDOWS[window].lower()}**")
        shown = pd.DataFrame({
            "Element": [named(e) for e in stats.index], "Last": stats["last"], "Mean": stats["mean"], "Spread (SD)": stats["sd"],
            "Min": stats["min"], "Median": stats["median"], "Max": stats["max"], "Trend, 30 days": stats["trend"]})
        st.dataframe(shown, hide_index=True, width="stretch", column_config={
            **{c: st.column_config.NumberColumn(format="%.2f") for c in shown.columns[1:-1]},
            "Trend, 30 days": st.column_config.NumberColumn(format="%+.2f")})


def show(run, day: int, names: dict[str, str]) -> None:
    """The part chosen on the map or in the list: st.session_state["node"]."""
    title, pick = st.columns([3, 2], vertical_alignment="bottom")
    node = pick.selectbox("Details of", list(names), format_func=names.get, **kept("node"))
    title.subheader(names[node])
    kind, _, name = node.partition(".")
    today, before = st.tabs([f"Day {day}", "History and statistics"])
    with today:
        TODAY[kind](view(run), day, name)
        with st.expander("How it is computed", icon=":material/function:"):
            st.markdown(subscripts(HOW[kind]))
    with before:
        past(get_history(run), node, day)
