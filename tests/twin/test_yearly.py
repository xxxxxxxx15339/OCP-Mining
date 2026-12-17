import pytest

from twin.constants import FAMILIES, MINES, PLANTS
from twin.params import load
from twin.planner.network import build_network, make_agents
from twin.planner.yearly import MT_Y, fixed_recipe_year, solve_net, solve_year


CLIENTS = load().acid


def same(ceiling):
    return dict.fromkeys(CLIENTS, ceiling)


@pytest.fixture(scope="module")
def p():
    return load()


def test_fixed_recipe(p):
    plan = fixed_recipe_year(p)
    assert plan.ore_mt == pytest.approx(23.30, abs=0.05)
    assert plan.product_mt == pytest.approx(22.45, abs=0.05)
    for client in CLIENTS:  # today everyone gets the same rock
        assert plan.profile[client][:2] == pytest.approx([30.2, 50.2], abs=0.05)
    assert plan.cs_all == pytest.approx(3.139, abs=0.002)


@pytest.mark.parametrize(
    "ceiling, cs, rock, acid, total",
    [
        (None, 3.126, 129.2, 350.1, 479.3),
        (3.12, 3.120, 130.1, 349.4, 479.5),
        (3.08, 3.080, 141.1, 345.0, 486.0),
        (3.06, 3.060, 151.8, 342.7, 494.5),
        (3.04, 3.040, 170.7, 340.5, 511.2),
    ],
)
def test_ceiling_table(p, ceiling, cs, rock, acid, total):
    plan = solve_year(p, None if ceiling is None else same(ceiling))
    assert plan.cs_all == pytest.approx(cs, abs=0.002)
    assert plan.rock_cost == pytest.approx(rock, rel=0.005)
    assert plan.acid_cost == pytest.approx(acid, rel=0.005)
    assert plan.total == pytest.approx(total, rel=0.005)


def test_unreachable(p):
    assert solve_year(p, same(3.02)) is None


@pytest.mark.parametrize("price, cs", [(210, 3.113), (360, 3.085)])
def test_expensive_acid_lowers_cs(p, price, cs):
    assert solve_year(p, None, acid_price=price).cs_all == pytest.approx(cs, abs=0.002)


@pytest.mark.parametrize("phi, cs", [(1.0, 3.034), (0.25, 3.141)])
def test_plant_response(p, phi, cs):
    plan = solve_year(p.with_overrides({"client.phi": phi}), None)
    assert plan.cs_all == pytest.approx(cs, abs=0.002)


def test_weak_response_cannot_reach_306(p):
    weak = p.with_overrides({"client.phi": 0.25})
    assert solve_year(weak, same(3.06)) is None


def test_one_client_alone_asks_for_less(p):
    """Only its rock changes; the whole chain pays less than when everyone asks for it."""
    plan = solve_year(p, {**same(3.12), "JFC 1": 3.06})
    assert plan.cs["JFC 1"] <= 3.06 + 1e-6 < max(plan.cs.values())
    assert plan.total == pytest.approx(479.936, abs=0.01)
    assert plan.total < solve_year(p, same(3.06)).total


def test_the_usual_gap_of_a_client_is_counted_in_its_limit(p):
    from dataclasses import replace

    limits = {**same(3.12), "E": 3.06}
    plain, gap = solve_year(p, limits), solve_year(replace(p, gaps={"E": 0.015}), limits)
    assert gap.cs["E"] == pytest.approx(3.06, abs=1e-6)  # gap included, so its rock is 0.015 better
    ratio = lambda plan: plan.profile["E"][1] / plan.profile["E"][0]
    assert ratio(gap) < ratio(plain)
    assert gap.total > plain.total


def test_mea_plant_stopped(p):
    plan = solve_year(p, same(3.08), availability={"plant.MEA": 0})
    assert plan.total == pytest.approx(492.4, abs=0.1)
    assert plan.plants["BeniAmir"] == pytest.approx(12.0, abs=0.1)
    assert plan.rail_mt == pytest.approx(4.9, abs=0.1)


def test_swapped_model_reaches_the_planner(p):
    ceilings = same(3.06)
    base = solve_net(build_network(p), p, ceilings)
    agents = make_agents(p, models={"washing": "table with lower recovery"})
    swapped = solve_net(build_network(p, agents), p, ceilings)
    assert swapped.total > base.total + 0.1


def test_plan_respects_every_limit(p):
    ceilings = same(3.06)
    plan = solve_year(p, ceilings)
    net = build_network(p)
    index = {k: i for i, k in enumerate(net.classes)}
    tol = 1e-6
    cap = lambda x: x * MT_Y + tol
    ore = plan.ore
    for m in MINES:
        mined = sum(t for (mm, _, _, _), t in ore.items() if mm == m)
        assert net.mine_min[m] * MT_Y - tol <= mined <= cap(net.mine_capacity[m])
        for i, f in enumerate(FAMILIES):
            share = sum(t for (mm, _, ff, _), t in ore.items() if (mm, ff) == (m, f))
            low, high = (1 - net.tilt) * net.mixes[m][i], (1 + net.tilt) * net.mixes[m][i]
            assert low * mined - tol <= share <= high * mined + tol
    for plant in PLANTS:
        used = sum(t for (_, pp, _, _), t in ore.items() if pp == plant)
        assert used <= cap(net.plant_capacity[plant])
    for (m, plant), limit in net.link_capacity.items():
        used = sum(t for (mm, pp, _, _), t in ore.items() if (mm, pp) == (m, plant))
        assert used <= cap(limit)
    flows = plan.flows
    by_corridor = lambda c: sum(t for (_, cc, _), t in flows.items() if cc == c)
    assert by_corridor("rail") <= cap(net.dryer_capacity)
    assert by_corridor("pipeline") <= cap(net.pipeline_capacity)
    export = sum(t for (_, _, j), t in flows.items() if j == "EXPORT")
    export_rail = sum(t for (_, c, j), t in flows.items() if j == "EXPORT" and c == "rail")
    assert export_rail >= net.export_rail_min * export - tol
    assert export == pytest.approx(net.need["EXPORT"] * MT_Y, abs=tol)
    for cls, c, _ in flows:
        if cls[0] == "direct":
            assert c == "rail"
    for j in CLIENTS:
        mine = [(index[k], t) for (k, c, jj), t in flows.items() if jj == j]
        rock = sum(t for _, t in mine)
        p2o5 = sum(t * net.chem[i, 0] / 100 for i, t in mine)
        assert p2o5 == pytest.approx(net.need[j] * MT_Y, abs=tol)
        assert p2o5 / rock * 100 >= net.floor[j] - tol
        assert plan.cs[j] <= ceilings[j] + 1e-6
    for j in ("EXPORT",):
        mine = [(index[k], t) for (k, c, jj), t in flows.items() if jj == j]
        assert sum(t * net.chem[i, 0] for i, t in mine) / sum(t for _, t in mine) >= net.floor[j] - tol
    assert plan.ore_mt == pytest.approx(sum(plan.mines.values()))
