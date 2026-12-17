"""Lot trace page (spec 10.5): where one batch shipped to a client comes from, back to the mines."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin.chemistry import client_cs
from twin.constants import EXPORT, FAMILIES, SITE_NAMES
from twin.lot import Lot
from twin.trace import contributions
from webapp.common import get_run, page_header, run_controls

STAGES = {"extraction": "Mined", "screening": "Screened", "raw_stock": "Opening stock at the mine",
          "washing": "Washing plant", "blending": "Head tanks", "washing_reject": "Washing rejects"}
ROUTES = {"bypass": "not washed", "LS": "light wash", "LF": "full wash", "ore": ""}
COLUMNS = ("Ore family", "Mine", "Plant and route", "Corridor", "Client")
NODE = "#2387a8"  # the platform's accent; links stay neutral
OPENING = "Opening stock"


def opening(lot: Lot) -> bool:
    return lot.id.startswith(("RAW0-", "START-"))


def shipped(run, client: str) -> list[Lot]:
    """Batches made for this client, opening stock at Jorf (without history) left out."""
    return [lot for lot in run.ledger.lots.values()
            if lot.stage == "blending" and not lot.id.startswith("START-JORF-") and lot.site == client]


def corridor(lot: Lot) -> str:
    return "Rail, after the dryers" if "rail" in lot.id else "Pipeline"


def batch_label(lot: Lot) -> str:
    when = "In transit at the start" if lot.id.startswith("START-") else f"Day {lot.day_made}"
    return f"{when}, {corridor(lot).split(',')[0].lower()}, {lot.tonnes:,.0f} t"


def node(lot: Lot, batch: Lot) -> tuple[int, str] | None:
    """The Sankey column and node a lot belongs to; None for lots folded into the next one."""
    if opening(lot) and lot.id != batch.id:
        return 1, OPENING
    if lot.stage in ("extraction", "screening"):
        return 1, SITE_NAMES[lot.site]
    if lot.stage == "washing":
        return 2, f"{SITE_NAMES[lot.site]}, {ROUTES.get(lot.route, lot.route)}"
    if lot.id == batch.id:
        return 3, corridor(lot)
    return None


def sankey(run, batch: Lot, links: pd.DataFrame) -> go.Figure:
    lots = run.ledger.lots
    flows: dict[tuple, float] = {}

    def add(a, b, t):
        if a != b:
            flows[(a, b)] = flows.get((a, b), 0.0) + t

    for parent, child, t in links.itertuples(index=False):
        p, c = node(lots[parent], batch), node(lots[child], batch)
        if p is not None and c is not None:
            add(p, c, t)
        if not lots[parent].parents and lots[parent].family in FAMILIES:  # where ore enters the chain
            add((0, lots[parent].family), p, t)
    add(node(batch, batch), (4, run.params.name(batch.site)), batch.tonnes)
    names = sorted({n for pair in flows for n in pair})
    index = {n: i for i, n in enumerate(names)}
    fig = go.Figure(go.Sankey(
        arrangement="snap",
        node={"label": [n[1] for n in names], "color": NODE, "pad": 14, "thickness": 14,
              "line": {"width": 0}, "hovertemplate": "%{label}: %{value:,.0f} t<extra></extra>"},
        link={"source": [index[a] for a, _ in flows], "target": [index[b] for _, b in flows],
              "value": list(flows.values()), "color": "rgba(128,128,128,0.3)",
              "hovertemplate": "%{source.label} to %{target.label}: %{value:,.0f} t<extra></extra>"},
    ))
    fig.update_layout(height=460, margin={"l": 10, "r": 10, "t": 30, "b": 10}, font={"size": 13})
    present = sorted({n[0] for n in names})  # a batch of opening stock skips some columns
    for i, column in enumerate(present):
        anchor = "left" if i == 0 else "right" if i == len(present) - 1 else "center"
        fig.add_annotation(x=i / (len(present) - 1), y=1.06, xref="paper", yref="paper",
                           text=f"<b>{COLUMNS[column]}</b>", showarrow=False, xanchor=anchor)
    return fig


def ancestors(run, batch: Lot, links: pd.DataFrame) -> pd.DataFrame:
    lots = run.ledger.lots
    belongs = links.groupby("parent").tonnes.sum()
    rows = []
    for id, t in belongs.items():
        lot = lots[id]
        stage = OPENING if opening(lot) else STAGES.get(lot.stage, lot.stage)
        where = run.params.name(lot.site) if lot.stage == "blending" else SITE_NAMES[lot.site]
        rows.append({"Stage": stage, "Lot": id, "Where": where, "Family": lot.family,
                     "Route": ROUTES.get(lot.route, lot.route), "Day": lot.day_made,
                     "Tonnes in this batch": t, "Tonnes of the lot": float(lot.tonnes),
                     "P₂O₅ %": float(lot.chem[0]), "CaO/P₂O₅": float(lot.chem[1] / lot.chem[0])})
    order = {name: i for i, name in enumerate((*STAGES.values(), OPENING))}
    frame = pd.DataFrame(rows)
    return frame.sort_values(["Day", "Stage"], key=lambda c: c.map(order) if c.name == "Stage" else c,
                             ascending=[False, True], ignore_index=True)


scenario, policy, days, seed = run_controls()
page_header("Lot trace", "Pick a batch shipped to a client in the current run, and follow it back to the mines.")
run = get_run(scenario, policy, days, seed)

left, right = st.columns([1, 2])
client = left.selectbox("Client", run.params.everyone, format_func=run.params.name, key="trace.client")
batches = sorted(shipped(run, client), key=lambda lot: (lot.day_made, lot.id))
if not batches:
    st.info("No batch was sent to this client in this run.", icon=":material/info:")
    st.stop()
near = min(range(len(batches)), key=lambda i: abs(batches[i].day_made - st.session_state["day"]))
picked = right.selectbox("Batch", range(len(batches)), index=near, format_func=lambda i: batch_label(batches[i]),
                         key=f"trace.batch.{client}", help="Batches are made in the head tanks each day, one per "
                         "client and corridor. Opening stock at Jorf Lasfar has no history and is left out.")
batch = batches[picked]
links = contributions(run.ledger, batch.id)

cols = st.columns(5 if client == EXPORT else 6)
cols[0].metric("Tonnes", f"{batch.tonnes:,.0f}")
cols[1].metric("Day made", "Before day 0" if batch.day_made < 0 else str(batch.day_made))
cols[2].metric("Corridor", corridor(batch).split(",")[0])
cols[3].metric("P₂O₅", f"{batch.chem[0]:.2f} %")
cols[4].metric("CaO/P₂O₅", f"{batch.chem[1] / batch.chem[0]:.3f}")
if client != EXPORT:
    cs = client_cs(batch.chem, run.beliefs[st.session_state["day"]], client)
    cols[5].metric("Cs expected", f"{cs:.3f}", help="t of sulfuric acid per t of P₂O₅ at its plant: predicted from "
                   "the batch's chemistry, plus this client's usual gap.")
st.caption(f"Lot {batch.id}")

if links.empty:
    st.info("This batch was already in transit at the start of the run: it has no history in the twin.",
            icon=":material/history_toggle_off:")
    st.stop()
st.plotly_chart(sankey(run, batch, links), theme="streamlit", width="stretch")
st.caption("Width is the tonnes of each source that really ended in this batch. A washed lot needs more feed "
           "than it gives, so the columns before the plants carry the rejects too.")

st.subheader("Where it comes from, lot by lot")
table = ancestors(run, batch, links)
stage = st.segmented_control("Stage", ["All", *dict.fromkeys(table.Stage)], default="All", required=True,
                             key="trace.stage")
shown = table if stage == "All" else table[table.Stage == stage]
st.dataframe(shown, hide_index=True, width="stretch", column_config={
    "Tonnes in this batch": st.column_config.NumberColumn(format="%.0f"),
    "Tonnes of the lot": st.column_config.NumberColumn(format="%.0f"),
    "P₂O₅ %": st.column_config.NumberColumn(format="%.2f"),
    "CaO/P₂O₅": st.column_config.NumberColumn(format="%.3f"),
})
