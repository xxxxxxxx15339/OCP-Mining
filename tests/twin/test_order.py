import math
import time

import pytest

from twin.constants import CS_MARGIN
from twin.params import load
from twin.planner.order import answer
from twin.planner.yearly import solve_year
from twin.policies import CoordinatorWithMargin
from twin.run import simulate


@pytest.fixture(scope="module")
def p():
    return load()


@pytest.fixture(scope="module")
def a306(p):
    return answer(p, 3.06)


def test_order_306(a306):
    a = a306
    assert a.status == "meets ceiling"
    assert a.plan.total == pytest.approx(483.1, rel=0.005)
    assert a.plan.cs["A"] == pytest.approx(3.060, abs=0.002)
    assert a.counter_ceiling == pytest.approx(3.11)
    assert a.counter.cs["A"] == pytest.approx(3.110, abs=0.002)
    assert a.counter.total == pytest.approx(479.9, rel=0.005)
    assert a.saving_year == pytest.approx(16.5e6, rel=0.03)
    assert a.extra_acid_t == pytest.approx(102e3, rel=0.03)
    assert a.needs_ratio == pytest.approx(1.563, abs=0.001)
    assert a.other_response[1.0] == pytest.approx(2.93, abs=0.01)
    assert a.other_response[0.25] == pytest.approx(3.10, abs=0.01)
    assert a.other_response[0.42] == pytest.approx(a.plan.cs["A"], abs=0.002)


def test_alternatives(p, a306):
    names = [x["name"] for x in a306.alternatives]
    assert names == [
        "No washing",
        "Lowest possible Cs",
        "Fixed recipe",
        "Cheapest rock, ignoring acid",
    ]
    lowest = a306.alternatives[1]
    assert lowest["cs"] == pytest.approx(3.012, abs=0.003)
    assert a306.alternatives[2]["cs"] == pytest.approx(3.139, abs=0.002)


def test_loose_ceiling_has_no_counter_offer(p):
    a = answer(p, 3.12)
    assert a.status == "meets ceiling"
    assert a.counter is None and a.counter_ceiling is None
    assert a.saving_t == 0 and a.saving_year == 0 and a.extra_acid_t == 0


def test_impossible_ceiling(p):
    a = answer(p, 2.95)
    assert a.status == "cannot deliver"
    assert a.plan is None and a.counter is not None
    lowest = solve_year(p, {"B": 3.12}, goal="cs_A")
    assert a.counter.cs["A"] == pytest.approx(lowest.cs["A"], abs=0.003)
    assert a.counter_ceiling == pytest.approx(a.counter.cs["A"])
    assert a.saving_year == 0 and a.extra_acid_t == 0
    assert a.blocking


@pytest.mark.parametrize("ceiling, status", [(0.0, "cannot deliver"), (2.0, "cannot deliver"), (4.0, "meets ceiling")])
def test_meaningless_ceiling_does_not_crash(p, ceiling, status):
    a = answer(p, ceiling)
    assert a.status == status
    assert (a.plan is None) == (status == "cannot deliver")


def test_answer_is_fast(p):
    start = time.perf_counter()
    answer(p, 3.06)
    assert time.perf_counter() - start < 5


def test_the_accepted_lowest_offer_delivers_every_tonne(p):
    a = answer(p, 2.95)
    assert a.proposed_ceiling == pytest.approx(math.ceil(round((a.counter_ceiling + CS_MARGIN) * 100, 6)) / 100)
    run = simulate("normal", CoordinatorWithMargin(counter_offers=False), days=14,
                   ceiling_changes=((0, "A", a.proposed_ceiling), (0, "B", 3.12)))
    assert run.summary()["missing_t"] == 0


def test_a_one_step_offer_is_proposed_as_it_is(a306):
    assert a306.proposed_ceiling == a306.counter_ceiling


def test_a_chosen_model_reaches_the_order(p, a306):
    lower = answer(p, 3.06, models={"washing": "table with lower recovery"})
    assert lower.plan.total > a306.plan.total + 1
