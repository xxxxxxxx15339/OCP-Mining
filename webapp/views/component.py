"""Component page (spec 10.2): one agent, what it does now, its parameters, and a run on its own."""

import math

import pandas as pd
import streamlit as st

import twin.agents  # noqa: F401  (registers every agent model)
from twin.agents.base import MODELS, create
from twin.constants import SITE_NAMES
from twin.layout import SET_BY_LAYOUT
from twin.scenarios import SCENARIOS
from webapp.common import (
    chosen_models,
    current_params,
    default_params,
    get_run,
    kept,
    overrides,
    page_header,
    reset_overrides,
    run_controls,
    set_override,
    subscripts,
)

CHAIN_ORDER = ("deposit", "extraction", "screening", "raw_stock", "washing", "drying", "blending", "transport",
               "client", "investigator")
WORDS = {"LS": "light wash", "LF": "full wash", "SC": "Sidi Chennane", "BA": "Beni Amir", "DA": "Daoui", "BeniAmir": "Beni Amir",
         "A": "Client A", "B": "other clients", "EXPORT": "export"}
OWN_CEILING = ", ".join(sc.title for sc in SCENARIOS.values() if sc.ceiling is not None)
EXTRA_HELP = {"client.ceiling": f" Scenarios with a ceiling of their own keep it ({OWN_CEILING}); "
                                "an accepted ceiling wins over both."}
# Agents whose run alone checks a balance, and what it checks; the others show no balance line.
BALANCE_CHECKED = {
    "screening": "Every tonne and every element in comes out.",
    "washing": "Every tonne and every element in comes out.",
    "blending": "Every tonne and every element in comes out.",
    "raw_stock": "Every tonne taken leaves the pile.",
    "transport": "Every tonne shipped arrives.",
}
CHOICE_NAMES = {"bypass": "Bypass", "LS": "Light wash (LS)", "LF": "Full wash (LF)", "pipeline": "Pipeline",
                "rail": "Rail", **SITE_NAMES}


def plain(text: str) -> str:
    words = [WORDS.get(w, w) for w in str(text).replace("_", " ").split()]
    out = " ".join(words)
    return out[:1].upper() + out[1:]


def kt(t) -> str:
    return "" if t is None else f"{t / 1000:,.1f} kt"


def pct(value) -> str:
    return "" if value is None else f"{value:.2f}"


def share(used: float, capacity: float) -> str:
    """Used share of a capacity; a capacity of 0 reads 0 %."""
    return f"{used / capacity:.0%}" if capacity > 0 else "0%"


def status(part) -> str:
    available = part.get("available", 1.0)
    return "Stopped" if available <= 0 else ("Running" if available >= 1 else f"At {available:.0%}")


def now_rows(key: str, state: dict) -> list[dict]:
    """This agent's part of the day's state, as table rows with plain column names."""
    links, site = state["links"], SITE_NAMES
    if key == "deposit":
        return [{"Mine": site[m], "Ore mined, P₂O₅ %": pct(links[(f"mine.{m}", f"raw.{m}")]["P2O5"]),
                 "Ore mined, CaO/P₂O₅": pct(links[(f"mine.{m}", f"raw.{m}")]["ratio"])} for m in state["mines"]]
    if key in ("extraction", "screening"):
        return [{"Mine": site[m], "Status": status(v), "Into raw stock today": kt(v["t"]),
                 "Capacity per day": kt(v["capacity"]), "Load": share(v["t"], v["capacity"])}
                for m, v in state["mines"].items()]
    if key == "raw_stock":
        return [{"Mine": site[m], "Stock": kt(v["t"]), "Capacity": kt(v["capacity"]),
                 "Full": share(v["t"], v["capacity"]), "P₂O₅ %": pct(v["P2O5"]), "CaO/P₂O₅": pct(v["ratio"])}
                for m, v in state["raw"].items()]
    if key == "washing":
        return [{"Plant": site[p], "Status": status(v), "Fed today": kt(v["t"]), "Capacity per day": kt(v["capacity"]),
                 "Bypass": kt(v["routes"]["bypass"]), "Light wash": kt(v["routes"]["LS"]),
                 "Full wash": kt(v["routes"]["LF"]), "P₂O₅ in %": pct(v["P2O5_in"]),
                 "P₂O₅ out %": pct(v["P2O5_out"]), "Rejects": kt(v["reject_t"])}
                for p, v in state["plants"].items()]
    if key == "drying":
        d = state["dryers"]
        return [{"Status": status(d), "Dried today": kt(d["t"]), "Capacity per day": kt(d["capacity"]),
                 "Load": share(d["t"], d["capacity"])}]
    if key == "blending":
        return [{"Leaving the head tanks by": c.capitalize(), "Tonnes today": kt(links[("treated", c)]["t"]),
                 "P₂O₅ %": pct(links[("treated", c)]["P2O5"]), "CaO/P₂O₅": pct(links[("treated", c)]["ratio"]),
                 "Head tanks hold": kt(state["treated"]["t"])} for c in ("pipeline", "rail")]
    if key == "transport":
        return [{"Corridor": c.capitalize(), "Status": status(state.get(c, {})), "Moved today": kt(state[c]["t"]),
                 **{f"To {plain(j)}": kt(links[(c, f"jorf.{j}")]["t"]) for j in state["jorf"]}}
                for c in ("pipeline", "rail")]
    if key == "client":
        return [{"Client": plain(j), "Stock": kt(v["t"]),
                 "Days of need held": "" if v["days"] is None else f"{v['days']:.1f}",
                 "Missing today, t": f"{v['missing_t']:,.0f}",
                 "Cs this week": "" if v["cs_week"] is None else f"{v['cs_week']:.3f}",
                 "Ceiling": "" if v["ceiling"] is None else f"{v['ceiling']:.3f}"} for j, v in state["jorf"].items()]
    return []


def slider_format(low: float, high: float) -> tuple[float, str]:
    step = (high - low) / 200
    digits = max(0, -math.floor(math.log10(step))) if step > 0 else 0
    step = round(step, digits) or 10 ** -digits
    return step, f"%.{digits}f"


def parameters(agent, params) -> None:
    ids = [id for id in agent.parameter_ids() if id not in SET_BY_LAYOUT]
    if len(ids) < len(agent.parameter_ids()):
        names = [plain(params.table.at[id, "name"]) for id in agent.parameter_ids() if id in SET_BY_LAYOUT]
        st.caption(f"Set on the page Configure the chain: {', '.join(names).lower()}.")
    if not ids:
        st.caption("This agent has no parameters.")
        return
    table = params.table
    cols = st.columns(2, gap="large")
    for i, id in enumerate(ids):
        row = table.loc[id]
        low, high = float(row["min"]), float(row["max"])
        step, fmt = slider_format(low, high)
        name, unit = plain(row["name"]), str(row["unit"])
        label = name if unit in name.split() else f"{name} ({unit})"
        with cols[i % 2]:
            st.slider(label, low, high, float(row["value"]), step=step, format=fmt,
                      key=f"param.{id}", on_change=lambda id=id: set_override(id, st.session_state[f"param.{id}"]),
                      help=f"Default {default_params()[id]:g}. Allowed from {low:g} to {high:g}."
                           + EXTRA_HELP.get(id, ""))
            mark = "⚠ " if row["label"] == "Assumed" else ""
            changed = " **Changed.**" if id in overrides() else ""
            st.caption(f"{mark}**{row['label']}**: {row['source']}{changed}")


def try_alone(key: str, agent) -> None:
    values = {}
    cols = st.columns(len(agent.inputs) + 1, vertical_alignment="bottom")
    for col, (name, spec) in zip(cols, agent.inputs.items()):
        widget_key = f"try.{key}.{name}"
        if spec["type"] == "choice":
            values[name] = col.selectbox(plain(name), spec["options"], key=widget_key,
                                         format_func=lambda o: CHOICE_NAMES.get(o, o))
        else:
            default = spec["default"]
            step = 1000 if isinstance(default, int) and default >= 1000 else None
            values[name] = col.number_input(plain(name), value=default, step=step, key=widget_key)
    if not cols[-1].button("Run", key="try.run", type="primary", icon=":material/play_arrow:", width="stretch"):
        st.caption("Choose the inputs, then run the agent on its own, outside the chain.")
        return
    try:
        result = agent.try_once(**values)
    except ValueError as error:
        st.error(str(error))
        return
    st.markdown(subscripts(result["summary"]).replace("\n", "  \n"))
    st.dataframe(pd.DataFrame(result["table"]), hide_index=True)
    checked = BALANCE_CHECKED.get(key)
    if checked is None:
        return
    if result["balance_ok"]:
        st.success(f"Balance closed ✓ {checked}")
    else:
        st.error("Balance not closed: the run was refused.")


scenario, policy, days, seed = run_controls()
params = current_params()
keys = [k for k in CHAIN_ORDER if k in MODELS]
titles = {k: create(k, params).title for k in keys}
st.session_state.setdefault("agent", keys[0])
key = st.columns([1, 2])[0].selectbox("Component", keys, format_func=titles.get, **kept("agent"),
                                      help="Every stage of the chain, from the deposit to the clients.")
models = list(MODELS[key])
model = chosen_models().get(key, models[0])
agent = create(key, params, model=model)
page_header(agent.title, subscripts(agent.role))
day = st.session_state["day"]

about, choice = st.columns([3, 2], gap="large")
with about:
    st.markdown(f"**What it decides.** {subscripts(agent.decides)}")
    with st.expander("Equations", icon=":material/function:"):
        st.code(subscripts(agent.equations), language=None, wrap_lines=True)
if len(models) > 1:
    def _set_model() -> None:
        chosen = st.session_state[f"model.{key}"]
        if chosen == models[0]:
            chosen_models().pop(key, None)
        else:
            chosen_models()[key] = chosen
    choice.selectbox("Model", models, index=models.index(model), key=f"model.{key}", on_change=_set_model,
                     format_func=plain, help="Every page uses the model chosen here.")

# "Now" needs the run, which can take a while: its place is kept, and it is filled last, so that
# the parameters and "Try it alone" come back at once after a change.
now = st.container()

st.subheader("Parameters")
left, right = st.columns([3, 1], vertical_alignment="center")
left.caption("A change applies to every page and starts a new run. ⚠ marks values assumed for the proof of concept.")
right.button("Reset to defaults", key="reset.page", on_click=reset_overrides, icon=":material/restart_alt:",
             width="stretch")
parameters(agent, params)

st.subheader("Try it alone")
try_alone(key, agent)

with now:
    st.subheader(f"Now, day {day}")
    run = get_run(scenario, policy, days, seed)
    if key == "investigator":
        alerts = [e for e in run.ledger.events if e["kind"] == "alert" and e["day"] <= day]
        if alerts:
            st.code(subscripts(alerts[-1]["text"]), language=None, wrap_lines=True)
        else:
            st.caption(f"No alert in this run up to day {day}, so nothing to investigate.")
    else:
        st.dataframe(pd.DataFrame(now_rows(key, run.states[day])), hide_index=True)
