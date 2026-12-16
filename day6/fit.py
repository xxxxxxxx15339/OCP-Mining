from functools import lru_cache

from sklearn.cross_decomposition import PLSRegression
from sklearn.linear_model import BayesianRidge, ElasticNet

from day4.forward import estimate, preprocess

from .base import dates, features, grids, np, plans, raw


def prep(x, y, n, g, f, idx, i):
    w = np.full(len(idx), n[idx].mean()) if f in ("Ridge", "Old") else np.ones(len(idx))
    a = x[g]
    u, z, s = preprocess(a[idx], a[min(i, 35)], features[g], w)
    return u, z, s, w, y[idx]


def fit(f, k, b, detail=False):
    u, z, s, w, y = b
    if f in ("PCR", "PLS") and k > min(u.shape[1], len(y) // 3):
        raise ValueError("component limit")
    r = estimate("Ridge" if f == "Old" else f, k, u, z, y, w)
    assert np.isfinite(r["prediction"])
    if not detail:
        return r
    info = {}
    c = r["coef"]
    if f in ("PCR", "PLS"):
        axes = (
            r["axes"]
            if f == "PCR"
            else PLSRegression(n_components=k, scale=False).fit(u, y).x_rotations_.T
        )
        latent = np.linalg.lstsq(axes.T, c, rcond=None)[0]
        np.testing.assert_allclose(axes.T @ latent, c, atol=1e-12)
        info = {
            "directions": axes,
            "latent_slopes": latent,
            "latent_intercept": r["intercept"],
        }
    if f == "Bayes":
        m = BayesianRidge().fit(u, y)
        info = {
            "noise_precision": m.alpha_,
            "prior_precision": m.lambda_,
            "iterations": m.n_iter_,
            "converged": m.n_iter_ < m.max_iter,
        }
    if f == "Elastic":
        m = ElasticNet(alpha=k[0], l1_ratio=k[1], tol=1e-8, max_iter=200000).fit(u, y)
        info = {"iterations": m.n_iter_, "converged": m.n_iter_ < m.max_iter}
    v = np.array(list(s.values()))
    slope = c / v[:, 2]
    return dict(
        intercept=r["intercept"] - v[:, 1] @ slope,
        slopes=dict(zip(s, slope)),
        standardized=c,
        centered_intercept=r["intercept"],
        preprocessing=s,
        offset=0,
        **info,
    )


def replay(eq, row):
    def value(k):
        if k in ("proxy", "D/O", "S/O"):
            if not row.O > 0:
                return np.nan
            return {
                "proxy": 98 / 56 * 0.991 * 0.98 * (row.D / row.O)
                - 98 / 96 * (row.S / row.O),
                "D/O": row.D / row.O,
                "S/O": row.S / row.O,
            }[k]
        return row[k]

    v = [value(k) for k in eq["slopes"]]
    return eq["intercept"] + sum(
        c * (a if np.isfinite(a) else eq["preprocessing"][k][0])
        for (k, c), a in zip(eq["slopes"].items(), v)
    )


def choose(history, contest, restrict=None):
    common = [
        j
        for j, row in history.items()
        if (restrict is None or j in restrict) and all(k in row for k in contest)
    ]
    risks = (
        {k: np.mean([history[j][k] for j in common]) for k in contest}
        if len(common) >= 4
        else {}
    )
    return min(risks, key=risks.get) if risks else contest[0], common, risks


def run(a, target, count, stress=True, stop=36):
    assert a.index.equals(target.index) and a.index.equals(count.index)
    assert a.index.is_unique and a.index.astype(str).tolist() == dates
    y = target.to_numpy()
    n = count.to_numpy()
    x = {g: a[v].to_numpy(float) for g, v in features.items()}
    history = {}
    rows = []
    matrices = []
    failed = []
    coefs = []
    deletes = []
    snap = {}
    inner = []
    adaptive_dates = None
    for i in range(6, stop + 1):
        month = dates[i] if i < 36 else "snapshot"
        idx = np.arange(i)
        bank = {}
        current = {}
        for g in raw:
            for f in grids:
                if g not in list("ABCDE") and f != "Ridge":
                    continue
                b = prep(x, y, n, g, f, idx, i)
                u, _z, s, w, _t = b
                dropped = [k for k in features[g] if k not in s]
                reverse = preprocess(
                    x[g][idx, ::-1], x[g][min(i, 35), ::-1], features[g][::-1], w
                )[2]
                matrices.append(
                    {
                        "month": month,
                        "group": g,
                        "family": f,
                        "training": dates[:i],
                        "stats": s,
                        "matrix": u.tolist(),
                        "removed": dropped,
                        "reverse_removed": [k for k in features[g] if k not in reverse],
                    }
                )
                if dropped:
                    failed.append(
                        {
                            "month": month,
                            "group": g,
                            "family": f,
                            "reason": "removed " + str(dropped),
                        }
                    )
                    continue
                bank[f, g] = b
                for k in grids[f]:
                    if f in ("PCR", "PLS") and k > min(len(s), i // 3):
                        continue
                    current[f, g, k] = fit(f, k, b)
        if i >= 12:
            choices = {}

            @lru_cache(None)
            def deleted(f, g, k, omit, idx=idx, i=i):
                keep = np.delete(idx, list(omit))
                b = prep(x, y, n, g, f, keep, i)
                if list(b[2]) != features[g]:
                    raise ValueError("reduced after deletion")
                r = fit(f, k, b)
                v = np.array(list(b[2].values()))
                slope = r["coef"] / v[:, 2]
                return {
                    "intercept": r["intercept"] - v[:, 1] @ slope,
                    "slopes": dict(zip(b[2], slope)),
                    "preprocessing": b[2],
                }

            for name, (f, gs, parent) in plans.items():
                grid = grids[f]
                if f in ("PCR", "PLS"):
                    grid = grid[: min(i // 3, len(features[gs[0]]))]
                contest = [(f, g, k) for g in gs for k in grid]
                key, common, risks = choose(
                    history, contest, adaptive_dates if name == "Matched_A" else None
                )
                if name == "Adaptive":
                    adaptive_dates = common
                reason = ""
                if key not in current:
                    reason = "full group unavailable"
                elif len(grid) > 1 and not risks:
                    reason = "under four common errors"
                if reason and name != f + "_A":
                    key = choices[f + "_A"]
                choices[name] = key
                _, g, k = key
                b = bank[f, g]
                u, _z, s, w, _t = b
                r = current[key]
                eq = fit(f, k, b, True)
                err = abs(replay(eq, a.iloc[min(i, 35)]) - r["prediction"])
                assert err < 1e-12
                meta = dict(
                    month=month,
                    model=name,
                    family=f,
                    group=g,
                    required=raw[g],
                    parameter=str(k),
                    weight_sum=w.sum(),
                    alpha=k if f in ("Ridge", "Old") else None,
                    normalized=k / w.sum() if f in ("Ridge", "Old") else None,
                    boundary=k in [min(grid), max(grid)]
                    if f in ("Ridge", "Old")
                    else False,
                    training=dates[:i],
                    common=[dates[j] for j in common],
                    risks={str(l): v for l, v in risks.items()},
                    fallback=bool(reason),
                    reason=reason,
                    complexity=k
                    if f in ("PCR", "PLS")
                    else int(sum(abs(r["coef"]) > 1e-12)),
                    replay_error=err,
                    **eq,
                )
                if i == 36:
                    snap[name] = dict(meta, dec23_check=r["prediction"])
                    continue
                rows.append(
                    dict(
                        meta,
                        prediction=r["prediction"],
                        posterior_sd=r["posterior_sd"],
                        actual=y[i],
                    )
                )
                for h, (field, c) in enumerate(eq["slopes"].items()):
                    coefs.append(
                        {
                            "month": month,
                            "model": name,
                            "field": field,
                            "slope": c,
                            "standardized": r["coef"][h],
                            "state": "zero" if abs(r["coef"][h]) <= 1e-12 else "active",
                        }
                    )
                if stress:
                    for omit in [(j,) for j in idx] + [
                        tuple(range(j, j + 6)) for j in range(0, i - 5, 6)
                    ]:
                        rec = {
                            "month": month,
                            "model": name,
                            "start": dates[omit[0]],
                            "length": len(omit),
                        }
                        try:
                            q = deleted(f, g, k, omit)
                            deletes.append(
                                dict(
                                    rec,
                                    change=replay(q, a.iloc[i]) - r["prediction"],
                                    **q["slopes"],
                                )
                            )
                        except ValueError as exc:
                            failed.append(dict(rec, reason=str(exc)))
        if i < 36:
            history[i] = {
                key: abs(y[i] - r["prediction"]) for key, r in current.items()
            }
            inner.extend(
                {"month": month, "family": f, "group": g, "param": str(k), "loss": v}
                for (f, g, k), v in history[i].items()
            )
    return rows, coefs, matrices, failed, deletes, snap, inner
