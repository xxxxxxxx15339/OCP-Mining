"""Predeclared groups and descriptive diagnostics, separate from fold fitting."""

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_regression

from day2_features import CORE, RATIOS
from day3_analysis import CARB, CONTRAST, MG, SILICA, partial
from day4.data import D3, chemistry

EXTRA = [CARB, MG]
OXIDES = ["anon_J", "anon_B"]
GROUPS = {
    "E0": CORE,
    "E1": [CONTRAST],
    "E2": CORE + [CARB],
    "E3": CORE + [MG],
    "E4": CORE + EXTRA,
    "E5": CORE + SILICA,
    "E6": CORE + OXIDES,
    "E7": CORE + EXTRA + [SILICA[0]] + OXIDES,
    "E8": RATIOS,
    "E9": [CONTRAST] + EXTRA,
    "E10": CORE + EXTRA + [CONTRAST],
    "E11": CORE + EXTRA + [k + "_over_raw_P" for k in EXTRA],
    "H3": EXTRA,
    "H4": [CONTRAST],
}
SINGLE = ["anon_" + s for s in "BCEGIJKMNPQR"]
GROUPS.update({"add_" + k[5:]: CORE + [k] for k in SINGLE})


def mapping():
    reg = pd.read_csv(D3 / "chemical_mapping_registry.csv")
    return reg[reg.axis == "Axe01"].set_index("day2_name")


def diagnostics(y):
    rows = []
    for policy in ["strict", "context"]:
        x = chemistry(policy, True)
        avg = y.mean(axis=1)
        for k, r in mapping().iterrows():
            rest = [v for v in CORE if v != k]
            frame = (
                x[[k, *rest]]
                .assign(
                    Cs=avg, trend=np.arange(len(x)), L1=avg.shift(), L2=avg.shift(2)
                )
                .dropna()
            )
            a, b = frame[k], frame.Cs
            control = frame[rest]
            halves = frame.index.year * 2 + (frame.index.month > 6)
            deleted = []
            for labels in [halves, frame.index]:
                estimates = []
                for i in labels.unique():
                    mask = labels != i
                    estimates.append(partial(a[mask], b[mask], control[mask])[1])
                deleted.extend([np.nanmin(estimates), np.nanmax(estimates)])
            row = {
                "policy": policy,
                "feature": k,
                "name": r.canonical_name,
                "identity": r.confidence_status,
                "unit": r.original_unit,
                "official_mapping_unit": r.mapping_unit,
                "scale_status": r.scale_status,
                "basis": r.measurement_basis,
                "availability": r.availability_timestamp,
                "support": len(frame),
                "missing_months": len(x) - len(frame),
                "dates": " ".join(map(str, frame.index)),
                "pearson": a.corr(b),
                "spearman": a.corr(b, method="spearman"),
                "controls": ",".join(rest),
                "partial": partial(a, b, control)[1],
                "mi_nats": mutual_info_regression(
                    a.to_numpy()[:, None], b, n_neighbors=3, random_state=41
                )[0]
                if k in EXTRA + OXIDES + SILICA + CORE
                else np.nan,
                "half_low": deleted[0],
                "half_high": deleted[1],
                "month_low": deleted[2],
                "month_high": deleted[3],
            }
            for lag in ["L1", "L2"]:
                row["partial_trend_" + lag] = partial(a, b, frame[["trend", lag]])[1]
                row["partial_core_trend_" + lag] = partial(
                    a, b, frame[rest + ["trend", lag]]
                )[1]
            rows.append(row)
    return pd.DataFrame(rows)
