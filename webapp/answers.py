"""One answer of the request desk on the screen: the verdict, the costs, the rock, the recipe. No run is read here."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin import desk
from twin.constants import ELEMENTS, SITE_NAMES
from twin.desk import Answer, Offer, Request
from twin.layout import Layout
from webapp.common import subscripts

ROCK, ACID = "#257de0", "#f47230"  # categorical slots 1 and 2
BADGES = {desk.YES: ":green-badge[:material/check: Yes]", desk.NO: ":red-badge[:material/close: No]",
          desk.COUNTER: ":orange-badge[:material/handshake: Counter-offer]"}
WORDS = {desk.YES: "Yes", desk.NO: "No", desk.COUNTER: "Counter-offer"}
WASHING = {"bypass": "Not washed", "LS": "Light wash", "LF": "Full wash", "dried": "Not washed, dried"}
CHEAPEST, AS_ASKED, PROPOSED = "Cheapest", "As asked", "Counter-offer"
SMALL_SHARE = 0.005  # a line of a recipe under this share is put with the others


def unit(element: str) -> str:
    return "ppm" if element == "Cd" else "%"


def number(element: str, value: float) -> str:
    return f"{value:.1f}" if element == "Cd" else f"{value:.2f}"


def limits_text(limits: dict) -> str:
    parts = []
    for e, (low, high) in limits.items():
        if low is not None and high is not None:
            parts.append(f"{e} {low:g} to {high:g} {unit(e)}")
        elif low is not None or high is not None:
            parts.append(f"{e} {'≥' if high is None else '≤'} {low if high is None else high:g} {unit(e)}")
    return subscripts(", ".join(parts)) or "none"


def period_text(r: Request) -> str:
    return f"day {r.days[0]} to day {r.days[1]}"


def change_text(c: desk.Change) -> str:
    if c.what == "quantity":
        return f"**Quantity**: at most {c.possible:,.0f} t of P₂O₅ instead of {c.asked:,.0f}"
    bound = "at most" if c.side == "max" else "at least"
    if c.what == "Cs":
        return f"**Cs**: {bound} {c.possible:.3f} instead of {c.asked:.3f}"
    return f"**{subscripts(c.what)}**: {bound} {c.possible:g} {unit(c.what)} instead of {c.asked:g}"


def offers(a: Answer) -> dict[str, Offer]:
    """Every rock the client can accept, the recommended one first."""
    first = {PROPOSED: a.counter, AS_ASKED: a.plan} if a.status == desk.COUNTER else {CHEAPEST: a.plan}
    return {name: o for name, o in {**first, **a.profiles}.items() if o is not None}


# ----- the verdict -----
def verdict(a: Answer) -> None:
    r = a.request
    st.markdown(f"### {BADGES[a.status]}")
    if a.status == desk.YES:
        st.markdown(f"We can deliver **{r.p2o5_t:,.0f} t of P₂O₅** (about {a.plan.rock_t:,.0f} t of rock) from "
                    f"{period_text(r)}, with a Cs of **{a.plan.cs:.3f}** for a limit of {r.cs:.3f}.")
    elif a.status == desk.COUNTER:
        per = a.plan.acid_p2o5_t
        st.markdown(f"Possible at {r.cs:.3f}, but it costs more than the acid it saves. Accept a Cs of up to "
                    f"**{a.counter.cs_limit:.3f}**: the rock costs ${a.deal.rock_saved / per:,.1f}/t less, your acid "
                    f"${a.deal.client_acid / per:,.1f}/t more. That leaves **${a.deal.net / per:,.1f}/t to share**.")
    else:
        st.markdown(refusal(a))
    ticks(a)


def refusal(a: Answer) -> str:
    if not a.rock_exists:
        what = {c.what for c in a.changes}
        together = "" if a.changes else " No single change is enough: several must move together."
        blocking = "" if not what else " What blocks: " + " or ".join(
            "the Cs" if w == "Cs" else subscripts(w) for w in sorted(what)) + "."
        return "No mix of our ores and washing routes keeps these limits, whatever the quantity." + blocking + together
    text = "A rock with these limits exists, but the chain cannot deliver this quantity and serve the other clients."
    if a.lacks:
        text += " What blocks: " + " or ".join(
            f"**{x.name}** ({x.missing_t / 1000:,.0f} kt missing over the plan)" for x in a.lacks[:3]) + "."
    elif a.full:
        text += f" Already full: {', '.join(a.full)}."
    return text


def ticks(a: Answer) -> None:
    """The three questions, in the order they are asked."""
    possible = a.plan is not None
    steps = (("A rock keeps the limits", a.rock_exists),
             ("The whole chain can deliver it", possible if a.rock_exists else None),
             ("Lowest total cost, acid included", True if possible else None))
    marks = {True: ":green[:material/check_circle:]", False: ":red[:material/cancel:]", None: ":gray[:material/remove:]"}
    st.markdown("  \n".join(f"{marks[ok]} {i}. {text}" + ("" if ok is not None else " (not reached)")
                            for i, (text, ok) in enumerate(steps, 1)))


# ----- costs -----
def counter_table(a: Answer, worth: float) -> None:
    """What the counter-offer saves and costs, then how the gain can be shared."""
    d, per = a.deal, a.plan.acid_p2o5_t
    st.markdown("**Why this counter-offer**")
    st.dataframe(pd.DataFrame([
        {"": name, "$/t P₂O₅": f"{v / per:+,.1f}", "Over the delivery": f"${v / 1000:+,.0f}k".replace("$+", "+$").replace("$-", "-$")}
        for name, v in (("Rock cost saved, whole chain", d.rock_saved), ("Extra acid the client pays", -d.client_acid),
                        ("Net gain", d.net))]), hide_index=True, width="stretch")
    share = st.slider("Client's part of the gain, %", 0, 100, 50, step=5, key="answer.share") / 100
    cut = d.price_cut(share)
    st.markdown(f"Price cut for the client: **${cut / per:,.1f}/t**. It pays its extra acid (${d.client_acid / per:,.1f}) "
                f"and gives it ${share * d.net / per:,.1f} more. We keep **${(1 - share) * d.net / per:,.1f}/t**.")
    st.caption("The other clients pay the same for their acid in both cases. A higher limit would save less than "
               f"${worth:.1f}/t more: there is no reason to ask for it.")


def cost_chart(shown: dict[str, Offer], reference: Offer) -> None:
    names = list(shown)[::-1]
    fig = go.Figure()
    for part, color, i in (("Rock, delivered", ROCK, 0), ("Sulfuric acid", ACID, 1)):
        values = [shown[n].costs(reference)[i] for n in names]
        fig.add_bar(y=names, x=values, name=part, orientation="h", text=[f"${v:,.0f}" for v in values],
                    textposition="inside", insidetextanchor="middle", textfont={"color": "white"},
                    marker={"color": color, "cornerradius": 4, "line": {"width": 2, "color": "rgba(0,0,0,0)"}},
                    hovertemplate="%{y}: $%{x:,.1f} /t P₂O₅<extra>" + part + "</extra>")
    fig.update_layout(barmode="stack", height=120 + 34 * len(names), margin={"l": 10, "r": 10, "t": 10, "b": 10},
                      xaxis_title="$ per t of P₂O₅ in the client's acid (assumed costs)", bargap=0.3,
                      legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "traceorder": "normal"})
    st.plotly_chart(fig, theme="streamlit", width="stretch", key="answer.costs")


def offers_table(shown: dict[str, Offer], reference: Offer) -> None:
    costs = {name: o.costs(reference) for name, o in shown.items()}
    cheapest = min(sum(c) for c in costs.values())
    rows = []
    for name, o in shown.items():
        washed = sum(x["rock_t"] for x in o.recipe if x["route"] in ("LS", "LF")) / o.rock_t
        rows.append({"Rock": name, "Cs": f"{o.cs:.3f}", "Limit": f"{o.cs_limit:.3f}",
                     **{f"{subscripts(e)}, {unit(e)}": number(e, o.chem[e]) for e in ELEMENTS}, "Washed": f"{washed:.0%}",
                     "Rock $/t": f"{costs[name][0]:,.1f}", "Acid $/t": f"{costs[name][1]:,.1f}",
                     "Total $/t": f"{sum(costs[name]):,.1f}", "Extra": f"{sum(costs[name]) - cheapest:+,.1f}"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("$ per t of P₂O₅ in the client's acid. The rock cost counts what a choice changes for the other clients: "
               "good rock kept for this one is missing for them.")


# ----- one rock -----
def composition(o: Offer, r: Request, received: dict | None) -> None:
    rows = []
    for e in ELEMENTS:
        low, high = r.limits.get(e, [None, None])
        rows.append({"Element": f"{subscripts(e)}, {unit(e)}", "Min": "" if low is None else f"{low:g}",
                     "This rock": number(e, o.chem[e]), "Max": "" if high is None else f"{high:g}",
                     "Today": "" if received is None else number(e, received[e])})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if received is not None:
        st.caption("Today: the rock this client receives now.")
    st.caption("Cs week by week: " + ", ".join(f"{cs:.3f}" for cs in o.weekly_cs) + ". Limits hold every week.")


def recipe(o: Offer) -> None:
    """Mine, loading point, ore quality, washing. Small lines are put together."""
    main = [x for x in o.recipe if x["rock_t"] >= SMALL_SHARE * o.rock_t]
    small = [x for x in o.recipe if x["rock_t"] < SMALL_SHARE * o.rock_t]
    rows = [{"Mine": SITE_NAMES[x["mine"]], "Loading point": x["source"], "Ore quality": x["quality"],
             "Plant": SITE_NAMES[x["plant"]] if x["plant"] else "None", "Washing": WASHING[x["route"]],
             "Share": 100 * x["rock_t"] / o.rock_t, "Rock, t": x["rock_t"], "Ore, t": x["ore_t"]} for x in main]
    if small:
        rows.append({"Mine": f"{len(small)} small lines", "Loading point": "", "Ore quality": "", "Plant": "", "Washing": "",
                     "Share": 100 * sum(x["rock_t"] for x in small) / o.rock_t,
                     "Rock, t": sum(x["rock_t"] for x in small), "Ore, t": sum(x["ore_t"] for x in small)})
    mines: dict[str, float] = {}
    for x in o.recipe:
        mines[x["mine"]] = mines.get(x["mine"], 0.0) + x["rock_t"] / o.rock_t
    st.markdown("From " + ", ".join(f"**{SITE_NAMES[m]}** {s:.0%}" for m, s in sorted(mines.items(), key=lambda kv: -kv[1])
                                    if s >= SMALL_SHARE) + ".")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=min(38 + 35 * len(rows), 400),
                 column_config={"Ore, t": st.column_config.NumberColumn(format="localized", step=1),
                                "Rock, t": st.column_config.NumberColumn(format="localized", step=1),
                                "Share": st.column_config.ProgressColumn(format="%.1f %%", min_value=0, max_value=100,
                                                                         width="small")})
    st.caption("The plan chooses the mine, the ore quality and the washing. Loading points share a quality by their "
               "weight and mix.")


def others(a: Answer, o: Offer, layout: Layout) -> None:
    """The other clients, with this delivery and without."""
    rows = [{"Client": c.name, "Cs with this delivery": f"{o.others_cs[c.id]:.3f}",
             "Cs without it": f"{a.usual_cs[c.id]:.3f}" if c.id in a.usual_cs else ""}
            for c in layout.clients if c.id in o.others_cs]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Every client keeps its tonnes and stays under its own limit.")
    if o.stock_used_t > 1000:
        st.caption(f"This delivery also leaves the stocks {o.stock_used_t / 1000:,.0f} kt lower at the end of the plan.")
