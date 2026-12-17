"""Cs model page: the Cs of a rock from its elements, and the rocks that give one client a demanded Cs."""

import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin.constants import CS_MARGIN, ELEMENTS, SITE_NAMES
from twin.cs_model import CsModel
from twin.planner.profiles import Backward, Profile, backward
from twin.planner.yearly import YearPlan
from twin.scenarios import SCENARIOS
from webapp import cs_v2
from webapp.common import (
    DEFAULTS,
    chosen_models,
    current_params,
    overrides,
    page_header,
    pick_client,
    subscripts,
    usual_gaps,
)

ORANGE, GRAY = "#f47230", "#8c8c8c"
COST_SCALE = [
    "#84b9f3",
    "#338ced",
    "#1757ac",
]  # one hue, light to dark: cheap to expensive
VISIBLE = tuple(e for e in ELEMENTS if e != "Cd")
TODAY = "Today's rock"
MODES = {"at most": "At most", "close to": "Close to"}
WASHING = {
    "bypass": "Not washed",
    "LS": "Light wash",
    "LF": "Full wash",
    "direct": "Not washed, dried",
}


@st.cache_resource(
    max_entries=32, show_spinner="Looking for the rocks the chain can deliver"
)
def _backward(
    applied: tuple,
    models: tuple,
    gaps: tuple,
    clients: tuple,
    client: str,
    demand: float,
    mode: str,
) -> Backward:
    params = replace(current_params(), gaps=dict(gaps))
    return backward(params, client, demand, mode=mode, models=dict(models) or None)


def limit_in_force(params, client: str) -> float:
    """The client's usual limit, or the one the scenario gives it on the day chosen."""
    scenario = SCENARIOS[st.session_state.get("scenario", DEFAULTS["scenario"])]
    day = st.session_state.get("day", DEFAULTS["day"])
    changed = [
        c.value
        for c in scenario.changes
        if c.kind == "ceiling" and c.target in ("", client) and c.day <= day
    ]
    return changed[-1] if changed else params.client(client).cs_limit


# ----- Cs -> profiles -----
def flows_of(x: Profile, client: str) -> dict[tuple, float]:
    """(class, corridor) -> Mt a year of this client's rock."""
    return {
        (cls, corridor): t
        for (cls, corridor, j), t in x.plan.flows.items()
        if j == client and t > 0
    }


def washed_share(x: Profile, client: str) -> float:
    flows = flows_of(x, client)
    return sum(t for (cls, _), t in flows.items() if cls[2] in ("LS", "LF")) / sum(
        flows.values()
    )


def extra_usd(x: Profile, cheapest: Profile, share: float) -> float:
    """What the chain pays more than with the cheapest rock, per t of this client's P2O5."""
    return (x.total - cheapest.total) / share


def profiles_chart(b: Backward, model: CsModel, gap: float, share: float) -> None:
    """Every rock the chain can deliver; the marks that matter are named, the rest is the colour of its cost."""
    chem, extra = (
        np.array([x.chem for x in b.profiles]),
        [extra_usd(x, b.best, share) for x in b.profiles],
    )
    fig = go.Figure(
        go.Scatter(
            x=chem[:, 0],
            y=chem[:, 1],
            mode="markers",
            name="Possible rocks",
            marker={
                "size": 8,
                "color": extra,
                "colorscale": COST_SCALE,
                "line": {"width": 0.5, "color": "rgba(255,255,255,0.7)"},
                "colorbar": {
                    "title": {"text": "Extra $/t"},
                    "thickness": 12,
                    "tickprefix": "+$",
                    "outlinewidth": 0,
                },
            },
            customdata=np.column_stack([[x.cs for x in b.profiles], extra]),
            hovertemplate="P₂O₅ %{x:.2f} %, CaO %{y:.2f} %<br>Cs %{customdata[0]:.3f}, +$%{customdata[1]:,.1f} /t<extra></extra>",
        )
    )
    xs = np.linspace(min(chem[:, 0].min(), b.today.chem[0]), chem[:, 0].max(), 50)
    ys = model.cao_for(b.demand - gap, xs, b.best.chem)
    seen = (ys >= min(chem[:, 1].min(), b.today.chem[1]) - 0.3) & (
        ys <= chem[:, 1].max() + 0.3
    )
    fig.add_scatter(
        x=xs[seen],
        y=ys[seen],
        mode="lines",
        name=f"Cs exactly {b.demand:.3f}",
        line={"color": GRAY, "width": 2, "dash": "dash"},
        hoverinfo="skip",
    )
    marks = (
        ("Cheapest", b.best, "star", ORANGE, 18, "middle left"),
        ("Lowest Cs", b.lowest_cs, "diamond", GRAY, 13, "bottom center"),
        ("Closest to today", b.closest, "square", GRAY, 12, "middle left"),
        ("Today's rock", b.today, "x", GRAY, 12, "middle right"),
    )
    for name, x, symbol, color, size, position in marks:
        fig.add_scatter(
            x=[x.chem[0]],
            y=[x.chem[1]],
            mode="markers+text",
            text=[name],
            textposition=position,
            name=name,
            marker={
                "symbol": symbol,
                "size": size,
                "color": color,
                "line": {"width": 2, "color": "white"},
            },
            hovertemplate=f"{name}<br>P₂O₅ %{{x:.2f}} %, CaO %{{y:.2f}} %<br>Cs {x.cs:.3f}"
            "<extra></extra>",
        )
    fig.update_layout(
        height=430,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        showlegend=False,
        xaxis={"title": "P₂O₅, %"},
        yaxis={"title": "CaO, %"},
    )
    st.plotly_chart(fig, theme="streamlit", width="stretch", key="cs.profiles")


def profile_card(
    name: str, badge: str, x: Profile, cheapest: Profile, client: str, share: float
) -> None:
    with st.container(border=True):
        st.markdown(f"#### {name}")
        st.caption(badge)
        extra = extra_usd(x, cheapest, share)
        more = "the lowest" if extra < 0.05 else f"+${extra:,.1f} /t P₂O₅"
        st.markdown(
            f"Cs **{x.cs:.3f}**  \nCost of this rock, acid included: **{more}**  \n"
            f"CaO/P₂O₅ **{x.chem[1] / x.chem[0]:.3f}**  \nWashed rock **{washed_share(x, client):.0%}**"
        )


def composition_table(b: Backward, named: dict[str, Profile]) -> pd.DataFrame:
    rows = []
    for e in VISIBLE:
        i = ELEMENTS.index(e)
        low, high = b.ranges[e]
        rows.append(
            {
                "Element": f"{subscripts(e)}, %",
                **{name: f"{x.chem[i]:.2f}" for name, x in named.items()},
                TODAY: f"{b.today.chem[i]:.2f}",
                "All possible rocks": f"{low:.2f} to {high:.2f}",
            }
        )
    return pd.DataFrame(rows)


def mines_of(plan: YearPlan, plant: str, family: str, route: str) -> str:
    """The mines that feed a plant with this ore, with their shares when there are several."""
    fed = {
        m: t
        for (m, k, f, r), t in plan.ore.items()
        if (k, f, r) == (plant, family, route)
    }
    total = sum(fed.values())
    shares = sorted(
        ((t / total, m) for m, t in fed.items() if t / total >= 0.005), reverse=True
    )
    return ", ".join(
        SITE_NAMES[m] + (f" {share:.0%}" if len(shares) > 1 else "")
        for share, m in shares
    )


def recipe_table(x: Profile, client: str) -> pd.DataFrame:
    """What this client's rock is made of: mine, plant, ore quality and washing, as a share of its tonnes."""
    tonnes: dict[tuple, float] = {}
    for ((place, second, third), corridor), t in flows_of(x, client).items():
        if place == "direct":
            key = (
                SITE_NAMES[second],
                "None: dryers",
                third,
                WASHING["direct"],
                corridor.capitalize(),
            )
        else:
            key = (
                mines_of(x.plan, place, second, third),
                SITE_NAMES[place],
                second,
                WASHING[third],
                corridor.capitalize(),
            )
        tonnes[key] = tonnes.get(key, 0.0) + t
    total = sum(tonnes.values())
    return pd.DataFrame(
        [
            {
                "Mine": m,
                "Plant": k,
                "Ore quality": f,
                "Washing": w,
                "Sent by": c,
                "Share": f"{t / total:.1%}",
                "kt a year": f"{1000 * t:,.0f}",
            }
            for (m, k, f, w, c), t in sorted(tonnes.items(), key=lambda kv: -kv[1])
            if t / total >= 0.001
        ]
    )


def all_profiles_table(b: Backward, share: float) -> pd.DataFrame:
    frame = pd.DataFrame([x.chem for x in b.profiles], columns=ELEMENTS)[list(VISIBLE)]
    frame.columns = [f"{subscripts(e)}, %" for e in VISIBLE]
    frame.insert(0, "Cs", [x.cs for x in b.profiles])
    frame.insert(
        0, "Extra cost, $/t P₂O₅", [extra_usd(x, b.best, share) for x in b.profiles]
    )
    return frame.round(3)


def out_of_reach(b: Backward, name: str) -> None:
    if not b.profiles:
        why = (
            "the usual Cs limits of the other clients are too tight"
            if b.blocked_by == "others"
            else "the mines, plants, pipeline or dryers are too small for the demand, whatever the Cs"
        )
        st.error(f"Nothing delivers every tonne: {why}.", icon=":material/block:")
        return
    nearest = b.profiles[0].cs
    below = nearest > b.demand
    usable = (math.ceil if below else math.floor)(round(nearest * 100, 6)) / 100
    st.error(
        f"The chain cannot give {name} a Cs of {b.demand:.3f}. The {'lowest' if below else 'highest'} it can "
        f"reach is **{nearest:.3f}**.",
        icon=":material/block:",
    )
    st.button(
        f"Use {usable:.2f} instead",
        key="cs.use",
        icon=":material/arrow_forward:",
        on_click=lambda: st.session_state.update({"cs.demand": usable}),
    )


def backward_tab(params, client: str) -> None:
    who, share, gap = params.client(client), params.share(client), params.gap(client)
    one, two = st.columns([3, 7], vertical_alignment="bottom")
    demand = one.number_input(
        f"Cs demanded by {who.name}",
        2.90,
        3.30,
        3.06,
        step=0.01,
        format="%.3f",
        key="cs.demand",
        help="t of sulfuric acid per t of P₂O₅, at its plant.",
    )
    mode = two.segmented_control(
        "The rock's Cs must be",
        list(MODES),
        default="at most",
        required=True,
        key="cs.mode",
        format_func=MODES.get,
        help="Close to: within 0.005 of the demand.",
    )
    st.caption(
        f"Its usual gap of {gap:+.3f} is counted. The other clients keep their own usual limits, and every client "
        "gets every tonne."
    )
    b = _backward(
        tuple(sorted(overrides().items())),
        tuple(sorted(chosen_models().items())),
        tuple(sorted(params.gaps.items())),
        params.clients,
        client,
        float(demand),
        mode,
    )
    if not b.reachable:
        out_of_reach(b, who.name)
        return
    named = {
        "Cheapest": b.best,
        "Lowest Cs": b.lowest_cs,
        "Closest to today": b.closest,
    }
    st.markdown(
        f"**{len(b.profiles)} rocks** the simulated chain can deliver to {who.name} at this Cs. With the cheapest "
        f"one, the whole chain costs **${b.best.total:,.1f}** per t of P₂O₅, sulfuric acid included."
    )
    badges = (
        "Lowest total cost, acid included",
        "The least acid the chain can reach here",
        "The smallest change from today's rock",
    )
    for col, (name, x), badge in zip(st.columns(3), named.items(), badges):
        with col:
            profile_card(name, badge, x, b.best, client, share)
    if st.button(
        "Make it a request of this client",
        key="cs.ask",
        type="primary",
        icon=":material/request_quote:",
    ):
        st.session_state["ask.cs"] = float(demand)
        st.switch_page("views/client_requests.py")
    st.caption(
        "This page plans an average year. A request adds the quantity, the dates, the stocks and the stops, and its "
        f"plans stay {CS_MARGIN:.3f} under the Cs accepted."
    )
    if not b.runnable:
        st.caption(
            f"⚠ With that margin this Cs is too tight to deliver every tonne: the lowest the chain can give "
            f"{who.name} is {b.lowest:.3f}."
        )
    st.markdown("**The chemistry of each rock**")
    st.dataframe(composition_table(b, named), hide_index=True, width="stretch")
    if any(0 < step - x.chem[2] < 0.005 for x in named.values() for step in (0.6, 0.8)):
        st.caption("MgO shown as 0.60 or 0.80 is just under the step where Cs rises.")
    st.markdown("**All the possible rocks, and what they cost**")
    profiles_chart(b, CsModel(params), gap, share)
    st.caption(
        f"Each dot is a rock delivered to {who.name}. The darker it is, the more the chain pays per t of its P₂O₅, "
        "compared with the cheapest. The dashed line shows the rocks at exactly this Cs, with the MgO and SO₄ of "
        "the cheapest one: for the others it is only a guide."
    )
    st.markdown("**What the rock is made of**")
    name = st.segmented_control(
        "Rock",
        list(named),
        default="Cheapest",
        required=True,
        key="cs.recipe",
        label_visibility="collapsed",
    )
    st.dataframe(
        recipe_table(named[name], client),
        hide_index=True,
        width="stretch",
        column_config={"Mine": st.column_config.TextColumn(width="medium")},
    )
    with st.expander(
        f"The {len(b.profiles)} rocks, cheapest first", icon=":material/table_rows:"
    ):
        st.dataframe(all_profiles_table(b, share), hide_index=True, width="stretch")


def set_measurement(label, value, field):
    st.session_state[f"assay.{label}"] = value
    low, high = slider_bounds(field)
    st.session_state[f"range.{label}"] = min(high, max(low, value))


def slider_bounds(field):
    return math.ceil(field["low"] * 1e5) / 1e5, math.floor(field["high"] * 1e5) / 1e5


def reset_assay(fields):
    for label, field in fields.items():
        set_measurement(label, round(field["center"], 5), field)
    for key in ("ratio.ca", "ratio.p"):
        st.session_state[key] = None


def sync_assay(label, field, source):
    set_measurement(label, st.session_state[f"{source}.{label}"], field)


def assay_view(params=None, client=None) -> None:
    model = json.loads((Path(__file__).resolve().parents[1] / "assay.json").read_text())
    fields = model["fields"]
    ratio = "CaO/P₂O₅"
    st.markdown(
        """
    <style>
    :is(.st-key-assay_inputs, .st-key-assay_result) {
        --leaf: #00754a;
        --lime: #a7c936;
        --ink: color-mix(in srgb, var(--leaf) 72%, var(--text-color));
        border-radius: 16px;
        border-color: color-mix(in srgb, var(--leaf) 30%, transparent);
        box-shadow: 0 6px 22px rgba(0,75,45,.08);
    }
    .st-key-assay_inputs {
        border-top: 4px solid var(--lime);
        background: linear-gradient(165deg, rgba(167,201,54,.09), transparent 38%);
    }
    .st-key-assay_result {
        border-top: 4px solid var(--leaf);
        background: linear-gradient(155deg, rgba(0,148,86,.11), transparent 60%);
    }
    .st-key-assay_result [data-testid="stMetricValue"] {
        color: var(--ink); font-size: 3rem; font-weight: 650;
    }
    .st-key-assay_inputs h3, .st-key-assay_inputs [data-testid="stSliderThumbValue"] {
        color: var(--ink);
    }
    .st-key-assay_inputs [data-testid="stButton"] button {
        color: white; background: var(--leaf); border-color: var(--leaf);
    }
    .st-key-assay_inputs [data-testid="stButton"] button:hover {background: #00593a;}
    .st-key-assay_inputs :is(button, input):focus-visible {outline: 3px solid var(--lime);}
    .st-key-assay_inputs .react-aria-SliderThumb {background: var(--leaf);}
    /* Preserve the dynamic fill percentage in Streamlit's slider gradient. */
    .st-key-assay_inputs .react-aria-SliderTrack > div:first-child {
        filter: hue-rotate(125deg) brightness(.8);
    }
    .st-key-assay_inputs [data-testid="stNumberInput"] [data-baseweb="input"]:focus-within {
        border-color: var(--leaf);
    }
    @media (prefers-color-scheme: dark) {
        :is(.st-key-assay_inputs, .st-key-assay_result) {
            --ink: color-mix(in srgb, #41b679 42%, var(--text-color));
        }
    }
    </style>""",
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.2, 1], gap="large")
    changes, outside = {}, []
    with left.container(border=True, key="assay_inputs"):
        st.subheader("Chemical composition")
        st.caption(
            "Enter worksheet values or drag the sliders. Each range shows the monthly values observed in 2021–2023."
        )
        if client is not None:
            st.caption(
                "Defaults are historical averages. Simulator rock percentages use a different phosphate scale and cannot be entered directly."
            )
        with st.expander("Calculate CaO/P₂O₅ from two measurements"):
            st.caption("Use the same units and measurement basis for both values.")
            a, b = st.columns(2)
            ca = a.number_input(
                "CaO", min_value=0.0, value=None, key="ratio.ca", format="%.5f"
            )
            p = b.number_input(
                "P₂O₅", min_value=0.0, value=None, key="ratio.p", format="%.5f"
            )
            if p == 0:
                st.warning("P₂O₅ must be greater than zero.")
            elif ca is not None and p is not None:
                value = round(ca / p, 5)
                st.button(
                    f"Use ratio {value:.5f}",
                    on_click=set_measurement,
                    args=(ratio, value, fields[ratio]),
                )
        for label, field in fields.items():
            low, high = slider_bounds(field)
            if f"assay.{label}" not in st.session_state:
                set_measurement(label, round(field["center"], 5), field)
            a, b = st.columns([2, 3], vertical_alignment="center")
            value = a.number_input(
                label,
                min_value=0.0,
                step=0.001,
                format="%.5f",
                key=f"assay.{label}",
                on_change=sync_assay,
                args=(label, field, "assay"),
            )
            b.slider(
                f"{label} historical range",
                low,
                high,
                step=0.00001,
                format="%.5f",
                key=f"range.{label}",
                on_change=sync_assay,
                args=(label, field, "range"),
                label_visibility="collapsed",
            )
            if not field["low"] <= value <= field["high"]:
                outside.append(label)
                st.error(f"Enter {label} between {low:.5f} and {high:.5f}.")
            changes[label] = (value - field["center"]) * field["slope"]
        st.button(
            "Reset to historical averages",
            icon=":material/restart_alt:",
            on_click=reset_assay,
            args=(fields,),
            width="stretch",
        )

    with right.container(border=True, key="assay_result"):
        st.caption("AXE01   •   MONTHLY ESTIMATE")
        if outside:
            st.warning(
                "Estimate withheld. Check " + ", ".join(outside) + " on the left."
            )
        else:
            delta = sum(changes.values())
            st.metric(
                "Predicted Cs",
                f"{model['mean'] + delta:.5f}",
                f"{delta:+.5f} vs historical average"
                if abs(delta) >= 0.000005
                else "At historical average",
                delta_color="off",
            )
            st.caption(
                "Tonnes of sulfuric acid per tonne of P₂O₅ · Updates automatically"
            )
            if client is not None:
                gap = params.gap(client)
                expected = model["mean"] + delta + gap
                limit = limit_in_force(params, client)
                name = params.name(client)
                st.metric(
                    f"Expected at {name}",
                    f"{expected:.5f}",
                    f"simulated gap {gap:+.5f}",
                    delta_color="off",
                )
                difference = expected - limit
                status = st.warning if difference > 0 else st.success
                direction = "Above" if difference > 0 else "Within"
                status(
                    f"{direction} the limit of {limit:.3f} for {name} by {abs(difference):.5f}."
                )
                st.caption(
                    "Scenario only. Adding the simulator’s client gap to this monthly estimate has not been validated for deliveries."
                )
            else:
                st.success("All five values are within their historical ranges.")
            st.markdown("**Change from the average profile**")
            if max(map(abs, changes.values())) < 0.000005:
                st.caption(
                    "Adjust a measurement to see how much it changes the estimate."
                )
            fig = go.Figure(
                go.Bar(
                    y=list(changes),
                    x=list(changes.values()),
                    orientation="h",
                    marker_color=[
                        "#00754a" if v >= 0 else "#98b832" for v in changes.values()
                    ],
                    text=[
                        f"{v:+.5f}" if abs(v) >= 0.000005 else "0"
                        for v in changes.values()
                    ],
                    textposition="outside",
                    cliponaxis=False,
                    hoverinfo="skip",
                )
            )
            span = max(0.0001, *map(abs, changes.values()))
            fig.update_layout(
                height=215,
                margin={"l": 5, "r": 5, "t": 5, "b": 5},
                bargap=0.45,
                xaxis={
                    "range": [-2 * span, 2 * span],
                    "showticklabels": False,
                    "zeroline": True,
                },
                yaxis={"autorange": "reversed"},
            )
            st.plotly_chart(
                fig, key="cs.parts", width="stretch", config={"displayModeBar": False}
            )
            st.caption(
                "Each bar shows a term in the fitted equation. It does not establish causation."
            )
        st.caption(
            "For historical analysis only. Individual ranges cannot establish whether a blend is feasible."
        )
    with right.expander("Model accuracy and limitations"):
        st.write(
            f"Ridge regression fitted to 36 monthly profiles. The average absolute error was "
            f"{model['mae']:.5f} Cs across {model['months']} validation months. Each prediction used earlier months for training."
        )
        st.caption(
            "Use the original assay scale. The error above applies to the base prediction before any client adjustment."
        )


page_header(
    "Client Simulator",
    "Enter chemical values for a V2 Cs estimate or explore the rock profiles a client can receive.",
)
client = pick_client(st.columns([1, 2])[0])
if cs_v2.available():
    direction = st.radio(
        "Analysis",
        ["Enter chemistry → Cs", "Cs → profiles"],
        horizontal=True,
        key="cs.direction",
    )
    if direction == "Enter chemistry → Cs":
        cs_v2.render(client, current_params())
        st.stop()
else:
    st.info("V2 local measurement data is unavailable.")
    direction = st.radio(
        "Analysis", ["Cs → profiles"], horizontal=True, key="cs.direction"
    )
params = replace(
    current_params(),
    gaps=usual_gaps(int(st.session_state.get("seed", DEFAULTS["seed"]))),
)
try:
    backward_tab(params, client)
except (ValueError, RuntimeError, ArithmeticError) as error:
    st.error(f"No answer for these values: {error}", icon=":material/error:")
