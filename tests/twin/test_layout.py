from dataclasses import replace

import numpy as np
import pytest

from twin import layout as lay
from twin.constants import FAMILIES, MINES, PLANTS
from twin.layout import HEAD_TANKS, TANK_M3, TERMINAL_TANKS, Client, Layout, Source, default_layout
from twin.params import load
from twin.run import simulate


@pytest.fixture(scope="module")
def p():
    return load()


@pytest.fixture(scope="module")
def base():
    return default_layout()


def clients(n, negotiating=1, demand=5098.0):
    return tuple(Client(f"Client {i}", demand / n, 0.0, i < negotiating) for i in range(n))


def test_the_starting_configuration_is_ocps_screen(base):
    assert base.problems() == []
    assert [s.name for s in base.of_mine("SC")] == ["SC1 T1", "SC1 T2", "SC2 T1", "SC2 T2"]
    assert [s.name for s in base.of_mine("BA")] == ["TSM1", "TSM2"]
    assert [line.label for line in base.lines] == ["Daoui", "Beni Amir", "MEA LG", "MEA HG"]
    assert [base.separates(plant) for plant in PLANTS] == [False, False, True]
    assert (base.head_tanks, base.terminal_tanks) == (HEAD_TANKS, TERMINAL_TANKS) == (4, 8)
    assert [c.name for c in base.clients] == ["AB", "CD", "XY", "ZU", "E", "PMP", "IMACID",
                                              "JFC 1", "JFC 2", "JFC 3", "JFC 4", "JFC 5"]


def test_the_starting_configuration_changes_no_parameter(p, base):
    applied = base.apply(p)
    assert applied.table.value.equals(p.table.value)
    for mine in MINES:
        assert np.array_equal(applied.mixes[mine], p.mixes[mine])


def test_a_run_with_the_starting_configuration_is_the_same_run(base):
    plain, configured = (simulate("normal", "Fixed recipe", 5, layout=x) for x in (None, base))
    assert plain.days.equals(configured.days)
    assert plain.layout == configured.layout == base


def test_weights_and_mixes_reach_the_mine(p, base):
    rich, poor = (1.0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 1.0)
    others = tuple(s for s in base.sources if s.mine != "BA")
    new = replace(base, sources=(*others, Source("BA", "Rich", 30, rich), Source("BA", "Poor", 10, poor)))
    assert new.problems() == []
    mix = new.apply(p).mixes["BA"]
    assert mix == pytest.approx([0.75, 0, 0, 0, 0, 0.25])  # weights are shares of their sum
    assert p.mixes["BA"][0] == pytest.approx(0.01)  # the file's values are not touched
    run = simulate("normal", "Coordinator", 3, layout=new)
    assert run.summary()["missing_t"] == 0
    assert all(lot.family in ("THT", "TBT") for lot in run.ledger.lots.values()
               if lot.stage == "extraction" and lot.site == "BA")


def test_clients_set_the_demand_and_the_share_of_client_a(p, base):
    new = replace(base, clients=(Client("One", 1000, 0, True), Client("Two", 3000, 0, False)))
    applied = new.apply(p)
    assert applied["client.demand"] == pytest.approx(4.0)
    assert applied["client.share_A"] == pytest.approx(0.25)
    assert new.share("One") == 1.0 and new.group("Two") == "B"


def test_a_tank_adds_its_size(p, base):
    lines = list(base.lines)
    lines[0] = replace(lines[0], head_tanks=3, terminal_tanks=1)
    new = replace(base, lines=tuple(lines))
    tank = TANK_M3 * 0.951 / 1000
    assert new.apply(p)["washing.stock_capacity"] == pytest.approx(1200 + 2 * tank, abs=0.05)
    assert new.apply(p)["client.stock_capacity"] == pytest.approx(137 - 1 * tank, abs=0.05)


def test_every_ore_quality_has_its_line(base):
    assert base.line("MEA", "TBT").label == "MEA LG"
    assert base.line("MEA", "THT").label == "MEA HG"
    assert base.line("Daoui", "TBT").label == "Daoui"


def broken(base):
    sources, lines = base.sources, base.lines
    yield "no source", replace(base, sources=tuple(s for s in sources if s.mine != "DA"))
    yield "same name", replace(base, sources=(*sources, replace(sources[0], weight=1)))
    yield "weight", replace(base, sources=tuple(replace(s, weight=0) if s.mine == "BA" else s for s in sources))
    yield "mix", replace(base, sources=(replace(sources[0], mix=(0,) * 6), *sources[1:]))
    yield "negative", replace(base, sources=(replace(sources[0], weight=-5), *sources[1:]))
    yield "no line", replace(base, lines=(replace(lines[0], families=FAMILIES[:5]), *lines[1:]))
    yield "two lines", replace(base, lines=(*lines[:3], replace(lines[3], families=FAMILIES)))
    yield "tank", replace(base, lines=(replace(lines[0], head_tanks=0), *lines[1:]))
    yield "negotiation", replace(base, clients=clients(3, negotiating=0))
    yield "negotiation", replace(base, clients=clients(3, negotiating=3))
    yield "between 2 and 16", replace(base, clients=clients(17))
    yield "between 2 and 16", replace(base, clients=clients(1))
    yield "in all", replace(base, clients=clients(4, demand=9000))
    yield "name", replace(base, clients=(replace(base.clients[0], name="  "), *base.clients[1:]))
    yield "characters", replace(base, clients=(replace(base.clients[0], name="x" * 40), *base.clients[1:]))
    yield "gap", replace(base, clients=(replace(base.clients[0], cs_gap=0.5), *base.clients[1:]))


def test_a_wrong_configuration_is_said_in_words_and_refused(p, base):
    for words, layout in broken(base):
        problems = layout.problems()
        assert any(words in text.lower() for text in problems), (words, problems)
        with pytest.raises(ValueError):
            layout.apply(p)


def test_save_and_load(base):
    assert lay.load_layout() == (base, None)
    new = replace(base, clients=clients(16, negotiating=2))
    lay.save_layout(new)
    assert lay.load_layout() == (new, None)
    lay.forget_layout()
    assert lay.load_layout() == (base, None)


@pytest.mark.parametrize("text", ["{", "[]", '{"sources": [], "lines": [], "clients": []}', '{"sources": 3}'])
def test_a_damaged_file_gives_the_starting_configuration_and_a_sentence(base, text):
    lay.SAVED.write_text(text)
    loaded, problem = lay.load_layout()
    assert loaded == base
    assert "could not be read" in problem


def test_a_wrong_configuration_is_never_saved(base):
    with pytest.raises(ValueError):
        lay.save_layout(replace(base, clients=()))
    assert not lay.SAVED.exists()


def test_layouts_can_be_compared_and_hashed(base):
    assert hash(base) == hash(default_layout())
    assert isinstance(base, Layout)


def test_a_client_keeps_its_identity_when_its_name_changes(base):
    assert [c.id for c in base.clients] == [c.name for c in base.clients]
    assert {c.cs_limit for c in base.clients} == {3.12}
    new = base.change_client("AB", name="AB Nord", cs_limit=3.05)
    assert new.client("AB").name == "AB Nord" and new.client("AB").cs_limit == 3.05
    again = new.add_client("AB", 100.0)  # the old name is free again, its identity is not
    assert again.problems() == [] and again.clients[-1].id != "AB"
    lay.save_layout(again)
    assert lay.load_layout() == (again, None)
    assert again.remove_client("AB").clients[0].name == "CD"


def test_a_wrong_client_is_refused_in_words(base):
    for words, new in (("same name", base.add_client("CD", 100.0)), ("no name", base.add_client("  ", 100.0)),
                       ("consumption above 0", base.add_client("New", 0.0)),
                       ("limit must be between", base.change_client("AB", cs_limit=9.0)),
                       ("same identity", replace(base, clients=(*base.clients, replace(base.clients[0], name="Twin"))))):
        assert any(words in text for text in new.problems()), (words, new.problems())
