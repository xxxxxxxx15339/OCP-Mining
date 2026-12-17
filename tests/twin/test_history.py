import time

import numpy as np
import pandas as pd
import pytest

from twin.agents.client import usual_gap
from twin.constants import ELEMENTS, MINES
from twin.history import COLUMNS, History, drift_before, known, past_misses, past_run, statistics
from twin.layout import default_layout
from twin.params import load
from twin.physical import PAST_DAYS
from twin.planner.network import make_agents
from twin.run import simulate


@pytest.fixture(scope="module")
def past():
    return past_run()


@pytest.fixture(scope="module")
def run(past):
    return simulate("mea_stop", "Fixed recipe", 20, past=past_misses(past))


@pytest.fixture(scope="module")
def history(run, past):
    return History(run, past)


def test_the_past_is_26_weeks_and_quick(run):
    started = time.perf_counter()
    past = past_run(run.layout)
    assert len(past.states) == PAST_DAYS == 26 * 7
    assert time.perf_counter() - started < 15
    assert past.layout == run.layout and past.scenario == "normal"
    again = past_run(run.layout)
    assert again.days.equals(past.days)


def test_the_ore_drift_joins_at_day_0():
    p = load()
    path = drift_before(p, 0, None, 400)
    deposit = make_agents(p, 0)["deposit"]
    assert path[-1] == pytest.approx(deposit._slow)  # yesterday's drift is where the run starts
    p2o5 = path[:, 0]  # percent of its base value
    assert np.abs(np.diff(p2o5)).max() < 2  # it moves slowly
    assert p2o5.std() > 0.5  # but it does move


def test_constant_ore_has_no_drift():
    assert drift_before(load(), 0, {"deposit": "constant ore"}, 10) is None


def test_every_part_of_the_chain_has_a_history(history):
    nodes = history.nodes()
    for node in ("mine.SC", "raw.MEA", "plant.Daoui", "head", "pipe", "terminal", "client.JFC 1", "export", "dryers"):
        assert node in nodes
        frame = history.of(node)
        assert list(frame.columns) == list(COLUMNS)
        assert frame.day.min() <= -PAST_DAYS + 6 and frame.day.max() == 19
        assert set(frame.source) <= {"PI", "LIMS"}
        assert frame.value.notna().all() and np.isfinite(frame.value).all()


def test_sources_history_adds_up_to_the_mine(history):
    frame = history.of("mine.SC")
    tonnes = frame[frame.tag == "Tonnes"].pivot(index="day", columns="item", values="value").fillna(0)
    sources = [s.name for s in default_layout().of_mine("SC")]
    assert tonnes[sources].sum(axis=1).to_numpy() == pytest.approx(tonnes["Whole mine"].to_numpy())


def test_the_whole_table_is_the_nodes_put_together(history):
    table = history.table()
    assert len(table) == sum(len(history.of(n)) for n in history.nodes())
    assert set(table.node) == set(history.nodes())
    assert not table.duplicated(["day", "node", "item", "tag"]).any()


def test_laboratory_results_are_known_the_next_day(history):
    frame = known(history.of("mine.MEA"), 10)
    assert frame[frame.source == "PI"].day.max() == 10
    assert frame[frame.source == "LIMS"].day.max() == 9


def test_statistics_of_the_elements(history):
    frame = history.of("mine.SC")
    table = statistics(frame, "SC1 T1", day=15, window=30)
    assert list(table.index) == list(ELEMENTS)
    part = frame[(frame.item == "SC1 T1") & (frame.tag == "P2O5") & (frame.day > 15 - 30) & (frame.day <= 14)]
    row = table.loc["P2O5"]
    assert row.n == len(part) == 29
    assert row["min"] == pytest.approx(part.value.min()) and row["max"] == pytest.approx(part.value.max())
    assert row["median"] == pytest.approx(part.value.median())
    assert row["last"] == pytest.approx(part[part.day == 14].value.iloc[0])
    assert row["min"] <= row["mean"] <= row["max"] and row["sd"] > 0


def test_the_trend_is_per_30_days():
    days = range(-40, 1)
    rows = [(d, "x", "x", "P2O5", 30 + 0.1 * d, "%", "LIMS") for d in days]
    rows += [(d, "x", "x", "Tonnes", 100.0, "t", "PI") for d in days]
    frame = pd.DataFrame(rows, columns=COLUMNS)
    assert statistics(frame, "x", day=0, window=30).loc["P2O5", "trend"] == pytest.approx(3.0)


def test_statistics_of_a_site_that_gave_nothing(history):
    frame = history.of("mine.SC")
    assert statistics(frame[frame.day > 999], "SC1 T1", day=15, window=30).empty


def test_clients_have_cs_every_week(history):
    frame = history.of("client.IMACID")
    cs = frame[frame.tag == "Cs"]
    assert list(cs.day) == list(range(-PAST_DAYS + 6, 20, 7))
    assert cs.value.between(2.9, 3.4).all()
    assert set(cs.source) == {"LIMS"}


def test_mines_mined_all_the_past(history):
    for mine in MINES:
        frame = history.of(f"mine.{mine}")
        whole = frame[(frame.item == "Whole mine") & (frame.tag == "Tonnes")]
        assert len(whole) == PAST_DAYS + 20


def test_the_usual_gap_comes_from_measured_results():
    assert usual_gap(np.full(26, 0.02)).value == pytest.approx(0.02 * 26 / 30)
    assert usual_gap(np.full(7, 0.02)).value == 0.0  # too few weeks to trust
    assert usual_gap(np.array([])).value == 0.0
    recent = usual_gap(np.r_[np.full(50, -0.5), np.full(26, 0.01)])
    assert (recent.weeks, recent.mean) == (26, pytest.approx(0.01))  # only the last 26 weeks


def test_each_client_has_its_own_gap_known_with_the_laboratorys_delay(history):
    gaps = {c.name: history.gap(c.name, 15) for c in history.layout.clients}
    assert len({round(g.value, 6) for g in gaps.values()}) == len(gaps)
    assert all(g.weeks == 26 and abs(g.value) < 0.05 for g in gaps.values())
    assert gaps["E"].value > gaps["IMACID"].value  # +0.015 and -0.012 in the configuration
    assert history.cs_results("E", 13).day.max() == 6  # the week ending on day 13 is known on day 14
    assert history.cs_results("E", 14).day.max() == 13


def test_a_client_added_on_day_15_has_no_past():
    base = default_layout()
    layout = base.add_client("New", 200.0, since=15)
    past = past_run(layout)
    run = simulate("normal", "Fixed recipe", 30, layout=layout, past=past_misses(past))
    history = History(run, past)
    assert history.of("client.New").day.min() == 15
    assert history.gap("New", 29).value == 0.0 and history.gap("New", 15).weeks == 0
    assert history.gap("AB", 29).weeks == 26


def test_the_gap_shown_is_the_one_the_planner_used(history, run):
    """The run starts from the past's misses and keeps the list with each week's result."""
    for client in run.layout.clients:
        for day in (0, 6, 7, 15):
            shown = history.gap(client.name, day)
            results = history.cs_results(client.name, day)
            assert shown.value == run.beliefs[day].gap(client.id)
            assert shown.value == pytest.approx(usual_gap(results.cs - results.predicted).value, abs=1e-12)
