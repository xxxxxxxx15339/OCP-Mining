import sys

from day5.domain import physical_inputs

from .base import (
    Path,
    archive,
    data,
    dates,
    domains,
    dump,
    guard,
    json,
    legacy,
    lock,
    mapping,
    pd,
)
from .fit import run
from .reference import reference


def build(out):
    lock(out)
    old, log, scores = reference()
    scores.to_csv(out / "reference_replay.csv", index=False)
    old = old[old.model.isin(legacy)].merge(
        log, on=["model", "month", "policy", "period"], validate="1:1"
    )
    old.to_csv(out / "legacy.csv", index=False)
    tables = {}
    snaps = {}
    checks = []
    records = []
    for p in ["strict", "context"]:
        a, y, n = data(p)
        d = domains(a)
        assert [
            sum(d[i, g]["status"] == "accepted" for i in range(12, 36)) for g in "ABCDE"
        ] == ([12, 4, 0, 0, 0] if p == "strict" else [13, 2, 0, 0, 0])
        checks.extend(
            dict(policy=p, month=dates[i], group=g, **v) for (i, g), v in d.items()
        )
        cache = {(i, v["required"]): v for (i, g), v in d.items()}
        print(p, "support verified", flush=True)
        rows, c, m, h, l, s, t = run(a, y, n)
        print(p, "fits complete", flush=True)
        snaps[p] = s
        dump(out / (p + "_matrices.json"), m)
        for k, v in [
            ("hyperparameter_selection", rows),
            ("extended_coefficients_by_fold", c),
            ("failures", h),
            ("deletions", l),
            ("inner_losses", t),
        ]:
            tables.setdefault(k, []).append(pd.DataFrame(v).assign(policy=p))
        reverse = {v: k for k, v in mapping.items()}
        for r in rows + old[old.policy == p].to_dict("records"):
            i = dates.index(r["month"])
            if "required" in r:
                cols = r["required"]
                source = "new"
            else:
                source = "replay"
                cols = "".join(
                    reverse[k]
                    for k in physical_inputs(json.loads(r["features"]), False)
                )
                r["reason"] = "legacy default" if r["fallback"] else ""
            if (i, cols) not in cache:
                cache[i, cols] = (
                    guard(a, i, cols) if cols else {"status": "history", "required": ""}
                )
            records.append(
                dict(
                    policy=p,
                    source=source,
                    **{
                        k: r[k]
                        for k in [
                            "month",
                            "model",
                            "prediction",
                            "actual",
                            "posterior_sd",
                            "complexity",
                            "fallback",
                            "group",
                        ]
                        if k in r
                    },
                    fit_reason=r["reason"],
                    **cache[i, cols],
                )
            )
    for k, v in tables.items():
        table = pd.concat(v)
        if k == "hyperparameter_selection":
            for col in [
                "slopes",
                "preprocessing",
                "common",
                "risks",
                "training",
                "standardized",
                "directions",
                "latent_slopes",
            ]:
                table[col] = table[col].map(
                    lambda value: json.dumps(
                        value, allow_nan=False, default=lambda a: a.tolist()
                    ),
                    na_action="ignore",
                )
        table.to_csv(out / (k + ".csv"), index=False)
    pd.DataFrame(checks).to_csv(out / "support_by_origin.csv", index=False)
    pd.DataFrame(records).to_csv(out / "paths.csv", index=False)
    dump(out / "snapshots.json", snaps)
    assert not json.loads((archive / "frozen_profile_model.json").read_text())[
        "eligible_challengers"
    ]


if __name__ == "__main__":
    build(Path(sys.argv[1]))
