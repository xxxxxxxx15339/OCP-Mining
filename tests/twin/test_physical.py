from dataclasses import replace

import numpy as np
import pytest

from twin.constants import ELEMENTS, MINES, PLANTS
from twin.layout import Client, Line, default_layout
from twin.physical import PIPE_KM, RAIL, Physical
from twin.run import simulate
from twin.scenarios import Change, Scenario


@pytest.fixture(scope="module")
def stop():
    return Physical(simulate("mea_stop", "Coordinator with margin", 18))


@pytest.fixture(scope="module")
def normal():
    return Physical(simulate("normal", "Fixed recipe", 12))


@pytest.fixture(scope="module")
def blocked():
    down = Scenario("down", "Down", "", changes=(Change(5, "outage", "transport.pipeline", 0.0, 7),))
    return Physical(simulate(down, "Fixed recipe", 12))


def mass(rocks):
    """Tonnes, then tonnes x chemistry, of several rocks."""
    total = np.zeros(8)
    for r in rocks:
        if r.t > 0:
            total += np.concatenate(([r.t], r.t * r.chem))
    return total


def same(a, b, rel=1e-6):
    return np.allclose(a, b, rtol=rel, atol=1e-3)


# ----- mines -----
def test_the_sources_add_up_to_the_mine(stop):
    for day in (0, 9, 15):
        for mine in MINES:
            sources = stop.sources(day, mine)
            assert len(sources) == len(stop.layout.of_mine(mine))
            assert same(mass(s.rock for s in sources), mass([stop.mined(day, mine)]))
            assert stop.mined(day, mine).t == pytest.approx(stop.run.states[day]["mines"][mine]["t"])
            assert sum(s.share for s in sources) == pytest.approx(1 if stop.mined(day, mine).t else 0)


def test_source_weights_stay_near_the_configured_ones(normal):
    shares = np.array([[s.share for s in normal.sources(d, "SC")] for d in range(12)])
    assert shares.mean(axis=0) == pytest.approx([0.30, 0.25, 0.25, 0.20], abs=0.06)
    assert shares.std(axis=0).max() > 0.001  # but they move from day to day


# ----- washing -----
def test_washing_detail_closes_the_balance(stop):
    for day in (3, 13, 17):
        for plant in PLANTS:
            w = stop.washing(day, plant)
            state = stop.run.states[day]["plants"][plant]
            assert w.feed.t == pytest.approx(state["t"])
            assert w.reject.t == pytest.approx(state["reject_t"], abs=1e-3)
            assert same(mass([w.product, w.reject]), mass([w.feed]))
            assert same(mass(w.received.values()), mass([w.feed]))
            assert same(mass(w.qualities.values()), mass([w.feed]))
            assert same(mass(r.feed for r in w.routes.values()), mass([w.feed]))
            assert same(mass(r.product for r in w.routes.values()), mass([w.product]))
            assert same(mass(w.lines.values()), mass([w.product]))
            assert set(w.lines) == {line.label for line in stop.layout.of_plant(plant)}
            if w.feed.t:
                assert w.product.chem[0] == pytest.approx(state["P2O5_out"])


def test_a_stopped_plant_has_an_empty_detail(stop):
    w = stop.washing(15, "MEA")
    assert w.feed.t == w.product.t == w.reject.t == 0
    assert w.feed.chem is None and w.yield_ is None


def test_high_grade_and_low_grade_lines_carry_their_own_qualities(normal):
    lines = normal.washing(6, "MEA").lines
    assert lines["MEA HG"].chem[0] > lines["MEA LG"].chem[0]


# ----- tanks -----
def test_tanks_and_plant_stock_hold_the_whole_stock(stop, normal):
    for view in (stop, normal):
        for day in (0, 7, 11):
            tanks = view.head_tanks(day)
            assert len(tanks) == 4
            held = mass([t.rock for t in tanks] + list(view.plant_stock(day).values()))
            assert held[0] == pytest.approx(view.run.states[day]["treated"]["t"])
            assert same(held, mass(view.treated(day).values()))
            assert all(0 <= t.rock.t <= t.capacity_t * (1 + 1e-9) for t in tanks)


def test_terminal_tanks_and_client_stocks_hold_the_stock_at_jorf(stop, normal):
    for view in (stop, normal):
        for day in (0, 7, 11):
            jorf = view.run.states[day]["jorf"]
            tanks = view.terminal_tanks(day)
            assert len(tanks) == 8
            clients = view.clients(day)
            total = sum(t.rock.t for t in tanks) + sum(c.stock_t for c in clients)
            assert total == pytest.approx(sum(jorf[c.id]["t"] for c in view.layout.clients))
            assert all(0 <= t.rock.t <= t.capacity_t * (1 + 1e-9) for t in tanks)


def test_more_tanks_on_one_line():
    base = default_layout()
    lines = (replace(base.lines[0], head_tanks=3), *base.lines[1:])
    view = Physical(simulate("normal", "Fixed recipe", 3, layout=replace(base, lines=lines)))
    tanks = [t for t in view.head_tanks(2) if t.line == "Daoui"]
    assert [t.number for t in tanks] == [1, 2, 3]
    assert tanks[0].rock.t >= tanks[1].rock.t >= tanks[2].rock.t  # one fills after the other


# ----- pipe -----
def test_the_pipe_is_always_full(stop, normal, blocked):
    for view in (stop, normal, blocked):
        for day in range(len(view.run.states)):
            content = view.pipe(day)
            assert sum(s.m3 for s in content) == pytest.approx(106_000)
            assert content[0].start_km == pytest.approx(0) and content[-1].end_km == pytest.approx(PIPE_KM)
            for a, b in zip(content, content[1:]):
                assert a.end_km == pytest.approx(b.start_km)


def test_what_is_pumped_is_what_was_shipped(stop):
    for day in (2, 14):
        pumped = stop.pumped(day)
        assert sum(s.rock.t for s in pumped if s.kind == "slurry") == pytest.approx(
            stop.run.states[day]["pipeline"]["t"])
        assert sum(s.m3 for s in pumped) == pytest.approx(96_000)
        assert {s.line for s in pumped if s.kind == "slurry"} <= {line.label for line in stop.layout.lines}


def test_batches_are_separated_by_water(normal):
    kinds = [s.kind for s in normal.pumped(6)]
    assert len(kinds) == 8 and kinds == ["slurry", "water"] * 4  # Daoui, Beni Amir, MEA LG, MEA HG


def test_a_stopped_pipe_does_not_move(blocked):
    assert blocked.pumped(6) == []
    assert blocked.pipe(5) == blocked.pipe(7) == blocked.pipe(4)
    assert blocked.pipe(8) != blocked.pipe(7)


def test_two_lines_at_every_plant_give_six_products():
    hg, lg = ("THT", "HTN-HTM", "MT"), ("BTR", "BT", "TBT")
    lines = tuple(Line(p, n, f, 1, 1) for p in PLANTS for n, f in (("High", hg), ("Low", lg)))
    view = Physical(simulate("normal", "Fixed recipe", 4, layout=replace(default_layout(), lines=lines)))
    assert {s.line for s in view.pumped(3) if s.kind == "slurry"} == {line.label for line in lines}
    assert len(view.head_tanks(3)) == 6


# ----- clients and meters -----
def test_each_client_has_its_own_rock(stop):
    used = stop.run.states[10]["detail"]["used"]
    clients = stop.clients(10)
    assert [c.id for c in clients] == [c.id for c in stop.layout.clients]
    for c in clients:
        t = used[c.id]
        assert same(mass([c.rock]), np.concatenate((t[:1], t[1:7] * 100, t[7:] * 1e6)))


def test_clients_cs_are_the_run_s_own_results(stop):
    rows, weeks = stop.client_cs(), stop.run.weeks
    assert list(rows.columns) == ["day", "id", "cs", "predicted"] and len(rows) == 12 * 2
    one = rows[rows.id == "JFC 1"].set_index("day")
    of_run = weeks[weeks.client == "JFC 1"].set_index("week")
    assert one.cs[13] == of_run.measured[1]
    assert one.predicted[13] == pytest.approx(of_run.predicted[1] - of_run.gap[1])  # before its usual gap


def test_meters_give_back_the_tonnes(stop):
    readings = [stop.meter("line.MEA HG", d, 30_000.0) for d in range(18)]
    gaps = np.array([r.tonnes / 30_000 - 1 for r in readings])
    assert 0 < abs(gaps).max() < 0.03
    assert all(1550 < r.density < 1620 for r in readings)
    assert readings[3].flow == pytest.approx(30_000 / 0.951 / 24, rel=0.02)
    assert stop.meter("line.MEA HG", 3, 0.0).flow == 0
    assert stop.meter("line.MEA HG", 3, 30_000.0) == readings[3]  # the same reading each time


def test_rock_by_train_is_not_slurry(stop):
    for day in (8, 17):
        held = stop.jorf(day)["EXPORT"]
        assert sum(r.t for r in held.values()) == pytest.approx(stop.run.states[day]["jorf"]["EXPORT"]["t"])
        assert RAIL in held


def test_two_and_sixteen_clients():
    for n in (2, 16):
        clients = tuple(Client(f"C{i}", 5098 / n) for i in range(n))
        view = Physical(simulate("normal", "Fixed recipe", 8, layout=replace(default_layout(), clients=clients)))
        assert len(view.clients(7)) == n
        assert len(view.client_cs()) == n


def test_elements_are_the_seven(normal):
    assert len(normal.mined(3, "SC").chem) == len(ELEMENTS) == 7
