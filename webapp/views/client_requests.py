"""Client requests page: one client, its history, its request, our answer, its decision."""

from __future__ import annotations

from dataclasses import asdict, replace

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin import desk, store
from twin.constants import ELEMENTS
from twin.desk import Answer, Request
from twin.layout import CS_LIMIT, USUAL_LIMIT, Layout
from twin.physical import view
from twin.scenarios import SCENARIOS
from webapp import answers
from webapp.answers import AS_ASKED, limits_text, offers, period_text, unit
from webapp.common import (
    current_layout, get_history, get_run, kept, page_header, pick_client, promised, run_controls, run_settings, subscripts,
    use_layout, warn_promises,
)

SERIES = ("#257de0", "#f47230")  # categorical slots 1 and 2
GRAY = "#8c8c8c"
STEPS = {"Cd": 1.0, "MgO": 0.05, "SO4": 0.05}
USUAL_P2O5 = 30.2  # %, the floor the chain keeps for its clients; it can be emptied
DECISIONS = {store.WAITING: "No decision yet", store.ACCEPTED: "Accepted", store.REFUSED: "Refused by the client",
             store.CANCELLED: "Cancelled"}


# ----- clients: add, change, remove -----
def use(layout: Layout, client: str | None = None) -> None:
    """Apply a change of the clients, or say why it cannot be."""
    wrong = layout.problems()
    if wrong:
        st.session_state["client.problem"] = " ".join(wrong)
        return
    use_layout(layout)
    if client is not None:
        st.session_state["client"] = client


def add() -> None:
    new = current_layout().add_client(st.session_state["new.name"], st.session_state["new.demand"],
                                      st.session_state["new.limit"], since=st.session_state["day"])
    use(new, new.clients[-1].id)


def change(id: str) -> None:
    use(current_layout().change_client(id, name=st.session_state[f"edit.name.{id}"].strip(),
                                       demand_kt=st.session_state[f"edit.demand.{id}"],
                                       cs_limit=st.session_state[f"edit.limit.{id}"]))


def remove(id: str) -> None:
    layout, today = current_layout(), st.session_state["day"]
    running = [d.request for d in promised().values() if d.request.client == id and d.request.days[1] >= today]
    if running:
        st.session_state["client.problem"] = (f"{layout.client(id).name} has an accepted delivery until day "
                                              f"{running[0].days[1]}. Cancel it first.")
        return
    new = layout.remove_client(id)
    use(new, new.clients[0].id if new.clients else None)


def client_bar() -> str:
    """Choose a client, and change the list. Returns its identity."""
    choose, new, edit, gone = st.columns([4, 1.4, 1.4, 1.4], vertical_alignment="bottom")
    id = pick_client(choose)
    c = current_layout().client(id)
    with new.popover("Add", icon=":material/person_add:", width="stretch"), st.form("client.add", border=False):
        st.text_input("Name", key="new.name", max_chars=24)
        st.number_input("Consumption, kt of P₂O₅ a year", 1.0, 3000.0, 300.0, step=10.0, key="new.demand")
        st.number_input("Usual Cs limit", *CS_LIMIT, USUAL_LIMIT, step=0.01, format="%.3f", key="new.limit",
                        help="The highest Cs it accepts when it has no request running.")
        st.form_submit_button("Add this client", on_click=add, type="primary")
    with edit.popover("Change", icon=":material/edit:", width="stretch"), st.form(f"client.edit.{id}", border=False):
        st.text_input("Name", c.name, key=f"edit.name.{id}", max_chars=24, help="A new name keeps the history.")
        st.number_input("Consumption, kt of P₂O₅ a year", 1.0, 3000.0, float(c.demand_kt), step=10.0, key=f"edit.demand.{id}")
        st.number_input("Usual Cs limit", *CS_LIMIT, float(c.cs_limit), step=0.01, format="%.3f", key=f"edit.limit.{id}",
                        help="The highest Cs it accepts when it has no request running.")
        st.form_submit_button("Save", on_click=change, args=(id,), type="primary")
    with gone.popover("Remove", icon=":material/person_remove:", width="stretch"):
        st.markdown(f"Remove **{c.name}** from the chain? Its requests stay in the history.")
        st.button("Remove this client", key=f"remove.{id}", on_click=remove, args=(id,))
    problem = st.session_state.pop("client.problem", None)
    if problem:
        st.error(subscripts(problem), icon=":material/block:")
    return id


def client_metrics(id: str) -> None:
    c, results = layout.client(id), history.cs_results(layout.client(id).name, today)
    gap = history.gap(c.name, today)
    cols = st.columns(5)
    cols[0].metric("Consumption, kt P₂O₅ a year", f"{c.demand_kt:,.0f}")
    cols[1].metric("Usual Cs limit", f"{c.cs_limit:.3f}", help="Used when no request is running.")
    cols[2].metric("Last measured Cs", f"{results.cs.iloc[-1]:.3f}" if len(results) else "none yet",
                   help="Weekly result of the laboratory at its plant, known the next day. Simulated.")
    cols[3].metric("Usual gap to the prediction", f"{gap.value:+.3f}" if gap.weeks >= 8 else "not known yet",
                   help=f"Measured minus predicted Cs, over its last {gap.weeks} weekly results. It is counted when we "
                        "choose its rock. Under 8 results, 0 is used.")
    running = [d.request for d in promised().values() if d.request.client == id and d.request.days[1] >= today]
    cols[4].metric("Accepted deliveries", len(running), period_text(running[0]) if running else None,
                   delta_color="off", delta_arrow="off")


# ----- the request -----
def usual_t(id: str, weeks: int) -> float:
    return layout.client(id).demand_kt * 1000 / run.params["client.eta"] / 365 * 7 * weeks


def first_weeks() -> list[int]:
    start = -(-(today + desk.NOTICE) // desk.WEEK)
    return list(range(start, today // desk.WEEK + desk.MAX_AHEAD + 1))


def draft(id: str) -> dict:
    """The values of the form, kept for each client while the platform is open."""
    drafts = st.session_state.setdefault("drafts", {})
    if id not in drafts:
        past = store.of_client(id)
        if past:  # start from its last request
            last = Request(**past[-1].request)
            drafts[id] = {"t": last.p2o5_t, "first": last.first_week, "weeks": last.weeks, "cs": last.cs,
                          "limits": last.limits}
        else:
            drafts[id] = {"t": round(usual_t(id, 4), -2), "first": first_weeks()[0], "weeks": 4,
                          "cs": float(layout.client(id).cs_limit), "limits": {"P2O5": [USUAL_P2O5, None]}}
    d, wanted = drafts[id], st.session_state.pop("ask.cs", None)
    if wanted:  # the Cs chosen on the Cs model page
        d["cs"] = wanted
    if d["first"] not in first_weeks():
        d["first"] = first_weeks()[0]
    return d


def read_form(id: str) -> dict:
    s, limits = st.session_state, {}
    for e in ELEMENTS:
        pair = [s[f"ask.{id}.{e}.min"], s[f"ask.{id}.{e}.max"]]
        if pair != [None, None]:
            limits[e] = pair
    return {"t": float(s[f"ask.{id}.t"]), "first": s[f"ask.{id}.first"], "weeks": int(s[f"ask.{id}.weeks"]),
            "cs": float(s[f"ask.{id}.cs"]), "limits": limits}


def submit(id: str) -> None:
    st.session_state["drafts"][id] = read_form(id)
    st.session_state["ask"] = id


def ask_again(id: str, r: Request) -> None:
    """Put a request in the form, and send it."""
    first = r.first_week if r.first_week in first_weeks() else first_weeks()[0]
    st.session_state["drafts"][id] = {"t": r.p2o5_t, "first": first, "weeks": r.weeks, "cs": r.cs,
                                      "limits": {e: list(pair) for e, pair in r.limits.items()}}
    for key in [k for k in st.session_state if str(k).startswith(f"ask.{id}.")]:
        del st.session_state[key]
    st.session_state["ask"] = id


def request_form(id: str) -> None:
    d, s = draft(id), st.session_state
    rock = received(id)
    for key, value in (("t", d["t"]), ("first", d["first"]), ("weeks", d["weeks"]), ("cs", d["cs"])):
        s.setdefault(f"ask.{id}.{key}", value)
    if s[f"ask.{id}.first"] not in first_weeks():
        s[f"ask.{id}.first"] = first_weeks()[0]
    for e in ELEMENTS:
        low, high = d["limits"].get(e, [None, None])
        s.setdefault(f"ask.{id}.{e}.min", low)
        s.setdefault(f"ask.{id}.{e}.max", high)
    with st.form(f"ask.{id}", border=True):
        st.markdown("**Request**")
        st.number_input("Quantity, t of P₂O₅ in the rock", min_value=0.0, step=1000.0, format="%.0f", key=f"ask.{id}.t",
                        help=f"It uses about {usual_t(id, 1):,.0f} t a week. The request replaces this usual "
                             "consumption during the delivery.")
        a, b = st.columns([3, 2])
        a.selectbox("From", first_weeks(), key=f"ask.{id}.first", format_func=lambda w: f"Day {w * desk.WEEK}")
        b.number_input("Weeks", 1, desk.MAX_WEEKS, step=1, key=f"ask.{id}.weeks")
        st.number_input("Maximum Cs", *CS_LIMIT, step=0.01, format="%.3f", key=f"ask.{id}.cs",
                        help="t of sulfuric acid per t of P₂O₅, at its plant. No plan goes above it.")
        st.markdown("**Composition**")
        st.caption("An empty field is no limit." + (" In grey, the rock received today." if rock else ""))
        for e in ELEMENTS:
            name, low, high = st.columns([1.5, 1.5, 1.5], vertical_alignment="center")
            name.markdown(f"{subscripts(e)} {unit(e)}" + (f"  \n:gray[{answers.number(e, rock[e])}]" if rock else ""))
            for col, side in ((low, "min"), (high, "max")):
                col.number_input(f"{subscripts(e)} {side}", min_value=0.0, step=STEPS.get(e, 0.1), key=f"ask.{id}.{e}.{side}",
                                 placeholder=side, label_visibility="collapsed", format=f"%.{1 if e == 'Cd' else 2}f")
        st.form_submit_button("Get the answer", type="primary", icon=":material/send:", width="stretch",
                              on_click=submit, args=(id,))


def received(id: str) -> dict | None:
    """The rock this client used the day before: its laboratory results are known today."""
    c, day = layout.client(id), today - 1
    if day < 0 or (c.since is not None and day < c.since):
        return None
    rock = next(x.rock for x in view(run).clients(day) if x.name == c.name)
    return None if rock.chem is None else {e: float(v) for e, v in zip(ELEMENTS, rock.chem)}


def give_answer(id: str) -> None:
    """Answer the request of the form, and write both in the client's history."""
    d, rock = st.session_state["drafts"][id], received(id)
    r = Request(id, d["t"], d["first"], d["weeks"], d["cs"], {e: p for e, p in d["limits"].items() if p != [None, None]})
    kept_ = list(promised().values())
    wrong = desk.problems(r, layout, today, kept_)
    if wrong:
        st.error(subscripts(" ".join(wrong)), icon=":material/block:")
        return
    chem = None if rock is None else np.array([rock[e] for e in ELEMENTS])
    with st.spinner("Planning the whole chain, every client included"):
        try:
            a = desk.answer(run, today, r, kept_, chem)
        except ValueError as error:
            st.error(subscripts(str(error)), icon=":material/block:")
            return
    number = store.add(id, layout.client(id).name, today, run_settings(scenario, policy, seed), asdict(r), a.status, a.to_dict())
    st.session_state[f"shown.{id}"] = number


# ----- the answer -----
def why_stale(entry: store.Entry) -> str | None:
    """An answer holds for the chain it was given on: same day, same run, same deliveries promised."""
    now = run_settings(scenario, policy, seed)
    if entry.run.get("reserved") != now["reserved"]:
        return "Deliveries were accepted or cancelled after this answer."
    if entry.day != today:
        return f"This answer was given on day {entry.day}; today is day {today}."
    if entry.run != now:
        return "The chain has other settings than when this answer was given."
    return None


def accept(number: int, name: str) -> None:
    entry = store.get(number)
    a = Answer.from_dict(entry.answer)
    terms = {**desk.agreement(a.request, offers(a)[name]), "rock": name}
    if a.deal and name == answers.PROPOSED:
        terms["client_share"] = st.session_state.get("answer.share", 50) / 100
        terms["price_cut_usd"] = a.deal.price_cut(terms["client_share"])
    decide(number, store.ACCEPTED, terms)


def decide(number: int, decision: str, terms: dict | None = None) -> None:
    try:
        store.decide(number, decision, terms)
    except ValueError as error:
        st.session_state["client.problem"] = str(error)


def decision(entry: store.Entry, a: Answer) -> None:
    """Accept, refuse, or what was decided."""
    if entry.decision != store.WAITING:
        text = DECISIONS[entry.decision]
        if entry.terms:
            r = Request(**entry.terms["request"])
            text += (f": **{entry.terms.get('rock', AS_ASKED).lower()}**, {r.p2o5_t:,.0f} t of P₂O₅, Cs up to "
                     f"**{r.cs:.3f}**, {period_text(r)}.")
            if "price_cut_usd" in entry.terms:
                text += f" Price cut ${entry.terms['price_cut_usd'] / 1000:,.0f}k."
            if entry.decision == store.ACCEPTED:
                text += " Its rock and capacity are reserved before any later request."
        st.info(text, icon=":material/gavel:")
        if entry.decision == store.ACCEPTED:
            st.button("Cancel this delivery", key=f"cancel.{entry.id}", icon=":material/undo:", on_click=decide,
                      args=(entry.id, store.CANCELLED))
        return
    stale = why_stale(entry)
    if stale:
        st.warning(f"{stale} Ask again before deciding.", icon=":material/history:")
        st.button("Ask again", key=f"again.{entry.id}", icon=":material/refresh:", on_click=ask_again,
                  args=(entry.client, a.request))
        return
    if a.status == desk.NO:
        return
    shown = offers(a)
    name = st.segmented_control("The client chooses", list(shown), default=next(iter(shown)), required=True,
                                key=f"choose.{entry.id}", help="Every rock here keeps its limits; only their cost, "
                                                               "Cs and recipe differ.")
    yes, no = st.columns(2)
    yes.button(f"Accept: {name.lower()}, Cs up to {shown[name].cs_limit:.3f}", key=f"accept.{entry.id}", type="primary",
               icon=":material/handshake:", on_click=accept, args=(entry.id, name), width="stretch")
    no.button("The client refuses", key=f"refuse.{entry.id}", icon=":material/close:", on_click=decide,
              args=(entry.id, store.REFUSED), width="stretch")


def ways_out(entry: store.Entry, a: Answer) -> None:
    """After a no: the smallest changes, the closest request, and the cheapest limit."""
    def button(label: str, r: Request, key: str) -> None:
        st.button(label, key=f"{key}.{entry.id}", on_click=ask_again, args=(entry.client, r), icon=":material/arrow_forward:")

    if a.changes:
        st.markdown("**One of these changes is enough**, smallest first:")
        for i, c in enumerate(a.changes):
            text, go_ = st.columns([3, 1.2], vertical_alignment="center")
            text.markdown(f"- {answers.change_text(c)}")
            with go_:
                button("Ask with this", desk._changed(a.request, c), f"change.{i}")
    elif a.closest:
        r = a.closest
        st.markdown("**The closest request we can deliver**, every blocking limit moved by the same part of the way:")
        quantity = "" if r.p2o5_t == a.request.p2o5_t else f"; {r.p2o5_t:,.0f} t of P₂O₅"
        st.markdown(f"- Cs at most **{r.cs:.3f}**; {limits_text(r.limits)}{quantity}")
        button("Ask with these limits", r, "closest")
    else:
        st.markdown("Nothing close to this request can be delivered in this period.")
    if a.counter:
        st.markdown(f"**Counter-offer.** The cheapest limit for this client, its acid included, is a Cs of up to "
                    f"**{a.counter.cs_limit:.3f}** (total ${sum(a.counter.costs(a.closest_offer or a.counter)):,.0f} per t of P₂O₅"
                    + (f", against ${sum(a.closest_offer.per_t):,.0f} for the closest request)." if a.closest_offer else ")."))
        button(f"Ask with {a.counter.cs_limit:.3f}", replace(a.request, cs=a.counter.cs_limit), "counter")


def show(entry: store.Entry) -> None:
    a = Answer.from_dict(entry.answer)
    r = a.request
    st.caption(f"Request {entry.id}, sent on day {entry.day}: {r.p2o5_t:,.0f} t of P₂O₅, {period_text(r)}, Cs at most "
               f"{r.cs:.3f}; composition: {limits_text(r.limits)}.")
    answers.verdict(a)
    if a.moved:
        names = [c.name for c in layout.clients if c.id in a.moved]
        st.caption(f"The ore has changed: the recipe already promised to {', '.join(names)} was adapted, inside its limits.")
    if a.status == desk.NO:
        ways_out(entry, a)
    if a.status == desk.COUNTER:
        answers.counter_table(a, run.params["coordinator.min_saving"])
    decision(entry, a)


def details(entry: store.Entry) -> None:
    """Everything about the rocks of this answer, on the whole width."""
    a = Answer.from_dict(entry.answer)
    shown = offers(a) if a.plan else {"Closest request": a.closest_offer} if a.closest_offer else {}
    if not shown:
        return
    st.divider()
    st.markdown("**The possible rocks and what they cost**" if len(shown) > 1 else "**What the closest request gives**")
    reference = a.plan or a.closest_offer
    answers.cost_chart(shown, reference)
    answers.offers_table(shown, reference)
    chosen = st.session_state.get(f"choose.{entry.id}") or next(iter(shown))
    name = chosen if chosen in shown else next(iter(shown))
    if entry.terms and entry.terms.get("rock") in shown:
        name = entry.terms["rock"]
    left, right = st.columns([1, 2], gap="medium")
    r = a.request if a.plan else a.closest
    with left:
        st.markdown(f"**Rock profile: {name.lower()}**")
        answers.composition(shown[name], r, received(entry.client))
        with st.expander("The other clients", icon=":material/groups:"):
            answers.others(a, shown[name], layout)
    with right:
        title, button = st.columns([3, 2], vertical_alignment="center")
        title.markdown(f"**Recipe: {name.lower()}**")
        if a.plan and button.button("Show it on the chain map", key=f"map.{entry.id}", icon=":material/account_tree:"):
            st.session_state["map.request"], st.session_state["map.rock"] = entry.id, (entry.id, name)
            st.switch_page("views/chain.py")
        answers.recipe(shown[name])


# ----- the past -----
def past_requests(id: str) -> None:
    entries = store.of_client(id)
    if not entries:
        st.caption("No request yet.")
        return
    rows = []
    for e in reversed(entries):
        r = Request(**e.request)
        offered = e.answer["counter"]["cs_limit"] if e.answer.get("counter") else None
        rows.append({"No.": e.id, "Sent on day": e.day, "P₂O₅, t": f"{r.p2o5_t:,.0f}", "Delivery": period_text(r).capitalize(),
                     "Max Cs": f"{r.cs:.3f}", "Composition": limits_text(r.limits), "Answer": answers.WORDS[e.status],
                     "Cs proposed": "" if offered is None else f"{offered:.3f}",
                     "Decision": "" if e.status == desk.NO and e.decision == store.WAITING else DECISIONS[e.decision],
                     "Cs accepted": f"{e.terms['request']['cs']:.3f}" if e.terms else ""})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def consumption_and_cs(id: str) -> None:
    c = layout.client(id)
    frame = history.of(f"client.{c.name}")
    used = frame[(frame.tag == "P2O5 used") & (frame.day <= today)]
    results = history.cs_results(c.name, today)
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Consumption, t of P₂O₅ a week**")
        weekly = used.groupby(used.day // 7).value.agg(["sum", "count"])
        weekly = weekly[weekly["count"] == 7]
        fig = go.Figure(go.Bar(x=weekly.index * 7 + 6, y=weekly["sum"], marker={"color": SERIES[0], "cornerradius": 2},
                               hovertemplate="Week ending on day %{x}: %{y:,.0f} t<extra></extra>"))
        fig.update_layout(height=260, margin={"l": 10, "r": 10, "t": 10, "b": 10}, bargap=0.25, xaxis_title="Day")
        st.plotly_chart(fig, theme="streamlit", width="stretch", key="past.used")
    with right:
        st.markdown("**Cs at its plant, week by week**")
        fig = go.Figure()
        for name, column, color, dash in (("Measured", "cs", SERIES[1], "solid"), ("Predicted from its rock", "predicted", SERIES[0], "dot")):
            fig.add_scatter(x=results.day, y=results[column], name=name, mode="lines+markers", marker={"size": 5},
                            line={"color": color, "width": 2, "dash": dash},
                            hovertemplate="Day %{x}: %{y:.3f}<extra>" + name + "</extra>")
        fig.add_hline(y=c.cs_limit, line={"color": GRAY, "width": 1.5, "dash": "dash"},
                      annotation_text=f"usual limit {c.cs_limit:.3f}", annotation_position="bottom left")
        fig.update_layout(height=260, margin={"l": 10, "r": 10, "t": 10, "b": 10}, xaxis_title="Day",
                          yaxis={"tickformat": ".3f"}, legend={"orientation": "h", "y": 1.02, "yanchor": "bottom"})
        st.plotly_chart(fig, theme="streamlit", width="stretch", key="past.cs")
    st.caption("Simulated, as if stored daily. Days below 0 are the 26 weeks before the run. Consumption would come from "
               "the sensors (PI), the Cs from the laboratory (LIMS), known the next day.")


def removed_clients() -> None:
    gone = store.past_clients({c.id for c in layout.clients})
    if gone:
        with st.expander(f"Removed clients ({len(gone)})", icon=":material/inventory_2:"):
            past_requests(st.selectbox("Removed client", list(gone), format_func=gone.get, key="removed"))


# ----- the page -----
scenario, policy, days, seed = run_controls()
page_header("Client requests", "A client asks for a quantity, a maximum Cs and, if it wants, limits on the composition. "
            "The answer covers the whole chain: yes, no with the reason, or a counter-offer.")
run = get_run(scenario, policy, days, seed)
layout = run.layout
history = get_history(run)
today = st.slider(f"Today is day (run: {SCENARIOS[scenario].title})", 0, days - 1, **kept("day"),
                  help="The answer starts from the stocks of this evening and the stops known then.")
warn_promises(policy)
id = client_bar()
client_metrics(id)
if st.session_state.pop("ask", None) == id:
    give_answer(id)

request, past, use_of = st.tabs(["Request and answer", "Past requests", "Consumption and Cs"])
with request:
    entries = store.of_client(id)
    shown = st.session_state.get(f"shown.{id}")
    entry = next((e for e in entries if e.id == shown), entries[-1] if entries else None)
    left, right = st.columns([3, 6], gap="large")
    with left:
        request_form(id)
    with right:
        if entry is None:
            st.info("No request from this client yet. Fill the form, then ask for the answer: it takes about ten seconds.",
                    icon=":material/mark_email_unread:")
        else:
            if len(entries) > 1:
                options = [e.id for e in reversed(entries)]
                names = {e.id: f"No. {e.id}, day {e.day}, Cs {e.request['cs']:.3f}: {answers.WORDS[e.status].lower()}" for e in entries}
                st.session_state[f"shown.{id}"] = entry.id
                number = st.selectbox("Request shown", options, format_func=names.get, **kept(f"shown.{id}"))
                entry = next(e for e in entries if e.id == number)
            show(entry)
    if entry is not None:
        details(entry)
with past:
    past_requests(id)
    removed_clients()
with use_of:
    consumption_and_cs(id)
