from .base import data, legend, np, pd, raw


def design(b):
    a = b.to_numpy()
    z = (a - a.mean(0)) / a.std(0)
    s = np.linalg.svd(z, compute_uv=False)
    tol = s[0] * max(z.shape) * np.finfo(float).eps
    r = int(sum(s > tol))
    vif = {}
    for j, k in enumerate(b):
        x = np.delete(z, j, 1)
        e = z[:, j] - x @ np.linalg.lstsq(x, z[:, j], rcond=None)[0]
        vif[k] = float(len(z) / (e @ e)) if e @ e > tol**2 else "infinite"
    return {
        "n": len(z),
        "rank": r,
        "tolerance": tol,
        "singular": s.tolist(),
        "condition": s[0] / s[-1] if r == z.shape[1] else np.inf,
        "pca_share": (s**2 / (s @ s)).tolist(),
        "vif": vif,
    }


def ols(x, y):
    d = np.column_stack((np.ones(len(x)), x))
    beta, _, r, _ = np.linalg.lstsq(d, y, rcond=None)
    df = len(x) - r
    info = {"rank": r, "residual_df": df, "unique": r == d.shape[1]}
    if info["unique"]:
        info["coefficients"] = beta.tolist()
        if df > 0:
            e = y - d @ beta
            info["se"] = np.sqrt(
                (e @ e) / df * (np.linalg.pinv(d) ** 2).sum(1)
            ).tolist()
    return info


def diagnostics(out):
    rows = []
    spectra = []
    fits = []
    pairs = []
    for p in ["strict", "context"]:
        a, y, _ = data(p)
        b = a[legend.index].assign(Cs=y)
        for mode, v in [
            ("level", b),
            (
                "change",
                b.reindex(
                    pd.period_range(b.index.min(), b.index.max(), freq="M")
                ).diff(),
            ),
        ]:
            for method in ["pearson", "spearman", "n"]:
                valid = v.notna().astype(int)
                mat = valid.T @ valid if method == "n" else v.corr(method=method)
                mat.to_csv(out / f"{p}_{mode}_{method}.csv")
        for k in b:
            info = {
                "policy": p,
                "field": k,
                "n": b[k].count(),
                "mean": b[k].mean(),
                "sd": b[k].std(),
                "identity": legend.loc[k, "confidence_status"]
                if k != "Cs"
                else "verified ratio",
                "units": legend.loc[k, "original_unit"]
                if k != "Cs"
                else "recorded ratio",
            }
            if k != "Cs":
                controls = [c for c in "ODS" if c != k]
                v = b[[*controls, k, "Cs"]].dropna()
                d = np.column_stack((np.ones(len(v)), v[controls]))
                t = v[[k, "Cs"]].to_numpy()
                beta, _, r, _ = np.linalg.lstsq(d, t, rcond=None)
                e = t - d @ beta
                ok = len(v) > r + 1 and min(e.std(0)) > 1e-12 if len(v) else False
                info.update(
                    controls="".join(controls),
                    partial_n=len(v),
                    rank=r,
                    residual_df=len(v) - r,
                    test_df=len(v) - r - 1,
                    partial=np.corrcoef(e.T)[0, 1] if ok else None,
                    undefined="" if ok else "insufficient variation or df",
                )
            for yr in [2021, 2022, 2023]:
                part = b[b.index.year == yr]
                rest = b[b.index.year != yr]
                info[f"mean_{yr}"] = part[k].mean()
                info[f"r_{yr}"] = part[k].corr(part.Cs)
                info[f"omit_{yr}"] = rest[k].corr(rest.Cs)
            rows.append(info)
        for u, v in ["QR", "BJ"]:
            q = b[[u, v]]
            pairs.append(
                dict(
                    policy=p,
                    pair=u + v,
                    missing=q.isna().sum().to_dict(),
                    joint=len(q.dropna()),
                    same_missing=q[u].isna().equals(q[v].isna()),
                    equal=(q.dropna()[u] == q.dropna()[v]).sum(),
                    r=q[u].corr(q[v]),
                    **design(q.dropna()),
                )
            )
        for g, cols in raw.items():
            if g.startswith(("Free", "Proxy")):
                continue
            z = b[list(cols)].dropna()
            spectra.append(dict(policy=p, group=g, **design(z)))
            for i in range(6, 37):
                w = z[z.index < b.index[i]] if i < 36 else z
                fits.append(
                    dict(
                        policy=p,
                        group=g,
                        history=i,
                        complete=len(w),
                        columns="1" + cols,
                        **ols(w, y.loc[w.index].to_numpy()),
                    )
                )
    for k, table in [
        ("field_diagnostics", rows),
        ("multicollinearity_analysis", spectra),
        ("ols_diagnostics", fits),
        ("redundancy", pairs),
    ]:
        pd.DataFrame(table).to_csv(out / (k + ".csv"), index=False)
