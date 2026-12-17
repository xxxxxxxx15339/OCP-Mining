"""Local development viewer for the selected V2 sulfate model."""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from day7.assay import OUT, PLANS, path

st.set_page_config(page_title="Cs V2 · Local research", layout="centered")
st.title("Cs V2 · Real measurements")
st.caption("Axe01  /  Monthly research estimate  ·  2021–2023  ·  Local use only")
choice = json.loads((OUT / "strict_choice.json").read_text())
if choice["family"] != "Sulfate":
    st.error("This viewer requires the sulfate model. Check the latest V2 selection.")
    st.stop()
history = pd.read_csv(OUT / "strict_profiles.csv", index_col="month")
fields = {"P2O5":"P₂O₅", "CaO":"CaO", "SO4":"Rock SO₄", "CO2":"CO₂"}
features = PLANS["Sulfate"][0]
public = pd.read_csv(ROOT / "reports/external/public_rock_assays.csv").set_index("sample")
profiles = pd.concat([history[list(fields)], public.reindex(columns=list(fields))])
profiles.index = profiles.index.astype(str)
def reset():
    for k in fields:
        v = profiles.at[st.session_state.sample, k]
        st.session_state["v2_"+k] = None if pd.isna(v) else float(v)

if "sample" not in st.session_state:
    st.session_state.sample = "2023-07"
    reset()
sample = st.selectbox("Monthly profile or public reference", profiles.index.tolist(), key="sample", on_change=reset)
if sample in public.index:
    st.info("Public comparison only. Matching sulfate and measured Cs are unavailable. SO₃ and SO₄ are distinct reporting bases.")
    st.link_button("Open source table", public.loc[sample,"source"])
with st.container(border=True):
    st.markdown("**Chemical composition**")
    st.caption("Use recovered percentages. V2 calculates all three ratios automatically.")
    cols = st.columns(2)
    row = {}
    for i,(k,label) in enumerate(fields.items()):
        row[k] = cols[i%2].number_input(label+" (%)", value=None, step=0.001, format="%.5f",key="v2_"+k)
    st.button("Restore selected profile", on_click=reset)
missing = [fields[k] for k,v in row.items() if v is None or v<=0]
if missing:
    st.warning("Estimate withheld. Missing or nonpositive values for " + ", ".join(missing))
    st.stop()
x = pd.Series(row)
x["ratio"], x["SO4_P"], x["CO2_P"] = x.CaO/x.P2O5,x.SO4/x.P2O5,x.CO2/x.P2O5
names = dict(fields,ratio="CaO/P₂O₅",SO4_P="SO₄/P₂O₅",CO2_P="CO₂/P₂O₅")
outside = [names[k] for k in x.index if not history[k].min()-1e-10<=x[k]<=history[k].max()+1e-10]
if outside or sample in public.index:
    st.warning("Estimate withheld. " + ("Outside recorded ranges for " + ", ".join(outside) if outside else "Choose a monthly profile to test V2."))
    st.stop()
full = pd.concat([history[features],x[features].to_frame().T],ignore_index=True)
prediction = path(full, history.Cs.values, history.clients.values,"Sulfate")[choice["parameter"]]
a,b,c = st.columns(3)
a.metric("V2 predicted Cs",f"{prediction:.5f}")
if all(round(row[k],5)==round(profiles.at[sample,k],5) for k in fields):
    actual=history.at[sample,"Cs"]
    b.metric("Recorded Cs",f"{actual:.5f}")
    c.metric("Prediction − recorded",f"{prediction-actual:+.5f}")
else:
    st.info("Edited profile. No measured outcome for this scenario.")
st.caption("Tonnes H₂SO₄ per tonne P₂O₅. These months were used for fitting. The comparison measures in-sample error only.")
st.table(pd.DataFrame([{"Ratio":names[k],"Value":f"{x[k]:.6f}"} for k in features]))
