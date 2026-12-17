"""Test bench page (spec 10.4): the saved results of every scenario under every policy. Nothing is computed here."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twin.bench import RESULTS, summarise
from twin.policies import POLICIES
from twin.scenarios import SCENARIOS
from webapp.common import default_params, page_header, subscripts

POINT = "#257de0"  # categorical slot 1: every policy is a position on the axis, not a colour
SHORT = {"Fixed recipe": "Fixed<br>recipe", "Local rules": "Local<br>rules", "Coordinator": "Coordinator",
         "Coordinator with margin": "Coordinator<br>with margin"}
CHARTS = (
    ("total_cost_t", "Total cost, $/t P₂O₅", "$%{y:,.1f}", ",.0f"),
    ("cs_mean", "Mean weekly Cs", "%{y:.3f}", ".3f"),
    ("weeks_above", "Weekly checks above the Cs limit", "%{y:.0f}", ",.0f"),
    ("missing_t", "Missing P₂O₅, t", "%{y:,.0f} t", ",.0f"),
    ("washed_share", "Share of ore washed", "%{y:.0%}", ".0%"),
)


COUNTS = ("weeks_above", "missing_t")


@st.cache_data(show_spinner=False)
def load(mtime: float) -> pd.DataFrame:
    return pd.read_csv(RESULTS)


def number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}"


def cell(row: pd.Series, checks: int, repeats: int) -> str:
    """One scenario under one policy: cost with its range, mean Cs, checks above, missing tonnes."""
    lines = [f"**${row.total_cost_t_mean:,.0f}** ({row.total_cost_t_p05:,.0f} to {row.total_cost_t_p95:,.0f})",
             f"Cs {row.cs_mean_mean:.3f}"]
    above = row.weeks_above_mean
    if above >= 0.05:
        lines.append(f":red[✕ {number(above, 0 if above == round(above) else 1)} of {checks} above]")
    else:
        lines.append(f"0 of {checks} above")
    if row.missing_t_mean >= 1:
        lines.append(f":orange[⚠ {row.missing_t_mean:,.0f} t P₂O₅ missing]")
    if row.repeats < repeats:
        lines.append(f"Only {row.repeats} of {repeats} runs saved")
    return "<br>".join(lines)


def table(summary: pd.DataFrame, checks: int, repeats: int) -> str:
    policies = [p for p in POLICIES if p in set(summary.policy)]
    head = "| Scenario | " + " | ".join(policies) + " |\n|---|" + "---|" * len(policies) + "\n"
    rows = []
    for key, scenario in SCENARIOS.items():
        part = summary[summary.scenario == key].set_index("policy")
        if part.empty:
            continue
        cells = [cell(part.loc[p], checks, repeats) if p in part.index else "No saved run" for p in policies]
        rows.append(f"| **{scenario.title}** | " + " | ".join(cells) + " |")
    return head + "\n".join(rows)


def chart(results: pd.DataFrame, column: str, title: str, hover: str, tick: str, ceiling: float | None) -> None:
    fig = go.Figure()
    policies = [p for p in POLICIES if p in set(results.policy)]
    x = [SHORT[p] for p in policies]
    for policy, label in zip(policies, x):
        values = results[results.policy == policy]
        fig.add_scatter(x=[label] * len(values), y=values[column], mode="markers", showlegend=False,
                        marker={"color": POINT, "size": 9, "opacity": 0.75,
                                "line": {"width": 1.5, "color": "rgba(255,255,255,0.8)"}},
                        customdata=values.seed, hovertemplate="Seed %{customdata}: " + hover + "<extra></extra>")
    means = results.groupby("policy")[column].mean().reindex(policies)
    fig.add_scatter(x=x, y=means, mode="markers", name="Mean", showlegend=False,
                    marker={"symbol": "line-ew", "size": 30, "line": {"width": 3, "color": "gray"}},
                    hovertemplate="Mean: " + hover + "<extra></extra>")
    if ceiling is not None:
        fig.add_hline(y=ceiling, line={"color": "gray", "width": 1.5, "dash": "dash"},
                      annotation_text=f"limit {ceiling:.2f}", annotation_position="top left")
    yaxis = {"tickformat": tick}
    if column in COUNTS:  # tonnes and weeks start at zero; all zero gets one tick, not a made-up scale
        yaxis |= {"rangemode": "tozero"} if results[column].max() > 0 else {"range": [-0.5, 1], "tickvals": [0]}
    fig.update_layout(height=260, margin={"l": 10, "r": 10, "t": 10, "b": 10}, yaxis=yaxis, xaxis={"tickangle": 0})
    st.markdown(f"**{title}**")
    st.plotly_chart(fig, theme="streamlit", width="stretch", key=f"chart.{column}")


page_header("Test bench", "Every scenario under every policy, with the same ore variation and the same stops "
            "for every policy; washing variation and train delays follow from each policy's own orders. "
            "The results were computed once and saved; nothing is simulated on this page.")
if not RESULTS.exists():
    st.warning("No saved results yet. Run `python -m twin.bench --repeats 3 --days 90` from the project folder.",
               icon=":material/hourglass_empty:")
    st.stop()
results = load(RESULTS.stat().st_mtime)
summary = summarise(results)
repeats, days, checks = int(summary.repeats.max()), int(results.days.iloc[0]), int(results.weekly_checks.iloc[0])
st.markdown(f"**{repeats} repeats of {days} days for each cell**, saved {results.saved.iloc[0]}. "
            f"Cost is the mean, with the 5 % to 95 % range in brackets; with {repeats} repeats that range is close "
            f"to the lowest and highest run. A weekly check is one client's Cs for one week: {checks} per run.")
st.info("How to read it: compare the policies along a row. A cheaper policy is not better if it breaks a "
        "client's Cs limit (✕) or leaves tonnes missing (⚠): its saving is paid by the client's acid or by rock not "
        "delivered.", icon=":material/lightbulb:")
st.caption("Missing tonnes: when no blend can keep a client's limit, the coordinators do not plan to ship above it: "
           "they leave tonnes missing.")
if (summary.repeats < repeats).any() or len(summary) < len(SCENARIOS) * len(POLICIES):
    st.caption("Some runs stopped with an error and are not in the file: their cells say how many runs were saved.")
st.markdown(table(summary, checks, repeats), unsafe_allow_html=True)

st.divider()
st.subheader("One scenario, policy by policy")
keys = [k for k in SCENARIOS if k in set(results.scenario)]
scenario = st.selectbox("Scenario", keys, index=keys.index("normal") if "normal" in keys else 0,
                        format_func=lambda k: SCENARIOS[k].title, key="bench.scenario")
picked = SCENARIOS[scenario]
st.caption(f"{subscripts(picked.shows)}. Each dot is one repeat (seed), the grey bar is the mean of the "
           f"{repeats} repeats.")
limits = {c.cs_limit for c in default_params().clients}  # the bench runs with the starting configuration
steady = len(limits) == 1 and not any(change.kind == "ceiling" for change in picked.changes)
rows = results[results.scenario == scenario]
counts = rows.groupby("policy").seed.count()
notes = [f"{policy}: no saved run in this scenario" for policy in POLICIES if policy not in counts.index]
notes += [f"{policy}: {n} of {repeats} runs saved" for policy, n in counts.items() if n < repeats]
if notes:
    st.caption("Some runs stopped with an error. " + "; ".join(notes) + ".")
columns = st.columns(3, gap="medium")
for i, (column, title, hover, tick) in enumerate(CHARTS):
    with columns[i % 3]:
        chart(rows, column, title, hover, tick, min(limits) if column == "cs_mean" and steady else None)
