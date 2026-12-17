import pytest

from twin.run import simulate
from twin.trace import contributions


@pytest.fixture(scope="module")
def ledger():
    return simulate("normal", "Fixed recipe", days=20).ledger


def shipped(ledger):
    return [lot for lot in ledger.lots.values() if lot.stage == "blending" and lot.id.startswith("BLD-")]


def test_direct_parents_add_up_to_the_batch(ledger):
    batch = shipped(ledger)[-1]
    links = contributions(ledger, batch.id)
    direct = links[links.child == batch.id]
    assert direct.tonnes.sum() == pytest.approx(batch.tonnes, rel=1e-9)


def test_washed_feed_is_larger_than_the_product_by_its_rejects(ledger):
    batch = shipped(ledger)[-1]
    links = contributions(ledger, batch.id)
    washed = next(pid for pid, _ in batch.parents if "-LS-" in pid)
    lot = ledger.lots[washed]
    in_batch = links[(links.child == batch.id) & (links.parent == washed)].tonnes.sum()
    feed = links[links.child == washed].tonnes.sum()
    feed_whole_lot = sum(t for _, t in lot.parents)
    assert feed_whole_lot > lot.tonnes  # a light wash rejects part of its feed
    assert feed == pytest.approx(in_batch * feed_whole_lot / lot.tonnes, rel=1e-9)
    assert feed > in_batch


def test_a_lot_reached_by_two_paths_sums_both(ledger):
    batch = shipped(ledger)[-1]
    links = contributions(ledger, batch.id)
    assert (links.groupby("parent").size() > 1).any()  # this batch has a lot reached by two paths

    by_paths = {}  # walk every path from the batch, one at a time

    def walk(id, tonnes):
        lot = ledger.lots[id]
        for pid, taken in lot.parents:
            share = tonnes / lot.tonnes * taken
            by_paths[pid] = by_paths.get(pid, 0.0) + share
            walk(pid, share)

    walk(batch.id, batch.tonnes)
    belongs = links.groupby("parent").tonnes.sum()
    assert set(belongs.index) == set(by_paths)
    for parent, tonnes in by_paths.items():
        assert belongs[parent] == pytest.approx(tonnes, rel=1e-9)
        assert tonnes <= ledger.lots[parent].tonnes * (1 + 1e-9)
