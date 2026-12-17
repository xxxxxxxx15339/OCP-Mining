"""Reproduce private V3 artifacts from local development data."""

import json
import os
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from day6.base import data, legend
from day7.assay import OUT as PREVIOUS, recover, summarize
from day8.model import FIELDS, fit, predict
from twin.params import load

OUT = Path("twin_private/cs_v3")
REFS = ["V1", "Sulfate", "V2", "Compact"]


def density(raw):
    meta = legend.loc["H"]
    with open("Anonymization multiplier lookup.xlsx", "rb") as file:
        workbook = openpyxl.load_workbook(file, data_only=True, read_only=True)
        (match,) = [
            r
            for r in workbook.active.values
            if (r[1], r[3], r[5])
            == (meta.source_workbook, meta.source_sheet, meta.original_header)
        ]
        workbook.close()
    if match[4] != "Densité g/l" or not 0 < match[6] < np.inf:
        raise ValueError("Density lookup mismatch")
    return raw.H / match[6]


def build(policy):
    raw, y, n = data(policy)
    frame = recover(raw, y, n)[FIELDS].copy()
    frame["density"] = density(raw)
    prev = pd.read_csv(PREVIOUS / f"{policy}_profiles.csv", index_col="month")
    np.testing.assert_array_equal(prev.index, frame.index.astype(str))
    np.testing.assert_allclose(
        prev[FIELDS + ["Cs", "clients"]],
        frame[FIELDS].assign(Cs=y, clients=n),
        atol=1e-10,
        rtol=0,
    )
    p = load()
    settings = {"eta": p["client.eta"], "d": p["client.density"], "k": p["client.k"]}
    rows, snap = fit(frame, y.to_numpy(), settings)
    ref = pd.read_csv(PREVIOUS / f"{policy}_predictions.csv")
    ref = ref[ref.model.isin(REFS)]
    for name in REFS:
        group = ref[ref.model == name]
        np.testing.assert_array_equal(group.month, frame.index[12:].astype(str))
        np.testing.assert_allclose(group.actual, y.iloc[12:], atol=1e-10, rtol=0)
    df, scores, _ = summarize(pd.concat([rows, ref], ignore_index=True))
    loss = df.pivot(index="month", columns="model", values="loss")
    pairs = []
    for name in REFS:
        delta = loss[name] - loss.V3
        worst = (delta.sum() - delta.max()) / (len(delta) - 1)
        metrics = ["mae", "rmse", "extreme_mae"]
        ok = (
            (scores.loc["V3", metrics] < scores.loc[name, metrics]).all()
            and abs(scores.loc["V3", "spread"] - 1)
            < abs(scores.loc[name, "spread"] - 1)
            and worst > 0
        )
        pairs.append(
            dict(
                reference=name,
                gain=delta.mean(),
                wins=(delta > 0).sum(),
                worst=worst,
                passed=ok,
            )
        )
    folder = OUT / policy
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.json").write_text(json.dumps(snap, allow_nan=False, indent=2))
    frame.assign(Cs=y, fit=[predict(r, snap)[0] for _, r in frame.iterrows()]).to_csv(
        folder / "profiles.csv"
    )
    df.to_csv(folder / "rolling.csv", index=False)
    scores.to_csv(folder / "scores.csv")
    pd.DataFrame(pairs).to_csv(folder / "comparisons.csv", index=False)
    print(
        policy,
        scores[["mae", "rmse", "extreme_mae", "spread"]].round(6),
        pd.DataFrame(pairs),
        sep="\n",
    )


if __name__ == "__main__":
    os.umask(0o077)
    for policy in ("strict", "context"):
        build(policy)
