"""Verify saved equations, summarize both policies, and seal a local build."""

import platform
import subprocess
import sys
from importlib.metadata import version

from day3_mapping import D1, D2
from day5.__main__ import verify

from .base import Path, archive, data, dates, digest, dump, json, np, pd
from .diagnostics import diagnostics
from .fit import replay
from .report import report
from .score import stability, summarize


def audit(out):
    h = pd.read_csv(out / "hyperparameter_selection.csv")
    assert h.converged.dropna().all()
    for p, b in h.groupby("policy"):
        a = data(p)[0]
        for r in b.itertuples():
            i = dates.index(r.month)
            assert json.loads(r.training) == dates[:i]
            assert all(t < r.month for t in json.loads(r.common))
            eq = {
                "intercept": r.intercept,
                "slopes": json.loads(r.slopes),
                "preprocessing": json.loads(r.preprocessing),
            }
            assert abs(replay(eq, a.iloc[i]) - r.prediction) < 1e-12
            if r.family in ("PCR", "PLS"):
                z = np.array(
                    [
                        (a.iloc[i][k] if np.isfinite(a.iloc[i][k]) else v[0]) - v[1]
                        for k, v in eq["preprocessing"].items()
                    ]
                ) / np.array([v[2] for v in eq["preprocessing"].values()])
                assert (
                    abs(
                        r.latent_intercept
                        + np.array(json.loads(r.latent_slopes))
                        @ np.array(json.loads(r.directions))
                        @ z
                        - r.prediction
                    )
                    < 1e-12
                )
        wide = b[b.model == "Adaptive"]
        assert (
            wide.fallback.sum() == 4
            and wide[~wide.fallback].required.str.len().gt(4).all()
        )
        assert wide.common.tolist() == b[b.model == "Matched_A"].common.tolist()
        assert wide[wide.fallback].required.eq("ODS").all()
    return len(h)


def finish(out):
    lock = json.loads((out / "lock.json").read_text())
    assert all(digest(out / k) == v for k, v in lock.items())
    checked = audit(out)
    support = pd.read_csv(out / "support_by_origin.csv")
    support.groupby(["policy", "group", "status"]).size().unstack(fill_value=0).reindex(
        columns=["accepted", "rejected", "indeterminate"], fill_value=0
    ).to_csv(out / "raw_support_counts.csv")
    for policy in ["strict", "context"]:
        assert not (support[support.policy == policy].status == "indeterminate").any()
    diagnostics(out)
    s, r, d = summarize(out)
    stats, h = stability(out)
    report(out, s, r, d, stats, h)
    for policy, part in d.groupby("policy"):
        wide = part.pivot(index="month", columns="model", values="prediction")
        for m, ref in [("Old_A", "Ridge_G0"), ("Old_B", "Ridge_G4")]:
            np.testing.assert_allclose(wide[m], wide[ref], rtol=0, atol=1e-12)
    counts = h.groupby(["policy", "model"]).agg(
        boundary_selections=("boundary", "sum"),
        max_replay_error=("replay_error", "max"),
        fallbacks=("fallback", "sum"),
    )
    counts.to_csv(out / "tuning_audit.csv")
    git = lambda *args: subprocess.check_output(["git", *args], text=True).strip()
    rev = git("rev-parse", "HEAD")
    assert rev == "90ce08cad10731fec858ea9cf25198e3ac1c72ef"
    pins = [Path(f"day{i}_freeze.json") for i in [3, 4, 5]]
    inputs = [
        D1 / "monthly_panel.csv",
        D2 / "manifest.json",
        *(D2 / p / "cutoff_features.csv" for p in ["strict", "context"]),
        Path("reports/day3/model_predictions.csv"),
        Path("reports/day4/chemical_registry_extension.csv"),
        archive / "supplied_profile_predictions.csv",
        archive / "supplied_profile_model_scores.csv",
        archive / "supplied_profile_hyperparameters.csv",
        archive / "frozen_profile_model.json",
    ]

    def hashes(paths):
        return {
            str(k.resolve().relative_to(Path.cwd())): digest(k) for k in sorted(paths)
        }

    dump(
        out / "manifest.json",
        {
            "reference": rev,
            "initial_status": "?? Cs_Day6_Codex_Prompt.md",
            "tracked_changes": git("diff", "--name-only", "HEAD"),
            "python": platform.python_version(),
            "versions": {
                k.split("==")[0]: version(k.split("==")[0])
                for k in Path("requirements.txt").read_text().splitlines()
            },
            "inputs": hashes(inputs),
            "freezes": hashes(pins),
            "official_day5": verify(archive),
            "code": hashes(
                [
                    *Path("day6").glob("*.py"),
                    Path("tests/test_day6.py"),
                    Path("Cs_Day6_Codex_Prompt.md"),
                ]
            ),
            "locked": lock,
            "absolute_tolerance": 1e-12,
            "replayed_rows": 4176,
            "exported_equations_checked": checked,
            "outputs": {
                p.name: digest(p)
                for p in sorted(out.iterdir())
                if p.name != "manifest.json"
            },
        },
    )


if __name__ == "__main__":
    finish(Path(sys.argv[1]))
