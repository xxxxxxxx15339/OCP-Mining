import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import QhullError

from audit_config import digest
from day2_features import RATIOS, physics
from day4.forward import GRIDS
from day4.service import support
from day5 import models

archive = Path("reports/day5")
legend = (
    pd.read_csv("reports/day4/chemical_registry_extension.csv")
    .query("axis=='Axe01' and source_sheet=='Sheet_02'")
    .set_index("source_column")
)
mapping = legend.day2_name.to_dict()
raw = {"A": "ODS", "B": "ODSFL", "C": "ODSEQR", "D": "ODSFLEQR", "E": "ODSFLEQRJBM"}
raw.update({"F_" + k: "ODS" + k for k in "CGIKNP"})
features = {g: list(v) for g, v in raw.items()}
for g, s in [
    ("Proxy", ""),
    ("ProxyFL", "FL"),
    ("ProxyWide", "FLEQR"),
    ("Free", ""),
    ("FreeWide", "FLEQR"),
]:
    raw[g] = "ODS" + s
    features[g] = (["D/O", "S/O"] if g.startswith("Free") else ["proxy"]) + list(s)
grids = {
    "Ridge": GRIDS["Ridge"] + [512, 1024, 4096],
    "Old": GRIDS["Ridge"],
    **{k: GRIDS[k] for k in ["PCR", "PLS", "Elastic", "Bayes"]},
}
legacy = [
    "B0",
    "B1",
    "B2",
    "B3",
    "B4",
    "B5",
    "Ridge_G0",
    "Ridge_G2",
    "Ridge_G4",
    "Ridge_G10",
    "PCR_G0",
    "PCR_G7",
    "PCR_G9",
]
dates = models.DATES.astype(str).tolist()
plans = {}
for f in grids:
    for g in raw if f == "Ridge" else "ABCDE":
        parent = {
            "D": "B",
            "E": "D",
            "ProxyFL": "Proxy",
            "ProxyWide": "ProxyFL",
            "FreeWide": "Free",
        }.get(g, "A")
        plans[f + "_" + g] = (f, [g], f + "_" + parent if g != "A" else "B2")
plans.update(
    Adaptive=("Ridge", list("BCDE"), "Matched_A"), Matched_A=("Ridge", ["A"], "Ridge_A")
)


def dump(p, v):
    p.write_text(
        json.dumps(v, indent=2, allow_nan=False, default=lambda a: a.tolist()) + "\n"
    )


def lock(out):
    out.mkdir()
    (out / "protocol.md").write_bytes(Path("day6/protocol.md").read_bytes())
    reg = {
        m: {
            "family": f,
            "groups": gs,
            "parent": p,
            "grid": grids[f],
            "weight": "N/M" if f in ["Old", "Ridge"] else "1",
            "fallback": f + "_A",
            "min_history": 6,
            "min_common": 4,
            "missing": "training median offline only",
            "complexity": "components or active slopes",
            "compare": ["B0", "B2", "PCR_G9", f + "_A", p],
        }
        for m, (f, gs, p) in plans.items()
    }
    dump(
        out / "registry.json",
        {
            "new": reg,
            "ordered_features": features,
            "mandatory": raw,
            "replay": models.registry().to_dict("records"),
            "retain": legacy,
            "rules": "protocol.md",
        },
    )
    dump(
        out / "lock.json",
        {k: digest(out / k) for k in ["protocol.md", "registry.json"]},
    )
    legend.assign(
        scope=[
            "registered" if k in "".join(raw.values()) else "outside assay panel"
            for k in legend.index
        ]
    ).to_csv(out / "legend.csv")
    pd.DataFrame(
        [
            {"group": g, "raw": v, "features": " ".join(features[g])}
            for g, v in raw.items()
        ]
    ).to_csv(out / "extended_feature_groups.csv", index=False)


def data(policy):
    x, y, n = models.inputs(policy)
    assert n.sum() == 285 and y.index.is_unique and len(y) == 36
    a = x[list(mapping.values())].rename(columns={v: k for k, v in mapping.items()})
    a[["proxy", "D/O", "S/O"]] = physics(x)[["A_proxy", *RATIOS]]
    return a, y, n


def guard(a, i, cols):
    x = a[list(cols)].iloc[: i + 1].to_numpy(float)
    z = x[-1]
    t = x[:-1]
    t = t[np.isfinite(t).all(1)]
    r = {
        "required": cols,
        "complete_training": len(t),
        "status": "indeterminate",
        "missing": "".join(k for k, v in zip(cols, z) if not np.isfinite(v)),
    }
    if r["missing"]:
        return dict(r, status="rejected", reason="missing")
    if len(t) <= len(cols):
        return dict(r, reason="insufficient")
    try:
        if np.linalg.matrix_rank(t - t.mean(0)) < len(cols):
            return dict(r, reason="rank")
        s = support(
            {
                "features": list(cols),
                "support": t,
                "minimum": t.min(0),
                "maximum": t.max(0),
            },
            z,
        )
        if not np.isfinite(
            [s["nearest_standardized"], s["largest_loo_distance"]]
        ).all():
            return dict(r, reason="numeric")
    except (ValueError, QhullError, np.linalg.LinAlgError, FloatingPointError):
        return dict(r, reason="numeric")
    return dict(
        r,
        **s,
        status="accepted" if s["supported"] else "rejected",
        reason=",".join(
            k
            for k, b in [
                ("range", s["outside_ranges"]),
                (
                    "distance",
                    s["nearest_standardized"] > s["largest_loo_distance"] + 1e-9,
                ),
                ("hull", not s["inside_hull"]),
            ]
            if b
        ),
    )


def domains(a):
    return {
        (i, g): guard(a, i, raw[g])
        for i in range(12, 36)
        for g in raw
        if g in list("ABCDE") or g.startswith("F_")
    }
