"""Frozen expanding monthly experiments. Models never receive validation labels."""

import numpy as np
import pandas as pd
from sklearn.cross_decomposition import PLSRegression
from sklearn.linear_model import ElasticNet, Lasso

from audit_config import VALIDATE, role
from day2_features import CAL, CORE, GAP, PRODUCTS, RATIOS, SD, TIME, physics

SCENARIOS = {
    "L1-C1": (1, 1),
    "L2-C1": (2, 1),
    "L2-C2": (2, 2),
    "retro-S0": (1, 0),
    "retro-S2": (1, 0),
}
CTX = ["latest", "exact", "mean2", "mean3", "ewm", "trend", "sd3", "age"]


def context(y: pd.DataFrame, lag: int, *, calendar=CAL) -> dict:
    y = y.reindex(calendar)
    h = y.shift(lag)
    t = pd.DataFrame(
        np.broadcast_to(np.arange(len(y))[:, None], y.shape),
        index=y.index,
        columns=y.columns,
    )
    return {
        "latest": h.ffill(),
        "exact": h,
        "mean2": h.rolling(2, min_periods=1).mean().fillna(h.ffill()),
        "mean3": h.rolling(3, min_periods=1).mean().fillna(h.ffill()),
        "ewm": h.ewm(alpha=0.5, adjust=True).mean(),
        "trend": (h - h.shift(2)) / 2,
        "sd3": h.rolling(3, min_periods=2).std(),
        "age": t - t.where(y.notna()).shift(lag).ffill(),
        "historical_mean": h.expanding().mean(),
        "historical_median": h.expanding().median(),
    }


def align(x: pd.DataFrame, scenario: str, *, calendar=CAL) -> pd.DataFrame:
    if scenario == "retro-S2":
        x = x.reindex(calendar)
        mix = 0.75 * x[CORE] + 0.25 * x[CORE].shift()
        return pd.concat([mix, physics(mix)], axis=1)
    return x.reindex(calendar).shift(SCENARIOS[scenario][1])


def specs(anonymous: list) -> dict:
    """Predeclared families. Context models predict a persistence innovation."""
    a = ["A_proxy"]
    families = [CORE, RATIOS, a, anonymous, CORE + SD, CORE + GAP, CORE + PRODUCTS]
    e5 = CORE + SD + GAP
    result = {
        "W_core": CORE,
        "W_A": a,
        "A0": [],
        "B6": ["latest"],
        "B7": CTX,
        "B7_full": CTX,
        "D0": [],
        "D1": CORE,
        "D2": CORE,
        "D3": a,
        "D4": a,
        "D_row": a,
        "D_intercept": a,
        "T": ["time"],
        "T_X": ["time"] + CORE,
    }
    result.update({f"A{i + 1}": v for i, v in enumerate(families[:6])})
    result.update({f"C{i}": CTX + v for i, v in enumerate(families)})
    for i, v in enumerate(
        [[], CORE, RATIOS, a, CORE + SD, e5, e5 + PRODUCTS, e5 + TIME, a + SD]
    ):
        result[f"E{i}"] = CTX + v
    for name in ["Lasso", "ElasticNet", "PLS1", "PLS2", "Ridge4", "Ridge64", "Ridge16"]:
        result[name] = anonymous + CORE
    for f in CORE + SD + GAP + PRODUCTS:
        full = e5 + PRODUCTS
        result["omit_" + f] = CTX + [k for k in full if k != f]
    return result


def prepare(train: np.ndarray, test: np.ndarray, names: list, compact=False) -> tuple:
    """Train-only median, scale and ordered rank screen, one representative per near duplicate."""
    valid = np.isfinite(train)
    count = valid.sum(0)
    use = np.where(count >= max(3, len(train) * 0.5))[0]
    if compact:
        # Retain declared context first. Prioritize the carbonate, magnesium,
        # silica and oxide hypotheses, then support and lexical alias.
        priority = ["anon_F", "anon_L", "anon_Q", "anon_R", "anon_J", "anon_B"]

        def order(i):
            name = names[i]
            if not name.startswith("anon_"):
                return (0, i)
            rank = priority.index(name) if name in priority else len(priority)
            return (1, rank, -int(count[i]), name)

        use = sorted(use, key=order)
    if not len(use):
        return train[:, :0], test[:, :0], [], {}
    train = np.where(valid, train, np.nan)[:, use]
    med = np.nanmedian(train, axis=0)
    x = np.where(np.isfinite(train), train, med)
    y = np.where(np.isfinite(test[:, use]), test[:, use], med)
    sd = x.std(0)
    mean = x.mean(0)
    scale = np.where(sd > 0, sd, 1)
    x = (x - mean) / scale
    y = (y - mean) / scale
    chosen = []
    audit = {}
    for j, i in enumerate(use):
        if sd[j] <= 1e-10 * max(1, abs(mean[j])):
            continue
        if chosen and (
            np.max(abs(x[:, chosen].T @ x[:, j] / len(x))) >= 0.995
            or np.linalg.matrix_rank(x[:, chosen + [j]]) <= len(chosen)
        ):
            continue
        if (
            compact
            and names[i].startswith("anon_")
            and sum(names[use[k]].startswith("anon_") for k in chosen) >= 5
        ):
            break
        chosen.append(j)
        audit[names[i]] = (med[j], mean[j], sd[j], count[i])
    return x[:, chosen], y[:, chosen], list(audit), audit


def fit(x: np.ndarray, z: np.ndarray, y: np.ndarray, model: str) -> tuple:
    if not x.shape[1]:
        return np.full(len(z), y.mean()), np.array([])
    if model in ("ElasticNet", "Lasso", "PLS1", "PLS2"):
        est = (
            PLSRegression(n_components=min(int(model[-1]), x.shape[1]), scale=False)
            if model.startswith("PLS")
            else (Lasso if model == "Lasso" else ElasticNet)(
                alpha=0.002, max_iter=20000
            )
        )
        est.fit(x, y)
        return est.predict(z).ravel(), est.coef_.ravel()
    strength = (
        float(model[5:])
        if model.startswith("Ridge")
        else 0
        if model in ["D1", "B6"]
        else 16
    )
    xc = x - x.mean(0)
    co = (
        np.linalg.solve(
            xc.T @ xc + strength * np.eye(x.shape[1]), xc.T @ (y - y.mean())
        )
        if strength
        else np.linalg.lstsq(xc, y - y.mean(), rcond=None)[0]
    )
    return y.mean() + (z - x.mean(0)) @ co, co


def evaluate(
    y: pd.DataFrame,
    x: pd.DataFrame,
    scenario: str,
    only=None,
    omit=None,
    *,
    calendar=CAL,
    start=VALIDATE,
) -> tuple:
    """One origin per month. Hold shared exposures together even for residual models."""
    l, _c = SCENARIOS[scenario]
    y = y.reindex(calendar)
    h = context(y, l, calendar=calendar)
    names = list(y.columns)
    n = len(names)
    t = np.repeat(np.arange(len(y)), n)
    client = np.tile(np.arange(n), len(y))
    identities = np.eye(n)[client]
    target = y.to_numpy().ravel()
    base = h["latest"].to_numpy().ravel()
    chem = align(x, scenario, calendar=calendar).reindex(calendar)
    data = {k: v.to_numpy().ravel() for k, v in h.items()}
    data.update({k: np.repeat(chem[k].to_numpy(), n) for k in chem})
    data["time"] = t
    support = np.isfinite(data[CORE[0]])
    anonymous = [f for f in chem if f.startswith("anon_")]
    plans = specs(anonymous)
    if only:
        plans = {k: plans[k] for k in only}
    if scenario.startswith("retro"):
        plans = {k: plans[k] for k in ["E0", "E1", "E2", "E3"]}
    values = []
    selection = []
    for i, m in enumerate(calendar):
        if str(m) < start:
            continue
        tr = (t <= i - l) & np.isfinite(target) & np.isfinite(base)
        if omit is not None:
            tr &= client != omit
        test = (t == i) & np.isfinite(target) & np.isfinite(base)
        cache = {}
        predictions = {}
        if not only:
            for j, f in enumerate(
                [
                    "historical_mean",
                    "historical_median",
                    "latest",
                    "mean2",
                    "mean3",
                    "ewm",
                ]
            ):
                predictions["B" + str(j)] = data[f][test]
        for model, features in plans.items():
            ctx = model.startswith(
                (
                    "C",
                    "E0",
                    "E1",
                    "E2",
                    "E3",
                    "E4",
                    "E5",
                    "E6",
                    "E7",
                    "E8",
                    "omit",
                    "B7",
                )
            )
            shared = model.startswith(("W_", "Ridge")) or model in [
                "D0",
                "D1",
                "D2",
                "D3",
                "ElasticNet",
                "Lasso",
                "PLS1",
                "PLS2",
            ]
            direct = model.startswith(("A", "B6", "T"))
            train = tr if model in ("B6", "B7_full") else tr & support
            if not train.any():
                continue
            key = (
                tuple(features),
                ctx,
                shared,
                direct,
                model
                if model in ("D1", "D4", "D_intercept", "B7_full") or shared
                else "",
            )
            if key not in cache:
                raw = (
                    np.column_stack([data[k] for k in features])
                    if features
                    else np.empty((len(t), 0))
                )
                a, b = raw[train], raw[test]
                offset = data["ewm"] if model.startswith("W_") else base
                response = target[train] if direct else target[train] - offset[train]
                if shared:
                    _, idx, counts = np.unique(
                        t[train], return_index=True, return_counts=True
                    )
                    a = a[idx]
                    response = np.add.reduceat(response, idx) / counts
                u, v, kept, params = prepare(a, b, features, model in ["A4", "C3"])
                if ctx or model in ("D_intercept", "D4"):
                    for mat, ix in [(identities[train], 0), (identities[test], 1)]:
                        design = v if ix else u
                        extra = (
                            [mat[:, :-1]]
                            if ctx or model == "D_intercept"
                            else [mat * design[:, :1] * 0.35]
                            if design.shape[1]
                            else []
                        )
                        extended = np.column_stack([design, *extra])
                        if ix:
                            v = extended
                        else:
                            u = extended
                    kept += (
                        ["slope_" + k for k in names]
                        if model == "D4" and params
                        else []
                        if model == "D4"
                        else ["id_" + k for k in names[:-1]]
                    )
                pred, coef = fit(u, v, response, model)
                cache[key] = (
                    pred if direct else offset[test] + pred,
                    kept,
                    params,
                    dict(zip(kept, coef)),
                )
            predictions[model], kept, params, coefs = cache[key]
            if not only or omit is not None:
                for f in dict.fromkeys(features + kept):
                    selection.append(
                        (
                            scenario,
                            str(m),
                            model,
                            f,
                            len(set(features + kept)),
                            len(kept),
                            len(np.unique(t[train])),
                            str(calendar[i - l]),
                            f in kept,
                            coefs.get(f, np.nan),
                            *params.get(f, (np.nan,) * 4),
                        )
                    )
        for j, k in enumerate(np.flatnonzero(test)):
            values.append(
                dict(
                    scenario=scenario,
                    month=str(m),
                    period=role(str(m)),
                    client=names[client[k]],
                    actual=target[k],
                    **{key: v[j] for key, v in predictions.items()},
                )
            )
    return pd.DataFrame(values), pd.DataFrame(
        selection,
        columns=[
            "scenario",
            "month",
            "model",
            "feature",
            "candidates",
            "retained",
            "training_months",
            "cutoff",
            "eligible",
            "coefficient",
            "median",
            "center",
            "scale",
            "observed",
        ],
    )
