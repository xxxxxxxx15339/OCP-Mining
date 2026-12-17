"""Configure the chain: loading points, washing lines, tanks and clients. Saved on this computer."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import streamlit as st

from twin.constants import FAMILIES, MINES, PLANTS, SITE_NAMES
from twin.layout import CS_LIMIT, MAX_GAP, MAX_LINES, MAX_SOURCES, MAX_TANKS, Layout, Line, Source, default_layout
from webapp.common import current_layout, default_params, page_header, subscripts, use_layout

VERSION = "configure.version"  # a new one empties the tables of what was typed


def key(name: str) -> str:
    return f"configure.{st.session_state.setdefault(VERSION, 0)}.{name}"


def start_again(layout: Layout | None = None) -> None:
    """Forget what was typed; with a layout, use it on every page."""
    if layout is not None:
        use_layout(layout)
        st.session_state["configure.done"] = True
    st.session_state[VERSION] = st.session_state.get(VERSION, 0) + 1


def number(value) -> float:
    """What a table gives for an empty cell is no number: the check of the layout names it."""
    return float("nan") if value is None or pd.isna(value) else float(value)


# ----- loading points -----
def sources_of(layout: Layout, mine: str) -> list[Source]:
    points = layout.of_mine(mine)
    frame = pd.DataFrame([{"Loading point": s.name, "Weight": s.weight, **{f: 100 * x / sum(s.mix) for f, x in zip(FAMILIES, s.mix)}}
                          for s in points])
    with st.expander(f"{SITE_NAMES[mine]} mine: {len(points)} loading point{'s' if len(points) > 1 else ''}", expanded=mine == "SC"):
        edited = st.data_editor(frame, key=key(f"sources.{mine}"), num_rows="dynamic", hide_index=True, width="stretch", column_config={
            "Loading point": st.column_config.TextColumn(required=True, max_chars=24),
            "Weight": st.column_config.NumberColumn(min_value=0.0, format="%.1f", default=10.0, required=True,
                                                    help="Its part of the mine's ore, against the mine's other points."),
            **{f: st.column_config.NumberColumn(f"{f}, %", min_value=0.0, format="%.1f", default=0.0, required=True) for f in FAMILIES}})
        out = [Source(mine, str(r["Loading point"] or "").strip(), number(r["Weight"]), tuple(number(r[f]) for f in FAMILIES))
               for _, r in edited.iterrows()]
        preview(out)
    return out


def preview(points: list[Source]) -> None:
    """The quality these weights and mixes give, on an average day."""
    ok = [s for s in points if s.weight > 0 and np.all(np.isfinite(s.mix)) and sum(s.mix) > 0]
    if not ok:
        return
    chem = np.array([default_params().base_chem(f) for f in FAMILIES])
    rows = [(s.name, s.weight, np.array(s.mix) / sum(s.mix) @ chem) for s in ok]
    total = sum(w for _, w, _ in rows)
    whole = sum(w * c for _, w, c in rows) / total
    st.caption("Average quality: " + "; ".join(f"{name} {w / total:.0%}, P₂O₅ {c[0]:.1f} %, CaO/P₂O₅ {c[1] / c[0]:.2f}" for name, w, c in rows)
               + f". **Whole mine: P₂O₅ {whole[0]:.1f} %, CaO/P₂O₅ {whole[1] / whole[0]:.2f}.**")


# ----- lines and tanks -----
def lines_of(layout: Layout, plant: str) -> list[Line]:
    lines = layout.of_plant(plant)
    with st.container(border=True):
        name, count = st.columns([2, 3], vertical_alignment="center")
        name.markdown(f"**{SITE_NAMES[plant]} washing plant**")
        n = count.segmented_control("Products", list(range(1, MAX_LINES + 1)), default=len(lines), required=True, key=key(f"count.{plant}"),
                                    format_func=lambda x: "One product" if x == 1 else f"{x} separate products", label_visibility="collapsed")
        out = []
        for i in range(n):
            old = lines[i] if i < len(lines) else Line(plant, f"Product {i + 1}", (), 1, 2)
            one, two, three, four = st.columns([2, 5, 1.5, 1.5], vertical_alignment="bottom")
            if n == 1:
                one.markdown("Not separated")
                label, families = "", FAMILIES
                two.caption("Every ore quality goes in the same tanks.")
            else:
                label = one.text_input("Name", old.name or f"Product {i + 1}", key=key(f"line.{plant}.{n}.{i}"), max_chars=24)
                families = two.multiselect("Ore qualities it carries", FAMILIES, [f for f in old.families if len(lines) > 1],
                                           key=key(f"families.{plant}.{n}.{i}"))
            head = three.number_input("Tanks, head", 1, MAX_TANKS, old.head_tanks, key=key(f"head.{plant}.{n}.{i}"))
            terminal = four.number_input("Tanks, terminal", 1, MAX_TANKS, old.terminal_tanks, key=key(f"terminal.{plant}.{n}.{i}"))
            out.append(Line(plant, label.strip(), tuple(f for f in FAMILIES if f in families), int(head), int(terminal)))
    return out


# ----- clients -----
def clients_of(layout: Layout) -> tuple:
    frame = pd.DataFrame([{"Client": c.name, "Consumption": c.demand_kt, "Usual Cs limit": c.cs_limit, "Gap of its plant": c.cs_gap}
                          for c in layout.clients])
    edited = st.data_editor(frame, key=key("clients"), hide_index=True, width="stretch", height=38 + 35 * len(frame), column_config={
        "Client": st.column_config.TextColumn(required=True, max_chars=24),
        "Consumption": st.column_config.NumberColumn("Consumption, kt of P₂O₅ a year", min_value=1.0, format="%.0f", required=True),
        "Usual Cs limit": st.column_config.NumberColumn(min_value=CS_LIMIT[0], max_value=CS_LIMIT[1], step=0.001, format="%.3f", required=True,
                                                        help="The highest Cs it accepts when no request is running."),
        "Gap of its plant": st.column_config.NumberColumn(
            min_value=-MAX_GAP, max_value=MAX_GAP, step=0.001, format="%+.3f", required=True,
            help="Simulation only: what its plant truly measures above or below the prediction. The chain does not know it: "
                 "it learns it from the weekly results.")})
    st.page_link("views/client_requests.py", label="Add or remove a client on the page Client requests", icon=":material/person_add:")
    return tuple(replace(c, name=str(r["Client"] or "").strip(), demand_kt=number(r["Consumption"]), cs_limit=number(r["Usual Cs limit"]),
                         cs_gap=number(r["Gap of its plant"])) for c, (_, r) in zip(layout.clients, edited.iterrows()))


# ----- the page -----
page_header("Configure the chain", "What the chain is made of. A change applies to every page and starts a new run.")
layout = current_layout()
if st.session_state.pop("configure.done", False):
    st.success("Saved on this computer. The next page opened uses it.", icon=":material/check_circle:")
points, products, buyers = st.tabs(["Loading points", "Washing lines and tanks", "Clients"])
with points:
    st.caption(f"Each mine has 1 to {MAX_SOURCES} loading points. A point gives its weight of the mine's ore, with its own mix of the six ore "
               "qualities. In real life both would come from the mine's software.")
    sources = tuple(s for mine in MINES for s in sources_of(layout, mine))
with products:
    st.caption("A plant can keep its products apart, each with its own tanks at the head station. After the pipe everything is one mix: the "
               "tanks of the terminal station only give its size.")
    lines = tuple(line for plant in PLANTS for line in lines_of(layout, plant))
    st.caption(f"In all: {sum(x.head_tanks for x in lines)} tanks at the head station, {sum(x.terminal_tanks for x in lines)} at the terminal station, "
               "5,500 m³ each. One more tank adds its tonnes to the stock the plan can use.")
with buyers:
    clients = clients_of(layout)

new = Layout(sources, lines, clients)
changed, wrong = new != layout, new.problems()
# the tables give shares in %: the same shares are not a change
if changed and replace(new, sources=layout.sources) == layout and all(
        a.name == b.name and a.mine == b.mine and np.isclose(a.weight, b.weight) and np.allclose(np.array(a.mix) / sum(a.mix), np.array(b.mix) / sum(b.mix))
        for a, b in zip(new.sources, layout.sources)) and len(new.sources) == len(layout.sources):
    changed = False
if wrong:
    st.error("  \n".join(subscripts(x) for x in wrong), icon=":material/block:")
elif changed:
    st.info("Not applied yet.", icon=":material/edit:")
save, undo, reset = st.columns(3)
save.button("Apply", key="configure.apply", type="primary", icon=":material/save:", width="stretch", disabled=bool(wrong) or not changed,
            on_click=start_again, args=(new,))
undo.button("Undo what I typed", key="configure.undo", icon=":material/undo:", width="stretch", on_click=start_again)
reset.button("Back to the starting configuration", key="configure.reset", icon=":material/restart_alt:", width="stretch",
             disabled=layout == default_layout(), on_click=start_again, args=(default_layout(),))
