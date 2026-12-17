"""The test bench (spec 11): every scenario under every policy, on the same seeds.

python -m twin.bench --repeats 5 --days 90 [--scenarios normal,mea_stop] [--workers 6]
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from twin.history import past_misses, past_run
from twin.policies import POLICIES, Coordinator
from twin.run import simulate
from twin.scenarios import SCENARIOS

RESULTS = Path(__file__).parent / "data" / "bench_results.csv"
INDICATORS = ("total_cost_t", "cs_mean", "weeks_above", "missing_t", "washed_share")
COLUMNS = ["scenario", "policy", "seed", *INDICATORS, "days", "weekly_checks", "saved"]


class BenchError(RuntimeError):
    def __init__(self, results: pd.DataFrame, count: int) -> None:
        super().__init__(f"{count} run(s) failed")
        self.results = results


@lru_cache(maxsize=None)
def _past(seed: int) -> dict:
    """What each client's plant measured before the run: the planners start with its usual gap."""
    return past_misses(past_run(seed=seed))


def _one(job: tuple[str, str, int, int]) -> dict:
    scenario, policy, seed, days = job
    run = simulate(scenario, policy, days, seed, past=_past(seed))
    summary = run.summary()
    return {"scenario": scenario, "policy": policy, "seed": seed, **{k: summary[k] for k in INDICATORS},
            "days": days, "weekly_checks": len(run.weeks)}


def run_bench(scenarios, policies, repeats: int, days: int, workers: int | None = None) -> pd.DataFrame:
    """One row per scenario, policy and seed (0 to repeats - 1, the same for every policy).
    A run that fails is printed and left out; the error is raised once the others are done."""
    jobs = [(s, p, seed, days) for p in policies for s in scenarios for seed in range(repeats)]
    jobs.sort(key=lambda job: not issubclass(POLICIES[job[1]], Coordinator))  # the slow ones first
    rows, failed = [], []
    if workers == 1:
        for job in jobs:
            try:
                rows.append(_one(job))
            except Exception as error:  # noqa: BLE001  (reported with its run, then raised)
                failed.append((job, error))
    else:
        with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
            futures = {pool.submit(_one, job): job for job in jobs}
            for done, future in enumerate(as_completed(futures), 1):
                job = futures[future]
                try:
                    rows.append(future.result())
                except Exception as error:  # noqa: BLE001
                    failed.append((job, error))
                print(f"{done}/{len(jobs)} {job[0]}, {job[1]}, seed {job[2]}", flush=True)
    saved = datetime.now().strftime("%Y-%m-%d %H:%M")
    results = pd.DataFrame([row | {"saved": saved} for row in rows], columns=COLUMNS)
    results = results.sort_values(["scenario", "policy", "seed"], ignore_index=True)
    for (scenario, policy, seed, _), error in failed:
        print(f"FAILED: scenario {scenario}, policy {policy}, seed {seed}: {error}", file=sys.stderr)
    if failed:
        raise BenchError(results, len(failed))
    return results


def summarise(results: pd.DataFrame) -> pd.DataFrame:
    """Mean, 5 % and 95 % of each indicator per scenario and policy, with the number of repeats."""
    groups = results.groupby(["scenario", "policy"], sort=False)
    parts = [groups.seed.count().rename("repeats")]
    for name in INDICATORS:
        parts += [groups[name].mean().rename(f"{name}_mean"), groups[name].quantile(0.05).rename(f"{name}_p05"),
                  groups[name].quantile(0.95).rename(f"{name}_p95")]
    return pd.concat(parts, axis=1).reset_index()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the test bench and save the results.")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--scenarios", default=",".join(SCENARIOS), help="comma-separated keys")
    parser.add_argument("--policies", default=",".join(POLICIES), help="comma-separated names")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    start = time.monotonic()
    code = 0
    try:
        results = run_bench(args.scenarios.split(","), args.policies.split(","), args.repeats, args.days,
                            args.workers)
    except BenchError as error:
        results, code = error.results, 1
        print(error, file=sys.stderr)
    results.to_csv(args.out, index=False)
    print(f"{len(results)} runs saved to {args.out} in {(time.monotonic() - start) / 60:.1f} min")
    sys.exit(code)


if __name__ == "__main__":
    main()
