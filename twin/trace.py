"""Where a shipped batch comes from: the tonnes of each ancestor that really ended in it."""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from twin.ledger import Ledger

COLUMNS = ["parent", "child", "tonnes"]


def contributions(ledger: Ledger, lot_id: str) -> pd.DataFrame:
    """One row per parent-child link: the tonnes of the parent that belong to this batch,
    summed over every path. A child passes on the share of it that ended in the batch:
    tonnes in the batch ÷ child tonnes × tonnes taken from the parent."""
    lots = ledger.lots
    # Every ancestor, and how many of its children are ancestors too (or the batch).
    waiting, queue, seen = defaultdict(int), [lot_id], {lot_id}
    while queue:
        lot = lots[queue.pop()]
        for pid, _ in lot.parents:
            waiting[pid] += 1
            if pid not in seen:
                seen.add(pid)
                queue.append(pid)
    # From the batch upwards: a lot is passed on once all its children have given it their share.
    belongs = defaultdict(float, {lot_id: lots[lot_id].tonnes})
    links: dict[tuple[str, str], float] = defaultdict(float)
    ready = [lot_id]
    while ready:
        lot = lots[ready.pop()]
        part = belongs[lot.id] / lot.tonnes if lot.tonnes > 0 else 0.0
        for pid, taken in lot.parents:
            links[(pid, lot.id)] += part * taken
            belongs[pid] += part * taken
            waiting[pid] -= 1
            if waiting[pid] == 0:
                ready.append(pid)
    return pd.DataFrame([(p, c, t) for (p, c), t in links.items()], columns=COLUMNS)
