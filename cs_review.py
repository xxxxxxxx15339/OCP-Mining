"""Independent numerical replay and historical feature comparison. Run from repo root."""

from pathlib import Path

import numpy as np
import pandas as pd

from twin.chemistry import client_cs
from twin.constants import ELEMENTS
from twin.params import load
from twin.planner.profiles import backward

OUT = Path("reports/cs_review")
P = load()
CLIENT = "JFC 1"


def replay(x):
    phosphate, ca, mg, sulf = x[:4]
    free = 32 if mg < 0.6 else 35 if mg <= 0.8 else 38
    formula = (
        (98 / 56 * 0.991 * 0.98 * ca - 98 / 96 * sulf) / phosphate
        + 98 / 96 * free / P["client.k"] / P["client.density"]
    ) / P["client.eta"]
    return (
        P["client.level"]
        + P["client.phi"] * (formula - P["client.reference"])
        + P.gap(CLIENT)
    )


def simulate():
    rows = []
    for limit in [3.06, 3.0, 3.12, 3.18]:
        b = backward(P, CLIENT, limit, n=40)
        errors = []
        for r in b.profiles:
            errors.append(abs(replay(r.chem) - r.cs))
            for c in P.clients:
                cs = client_cs(r.plan.profile[c.id], P, c.id)
                if b.reachable:
                    assert cs <= (limit if c.id == CLIENT else c.cs_limit) + 1e-6
        assert max(errors) < 1e-9
        best = b.best or b.profiles[0]
        rows.append(
            dict(
                limit=limit,
                reachable=b.reachable,
                margin_ok=b.runnable,
                minimum=b.lowest,
                count=len(errors),
                max_error=max(errors),
                selected_or_fallback=best.cs,
                **dict(zip(ELEMENTS, best.chem)),
            )
        )
        pd.DataFrame(rows).to_csv(OUT / "plans.csv", index=False)
    rock = np.array([30.2, 50, 0.5, 2, 5, 6, 10])
    runs = []
    for i, key in enumerate(ELEMENTS):
        for value in [0.599999, 0.6, 0.8, 0.800001] if i == 2 else [rock[i] + 0.1]:
            test = rock.copy()
            test[i] = value
            np.testing.assert_allclose(
                client_cs(test, P, CLIENT), replay(test), rtol=1e-12
            )
            runs.append(
                {"field": key, "value": value, "delta": replay(test) - replay(rock)}
            )
    pd.DataFrame(runs).to_csv(OUT / "sensitivity.csv", index=False)


def compare():
    from day4.forward import estimate, preprocess
    from day6.base import data, grids, guard
    from day6.fit import choose

    rows = []
    for policy in ["strict", "context"]:
        a, y, n = data(policy)
        groups = {
            "core": "ODS",
            "four": "ODSL",
            "seven_proxy": "ODSLRFE",
            "ratios": "ODS",
            "net": "ODS",
            "net_Mg": "ODSL",
            "Mg_CO2": "ODSLF",
        }
        for k in "ODS":
            groups["omit_" + k] = "ODS".replace(k, "")
        for k in "FERQJB":
            groups["add_" + k] = "ODS" + k
        for group, raw in groups.items():
            x = a[list(raw)].copy()
            if group == "ratios":
                x = a[["D/O", "S/O"]]
            if group.startswith("net"):
                x = a[["proxy"]].copy()
                if group == "net_Mg":
                    x["Mg_per_P"] = a.L / a.O
            losses = {}
            for i in range(6, len(y)):
                u, z, stats = preprocess(
                    x.values[:i], x.values[i], list(x), np.full(i, n.iloc[:i].mean())
                )
                if list(stats) != list(x):
                    assert i < 12
                    continue
                alpha, _, _ = choose(losses, grids["Ridge"])
                forecasts = {
                    k: estimate(
                        "Ridge", k, u, z, y.values[:i], np.full(i, n.iloc[:i].mean())
                    )["prediction"]
                    for k in grids["Ridge"]
                }
                losses[i] = {k: abs(v - y.iloc[i]) for k, v in forecasts.items()}
                if i >= 12:
                    rows.append(
                        {
                            "policy": policy,
                            "group": group,
                            "raw": raw,
                            "month": str(y.index[i]),
                            "alpha": alpha,
                            "actual": y.iloc[i],
                            "prediction": forecasts[alpha],
                            "loss": losses[i][alpha],
                            "supported": guard(a, i, raw)["status"] == "accepted",
                        }
                    )
    df = pd.DataFrame(rows)
    ref = (
        pd.read_csv("day6-run/extended_predictions.csv")
        .query("model=='Ridge_A'")
        .set_index(["policy", "month"])
    )
    base = df.query("group=='core'").set_index(["policy", "month"])
    np.testing.assert_allclose(
        base.prediction, ref.loc[base.index, "prediction"], atol=1e-12, rtol=0
    )
    df["gain"] = (
        base.loss.reindex(pd.MultiIndex.from_frame(df[["policy", "month"]])).values
        - df.loss
    )
    df.to_csv(OUT / "predictions.csv", index=False)
    scores = df.groupby(["policy", "group", "raw"]).agg(
        mae=("loss", "mean"),
        wins=("gain", lambda x: (x > 0).sum()),
        supported=("supported", "sum"),
        months=("loss", "size"),
    )
    assert (scores.months == 24).all()
    scores.sort_values(["policy", "mae"]).to_csv(OUT / "scores.csv")


def rounding():
    plans = pd.read_csv(OUT / "plans.csv")
    rows = []
    for _, r in plans.iterrows():
        x = r[list(ELEMENTS)].to_numpy(float)
        original = replay(x)
        x[2] = round(x[2], 2)
        rows.append(
            {
                "limit": r.limit,
                "original": original,
                "rounded_mg": x[2],
                "replayed": replay(x),
                "change": replay(x) - original,
            }
        )
    pd.DataFrame(rows).to_csv(OUT / "rounding.csv", index=False)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    simulate()
    rounding()
    compare()
