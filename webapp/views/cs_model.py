"""Cs model page: the Cs of a rock from its elements, and the rocks that give a demanded Cs."""

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin.chemistry import to_sulfur
from twin.constants import CS_MARGIN, ELEMENTS, FAMILIES, SITE_NAMES
from twin.cs_model import CsModel
from twin.planner.profiles import Backward, Profile, backward
from twin.planner.yearly import YearPlan, fixed_recipe_year
from twin.scenarios import SCENARIOS
from webapp.common import (
    DEFAULTS,
    ceiling_changes,
    chosen_models,
    current_params,
    overrides,
    page_header,
    run_order,
    subscripts,
)

BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8c8c8c"  # categorical slots 1 and 2, and no meaning
COST_SCALE = ["#84b9f3", "#338ced", "#1757ac"]  # one hue, light to dark: cheap to expensive
UNITS = {"Cd": "ppm"}  # every other element is in % of dry mass
LARGEST = {"P2O5": 42.0, "CaO": 60.0, "MgO": 6.0, "SO4": 8.0, "SiO2": 40.0, "CO2": 20.0, "Cd": 60.0}
TODAY = "Today's rock"
MODES = {"at most": "At most", "close to": "Close to"}
WASHING = {"bypass": "Not washed", "LS": "Light wash", "LF": "Full wash", "direct": "Not washed, dried"}
ROCKS = 2000
COUNTED = ("P2O5", "CaO", "MgO", "SO4")  # the elements of OCP's formula


def unit(element: str) -> str:
    return UNITS.get(element, "%")


def digits(element: str) -> int:
    return 1 if element == "Cd" else 2


@st.cache_resource(max_entries=32, show_spinner="Looking for the rocks the chain can deliver")
def _backward(applied: tuple, models: tuple, demand: float, mode: str, others: float) -> Backward:
    return backward(current_params(), demand, mode=mode, others=others, models=dict(models) or None)


@st.cache_data(max_entries=32, show_spinner=False)
def _around(applied: tuple, chem: tuple, spread: tuple) -> np.ndarray:
    return CsModel(current_params()).around(chem, dict(spread), ROCKS, seed=0)[1]


# ----- elements -> Cs -----
def starting_rock(params, name: str) -> np.ndarray:
    return fixed_recipe_year(params).profile["A"] if name == TODAY else params.base_chem(name)


def fill_elements() -> None:
    chem = starting_rock(current_params(), st.session_state["cs.start"])
    for element, value in zip(ELEMENTS, chem):
        st.session_state[f"cs.{element}"] = round(float(value), digits(element))


def element_inputs() -> np.ndarray:
    st.session_state.setdefault("cs.start", TODAY)
    if any(f"cs.{e}" not in st.session_state for e in ELEMENTS):
        fill_elements()
    st.selectbox("Start from", [TODAY, *FAMILIES], key="cs.start", on_change=fill_elements,
                 help="Fills the seven boxes. Today's rock is what the fixed recipe delivers.")
    cols = st.columns(2)
    values = []
    for i, e in enumerate(ELEMENTS):
        values.append(cols[i % 2].number_input(f"{subscripts(e)}, {unit(e)}", 0.0, LARGEST[e], step=0.1,
                                               format=f"%.{digits(e)}f", key=f"cs.{e}"))
    return np.array(values)


def parts_chart(parts: dict[str, float]) -> None:
    names = [subscripts(n) for n in parts][::-1]
    values = list(parts.values())[::-1]
    fig = go.Figure(go.Bar(y=names, x=values, orientation="h", text=[f"{v:+.3f}" for v in values],
                           textposition="outside", cliponaxis=False, marker={"color": BLUE, "cornerradius": 4},
                           hovertemplate="%{y}: %{x:+.3f}<extra></extra>"))
    span = max(values) - min(values)
    fig.update_layout(height=190, margin={"l": 10, "r": 10, "t": 10, "b": 10}, bargap=0.45,
                      xaxis={"title": "t of acid per t of P₂O₅", "tickformat": ".1f",
                             "range": [min(values) - 0.15 * span, max(values) + 0.15 * span]})
    st.plotly_chart(fig, theme="streamlit", width="stretch", key="cs.parts")


def around_chart(values: np.ndarray, limit: float) -> None:
    fig = go.Figure(go.Histogram(x=values, nbinsx=40, marker={"color": BLUE, "line": {"width": 0}},
                                 hovertemplate="Cs %{x}: %{y} rocks<extra></extra>"))
    fig.add_vline(x=limit, line={"color": GRAY, "width": 1.5, "dash": "dash"},
                  annotation_text=f"limit {limit:.3f}", annotation_position="top left")
    fig.update_layout(height=240, margin={"l": 10, "r": 10, "t": 24, "b": 10}, bargap=0.06,
                      xaxis={"title": "Predicted Cs", "tickformat": ".3f"}, yaxis={"title": "Rocks"})
    st.plotly_chart(fig, theme="streamlit", width="stretch", key="cs.around")


def limit_in_force(params) -> float:
    """Client A's limit in the current run, on the day chosen: an accepted limit, else the scenario's."""
    accepted = [cs for _, client, cs in ceiling_changes() if client == "A"]
    if accepted:
        return accepted[-1]
    scenario = SCENARIOS[st.session_state.get("scenario", DEFAULTS["scenario"])]
    day = st.session_state.get("day", DEFAULTS["day"])
    changed = [c.value for c in scenario.changes if c.kind == "ceiling" and c.target in ("", "A") and c.day <= day]
    return changed[-1] if changed else scenario.start_ceiling(params)


def warn_unlikely(params, chem: np.ndarray) -> None:
    """The formula answers for any numbers: say when they do not describe a rock of these mines."""
    total = sum(v for e, v in zip(ELEMENTS, chem) if unit(e) == "%")
    if total > 100:
        st.warning(f"These contents add up to {total:.0f} %, more than 100 %: check them.", icon=":material/warning:")
    known = np.array([params.base_chem(f) for f in FAMILIES])
    far = [subscripts(e) for i, e in enumerate(ELEMENTS)
           if e in COUNTED and not 0.5 * known[:, i].min() <= chem[i] <= 1.5 * known[:, i].max()]
    if far:
        st.warning(f"Far from the rocks of these mines: {', '.join(far)}. Read this Cs as an extrapolation.",
                   icon=":material/warning:")


def forward_tab(params) -> None:
    left, right = st.columns([2, 3], gap="large")
    with left:
        chem = element_inputs()
    model, limit = CsModel(params), limit_in_force(params)
    with right:
        if chem[0] <= 0:
            st.warning("A rock needs some P₂O₅: Cs is counted per tonne of P₂O₅.", icon=":material/science:")
            return
        f = model.forward(chem)
        a, b = st.columns(2)
        a.metric("Predicted Cs", f"{f.mean:.3f}", help="t of sulfuric acid per t of P₂O₅.")
        b.metric("OCP's formula alone", f"{f.formula:.3f}",
                 help="Real plants follow the rock's chemistry less strongly than the formula says, so the "
                      "prediction moves less than the formula.")
        if f.mean > limit:
            st.markdown(f":red[✕ **Above** Client A's limit of {limit:.3f}], by {f.mean - limit:.3f}.")
        else:
            st.markdown(f":green[✓ **Under** Client A's limit of {limit:.3f}], by {limit - f.mean:.3f}.")
        warn_unlikely(params, chem)
        st.markdown(f"Nine times out of ten, the plant should measure between **{f.low:.3f}** and **{f.high:.3f}**.")
        st.caption(f"CaO/P₂O₅ is {chem[1] / chem[0]:.3f}. In sulfur, Cs is {to_sulfur(f.mean):.3f} t S per t of P₂O₅.")
        st.markdown("**What makes up this Cs**")
        parts_chart(f.parts)
    left, right = st.columns([2, 3], gap="large")
    with left:
        st.markdown("**If one element rises by 1 %**")
        change = model.sensitivity(chem)
        st.dataframe(pd.DataFrame({
            "Element": [subscripts(e) for e in ELEMENTS],
            "From, to": [f"{v:.{digits(e)}f} to {1.01 * v:.{digits(e)}f} {unit(e)}" for e, v in zip(ELEMENTS, chem)],
            "Change of Cs": [f"{change[e]:+.4f}" if abs(change[e]) > 5e-5 else "none" for e in ELEMENTS],
        }), hide_index=True, width="stretch")
        st.caption("SiO₂, CO₂ and Cd do not enter OCP's formula, so they do not move this Cs. MgO acts by steps, "
                   "at 0.6 % and 0.8 %.")
    with right:
        st.markdown("**Simulate rocks around this one**")
        one, two = st.columns(2)
        main = one.slider("P₂O₅ and CaO vary by, ± %", 0.0, 3.0, 1.0, step=0.1, key="cs.spread.main")
        minor = two.slider("MgO and SO₄ vary by, ± %", 0.0, 30.0, 10.0, step=1.0, key="cs.spread.minor")
        spread = (("P2O5", main), ("CaO", main), ("MgO", minor), ("SO4", minor))
        values = _around(tuple(sorted(overrides().items())), tuple(chem), spread)
        around_chart(values, limit)
        st.caption(f"{ROCKS:,} simulated rocks; ± is one standard deviation. "
                   f"**{np.sum(values <= limit):,}** of them respect the limit of {limit:.3f}.")


# ----- Cs -> profiles -----
def washed_share(x: Profile) -> float:
    return x.plan.washed["LS"] + x.plan.washed["LF"]


def profiles_chart(b: Backward, model: CsModel) -> None:
    """Every rock the chain can deliver; the marks that matter are named, the rest is the colour of its cost."""
    chem, totals = np.array([x.chem for x in b.profiles]), [x.total for x in b.profiles]
    fig = go.Figure(go.Scatter(
        x=chem[:, 0], y=chem[:, 1], mode="markers", name="Possible rocks",
        marker={"size": 8, "color": totals, "colorscale": COST_SCALE, "line": {"width": 0.5, "color": "rgba(255,255,255,0.7)"},
                "colorbar": {"title": {"text": "$/t P₂O₅"}, "thickness": 12, "tickprefix": "$", "outlinewidth": 0}},
        customdata=np.column_stack([[x.cs for x in b.profiles], totals]),
        hovertemplate="P₂O₅ %{x:.2f} %, CaO %{y:.2f} %<br>Cs %{customdata[0]:.3f}, $%{customdata[1]:,.1f}<extra></extra>"))
    xs = np.linspace(min(chem[:, 0].min(), b.today.chem[0]), chem[:, 0].max(), 50)
    ys = model.cao_for(b.demand, xs, b.best.chem)
    seen = (ys >= min(chem[:, 1].min(), b.today.chem[1]) - 0.3) & (ys <= chem[:, 1].max() + 0.3)
    fig.add_scatter(x=xs[seen], y=ys[seen], mode="lines", name=f"Cs exactly {b.demand:.3f}",
                    line={"color": GRAY, "width": 2, "dash": "dash"}, hoverinfo="skip")
    marks = (("Cheapest", b.best, "star", ORANGE, 18, "middle left"),
             ("Lowest Cs", b.lowest_cs, "diamond", GRAY, 13, "bottom center"),
             ("Closest to today", b.closest, "square", GRAY, 12, "middle left"),
             ("Today's rock", b.today, "x", GRAY, 12, "middle right"))
    for name, x, symbol, color, size, position in marks:
        fig.add_scatter(x=[x.chem[0]], y=[x.chem[1]], mode="markers+text", text=[name], textposition=position, name=name,
                        marker={"symbol": symbol, "size": size, "color": color, "line": {"width": 2, "color": "white"}},
                        hovertemplate=f"{name}<br>P₂O₅ %{{x:.2f}} %, CaO %{{y:.2f}} %<br>Cs {x.cs:.3f}, "
                                      f"${x.total:,.1f}<extra></extra>")
    fig.update_layout(height=430, margin={"l": 10, "r": 10, "t": 10, "b": 10}, showlegend=False,
                      xaxis={"title": "P₂O₅, %"}, yaxis={"title": "CaO, %"})
    st.plotly_chart(fig, theme="streamlit", width="stretch", key="cs.profiles")


def profile_card(name: str, badge: str, x: Profile, cheapest: Profile) -> None:
    with st.container(border=True):
        st.markdown(f"#### {name}")
        st.caption(badge)
        extra = x.total - cheapest.total
        more = "" if extra < 0.05 else f" (+${extra:,.1f})"
        st.markdown(f"Cs **{x.cs:.3f}**  \nTotal cost **${x.total:,.1f}** /t P₂O₅{more}  \n"
                    f"CaO/P₂O₅ **{x.chem[1] / x.chem[0]:.3f}**  \nOre washed, whole chain **{washed_share(x):.0%}**")


def composition_table(b: Backward, named: dict[str, Profile]) -> pd.DataFrame:
    rows = []
    for i, e in enumerate(ELEMENTS):
        low, high = b.ranges[e]
        d = digits(e)
        rows.append({"Element": f"{subscripts(e)}, {unit(e)}",
                     **{name: f"{x.chem[i]:.{d}f}" for name, x in named.items()},
                     TODAY: f"{b.today.chem[i]:.{d}f}", "All possible rocks": f"{low:.{d}f} to {high:.{d}f}"})
    return pd.DataFrame(rows)


def mines_of(plan: YearPlan, plant: str, family: str, route: str) -> str:
    """The mines that feed a plant with this ore, with their shares when there are several."""
    fed = {m: t for (m, k, f, r), t in plan.ore.items() if (k, f, r) == (plant, family, route)}
    total = sum(fed.values())
    shares = sorted(((t / total, m) for m, t in fed.items() if t / total >= 0.005), reverse=True)
    return ", ".join(SITE_NAMES[m] + (f" {share:.0%}" if len(shares) > 1 else "") for share, m in shares)


def recipe_table(x: Profile) -> pd.DataFrame:
    """What client A's rock is made of: mine, plant, ore quality and washing, as a share of its tonnes."""
    tonnes: dict[tuple, float] = {}
    for ((place, second, third), corridor, client), t in x.plan.flows.items():
        if client != "A":
            continue
        if place == "direct":
            key = (SITE_NAMES[second], "None: dryers", third, WASHING["direct"], corridor.capitalize())
        else:
            key = (mines_of(x.plan, place, second, third), SITE_NAMES[place], second, WASHING[third],
                   corridor.capitalize())
        tonnes[key] = tonnes.get(key, 0.0) + t
    total = sum(tonnes.values())
    return pd.DataFrame([
        {"Mine": m, "Plant": k, "Ore quality": f, "Washing": w, "Sent by": c, "Share": f"{t / total:.1%}",
         "Mt a year": f"{t:.2f}"}
        for (m, k, f, w, c), t in sorted(tonnes.items(), key=lambda kv: -kv[1]) if t / total >= 0.001
    ])


def all_profiles_table(b: Backward) -> pd.DataFrame:
    frame = pd.DataFrame([x.chem for x in b.profiles], columns=[f"{subscripts(e)}, {unit(e)}" for e in ELEMENTS])
    frame.insert(0, "Cs", [x.cs for x in b.profiles])
    frame.insert(0, "Total cost, $/t P₂O₅", [x.total for x in b.profiles])
    return frame.round(3)


def out_of_reach(b: Backward, others: float) -> None:
    if not b.profiles:
        why = (f"the other clients' limit of {others:.3f} is too tight" if b.blocked_by == "others" else
               "the mines, plants, pipeline or dryers are too small for the demand, whatever the Cs")
        st.error(f"Nothing delivers every tonne: {why}.", icon=":material/block:")
        return
    nearest = b.profiles[0].cs
    below = nearest > b.demand
    usable = (math.ceil if below else math.floor)(round(nearest * 100, 6)) / 100
    st.error(f"The chain cannot give Client A a Cs of {b.demand:.3f}. The {'lowest' if below else 'highest'} it can "
             f"reach is **{nearest:.3f}**.", icon=":material/block:")
    st.button(f"Use {usable:.2f} instead", key="cs.use", icon=":material/arrow_forward:",
              on_click=lambda: st.session_state.update({"cs.demand": usable}))


def backward_tab(params) -> None:
    one, two, three = st.columns([3, 4, 3], vertical_alignment="bottom")
    demand = one.number_input("Cs demanded by Client A", 2.90, 3.30, 3.06, step=0.01, format="%.3f", key="cs.demand",
                              help="t of sulfuric acid per t of P₂O₅.")
    mode = two.segmented_control("The rock's Cs must be", list(MODES), default="at most", required=True, key="cs.mode",
                                 format_func=MODES.get, help="Close to: within 0.005 of the demand.")
    others = three.number_input("Other clients: Cs at most", 2.90, 3.30, 3.12, step=0.01, format="%.3f", key="cs.others")
    b = _backward(tuple(sorted(overrides().items())), tuple(sorted(chosen_models().items())), float(demand), mode,
                  float(others))
    if not b.reachable:
        out_of_reach(b, others)
        return
    named = {"Cheapest": b.best, "Lowest Cs": b.lowest_cs, "Closest to today": b.closest}
    st.markdown(f"**{len(b.profiles)} rocks** the simulated chain can deliver at this Cs, with every tonne to every client. "
                f"The cheapest costs **${b.best.total:,.1f}** per t of P₂O₅, sulfuric acid included.")
    badges = ("Lowest total cost, acid included", "The least acid the chain can reach here",
              "The smallest change from today's rock")
    for col, (name, x), badge in zip(st.columns(3), named.items(), badges):
        with col:
            profile_card(name, badge, x, b.best)
    if st.button("Run the cheapest profile in the chain", key="cs.run", type="primary", icon=":material/play_arrow:"):
        run_order(demand, others, params["coordinator.acid_price"], params["client.phi"])
    st.caption(f"The daily run takes this Cs as a limit and stays {CS_MARGIN:.3f} under it, so its Cs is a little lower "
               "and its cost a little higher than on the card.")
    if not b.runnable:
        st.caption(f"⚠ With that margin these limits are too tight to deliver every tonne (the lowest Cs the chain can give "
                   f"Client A is {b.lowest:.3f}): the daily run may leave tonnes missing.")
    st.markdown("**The chemistry of each rock**")
    st.dataframe(composition_table(b, named), hide_index=True, width="stretch")
    if any(0 < step - x.chem[2] < 0.005 for x in named.values() for step in (0.6, 0.8)):
        st.caption("MgO shown as 0.60 or 0.80 is just under the step where Cs rises.")
    st.markdown("**All the possible rocks, and what they cost**")
    profiles_chart(b, CsModel(params))
    st.caption("Each dot is a rock delivered to Client A. The darker it is, the more the whole chain costs. The dashed line "
               "shows the rocks at exactly this Cs, with the MgO and SO₄ of the cheapest one. The other rocks have their own MgO and SO₄: for them it is only a guide.")
    st.markdown("**What the rock is made of**")
    name = st.segmented_control("Rock", list(named), default="Cheapest", required=True, key="cs.recipe",
                                label_visibility="collapsed")
    st.dataframe(recipe_table(named[name]), hide_index=True, width="stretch",
                 column_config={"Mine": st.column_config.TextColumn(width="medium")})
    with st.expander(f"The {len(b.profiles)} rocks, cheapest first", icon=":material/table_rows:"):
        st.dataframe(all_profiles_table(b), hide_index=True, width="stretch")


page_header("Cs model", "Both directions: from the elements of a rock to its Cs, and from a demanded Cs to the rocks "
            "the chain can deliver, with the cheapest one.")
params = current_params()
elements, profiles = st.tabs(["Elements → Cs", "Cs → profiles"])
try:
    with elements:
        forward_tab(params)
    with profiles:
        backward_tab(params)
except (ValueError, RuntimeError, ArithmeticError) as error:
    st.error(f"No answer for these values: {error}", icon=":material/error:")
