"""Development views. Calendar-indexed frames keep all missing months explicit."""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.utils import get_column_letter

from audit_config import FILES, ROOT, development, months, number, require
from data_audit import build
from date_resolution import resolve
from day1_panel import clean
from day1_run import spine_for, splits
from mapping_registry import PROXIES
from report_io import write

ALPHA = 98 / 56 * 0.991 * 0.98
BETA = 98 / 96
P, C, R = CORE = [r[2] for r in PROXIES.values()]
RATIOS = ["ratio_cao_p2o5", "ratio_so4_p2o5"]
SD = [x + "_sd" for x in CORE]
GAP = ["aggregation_gap", "F_cov"]
PRODUCTS = ["p2o5_cao", "p2o5_rock_so4", "cao_rock_so4"]
TIME = ["A_proxy_change", "A_proxy_rolling_mean_3"]
CAL = pd.PeriodIndex([m for m in months() if development(m)], freq="M", name="month")


def source(out: Path) -> tuple:
    audit = build()
    with TemporaryDirectory() as tmp:
        for key in ["splits", "target_audit", "date_resolution_audit"]:
            write(key, audit[key], Path(tmp))
        rows = spine_for(Path(tmp), splits(Path(tmp)))
        _, _, pools, names = clean(Path(tmp))
    write("mapping_registry", audit["mapping_registry"], out)
    y = pd.DataFrame(rows).pivot(index="month", columns="client", values="actual")
    y.index = pd.PeriodIndex(y.index, freq="M")
    y = y.reindex(CAL)
    w = openpyxl.load_workbook(ROOT / FILES[0], read_only=True, data_only=True)
    grid = list(w.worksheets[1].values)
    w.close()
    eta = pd.DataFrame(index=CAL, columns=y.columns, dtype=float)
    for row in grid[2:]:
        for date, v in zip(grid[1][4:], row[4:]):
            if date and development(str(date)[:7]) and number(v) and row[2] in y:
                eta.loc[str(date)[:7], row[2]] = v
    eta.where(y.notna()).describe().to_csv(out / "yield_development.csv")
    letters = {get_column_letter(i): n for i, n in enumerate(names, 2)}
    rename = {k: "anon_" + k for k in letters}
    for letter, field, key in PROXIES.values():
        require(letters[letter] == field, "crosswalk mismatch")
        rename[letter] = key
    pd.DataFrame({"column": letters, "feature_name": rename}).to_csv(
        out / "feature_inventory.csv", index_label="excel"
    )
    w = openpyxl.load_workbook(ROOT / FILES[2], read_only=True, data_only=True)
    raw = list(w.worksheets[1].values)[1:]
    w.close()
    dates = [r[0] for r in raw]
    available = []
    for m in map(str, CAL):
        origin = str(pd.Period(m) + 1) + "-01"
        for j, d in enumerate(resolve(dates, as_of=origin), 2):
            if d["selected"][:7] == m:
                v = [val if number(val) else np.nan for val in raw[j - 2][1:]]
                if np.isfinite(v).any():
                    available.append((j, d["selected"][:10], *v))
    frames = {}
    for policy in ["strict", "context"]:
        # Anchor evidence must already exist by the end of the source month in conditional forecasts.

        data = [
            (j, t[:10], *v)
            for (p, m), group in sorted(pools.items())
            if p == policy
            for j, t, v in group
        ]
        a = pd.DataFrame(data, columns=["row", "day", *rename.values()]).sort_values(
            ["day", "row"]
        )
        a.index = pd.to_datetime(a.pop("day"))
        ids = a.pop("row")
        a = a.astype(float)
        cutoff = a
        if policy == "context":
            cutoff = pd.DataFrame(
                available, columns=["row", "day", *rename.values()]
            ).sort_values(["day", "row"])
            require(
                not cutoff.duplicated(["day", *rename.values()]).any(),
                "review duplicate as-of assay",
            )
            cutoff.index = pd.to_datetime(cutoff.pop("day"))
            cutoff = cutoff.drop(columns="row").astype(float)
        frames[policy] = (
            a,
            cutoff,
            ~ids.isin(
                {j for (p, m), g in pools.items() if p == "strict" for j, t, v in g}
            ).to_numpy(),
        )
    return y, frames


def physics(x: pd.DataFrame) -> pd.DataFrame:
    v = x[P].where((x[P] > 0) & np.isfinite(x[P]))
    z = pd.DataFrame(
        {
            RATIOS[0]: x[C] / v,
            RATIOS[1]: x[R] / v,
            "inverse_p2o5": 1 / v,
            "inverse_p2o5_squared": 1 / v**2,
        }
    )
    z["A_proxy"] = ALPHA * z.iloc[:, 0] - BETA * z.iloc[:, 1]
    for name, (a, b) in zip(PRODUCTS, [(P, C), (P, R), (C, R)]):
        z[name] = x[a] * x[b]
    return z.replace([np.inf, -np.inf], np.nan)


def nonlinear(a: pd.DataFrame) -> dict:
    """Population moments on one common support. Jackknife measures influence."""
    b = a[CORE].replace([np.inf, -np.inf], np.nan).dropna()
    v, c, r = b[b[P] > 0].to_numpy().T
    u = ALPHA * c - BETA * r
    n = len(v)
    d = {"pairs": n}
    if not n:
        return d
    m = v.mean()
    ratio = u.mean() / m
    exact = (u / v).mean()
    d.update(mean_ratio=exact, ratio_means=ratio, aggregation_gap=exact - ratio)
    if n < 2:
        return d
    cov = -np.mean((u - u.mean()) * (v - m)) / m**2
    var = ratio * v.var() / m**2
    approx = ratio + cov + var
    leave = ((u / v).sum() - u / v) / (n - 1) - (u.sum() - u) / (v.sum() - v)
    return d | {
        "F_cov": cov,
        "F_var": var,
        "F_taylor": approx,
        "F_approximation_error": exact - approx,
        "denominator_cv": v.std() / m,
        "max_gap_shift": np.max(abs(leave - (exact - ratio))),
    }


def engineer(a: pd.DataFrame, reconstructed=None) -> tuple:
    g = a.groupby(a.index.to_period("M"))
    x = g.mean()
    x = x.reindex(pd.period_range(x.index.min(), x.index.max(), freq="M", name="month"))
    z = physics(x)
    parts = [x, z]
    meta = {}

    def register(
        name,
        family,
        formula,
        inputs,
        order,
        reason,
        domain="finite",
        time="source month",
    ):
        meta[name] = {
            "feature_name": name,
            "feature_family": family,
            "mathematical_definition": formula,
            "source_columns": ",".join(inputs),
            "required_inputs": ",".join(inputs),
            "aggregation_order": order,
            "scientific_rationale": reason,
            "valid_domain": domain,
            "temporal_dependencies": time,
            "measurement_basis": "unverified proxy",
            "missing_value_policy": "undefined if unsupported",
            "retrospective_eligibility": True,
            "forecast_eligibility": "diagnostic only"
            if family == "F8"
            else "conditional on cutoff and release",
            "recipe_computability": "blocked",
            "mapping_status": "anonymous"
            if any("anon" in i for i in inputs)
            else "identity only",
        }

    for f in x:
        register(f, "F0", f"mean({f})", [f], "equal assay", "profile level")
    for f, expr, inputs in zip(
        z,
        [
            "CaO/P2O5",
            "rock SO4/P2O5",
            "1/P2O5",
            "1/P2O5²",
            "alpha*CaO/P2O5 - beta*rock SO4/P2O5",
            "P2O5*CaO",
            "P2O5*rock SO4",
            "CaO*rock SO4",
        ],
        [[C, P], [R, P], [P], [P], CORE, [P, C], [P, R], [C, R]],
    ):
        register(
            f,
            "F4" if f in PRODUCTS else "F1",
            expr,
            inputs,
            "after field means",
            "joint variation" if f in PRODUCTS else "simulator structure",
            "finite" if f in PRODUCTS else "positive P2O5",
        )
    for f in CORE:
        h = g[f]
        q10, q90 = h.quantile(0.1), h.quantile(0.9)
        stats = {
            "median": h.median(),
            "sd": h.std(),
            "variance": h.var(),
            "iqr": h.quantile(0.75) - h.quantile(0.25),
            "mad": h.apply(lambda s: (s - s.median()).abs().median()),
            "q10": q10,
            "q90": q90,
            "q90_minus_q10": q90 - q10,
            "cv": h.std() / h.mean().where(h.mean() > 0),
        }
        for k, s in stats.items():
            name = f + "_" + k
            parts.append(s.where(h.count() >= 2).rename(name))
            register(
                name,
                "F2",
                k + "(" + f + ")",
                [f],
                "within month",
                "delivered heterogeneity",
                "n>=2, positive mean for CV",
            )
    nl = pd.DataFrame({m: nonlinear(b) for m, b in g}).T
    parts.append(nl)
    formulas = [
        "count",
        "mean(U/V)",
        "mean(U)/mean(V)",
        "mean_ratio-ratio_means",
        "-cov(U,V)/mean(V)^2",
        "ratio_means*var(V)/mean(V)^2",
        "ratio_means+F_cov+F_var",
        "mean_ratio-F_taylor",
        "sd(V)/mean(V)",
        "max absolute leave-assay-out gap change",
    ]
    for f, expr in zip(nl, formulas):
        register(
            f,
            "F3",
            expr,
            CORE,
            "matched rows, population moments",
            "nonlinear averaging",
            "V>0, n>=2 for moments",
        )
    for f in CORE + ["A_proxy"]:
        s = x[f] if f in x else z[f]
        for k, w in {
            "lag1": s.shift(),
            "lag2": s.shift(2),
            "change": s.diff(),
            "previous_change": s.diff().shift(),
            "rolling_mean_2": s.rolling(2).mean(),
            "rolling_mean_3": s.rolling(3).mean(),
            "rolling_sd_3": s.rolling(3).std(),
        }.items():
            name = f + "_" + k
            parts.append(w.rename(name))
            register(
                name,
                "F6",
                k + "(" + f + ")",
                CORE if f == "A_proxy" else [f],
                "after monthly aggregation",
                "local dynamics",
                time="trailing calendar, complete",
            )
    quality = pd.DataFrame(
        {
            m: {
                "assays": len(b),
                "days": b.index.nunique(),
                "missing_fraction": b.isna().to_numpy().mean(),
                "max_gap": np.diff([0, *b.index.day, m.days_in_month + 1]).max() - 1,
                "coverage": b.index.nunique() / m.days_in_month,
                "complete": len(b.dropna()),
                "min_core_support": b[CORE].count().min(),
            }
            for m, b in g
        }
    ).T
    if reconstructed is not None:
        quality["reconstructed"] = (
            pd.Series(reconstructed, index=a.index)
            .groupby(a.index.to_period("M"))
            .sum()
        )
        quality["reconstructed_fraction"] = quality.reconstructed / quality.assays
    for f in quality:
        register(f, "F8", f, list(x), "within month", "sampling reliability")
    parts.append(quality)
    return (
        pd.concat(parts, axis=1)
        .rename_axis("month")
        .replace([np.inf, -np.inf], np.nan),
        pd.DataFrame(meta).T,
        g.count().reindex(x.index, fill_value=0),
    )
