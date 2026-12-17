import re
from dataclasses import replace

import pytest

from tests.twin.test_webapp_more import click, open_page, page_text
from twin import layout
from twin.agents.client import usual_gap
from twin.constants import SITE_NAMES
from twin.history import past_misses, past_run
from twin.params import load
from twin.planner.profiles import backward
from twin.planner.yearly import solve_year
from webapp.common import BANNER

CLIENT = "JFC 1"


@pytest.fixture(scope="module")
def params():
    """As the page reads them: with the usual gap of each client."""
    return replace(
        load(),
        gaps={id: usual_gap(m).value for id, m in past_misses(past_run()).items()},
    )


def open_cs(client=CLIENT, **state):
    return open_page("cs_model", client=client, **state)


def test_five_measurement_estimator():
    at = open_page("cs_model", **{"cs.calculation": "Five measurements"})
    assert not at.exception
    assert [w.label for w in at.number_input if w.key.startswith("assay.")] == [
        "CaO/P₂O₅",
        "Fe₂O₃",
        "MgO",
        "Al₂O₃",
        "CO₂",
    ]
    before = cs_shown(at)
    at.number_input(key="assay.CaO/P₂O₅").set_value(0.8).run()
    assert cs_shown(at) != before
    assert at.slider(key="range.CaO/P₂O₅").value == 0.8
    at.slider(key="range.Fe₂O₃").set_value(0.5).run()
    assert at.number_input(key="assay.Fe₂O₃").value == 0.5
    at.number_input(key="assay.MgO").set_value(0.0).run()
    assert "Estimate withheld" in page_text(at)
    click(at, "Reset to historical averages")
    assert cs_shown(at) == before
    at.number_input(key="ratio.ca").set_value(44.0)
    at.number_input(key="ratio.p").set_value(55.0).run()
    click(at, "Use ratio 0.80000")
    assert at.number_input(key="assay.CaO/P₂O₅").value == 0.8
    assert not at.exception


def shown(at, label: str) -> float:
    return float(next(m.value for m in at.metric if m.label.startswith(label)))


def cs_shown(at) -> float:
    return shown(at, "Predicted Cs")


def charts(at, key: str) -> int:
    return sum(key in str(c.proto.id) for c in at.get("plotly_chart"))


def test_page_opens_with_both_directions():
    at = open_cs()
    assert not at.exception
    text = page_text(at)
    assert "limit of 3.120" in text and "can deliver to JFC 1" in text
    assert at.radio(key="cs.direction").value == "Cs → profiles"
    for card in ("Cheapest", "Lowest Cs", "Closest to today"):
        assert f"#### {card}" in text
    assert charts(at, "cs.profiles") == 1


def test_client_uses_all_five_measurements():
    at = open_cs("AB", **{"cs.direction": "Elements → Cs"})
    assert charts(at, "cs.parts") == 1
    assert not any(
        w.key in {"cs.Cd", "cs.P2O5", "cs.CaO", "cs.SO4", "cs.SiO2"}
        for w in at.number_input
    )
    gap = shown(at, "Expected at AB") - cs_shown(at)
    for label, value in zip(
        ["CaO/P₂O₅", "Fe₂O₃", "MgO", "Al₂O₃", "CO₂"], [0.8, 0.5, 1.1, 0.3, 5.8]
    ):
        before = cs_shown(at)
        at.number_input(key=f"assay.{label}").set_value(value).run()
        assert not at.exception and cs_shown(at) != before
        assert shown(at, "Expected at AB") - cs_shown(at) == pytest.approx(
            gap, abs=0.00002
        )


def test_client_withholds_prediction_outside_assay_range():
    at = open_cs(**{"cs.direction": "Elements → Cs"})
    at.number_input(key="assay.CaO/P₂O₅").set_value(1.662).run()
    assert not at.exception and "Estimate withheld" in page_text(at)
    assert not any(
        m.label.startswith(("Expected at", "Predicted Cs")) for m in at.metric
    )


def test_a_demand_out_of_reach_gives_the_lowest_cs(params):
    at = open_cs()
    at.number_input(key="cs.demand").set_value(2.95).run()
    assert not at.exception
    lowest = solve_year(
        params,
        {c.id: c.cs_limit for c in params.clients if c.id != CLIENT},
        goal="cs",
        client=CLIENT,
    ).cs[CLIENT]
    assert f"**{lowest:.3f}**" in page_text(at) and charts(at, "cs.profiles") == 0
    usable = -(-round(lowest * 100, 6) // 1) / 100
    click(at, f"Use {usable:.2f} instead")
    assert not at.exception
    assert (
        at.number_input(key="cs.demand").value == usable
        and charts(at, "cs.profiles") == 1
    )


def test_a_loose_demand_opens():
    at = open_cs()
    at.number_input(key="cs.demand").set_value(3.30).run()
    assert not at.exception and charts(at, "cs.profiles") == 1
    at.segmented_control(key="cs.mode").set_value("close to").run()
    assert not at.exception and charts(at, "cs.profiles") == 0
    assert re.search(r"Use 3\.\d\d instead", " ".join(b.label for b in at.button))


def test_nothing_delivers_when_the_others_ask_too_much():
    start = layout.default_layout()
    tight = replace(
        start,
        clients=tuple(
            c if c.id == CLIENT else replace(c, cs_limit=2.95) for c in start.clients
        ),
    )
    at = open_cs(layout=tight)
    assert not at.exception
    text = page_text(at)
    assert (
        "Nothing delivers every tonne" in text and "other clients are too tight" in text
    )


def test_a_chain_too_small_is_named_as_the_reason():
    at = open_cs(overrides={"drying.capacity": 0.0})
    assert not at.exception
    text = page_text(at)
    assert "Nothing delivers every tonne" in text and "whatever the Cs" in text
    assert "too tight" not in text


def test_the_limit_is_the_one_of_the_client_on_that_day():
    assert "limit of 3.120" in page_text(open_cs())
    assert "limit of 3.120" in page_text(open_cs(scenario="tighter", day=13))
    assert "limit of 3.060" in page_text(open_cs(scenario="tighter", day=14))
    start = layout.default_layout()
    assert "limit of 3.090" in page_text(
        open_cs(layout=start.change_client(CLIENT, cs_limit=3.09))
    )
    assert "limit of 3.120" in page_text(
        open_cs("AB", layout=start.change_client(CLIENT, cs_limit=3.09))
    )


def test_the_usual_gap_of_the_client_is_added(params):
    gap = {id: params.gap(id) for id in (CLIENT, "JFC 3")}
    assert abs(gap[CLIENT] - gap["JFC 3"]) > 0.002
    for id, value in gap.items():
        at = open_cs(id)
        assert shown(at, "Expected at") - cs_shown(at) == pytest.approx(
            value, abs=0.0011
        )


def test_the_cards_and_the_recipe_show_the_right_rock(params):
    b, at = backward(params, CLIENT, 3.06), open_cs()
    cards = page_text(at)
    for name, x in (
        ("Cheapest", b.best),
        ("Lowest Cs", b.lowest_cs),
        ("Closest to today", b.closest),
    ):
        card = cards[cards.index(f"#### {name}") :][:500]
        own = {cls: t for (cls, _, j), t in x.plan.flows.items() if j == CLIENT}
        washed = sum(t for cls, t in own.items() if cls[2] in ("LS", "LF")) / sum(
            own.values()
        )
        assert f"Cs **{x.cs:.3f}**" in card and f"**{washed:.0%}**" in card
        extra = (x.total - b.best.total) / params.share(CLIENT)
        assert (
            "**the lowest**" if x is b.best else f"**+${extra:,.1f} /t P₂O₅**"
        ) in card
    recipe = next(f.value for f in at.dataframe if "Ore quality" in f.value.columns)
    own = sum(t for (_, _, j), t in b.best.plan.flows.items() if j == CLIENT)
    assert recipe["kt a year"].str.replace(",", "").astype(
        float
    ).sum() == pytest.approx(1000 * own, abs=5)
    fed = {
        (SITE_NAMES.get(plant), family, SITE_NAMES[mine])
        for (mine, plant, family, _) in b.best.plan.ore
    }
    for _, row in recipe[
        recipe["Plant"] != "None: dryers"
    ].iterrows():  # every row names the mines behind it
        named = [re.sub(r" \d+%$", "", mine) for mine in row["Mine"].split(", ")]
        assert all((row["Plant"], row["Ore quality"], mine) in fed for mine in named)


def test_the_cs_chosen_becomes_a_request():
    at = open_cs(policy="Fixed recipe")
    at.number_input(key="cs.demand").set_value(3.04).run()
    click(at, "Make it a request of this client")
    assert not at.exception
    assert (
        at.title[0].value == "Client requests" and at.session_state["client"] == CLIENT
    )
    assert at.number_input(key=f"ask.{CLIENT}.cs").value == 3.04
