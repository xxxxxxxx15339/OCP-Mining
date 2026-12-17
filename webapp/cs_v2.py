"""Local presentation of the V2 sulfate model. No training data bundled."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1] / "twin_private" / "cs_v2"
FIELDS = {"P2O5": "P₂O₅", "CaO": "CaO", "SO4": "Rock SO₄", "CO2": "CO₂"}
FILES = ["strict_profiles.csv", "strict_predictions.csv", "strict_choice.json"]
GREEN = "#00754a"


def available():
    return (
        st.get_option("server.address") in ("127.0.0.1", "localhost", "::1")
        and all((ROOT / f).is_file() for f in FILES)
        and st.context.ip_address
        in (
            None,
            "127.0.0.1",
            "::1",
        )
    )


def ratios(x):
    return x[["CaO", "SO4", "CO2"]].div(x.P2O5, axis=0)


def estimate(history, row, alpha):
    # Same standardized, constant-weight Ridge as day7.assay.path.
    x = ratios(history)
    scale = x.std(ddof=0).replace(0, 1)
    z = ((x - x.mean()) / scale).to_numpy()
    delta = ((ratios(pd.DataFrame([row])).iloc[0] - x.mean()) / scale).to_numpy()
    beta = np.linalg.solve(
        z.T @ z + np.eye(3) * alpha / history.clients.mean(),
        z.T @ (history.Cs - history.Cs.mean()),
    )
    return float(history.Cs.mean() + delta @ beta)


def load_cases():
    hist = pd.read_csv(ROOT / FILES[0], index_col="month")
    archive = pd.read_csv(ROOT / FILES[1])
    choice = json.loads((ROOT / FILES[2]).read_text())
    if choice["family"] != "Sulfate":
        raise ValueError("The local selection is no longer the sulfate model.")
    cases = archive[archive.model == "Sulfate"].set_index("month").copy()
    cases["V1"] = archive[archive.model == "V1"].set_index("month").prediction
    if list(cases.index) != list(hist.index[12:]) or len(cases) != 24:
        raise ValueError("Development calendar mismatch.")
    cases["actual"] = hist.loc[cases.index, "Cs"]
    cases["loss"] = (cases.actual - cases.prediction).abs()
    return hist, cases, float(choice["parameter"])


def render(client=None, params=None):
    if not available():
        st.info("Local V2 data unavailable.")
        return
    hist, cases, alpha = load_cases()
    st.markdown("### Enter chemical values · Get Cs")
    name = params.name(client) if client and params else "Axe01"
    gap = params.gap(client) if client and params else 0.0
    limit = params.client(client).cs_limit if client and params else None
    st.caption(
        f"V2 estimate for {name} · Enter real assay percentages. No date or profile selection is needed."
    )
    means = hist[list(FIELDS)].mean()
    lows, highs = hist[list(FIELDS)].min(), hist[list(FIELDS)].max()
    with st.container(border=True):
        st.markdown("**Rock chemistry**")
        st.caption(
            "Starting values are the historical averages. Values outside the observed range are flagged."
        )
        cols = st.columns(2)
        row = {}
        for i, (key, label) in enumerate(FIELDS.items()):
            row[key] = cols[i % 2].number_input(
                f"{label} (%)",
                min_value=0.0,
                value=float(means[key]),
                step=0.01,
                format="%.5f",
                key=f"v2.input.{key}",
                help=f"Observed range {lows[key]:.5f} to {highs[key]:.5f} %",
            )

        def reset_inputs():
            for key in FIELDS:
                st.session_state[f"v2.input.{key}"] = float(means[key])

        st.button("Reset values", on_click=reset_inputs)
    outside = [
        FIELDS[k]
        for k in FIELDS
        if not lows[k] - 0.00001 <= row[k] <= highs[k] + 0.00001
    ]
    if outside:
        st.warning(
            "Prediction withheld because these values are outside the historical data range: "
            + ", ".join(outside)
        )
    else:
        value = estimate(hist, row, alpha)
        expected = value + gap
        a, b, _details = st.columns(3)
        a.metric("V2 predicted Cs", f"{value:.5f}")
        if params and client:
            b.metric(
                f"Expected at {name}",
                f"{expected:.5f}",
                f"recent gap {gap:+.5f}",
                delta_color="off",
            )
            if limit is not None:
                status = st.warning if expected > limit else st.success
                status(
                    f"Expected Cs is {abs(expected - limit):.5f} {'above' if expected > limit else 'below'} {name}'s limit of {limit:.3f}. The client adjustment is a scenario estimate."
                )
        st.caption("Tonnes of sulfuric acid per tonne of P₂O₅ · Updates automatically")
        st.markdown("**Calculated V2 features**")
        ratios = {key: row[key] / row["P2O5"] for key in ("CaO", "SO4", "CO2")}
        st.write(
            f"CaO/P₂O₅ **{ratios['CaO']:.5f}** · SO₄/P₂O₅ **{ratios['SO4']:.5f}** · CO₂/P₂O₅ **{ratios['CO2']:.5f}**"
        )
    with st.expander("How V2 was evaluated"):
        st.write(
            f"On 24 chronological development predictions, V2 MAE was {cases.loss.mean():.5f}; V1 MAE was {(cases.V1 - cases.actual).abs().mean():.5f}. Model selection used this development period."
        )
        st.caption(
            "This is a monthly research estimate, not a delivery guarantee. Check assay basis and operational conditions before decisions."
        )
    st.caption(
        "V2 uses CaO, rock SO₄ and CO₂ divided by P₂O₅. Client simulator → Cs → profiles uses the original supply chain equations."
    )
