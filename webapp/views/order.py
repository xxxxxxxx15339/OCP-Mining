"""Client order page (spec 10.3): the plan that meets Client A's limit, and the counter-offer next to it."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin.chemistry import to_sulfur
from twin.constants import CS_MARGIN
from twin.planner.order import OrderAnswer, answer, other_response
from twin.planner.yearly import YearPlan
from webapp.common import chosen_models, current_params, overrides, page_header, run_order, subscripts

ACID_PRICES = (99, 112, 210, 360)
RESPONSES = {0.42: "Measured", 1.0: "OCP's formula", 0.25: "Weak"}
IF_RESPONSE = {0.42: "If plants respond as measured", 1.0: "If plants follow OCP's formula",
               0.25: "If plants respond weakly"}
ROCK, ACID = "#257de0", "#f47230"  # categorical slots 1 and 2
TOLERANCE = 5e-4  # as the run: Cs this close to the ceiling keeps it


@st.cache_resource(max_entries=32, show_spinner=False)
def _answer(applied: tuple, models: tuple, acid_price: float, phi: float, ceiling: float, others: float) -> OrderAnswer:
    params = current_params().with_overrides({"coordinator.acid_price": acid_price, "client.phi": phi})
    return answer(params, ceiling, others, dict(models) or None)


def cs_text(cs: float) -> str:
    return f"**{cs:.3f}** t H₂SO₄/t P₂O₅ ({to_sulfur(cs):.3f} t S)"


def washed_text(plan: YearPlan) -> str:
    light, full = plan.washed.get("LS", 0.0), plan.washed.get("LF", 0.0)
    if light + full < 0.005:
        return "No ore washed."
    parts = [f"{share:.0%} {how}" for share, how in ((light, "lightly"), (full, "fully")) if share >= 0.005]
    return "Ore washed " + ", ".join(parts) + f"; {1 - light - full:.0%} not washed."


def money_digits(a: OrderAnswer) -> int:
    """One decimal only when the two cards are close enough to need it."""
    if a.plan is not None and a.counter is not None and abs(a.plan.total - a.counter.total) < 10:
        return 1
    return 0


def costs(plan: YearPlan, digits: int) -> None:
    rows = (("Rock side", plan.rock_cost), ("Sulfuric acid", plan.acid_cost), ("Total", plan.total))
    st.markdown("  \n".join(f"{name}: **${value:,.{digits}f}** /t P₂O₅" for name, value in rows))


def responses(plan: YearPlan, params, phi: float, ceiling: float) -> None:
    """The plan's Cs if the plants respond differently from what the page assumes."""
    lines = []
    for other, cs in other_response(plan, params).items():
        if other == phi:
            continue
        mark = " ✕ **above the limit**" if cs > ceiling + TOLERANCE else " ✓"
        lines.append(f"{IF_RESPONSE[other]}: {cs:.3f}{mark}")
    st.caption("  \n".join(lines))


def plan_card(a: OrderAnswer, params, phi: float, digits: int, ceiling_b: float, acid_price: float) -> None:
    with st.container(border=True):
        if a.plan is None:
            st.markdown("#### We cannot deliver this ceiling")
            st.markdown(f"No plan keeps Client A at {a.ceiling:.3f} or below and delivers every tonne.")
            blocking = ", ".join(subscripts(b[:1].lower() + b[1:]) for b in a.blocking)
            st.markdown(f"What blocks: {blocking}.")
            if a.counter is not None:
                st.caption("Run as asked, the chain would keep this ceiling and leave tonnes missing. "
                           "The counter-offer delivers them.")
            return
        st.markdown("#### Plan :green-badge[:material/check: meets your limit]")
        st.markdown(f"Cs {cs_text(a.plan.cs['A'])}")
        costs(a.plan, digits)
        st.markdown(washed_text(a.plan))
        responses(a.plan, params, phi, a.ceiling)
        if st.button("Run this plan", key="order.run_plan", type="primary", icon=":material/play_arrow:"):
            run_order(a.ceiling, ceiling_b, acid_price, phi)


def counter_card(a: OrderAnswer, params, phi: float, digits: int, ceiling_b: float, acid_price: float) -> None:
    with st.container(border=True):
        if a.counter is None:
            st.markdown("#### No counter-offer")
            if a.plan is not None:
                st.markdown(f"Raising your limit by {params['coordinator.counter_step']:.3f} would save less "
                            f"than ${params['coordinator.min_saving']:.1f} /t P₂O₅, so the plan stands alone.")
            else:
                st.markdown("Nothing delivers every tonne, even at the lowest Cs this network can reach. "
                            f"The other clients' limit of {ceiling_b:.3f} may be too tight as well.")
            return
        cs, proposed = float(a.counter.cs["A"]), a.proposed_ceiling
        st.markdown("#### Counter-offer :orange-badge[:material/arrow_upward: above your limit]")
        st.markdown(f"A proposal to Client A: accept **{proposed:.3f}** instead of {a.ceiling:.3f} "
                    f"(+{proposed - a.ceiling:.3f}).")
        st.markdown(f"Cs {cs_text(cs)}")
        if proposed > a.counter_ceiling + 1e-9:
            st.caption(f"{a.counter_ceiling:.3f} is the lowest Cs that delivers every tonne. The proposal adds "
                       f"{CS_MARGIN:.3f}, the margin the coordinator keeps below a ceiling, rounded up to 0.01.")
        costs(a.counter, digits)
        st.markdown(washed_text(a.counter))
        if a.plan is not None:
            acid_cost = a.extra_acid_t * acid_price
            st.markdown(
                f"The whole chain saves **${a.saving_t:.1f} /t P₂O₅**, "
                f"about **${a.saving_year / 1e6:,.1f}M a year**, net of the extra acid: a saving to be shared. "
                "Client A's plants use "
                f"{a.extra_acid_t / 1000:,.0f} kt more sulfuric acid a year (about ${acid_cost / 1e6:,.1f}M), "
                "paid by the client.")
        else:
            st.markdown("It delivers every tonne. The sulfuric acid Client A's plants need at this Cs is paid "
                        "by the client.")
        responses(a.counter, params, phi, proposed)
        if st.button("Client accepts: run it", key="order.run_counter", icon=":material/handshake:"):
            run_order(proposed, ceiling_b, acid_price, phi)


def cost_split(a: OrderAnswer, digits: int) -> None:
    shown = [(name, plan) for name, plan in (("Plan", a.plan), ("Counter-offer", a.counter)) if plan is not None]
    if not shown:
        return
    names = [name for name, _ in shown][::-1]
    fig = go.Figure()
    for part, color, attr in (("Rock side", ROCK, "rock_cost"), ("Sulfuric acid", ACID, "acid_cost")):
        values = [getattr(plan, attr) for _, plan in shown][::-1]
        marker = {"color": color, "cornerradius": 4, "line": {"width": 2, "color": "rgba(0,0,0,0)"}}  # 2 px gap
        hover = "%{y}: $%{x:,." + str(digits) + "f} /t P₂O₅<extra>" + part + "</extra>"
        fig.add_bar(y=names, x=values, name=part, orientation="h", marker=marker, hovertemplate=hover)
    fig.update_layout(barmode="stack", height=90 + 45 * len(shown), margin={"l": 10, "r": 10, "t": 10, "b": 10},
                      xaxis_title="$ per t P₂O₅ (assumed costs)", bargap=0.35,
                      legend={"orientation": "h", "y": -0.6, "traceorder": "normal"})
    st.plotly_chart(fig, theme="streamlit", width="stretch")


def why(a: OrderAnswer, digits: int) -> None:
    no_wash = next(alt for alt in a.alternatives if alt["name"] == "No washing")
    line = f"**Why.** Your limit needs CaO/P₂O₅ of at most {a.needs_ratio:.3f} in the rock delivered to you."
    if no_wash["cs"] is not None:
        line += f" Without washing, the best this network can do for you is {no_wash['cs']:.3f}."
    st.markdown(line)
    rows = [{"Also tried": alt["name"],
             "Cs, Client A": "" if alt["cs"] is None else f"{alt['cs']:.3f}",
             "Total, $/t P₂O₅": "" if alt["total"] is None else f"${alt['total']:,.{digits}f}",
             "Result": subscripts(alt["note"] or "")} for alt in a.alternatives]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    limits = (a.plan or a.counter).limits if (a.plan or a.counter) else []
    if limits:
        with st.expander(f"Limits reached by the {'plan' if a.plan else 'counter-offer'} ({len(limits)})",
                         icon=":material/block:"):
            st.markdown("\n".join(f"- {subscripts(name)}" for name in limits))


page_header("Client order", "Client A asks for a Cs ceiling. The twin finds the cheapest plan for the whole chain, "
            "sulfuric acid included, and proposes a counter-offer when a slightly higher ceiling saves money.")
left, middle, right, far = st.columns([1, 1, 2, 2], vertical_alignment="bottom")
ceiling = left.number_input("Client A: Cs at most", 2.90, 3.30, 3.06, step=0.01, format="%.3f", key="order.ceiling",
                            help="t of sulfuric acid per t of P₂O₅. Client A takes 40% of the acid plants' demand.")
others = middle.number_input("Other clients", 2.90, 3.30, 3.12, step=0.01, format="%.3f", key="order.others")
acid_price = right.segmented_control("Sulfuric acid, $/t", ACID_PRICES, default=112, required=True,
                                     key="order.acid", format_func=lambda v: f"${v}")
phi = far.segmented_control("Plant response", list(RESPONSES), default=0.42, required=True, key="order.phi",
                            format_func=RESPONSES.get,
                            help="How strongly the acid plants follow the rock's chemistry: as measured on real "
                                 "plants, fully as OCP's formula says, or weakly.")
st.caption("These choices stay on this page until a button below runs the plan. Then they apply to every page: "
           "scenario Normal, both ceilings from day 0, this acid price and this plant response.")

params = current_params().with_overrides({"coordinator.acid_price": acid_price, "client.phi": phi})
try:
    a = _answer(tuple(sorted(overrides().items())), tuple(sorted(chosen_models().items())), float(acid_price),
                float(phi), float(ceiling), float(others))
except (ValueError, RuntimeError, ArithmeticError) as error:
    st.error(f"No answer for this order: {error}", icon=":material/error:")
    st.stop()
digits = money_digits(a)
plan_col, counter_col = st.columns(2, gap="medium")
with plan_col:
    plan_card(a, params, phi, digits, others, acid_price)
with counter_col:
    counter_card(a, params, phi, digits, others, acid_price)
why(a, digits)
st.markdown("**Where the money goes**")
cost_split(a, digits)
st.caption("All costs are assumptions for the proof of concept, per t of P₂O₅ delivered to the acid plants. "
           "Cs is t of sulfuric acid per t of P₂O₅; the sulfur value next to it is Cs × 32/98.")
