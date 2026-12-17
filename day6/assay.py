"""Build the five-input, same-month Axe01 estimate with expanding Ridge validation."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from day4.forward import estimate, preprocess
from day6.base import data, grids
from day6.fit import choose


def build():
    raw, y, n = data("strict")
    frame = pd.DataFrame(
        {
            "CaO/P₂O₅": raw.D / raw.O.where(raw.O > 0),
            "Fe₂O₃": raw.J,
            "MgO": raw.L,
            "Al₂O₃": raw.B,
            "CO₂": raw.F,
        }
    )
    x = frame.to_numpy(float)
    if not np.isfinite(x).all():
        raise ValueError("Incomplete assay history")
    history = {}
    errors = []
    for i in range(6, len(x) + 1):
        w = np.full(i, n.iloc[:i].mean())
        u, z, stats = preprocess(x[:i], x[min(i, len(x) - 1)], list(frame), w)
        if list(stats) != list(frame):
            raise ValueError("Incomplete design")
        alpha, _, _ = choose(history, grids["Ridge"])
        fits = {
            k: estimate("Ridge", k, u, z, y.iloc[:i].to_numpy(), w)
            for k in grids["Ridge"]
        }
        if i < len(x):
            history[i] = {k: abs(f["prediction"] - y.iloc[i]) for k, f in fits.items()}
            if i >= 12:
                errors.append(history[i][alpha])
    slopes = fits[alpha]["coef"] / x.std(axis=0)
    return {
        "alpha": alpha,
        "mae": float(np.mean(errors)),
        "months": len(errors),
        "mean": float(y.mean()),
        "fields": {
            name: dict(
                center=float(col.mean()),
                low=float(col.min()),
                high=float(col.max()),
                slope=float(slope),
            )
            for name, col, slope in zip(frame, x.T, slopes, strict=True)
        },
    }


if __name__ == "__main__":
    Path("webapp/assay.json").write_text(
        json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    )
