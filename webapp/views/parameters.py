"""Parameters page (spec 10.6): every number the twin uses, the changes in force, and the run's data."""

import pandas as pd
import streamlit as st

from twin.constants import SITE_NAMES
from twin.export import export_zip
from webapp.common import (
    ceiling_changes,
    chosen_models,
    current_layout,
    current_params,
    default_params,
    get_run,
    overrides,
    page_header,
    reset_overrides,
    run_controls,
    subscripts,
)

LABEL_ORDER = ("Provided", "Measured", "Published", "Science", "Assumed")


def plain(text) -> str:
    text = str(text).replace("_", " ")
    return text[:1].upper() + text[1:]


scenario, policy, days, seed = run_controls()
page_header("Parameters", "Every number the twin uses, where it comes from, and how sure we are of it.")
table = current_params().table
assumed = int((table.label == "Assumed").sum())
st.markdown(f"**{assumed} of {len(table)} values are assumed** for the proof of concept. "
            "The others are provided by OCP, measured on its data, published, or physics and chemistry.")

left, middle, right = st.columns([1, 1, 2])
components = left.multiselect("Component", sorted(table.component.unique()), format_func=plain,
                              key="params.component", placeholder="All components")
labels = middle.multiselect("Label", [x for x in LABEL_ORDER if x in set(table.label)], key="params.label",
                            placeholder="All labels")
words = right.text_input("Search", key="params.search", placeholder="Name, source or note")
shown = table
if components:
    shown = shown[shown.component.isin(components)]
if labels:
    shown = shown[shown.label.isin(labels)]
if words:
    text = (shown.index + " " + shown.name + " " + shown.source.fillna("") + " " + shown.note.fillna("")).str.lower()
    shown = shown[text.str.contains(words.lower(), regex=False)]
frame = pd.DataFrame({
    "Component": shown.component.map(plain), "Name": shown.name.map(plain), "Value": shown.value,
    "Unit": shown.unit, "Allowed from": shown["min"], "to": shown["max"],
    "Label": shown.label.map(lambda x: f"⚠ {x}" if x == "Assumed" else x),
    "Source": shown.source.map(lambda x: subscripts(str(x))), "Confidence": shown.confidence.map(plain),
    "Changed": [id in overrides() for id in shown.index],
})
st.dataframe(frame, hide_index=True, width="stretch", height=420,
             column_config={"Value": st.column_config.NumberColumn(format="%g"),
                            "Allowed from": st.column_config.NumberColumn(format="%g"),
                            "to": st.column_config.NumberColumn(format="%g")})
st.caption(f"{len(shown)} of {len(table)} values shown.")

st.subheader("Changes in force")
defaults = default_params()
lines = [f"- {plain(table.at[id, 'name'])} ({plain(table.at[id, 'component'])}): {defaults[id]:g} → **{value:g}** "
         f"{table.at[id, 'unit']}" for id, value in overrides().items()]
lines += [f"- Model of {plain(key)}: **{plain(model)}**" for key, model in chosen_models().items()]
lines += [f"- {SITE_NAMES[client]}: ceiling **{ceiling:.3f}** from day {day}" for day, client, ceiling in
          ceiling_changes()]
if lines:
    st.markdown("\n".join(lines))
    st.button("Reset to defaults", key="reset.params", on_click=reset_overrides, icon=":material/restart_alt:")
else:
    st.caption("None: every page uses the values above, as in the parameter file.")

st.subheader("Synthetic data of the current run")
st.markdown("The days, weeks, flows, lots, events and parameters of the run chosen in the sidebar, as CSV files "
            "with a README.")
st.caption(":material/lock: For internal use only: confidential values are left out of parameters.csv, but the "
           "weekly ceilings, predicted Cs and corrections still reveal some. Do not share outside the project "
           "without authorization.")
settings = (scenario, policy, days, seed, current_layout(), tuple(sorted(overrides().items())), tuple(ceiling_changes()),
            tuple(sorted(chosen_models().items())))
if st.button("Prepare the data", key="params.prepare", icon=":material/folder_zip:"):
    run = get_run(scenario, policy, days, seed)
    name = f"twin-{scenario}-{policy.lower().replace(' ', '-')}-seed{seed}-{days}d.zip"
    st.session_state["export"] = (settings, name, export_zip(run))
prepared = st.session_state.get("export")
if prepared and prepared[0] == settings:  # data of another run is not offered
    st.download_button(f"Download {prepared[1]}", prepared[2], file_name=prepared[1], mime="application/zip",
                       type="primary", icon=":material/download:", key="params.download")
