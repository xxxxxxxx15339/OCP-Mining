"""Day 4 uses verified development extracts and counts only for future assays."""

from collections import Counter
from contextlib import closing

import numpy as np
import openpyxl
import pandas as pd

from audit_config import END, FILES, HERE, LOCK, number, require
from date_resolution import parse
from day2_features import CAL, CORE
from day2_models import SCENARIOS
from day3_analysis import extend
from day3_mapping import D1, D2
from day3_models import TIMING
from mapping_registry import PROXIES

D3 = HERE / "reports/day3"


def coverage():
    """Mirror strict exact-row duplicate quarantine. No target or KPI sheets."""
    with closing(
        openpyxl.load_workbook(HERE / FILES[2], read_only=True, data_only=True)
    ) as w:
        rows = iter(w["Sheet_02"].values)
        header = next(rows)
        ix = [header.index(h) for _, h, _ in PROXIES.values()]
        data = Counter(r for r in rows if "2023-11" <= parse(r[0])[0][:7] < END)
    result = []
    for scenario in TIMING:
        lag, c = SCENARIOS[scenario]
        for m in pd.period_range(LOCK, END, freq="M"):
            source = str(m - c)
            valid = [
                r for r, n in data.items() if n == 1 and parse(r[0])[0][:7] == source
            ]
            counts = [sum(number(r[i]) for r in valid) for i in ix]
            positive = any(number(r[ix[0]]) and r[ix[0]] > 0 for r in valid) and all(
                r[ix[0]] > 0 for r in valid if number(r[ix[0]])
            )
            result.append(
                [
                    scenario,
                    str(m),
                    str(m - lag),
                    source,
                    *counts,
                    bool(min(counts) and positive),
                    "UNVERIFIED",
                ]
            )
    return pd.DataFrame(
        result,
        columns=[
            "scenario",
            "month",
            "label_cutoff",
            "source_month",
            *CORE,
            "strict_presence",
            "publication",
        ],
    )


def development():
    panel = pd.read_csv(D1 / "monthly_panel.csv")
    require(
        len(panel) == 474
        and panel.month.max() < LOCK
        and panel.partition.eq("development").all(),
        "development only",
    )
    y = panel.pivot(index="month", columns="client", values="actual")
    y.index = pd.PeriodIndex(y.index, freq="M")
    require(y.index.equals(CAL), "history drift")
    bench = pd.read_csv(D3 / "model_predictions.csv")
    require(bench.month.max() < LOCK and len(bench) == 1134, "invalid benchmark")
    return y, bench


def chemistry(policy, retrospective=False):
    require(policy in ["strict", "context"], "invalid policy")
    x = pd.read_csv(
        D2
        / policy
        / ("engineered_features.csv" if retrospective else "cutoff_features.csv"),
        index_col=0,
    )
    x.index = pd.PeriodIndex(x.index, freq="M")
    require(
        x.index.equals(CAL[-36:]) and np.isfinite(x[CORE]).all().all(),
        "chemistry support",
    )
    x = extend(x)
    return x
