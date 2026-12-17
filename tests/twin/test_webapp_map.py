"""The details opened from the map, and the recipe of a request drawn on it."""

import xml.etree.ElementTree as ET

import pytest
from streamlit.testing.v1 import AppTest

from tests.twin.test_webapp_more import APP, page_text
from twin import desk
from twin.history import past_misses, past_run
from twin.physical import view
from twin.request import Request
from twin.run import simulate
from webapp.chain_map import RECIPE, chain_svg, node_names, recipe_path


@pytest.fixture(scope="module")
def run():
    return simulate("normal", "Fixed recipe", days=16, past=past_misses(past_run()))


@pytest.fixture(scope="module")
def rock(run):
    return desk.answer(run, 10, Request("JFC 1", 30_000.0, 2, 4, 3.10, {})).plan


def test_the_recipe_is_drawn_from_the_loading_points_to_the_client(run, rock):
    path = recipe_path(rock.recipe, "JFC 1", run.layout)
    assert sum(path.sources.values()) == pytest.approx(1)
    assert sum(path.arcs.values()) + sum(path.direct.values()) == pytest.approx(1)
    assert sum(path.lines.values()) == pytest.approx(sum(path.arcs.values()))
    root = ET.fromstring(chain_svg(view(run), 10, path=path))
    parts = {g.get("data-node"): g for g in root.iter() if g.get("data-node")}
    assert parts["client.JFC 1"].get("opacity") is None and parts["client.AB"].get("opacity")
    for mine in ("DA", "SC", "BA", "MEA"):
        text = "".join(parts[f"mine.{mine}"].itertext())
        assert (f"{path.mine(mine):.0%}" in text) == (parts[f"mine.{mine}"].get("opacity") is None)
    assert any(x.get("class") == "recipe" and x.get("stroke") == RECIPE for x in root.iter())
    assert RECIPE not in chain_svg(view(run), 10)


def test_every_part_opens_its_details_and_its_history(run):
    at = AppTest.from_file(APP, default_timeout=300)
    for key, value in {"scenario": "mea_stop", "policy": "Fixed recipe", "days": 30, "day": 15}.items():
        at.session_state[key] = value
    at.run()
    names = node_names(run.layout)
    nodes = [n for n in names if not n.startswith("client.")] + ["client.AB"]
    for node in nodes:
        at.selectbox(key="pick.node").set_value(node).run()
        assert not at.exception, (node, at.exception)
        assert at.session_state["node"] == node and names[node] in [s.value for s in at.subheader]
        assert any(s.key and s.key.startswith(f"past.tag.{node}") for s in at.selectbox), node
        if node == "plant.Daoui":
            frame = next(f.value for f in at.dataframe if "Step" in f.value.columns)
            assert {"1. Ore received", "4. To the head station"} <= set(frame.Step) and "CaO/P₂O₅" in frame.columns
            assert "P₂O₅ closes" in page_text(at)
        if node == "raw.SC":
            assert "Example only, not connected" in page_text(at)
