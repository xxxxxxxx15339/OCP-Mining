"""Independent replay using repeated rows for B2 and an explicit inner loss ledger for G9."""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler

from day2_features import CORE
from day4.data import chemistry, development


def replay():
    p = Path("reports/day5")
    table = pd.read_csv(p / "supplied_profile_predictions.csv")
    log = pd.read_csv(p / "supplied_profile_hyperparameters.csv")
    target = development()[0].iloc[-36:]
    y = target.mean(axis=1).to_numpy()
    counts = target.count(axis=1).to_numpy()
    extra = ["core"] + ["anon_" + letter for letter in "FLQRBJME"]
    for policy in ["strict", "context"]:
        df = chemistry(policy)
        actual = table[table.policy == policy].pivot(
            index="month", columns="model", values="prediction"
        )
        expected = log[(log.policy == policy) & (log.model == "PCR_G9")].set_index(
            "month"
        )
        losses = []
        pcs = []
        b2 = []
        pcr = []
        for i in range(6, 36):
            # One profile per historical client, with each individual label.
            months = np.repeat(np.arange(i), counts[:i])
            rep = df.iloc[months][CORE].to_numpy()
            yy = np.array(
                [v for v in target.iloc[:i].to_numpy().ravel() if np.isfinite(v)]
            )
            scale = StandardScaler().fit(rep)
            fit = Ridge(alpha=16).fit(scale.transform(rep), yy)
            core_pred = fit.predict(
                scale.transform(df[CORE].iloc[i : i + 1].to_numpy())
            )[0]
            # Select the additional variable and component count from already realized inner losses.
            choice = (
                "core"
                if len(losses) < 4
                else extra[np.argmin(np.array(losses).mean(0))]
            )
            ncomp = 1
            if i >= 9 and len(pcs[3:]) >= 4:
                ncomp = int(np.argmin(np.array(pcs[3:]).mean(0))) + 1
            err = []
            cand = []
            for field in extra:
                cols = CORE + ([] if field == "core" else [field])
                raw = df[cols].iloc[: i + 1].to_numpy()
                imputer = SimpleImputer(strategy="median").fit(raw[:-1])
                a = imputer.transform(raw)
                X = StandardScaler().fit(a[:-1]).transform(a)
                # Equivalent scaling of the penalty instead of scaling all equal weights.
                ridge = Ridge(alpha=16 / counts[:i].mean()).fit(X[:-1], y[:i])
                err.append(abs(y[i] - ridge.predict(X[-1:])[0]))
                if field == choice:
                    for k in range(1, min(3, i // 3) + 1):
                        reduced = (
                            PCA(n_components=k, svd_solver="full")
                            .fit(X[:-1])
                            .transform(X)
                        )
                        cand.append(
                            LinearRegression()
                            .fit(reduced[:-1], y[:i])
                            .predict(reduced[-1:])[0]
                        )
            if i >= 12:
                m = str(df.index[i])
                assert choice == expected.loc[m, "G9_choice"], (
                    m,
                    choice,
                    expected.loc[m, "G9_choice"],
                )
                assert ncomp == int(expected.loc[m, "parameter"]), (
                    m,
                    ncomp,
                    expected.loc[m, "parameter"],
                )
                pcr.append(cand[ncomp - 1])
                b2.append(core_pred)
            losses.append(err)
            pcs.append(np.abs(np.array(cand) - y[i]))
        for k, pred in [("B2", b2), ("PCR_G9", pcr)]:
            print(
                policy,
                k,
                "origins",
                len(pred),
                "max_abs_diff",
                np.max(abs(actual[k] - pred)),
            )
            np.testing.assert_allclose(actual[k], pred, rtol=0, atol=1e-12)


if __name__ == "__main__":
    replay()
