"""Replay presentation scenarios with the platform's default client adjustments."""

from dataclasses import replace
from math import isclose

from twin.agents.client import usual_gap
from twin.chemistry import client_cs
from twin.history import past_misses, past_run
from twin.params import load
from twin.planner.profiles import backward


def check():
    gaps = {j: usual_gap(m).value for j, m in past_misses(past_run()).items()}
    p = replace(load(), gaps=gaps)
    for target, mode in [
        (3.08, "at most"),
        (3.045, "at most"),
        (3.08, "close to"),
        (2.95, "at most"),
    ]:
        b = backward(p, "AB", target, mode=mode)
        if not b.reachable:
            assert target == 2.95 and b.lowest > target
            print(mode, target, "unreachable", b.lowest, flush=True)
            continue
        assert target != 2.95 and b.best.total == min(q.total for q in b.profiles)
        for q in b.profiles:
            assert (
                q.cs <= target + 1e-6
                if mode == "at most"
                else abs(q.cs - target) <= 0.005001
            )
            for j in p.acid:
                profile = q.plan.profile[j]
                tonnes = sum(t for (_, _, dest), t in q.plan.flows.items() if dest == j)
                assert isclose(
                    tonnes * profile[0] / 100 * p["client.eta"],
                    p["client.demand"] * p.share(j),
                    rel_tol=1e-6,
                )
                assert abs(client_cs(profile, p, j) - q.plan.cs[j]) < 1e-6, (
                    j,
                    client_cs(profile, p, j),
                    q.plan.cs[j],
                )
                if j != "AB":
                    assert q.plan.cs[j] <= p.client(j).cs_limit + 1e-6
        print(
            mode,
            target,
            len(b.profiles),
            b.best.cs,
            b.lowest_cs.cs,
            b.best.total,
            flush=True,
        )


if __name__ == "__main__":
    check()
