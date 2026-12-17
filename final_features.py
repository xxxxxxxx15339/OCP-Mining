"""Offline same-month Cs features for Axe01, using the Day 6 development inputs."""

from pathlib import Path

import numpy as np
import pandas as pd

from day2_features import ALPHA, BETA
from day4.forward import estimate, preprocess
from day6.base import data, grids, guard
from day6.fit import choose

CORE = ["P2O5", "CaO", "Rock_SO4"]
GROUPS = {
    "compact": ("ODS", CORE),
    "ratios": ("ODS", ["CaO_per_P", "SO4_per_P"]),
    "log_balance": ("ODS", ["log_P", "log_CaO_per_P", "log_SO4_per_P"]),
    "net": ("ODS", ["net_proxy", "P2O5"]),
    "carbonate": ("ODSFL", ["net_proxy", "CO2_per_P", "MgO_per_P"]),
    "oxides": ("ODSJB", ["net_proxy", "Fe2O3_per_P", "Al2O3_per_P"]),
    "silica": ("ODSQR", CORE + ["reactive_share"]),
    "cadmium": ("ODSE", CORE + ["Cd_per_P"]),
}


def engineer(raw):
    """Transform monthly worksheet values independently. P denotes raw P2O5."""
    x = raw.replace([np.inf, -np.inf], np.nan)
    x = x.where(x >= 0)
    p = x.O.where(x.O > 0)
    out = pd.DataFrame({"P2O5": p, "CaO": x.D, "Rock_SO4": x.S})
    for key, name in zip(
        "DSFLJBE", ["CaO", "SO4", "CO2", "MgO", "Fe2O3", "Al2O3", "Cd"], strict=True
    ):
        out[name + "_per_P"] = x[key] / p
    out["net_proxy"] = ALPHA * out.CaO_per_P - BETA * out.SO4_per_P
    out["reactive_share"] = x.Q / x.R.where(x.R > 0)
    for name, v in [
        ("P", p),
        ("CaO_per_P", out.CaO_per_P),
        ("SO4_per_P", out.SO4_per_P),
    ]:
        out["log_" + name] = np.log(v.where(v > 0))
    return out.replace([np.inf, -np.inf], np.nan)


def evaluate(raw, target, counts):
    features = engineer(raw)
    rows = []
    for group, (required, cols) in GROUPS.items():
        x = features[cols].to_numpy(float)
        history = {}
        for i in range(6, len(x)):
            w = np.full(i, counts.iloc[:i].mean())
            u, z, stats = preprocess(x[:i], x[i], cols, w)
            if list(stats) != cols:
                if i >= 12:
                    raise ValueError(f"Unsupported features for {group} at {i}")
                continue
            alpha, common, _ = choose(history, grids["Ridge"])
            preds = {
                k: estimate("Ridge", k, u, z, target.iloc[:i].to_numpy(), w)[
                    "prediction"
                ]
                for k in grids["Ridge"]
            }
            actual = target.iloc[i]
            history[i] = {k: abs(v - actual) for k, v in preds.items()}
            if i >= 12:
                status = guard(raw, i, required)["status"]
                rows.append(
                    {
                        "month": str(raw.index[i]),
                        "group": group,
                        "alpha": alpha,
                        "prior_losses": len(common),
                        "status": status,
                        "actual": actual,
                        "prediction": preds[alpha],
                        "loss": history[i][alpha],
                    }
                )
    return pd.DataFrame(rows)


def main():
    folder = Path("reports/final_features")
    folder.mkdir(parents=True, exist_ok=True)
    archive = pd.read_csv("day6-run/extended_predictions.csv")
    scores = []
    for policy in ("strict", "context"):
        raw, y, n = data(policy)
        results = evaluate(raw, y, n)
        ref = archive.query("policy == @policy and model == 'Ridge_A'").set_index(
            "month"
        )
        base = results.query("group == 'compact'").set_index("month")
        np.testing.assert_allclose(
            base.prediction, ref.loc[base.index, "prediction"], rtol=0, atol=1e-12
        )
        results.to_csv(folder / f"{policy}_predictions.csv", index=False)
        engineer(raw)[CORE].to_csv(folder / f"{policy}_selected.csv")
        engineer(raw).to_csv(folder / f"{policy}_features.csv")
        for name, g in results.groupby("group"):
            g = g.set_index("month")
            gain = base.loss - g.loss
            ok = g.status.eq("accepted")
            scores.append(
                {
                    "policy": policy,
                    "group": name,
                    "mae": g.loss.mean(),
                    "rmse": np.sqrt((g.loss**2).mean()),
                    "wins": (gain > 0).sum(),
                    "worst_loo_gain": (gain.sum() - gain.max()) / (len(g) - 1),
                    "accepted": ok.sum(),
                    "accepted_mae": g.loss[ok].mean(),
                    "required": GROUPS[name][0],
                    "features": " ".join(GROUPS[name][1]),
                }
            )
    scores = pd.DataFrame(scores).sort_values(["policy", "mae"])
    scores.to_csv(folder / "scores.csv", index=False)
    print(scores.iloc[:, :7].to_string(index=False))


if __name__ == "__main__":
    main()
