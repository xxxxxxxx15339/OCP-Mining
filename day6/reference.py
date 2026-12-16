from day3_mapping import D1, D2
from day5.__main__ import verify

from .base import Path, archive, dates, digest, json, models, np, pd


def reference():
    verify(archive)
    for p in ("strict", "context"):
        k = p + "/cutoff_features.csv"
        assert (
            digest(D2 / k)
            == json.loads((D2 / "manifest.json").read_text())["numerical"][k]
        )
    assert (
        digest(D1 / "monthly_panel.csv")
        in Path("reports/day3/manifest.json").read_text()
    )
    keys = ["policy", "model", "month"]

    def read(s):
        return pd.read_csv(
            archive / ("supplied_profile_" + s + ".csv"), float_precision="round_trip"
        )

    old = read("predictions").set_index(keys, verify_integrity=True).sort_index()
    rebuilt = (
        pd.concat([models.path(p, *models.inputs(p))[0] for p in ("strict", "context")])
        .set_index(keys, verify_integrity=True)
        .sort_index()
    )
    assert len(old) == 87 * 48 and old.index.equals(rebuilt.index)
    for k in ["actual", "prediction", "error"]:
        np.testing.assert_allclose(old[k], rebuilt[k], atol=1e-12, rtol=0)
    scores = read("model_scores").set_index(keys[:2], verify_integrity=True)
    rows = []
    for (p, m), b in old.groupby(level=[0, 1]):
        assert list(b.index.get_level_values(2)) == dates[12:]
        e = b.prediction - b.actual
        vals = {
            "mae": e.abs().mean(),
            "rmse": np.sqrt((e**2).mean()),
            "bias": e.mean(),
            "median_ae": e.abs().median(),
            "r2": 1 - e.dot(e) / ((b.actual - b.actual.mean()) ** 2).sum(),
        }
        for k, v in vals.items():
            np.testing.assert_allclose(v, scores.loc[(p, m), k], rtol=0, atol=1e-12)
        rows.append(
            dict(
                policy=p,
                model=m,
                **vals,
                max_delta=(rebuilt.loc[b.index].prediction - b.prediction).abs().max(),
            )
        )
    log = read("hyperparameters")
    assert log.query(
        "policy=='strict' and model=='PCR_G9'"
    ).G9_choice.value_counts().to_dict() == {"anon_E": 15, "anon_R": 9}
    return old.reset_index(), log, pd.DataFrame(rows)
