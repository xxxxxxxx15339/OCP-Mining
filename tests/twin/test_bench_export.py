import io
import sys
import zipfile

import pandas as pd
import pytest

from twin import bench
from twin.bench import RESULTS, BenchError, run_bench, summarise
from twin.export import export_run, export_zip
from twin.policies import POLICIES
from twin.run import simulate
from twin.scenarios import SCENARIOS

EXPORTED = {"days.csv", "weeks.csv", "flows.csv", "lots.csv", "events.csv", "parameters.csv", "README.txt"}


def test_small_bench():
    results = run_bench(["normal"], ["Fixed recipe", "Local rules"], repeats=2, days=14, workers=1)
    assert len(results) == 4
    seeds = results.groupby("policy").seed.apply(sorted)
    assert seeds["Fixed recipe"] == seeds["Local rules"] == [0, 1]
    assert (results.days == 14).all() and (results.weekly_checks == 24).all()
    summary = summarise(results)
    assert len(summary) == 2
    assert {"total_cost_t_mean", "total_cost_t_p05", "total_cost_t_p95", "repeats"} <= set(summary.columns)


def test_a_failed_run_is_reported_and_the_others_saved(monkeypatch, tmp_path, capsys):
    real = bench._one

    def one(job):
        if job[2] == 1 and job[1] == "Local rules":
            raise RuntimeError("planted failure")
        return real(job)

    monkeypatch.setattr(bench, "_one", one)
    with pytest.raises(BenchError) as error:
        run_bench(["normal"], ["Fixed recipe", "Local rules"], repeats=2, days=7, workers=1)
    assert len(error.value.results) == 3
    assert "scenario normal, policy Local rules, seed 1: planted failure" in capsys.readouterr().err
    out = tmp_path / "bench.csv"
    argv = ["bench", "--scenarios", "normal", "--policies", "Fixed recipe,Local rules", "--repeats", "2",
            "--days", "7", "--workers", "1", "--out", str(out)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exit_code:
        bench.main()
    assert exit_code.value.code == 1
    assert len(pd.read_csv(out)) == 3


def test_saved_results_cover_the_bench():
    saved = pd.read_csv(RESULTS)
    pairs = set(zip(saved.scenario, saved.policy))
    assert pairs == {(s, p) for s in SCENARIOS for p in POLICIES}
    assert {"days", "weekly_checks", "saved"} <= set(saved.columns)


def test_export(tmp_path):
    overrides = {"coordinator.acid_price": 210.0, "client.phi": 0.3}  # the second one is confidential
    run = simulate("normal", "Fixed recipe", days=14, overrides=overrides)
    paths = export_run(run, tmp_path)
    assert {p.name for p in paths} == EXPORTED and len(paths) == 7
    lots = pd.read_csv(tmp_path / "lots.csv")
    assert (lots.tonnes > 0).all() and {"P2O5", "CaO", "Cd"} <= set(lots.columns)
    readme = (tmp_path / "README.txt").read_text()
    assert "synthetic" in readme
    assert "They are for internal use" in readme and "without authorization" in readme
    params = pd.read_csv(tmp_path / "parameters.csv", index_col="id")
    assert params.at["coordinator.acid_price", "value"] == 210.0
    hidden = params[params.confidential == "yes"]
    assert len(hidden) > 0 and "client.phi" in hidden.index
    assert hidden[["value", "min", "max", "source", "note"]].isna().all().all()
    assert hidden.name.notna().all()
    with zipfile.ZipFile(io.BytesIO(export_zip(run))) as archive:
        assert set(archive.namelist()) == EXPORTED
