import re
import xml.etree.ElementTree as ET

import pytest

from twin.constants import ARCS, MINES
from twin.params import load
from twin.physical import view
from twin.planner.network import build_network, plant_split
from twin.planner.yearly import solve_year
from twin.run import simulate
from twin.scenarios import SCENARIOS, Change, Scenario
from webapp.chain_map import chain_svg


@pytest.fixture(scope="module")
def p():
    return load()


def test_khouribga_total_and_costs_do_not_move(p):
    assert sum(p[f"extraction.capacity.{m}"] for m in MINES) == pytest.approx(34.5)
    plan = solve_year(p, dict.fromkeys(p.acid, 3.06))
    assert plan.total == pytest.approx(494.5, rel=0.005)
    assert plan.mines["DA"] > 0


def test_daoui_mine_only_feeds_the_daoui_plant():
    assert [plant for mine, plant in ARCS if mine == "DA"] == ["Daoui"]
    net = build_network(load())
    assert len(net.classes) == 54 + 24
    assert net.chem.shape == (78, 7)


def test_plant_split_shares_add_up():
    split = plant_split({"Daoui": 100.0, "BeniAmir": 200.0, "MEA": 50.0}, to_daoui=40.0, to_beni_amir=80.0)
    assert split["SC"] == pytest.approx({"Daoui": 60 / 180, "BeniAmir": 120 / 180})
    assert split["DA"] == {"Daoui": 1.0}
    assert split["BA"] == {"BeniAmir": 1.0}
    assert split["MEA"] == {"MEA": 1.0}


@pytest.mark.parametrize("policy", ["Fixed recipe", "Local rules"])
def test_simple_policies_use_the_new_mine(policy):
    run = simulate("normal", policy, days=10)
    assert all(s["mines"]["DA"]["t"] > 0 for s in run.states)
    assert run.summary()["missing_t"] == 0


def test_mine_runs_out_without_missing_tonnes(p):
    ends = Scenario("ends", "Ends", "", changes=(Change(0, "reach", "mine.DA", 8.0),))  # 8 days of ore at full capacity
    run = simulate(ends, "Coordinator", days=35)
    mined = [s["mines"]["DA"]["t"] for s in run.states]
    assert sum(mined) <= 8 * p["extraction.capacity.DA"] * 1e6 / 365 + 1
    assert mined[-1] < 1
    assert run.summary()["missing_t"] == 0
    assert not any("mine minimum rates dropped" in text for plan in run.plans for text in plan.limits)


def test_scenario_daoui_ends_is_registered():
    assert SCENARIOS["daoui_ends"].title == "The Daoui mine runs out of ore"
    assert SCENARIOS["daoui_ends"].changes == (Change(0, "reach", "mine.DA", 20.0),)


def test_map_names_the_mine_and_the_plant():
    run = simulate("normal", "Fixed recipe", days=2)
    parts = {g.get("data-node"): " ".join(g.itertext()) for g in ET.fromstring(chain_svg(view(run), 1)).iter() if g.get("data-node")}
    assert "Daoui mine" in parts["mine.DA"] and "Daoui washing plant" in parts["plant.Daoui"]
    assert not any(re.search(r"\bDA\b", text) for text in parts.values())
