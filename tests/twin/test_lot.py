import numpy as np
import pytest

from twin.constants import ELEMENTS
from twin.ledger import BalanceError, Ledger
from twin.lot import Lot, Pile, blend


def make(
    id, tonnes, p2o5=30.0, cao=50.0, day_made=1, day_available=1, cost=0.0, parents=()
):
    chem = np.array([p2o5, cao, 0.5, 2.0, 3.0, 6.0, 15.0])
    return Lot(
        id,
        "raw",
        "SC",
        "BT",
        "bypass",
        day_made,
        day_available,
        tonnes,
        chem,
        cost,
        parents=parents,
    )


def test_blend_is_mass_weighted():
    a = make("a", 100, p2o5=30, cost=1000)
    b = make("b", 300, p2o5=32, cost=6000)
    chem, tonnes, cost = blend([(a, 100), (b, 300)])
    assert chem[ELEMENTS.index("P2O5")] == pytest.approx(31.5)
    assert tonnes == 400
    assert cost == pytest.approx(7000)
    _, t2, c2 = blend([(b, 150)])
    assert (t2, c2) == (150, pytest.approx(3000))


def test_blend_of_nothing():
    chem, tonnes, cost = blend([])
    assert tonnes == 0 and cost == 0 and not np.isnan(chem).any()


def test_pile_oldest_first_and_availability():
    pile = Pile()
    pile.add(make("old", 100, day_made=0, day_available=0))
    pile.add(make("new", 100, day_made=1, day_available=2))
    assert pile.tonnes(1) == 100 and pile.tonnes() == 200
    assert [(l.id, t) for l, t in pile.withdraw(150, 1)] == [("old", 100)]
    pile.add(make("old2", 100, day_made=0, day_available=0))
    assert [(l.id, t) for l, t in pile.withdraw(150, 2)] == [("old2", 100), ("new", 50)]


def test_newest_first():
    pile = Pile()
    pile.add(make("old", 100, day_available=0))
    pile.add(make("new", 100, day_available=2))
    assert [l.id for l, _ in pile.withdraw(50, 2, "newest")] == ["new"]


def test_pile_gives_only_what_exists():
    pile = Pile()
    pile.add(make("a", 100))
    parts = pile.withdraw(500, 1)
    assert sum(t for _, t in parts) == 100
    assert pile.tonnes() == 0


def test_empty_pile_average_is_none():
    assert Pile().average() is None


def test_mixed_withdrawal_keeps_the_average():
    pile = Pile()
    pile.add(make("a", 100, p2o5=28))
    pile.add(make("b", 300, p2o5=32))
    before = pile.average()
    parts = pile.withdraw(200, 1, "mixed")
    np.testing.assert_allclose(blend(parts)[0], before, atol=1e-9)
    np.testing.assert_allclose(pile.average(), before, atol=1e-9)
    assert pile.tonnes() == pytest.approx(200)


def test_transform_balance_is_enforced():
    ledger = Ledger()
    src = make("src", 100)
    good = [(make("p", 80), 80), (make("r", 20), 20)]
    ledger.check_transform([(src, 100)], good[:1], good[1:], "wash")
    with pytest.raises(BalanceError, match="wash"):
        ledger.check_transform([(src, 100)], [(make("p", 79), 79)], good[1:], "wash")
    skewed = make("p", 80)
    skewed = Lot(
        **{**skewed.__dict__, "chem": skewed.chem * np.array([1, 0.99, 1, 1, 1, 1, 1])}
    )
    with pytest.raises(BalanceError, match="CaO"):
        ledger.check_transform(
            [(src, 100)], [(skewed, 80)], [(make("r", 20), 20)], "wash"
        )


def test_ids_are_deterministic():
    assert Ledger().new_id("LAV-MEA", 21) == "LAV-MEA-0021-01"
    ledger = Ledger()
    ledger.new_id("LAV-MEA", 21)
    assert ledger.new_id("LAV-MEA", 21) == "LAV-MEA-0021-02"


def test_trace_reaches_the_mine():
    ledger = Ledger()
    mine = ledger.register(make("mine", 100))
    wash = ledger.register(make("wash", 80, parents=(("mine", 100),)))
    ledger.register(make("tank", 40, parents=(("wash", 40),)))
    rows = ledger.trace("tank")
    assert [r["id"] for r in rows] == ["tank", "wash", "mine"]
    assert [r["depth"] for r in rows] == [0, 1, 2]
    assert rows[2]["share_t"] == 100 and rows[1]["share_t"] == 40
    assert mine.id == "mine" and wash.id == "wash"
