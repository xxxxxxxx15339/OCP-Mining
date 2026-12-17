"""Local, expanding-window comparison of supplied-profile Cs models."""

import json
import os
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import ElasticNet, LinearRegression, Ridge

from day6.base import data, grids, legend
from simulator import simulate
from twin.params import load

OUT = Path("twin_private/cs_v2")
NAMES = {
    "O": "P2O5",
    "D": "CaO",
    "J": "Fe2O3",
    "L": "MgO",
    "B": "Al2O3",
    "F": "CO2",
    "S": "SO4",
}
FIVE = ["ratio", "Fe2O3", "MgO", "Al2O3", "CO2"]
GRID = [0, 0.001, 0.01, 0.1, 1, 10, 50, 100, 256, 512, 1024, 4096]
# Input columns, algorithm, parameter grid, fixed offset.
PLANS = {
    "V1": (FIVE, "ridge", grids["Ridge"], False),
    "Compact": (["P2O5", "CaO", "SO4"], "ridge", grids["Ridge"], False),
    "OLS": (FIVE, "ols", [0], False),
    "Ridge": (FIVE, "ridge", GRID, False),
    "Elastic": (FIVE, "elastic", grids["Elastic"], False),
    "PCR": (FIVE, "pcr", [1, 2], False),
    "PLS": (FIVE, "pls", [1, 2], False),
    "Quadratic": (["ratio", "CO2", "ratio_squared"], "ridge", GRID, False),
    "Carbonate": (["ratio", "CO2_P", "MgO_P"], "ridge", GRID, False),
    "MER": (["ratio", "CO2_P", "MER"], "ridge", GRID, False),
    "Oxides": (["ratio", "oxides", "Mg_CO2"], "ridge", GRID, False),
    "Sulfate": (["ratio", "SO4_P", "CO2_P"], "ridge", GRID, False),
    "Physics": ([], "fixed", [0], True),
    "Residual": (["CO2_P", "MER", "MgO"], "ridge", GRID, True),
    "Calibrated": (["physics", "CO2_P", "MER"], "ridge", GRID, False),
}
CANDIDATES = [k for k in PLANS if k not in ("V1", "Compact", "Physics")]


def recover(raw, y, n):
    if list(map(str, y.index)) != list(
        pd.period_range("2021-01", "2023-12", freq="M").astype(str)
    ):
        raise ValueError("Development months only")
    book = openpyxl.load_workbook(
        "Anonymization multiplier lookup.xlsx", read_only=True, data_only=True
    )
    rows = list(book["Multiplier lookup"].values)[6:]
    book.close()

    def one(matches):
        if len(matches) != 1 or not 0 < matches[0][6] < np.inf:
            raise ValueError("Missing or ambiguous lookup")
        return matches[0]

    frame = pd.DataFrame(index=y.index)
    for key, name in NAMES.items():
        meta = legend.loc[key]
        row = one(
            [
                r
                for r in rows
                if r[1] == meta.source_workbook
                and r[3] == meta.source_sheet
                and r[5] == meta.original_header
            ]
        )
        if row[4].replace(" ", "") != name + "%":
            raise ValueError(f"Check field and unit for {name}")
        frame[name] = raw[key] / row[6]
    if (
        not np.isfinite(frame).all().all()
        or (frame <= 0).any().any()
        or (frame > 100).any().any()
    ):
        raise ValueError("Invalid recovered percentage")
    target = one(
        [
            r
            for r in rows
            if (r[1], r[3], r[4]) == ("dataset_02.xlsx", "Sheet_04", "Cs ACS")
        ]
    )
    book = openpyxl.load_workbook(target[1], read_only=True, data_only=True)
    # AA:BJ contains only the 36 development months.
    table = list(book[target[3]].iter_rows(min_row=2, max_col=62, values_only=True))
    book.close()
    if [str(d)[:7] for d in table[0][26:]] != list(map(str, y.index)):
        raise ValueError("Unexpected target calendar")
    records = (
        pd.DataFrame(
            [
                [None if v == "" else v for v in r[26:]]
                for r in table[1:]
                if r[1] == target[5]
            ],
            dtype=float,
        )
        / target[6]
    )
    np.testing.assert_array_equal(records.count().values, n.values)
    np.testing.assert_allclose(records.mean().values, y.values, atol=1e-10, rtol=0)
    return frame


def engineer(x):
    p = load()
    z = x.copy()
    z["ratio"] = x.CaO / x.P2O5
    z["oxides"] = x.Fe2O3 + x.Al2O3
    z["MER"] = (z.oxides + x.MgO) / x.P2O5
    z["Mg_CO2"] = x.MgO * x.CO2
    for name in ["MgO", "CO2", "SO4"]:
        z[name + "_P"] = x[name] / x.P2O5
    z["physics"] = simulate(
        e1=x.P2O5,
        e4=x.CaO,
        e15=x.SO4,
        e3=x.MgO,
        d=p["client.density"],
        k=p["client.k"],
        eta=p["client.eta"],
        scenario="C",
        unit="fraction",
    ).cs
    return z


def path(frame, y, n, name):
    """Fit all penalties on the prefix. Last row is the supplied profile."""
    cols, method, grid, offset = PLANS[name]
    base = frame.physics.to_numpy() if offset else np.zeros(len(frame))
    target = y - base[:-1]
    if method == "fixed":
        return {0: float(base[-1])}
    x = frame[[k for k in cols if k != "ratio_squared"]].to_numpy()
    if "ratio_squared" in cols:
        x = np.column_stack([x, (x[:, 0] - x[:-1, 0].mean()) ** 2])
    scale = x[:-1].std(axis=0)
    z = (x - x[:-1].mean(axis=0)) / np.where(scale > 1e-12, scale, 1)
    train, test = z[:-1], z[-1:]
    values = {}
    for k in grid:
        a, b = train, test
        if method == "pcr":
            pca = PCA(n_components=k).fit(train)
            a, b = pca.transform(train), pca.transform(test)
        if method == "pls":
            model = PLSRegression(n_components=k, scale=False)
        elif method == "elastic":
            model = ElasticNet(alpha=k[0], l1_ratio=k[1], tol=1e-8, max_iter=100000)
        elif method == "ridge" and k:
            model = Ridge(alpha=k / n.mean(), solver="svd")
        else:
            model = LinearRegression()
        values[k] = float(model.fit(a, target).predict(b).ravel()[0] + base[-1])
    return values


def evaluate(frame, y, n):
    history = {name: {k: [] for k in spec[2]} for name, spec in PLANS.items()}
    prior = {name: [] for name in CANDIDATES}
    rows = []
    for i in range(6, len(frame)):
        preds = {}
        params = {}
        for name, losses in history.items():
            values = path(frame.iloc[: i + 1], y[:i], n[:i], name)
            key = (
                min(losses, key=lambda k: np.mean(losses[k]))
                if i >= 10
                else next(iter(losses))
            )
            preds[name] = values[key]
            params[name] = str(key)
            for k, value in values.items():
                losses[k].append(abs(value - y[i]))
        if i >= 12:
            winner = min(prior, key=lambda name: np.mean(prior[name]))
            preds["V2"] = preds[winner]
            params["V2"] = winner
            for name, pred in preds.items():
                rows.append(
                    {
                        "month": str(frame.index[i]),
                        "model": name,
                        "choice": params[name],
                        "prediction": pred,
                        "actual": y[i],
                        "prior_mean": y[:i].mean(),
                        "error": pred - y[i],
                    }
                )
        if i >= 10:
            for name, errors in prior.items():
                errors.append(abs(preds[name] - y[i]))
    winner = min(prior, key=lambda name: np.mean(prior[name]))
    parameter = min(history[winner], key=lambda k: np.mean(history[winner][k]))
    return pd.DataFrame(rows), {"family": winner, "parameter": parameter}


def predict(profile, folder=OUT):
    """Offline research estimate from a recovered, complete percentage profile."""
    frame = pd.read_csv(folder / "strict_profiles.csv", index_col=0)
    choice = json.loads((folder / "strict_choice.json").read_text())
    cols = list(NAMES.values())
    row = pd.Series(profile, dtype=float).reindex(cols)
    if (
        not np.isfinite(row).all()
        or not row.between(frame[cols].min(), frame[cols].max()).all()
    ):
        raise ValueError("Incomplete profile or outside recovered development ranges")
    full = engineer(pd.concat([frame[cols], row.to_frame().T], ignore_index=True))
    key = choice["parameter"]
    return path(full, frame.Cs.values, frame.clients.values, choice["family"])[
        tuple(key) if isinstance(key, list) else key
    ]


def summarize(df):
    df = df.copy()
    df["loss"] = df.error.abs()
    monthly = df.drop_duplicates("month").set_index("month")
    extremes = (monthly.actual - monthly.prior_mean).abs().nlargest(6).index
    df["extreme"] = df.month.isin(extremes)
    df["half"] = df.month.str[:4] + "H" + np.where(df.month.str[-2:] <= "06", "1", "2")
    scores = []
    for name, g in df.groupby("model"):
        scores.append(
            {
                "model": name,
                "mae": g.loss.mean(),
                "rmse": np.sqrt((g.error**2).mean()),
                "extreme_mae": g.loc[g.extreme, "loss"].mean(),
                "bias": g.error.mean(),
                "r2": 1
                - g.error.var(ddof=0) / g.actual.var(ddof=0)
                - g.error.mean() ** 2 / g.actual.var(ddof=0),
                "calibration": g.actual.cov(g.prediction) / g.prediction.var(),
                "spread": g.prediction.std() / g.actual.std(),
                "correlation": g.prediction.corr(g.actual),
            }
        )
    scores = pd.DataFrame(scores).set_index("model").sort_values("mae")
    losses = df.pivot(index="month", columns="model", values="loss")
    pairs = []
    for ref in ("V1", "Compact"):
        gain = losses[ref] - losses.V2
        diff = scores.loc[ref] - scores.loc["V2"]
        worst = (gain.sum() - gain.max()) / (len(gain) - 1)
        passed = (
            (diff[["mae", "rmse", "extreme_mae"]] > 0).all()
            and worst > 0
            and abs(scores.loc["V2", "spread"] - 1) < abs(scores.loc[ref, "spread"] - 1)
        )
        pairs.append(
            {
                "reference": ref,
                "gain": gain.mean(),
                "wins": (gain > 0).sum(),
                "worst_deletion_gain": worst,
                "passed": bool(passed),
            }
        )
    return df, scores, pd.DataFrame(pairs)


def main():
    os.umask(0o077)
    OUT.mkdir(parents=True, exist_ok=True)
    archive = pd.read_csv("day6-run/extended_predictions.csv")
    for policy in ("strict", "context"):
        raw, y, n = data(policy)
        frame = engineer(recover(raw, y, n))
        predictions, choice = evaluate(frame, y.to_numpy(), n.to_numpy())
        df, scores, pairs = summarize(predictions)
        ref = archive.query("policy == @policy and model == 'Ridge_A'").set_index(
            "month"
        )
        compact = df.query("model=='Compact'").set_index("month")
        np.testing.assert_allclose(
            compact.prediction, ref.loc[compact.index, "prediction"], atol=1e-11, rtol=0
        )
        if policy == "strict":
            app = json.loads(Path("webapp/assay.json").read_text())
            np.testing.assert_allclose(
                scores.loc["V1", "mae"], app["mae"], atol=1e-11, rtol=0
            )
        (OUT / f"{policy}_choice.json").write_text(json.dumps(choice, indent=2) + "\n")
        frame.assign(Cs=y, clients=n).to_csv(OUT / f"{policy}_profiles.csv")
        df.to_csv(OUT / f"{policy}_predictions.csv", index=False)
        scores.to_csv(OUT / f"{policy}_scores.csv")
        pairs.to_csv(OUT / f"{policy}_comparisons.csv", index=False)
        print(
            policy,
            scores[["mae", "rmse", "extreme_mae", "spread"]].round(6).to_string(),
            pairs.to_string(index=False),
            sep="\n",
        )


if __name__ == "__main__":
    main()
