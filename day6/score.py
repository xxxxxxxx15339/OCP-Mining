from day2_validation import blocks

from .base import dates, legacy, models, np, pd, plans


def metrics(y, p):
    e = p - y
    if len(e) == 0 or not np.isfinite(e).all():
        return {"n": len(e), "mae": np.nan}
    return {
        "n": len(e),
        "mae": abs(e).mean(),
        "rmse": np.sqrt((e**2).mean()),
        "bias": e.mean(),
        "median_ae": np.median(abs(e)),
        "r2": 1 - (e @ e) / ((y - y.mean()) ** 2).sum()
        if len(y) > 1 and np.ptp(y) > 0
        else np.nan,
    }


def validate(df):
    expected = pd.MultiIndex.from_product(
        [["strict", "context"], legacy + list(plans), dates[12:]]
    )
    idx = df.set_index(["policy", "model", "month"]).index
    assert idx.is_unique
    assert len(idx) == len(expected) and expected.difference(idx).empty
    assert np.isfinite(df[["actual", "prediction"]]).all().all()
    assert df.groupby("month").actual.agg(lambda a: np.ptp(a.to_numpy())).max() < 1e-12


def summarize(out):
    df = pd.read_csv(out / "paths.csv", float_precision="round_trip").sort_values(
        ["policy", "model", "month"]
    )
    validate(df)
    df["error"] = df.prediction - df.actual
    df["loss"] = df.error.abs()
    df["fields"] = df.required.fillna("").str.len()
    df["calibration"] = df.groupby(["policy", "model"]).cumcount()
    df["half"] = (
        df.month.str[:4]
        + "H"
        + (1 + (df.month.str[-2:].astype(int) > 6).astype(int)).astype(str)
    )
    scores = []
    pairs = []
    segments = []
    monthly = []
    draws = {k: blocks(24, k) for k in [2, 4, 6]}
    parents = models.registry().set_index("model").parent.to_dict()
    for p, v in df.groupby("policy"):
        groups = dict(list(v.groupby("model")))
        for m, b in groups.items():
            key = {"policy": p, "model": m}
            y = b.actual.to_numpy()
            pred = b.prediction.to_numpy()
            e = abs(pred - y)
            rad = np.array(
                [
                    np.sort(e[:i])[int(np.ceil(0.9 * (i + 1))) - 1]
                    if i >= 9
                    else np.nan
                    for i in range(24)
                ]
            )
            df.loc[b.index, "lower"] = pred - rad
            df.loc[b.index, "upper"] = pred + rad
            accepted = b.status.eq("accepted").to_numpy()
            sd = b.posterior_sd.to_numpy()
            scores.append(
                dict(
                    **key,
                    **metrics(y, pred),
                    source=b.source.iloc[0],
                    standalone=sum(~b.fallback),
                    fallbacks=sum(b.fallback),
                    mean_fields=b.fields.mean(),
                    complexity=b.complexity.mean(),
                    accepted=sum(accepted),
                    rejected=sum(b.status == "rejected"),
                    indeterminate=sum(b.status == "indeterminate"),
                    hardest=b.month.iloc[e.argmax()],
                    max_error=e.max(),
                    available=sum(np.isfinite(rad)),
                    coverage=(e[9:] <= rad[9:]).mean(),
                    width=2 * rad[9:].mean(),
                    conditional_coverage=(e <= 1.644853627 * sd).mean()
                    if np.isfinite(sd).all()
                    else None,
                )
            )
            masks = {
                s: b.status.eq(s).to_numpy()
                for s in ["accepted", "rejected", "indeterminate", "history"]
            }
            masks.update({h: b.half.eq(h).to_numpy() for h in b.half.unique()})
            masks["standalone"] = ~b.fallback.to_numpy()
            masks["fallback"] = b.fallback.to_numpy()
            masks["accepted_without_fallback"] = accepted & ~b.fallback.to_numpy()
            masks["accepted_fallback"] = accepted & b.fallback.to_numpy()
            masks["accepted_extended"] = (
                accepted & (b.fields.to_numpy() > 4) & ~b.fallback.to_numpy()
            )
            for label, mask in masks.items():
                segments.append(
                    dict(**key, stratum=label, **metrics(y[mask], pred[mask]))
                )
            refs = ["B0", "B2", "PCR_G9"]
            if m in plans:
                f, gs, parent = plans[m]
                refs.extend([f + "_A", parent])
                if f == "Ridge" and len(gs) == 1 and gs[0] in list("ABCDE"):
                    refs.append("Old_" + gs[0])
            elif parents[m] in groups:
                refs.append(parents[m])
            for ref in dict.fromkeys(refs):
                if ref == m:
                    continue
                q = groups[ref]
                gain = q.loss.to_numpy() - e
                j = abs(gain).argmax()
                rec = dict(
                    **key,
                    reference=ref,
                    gain=gain.mean(),
                    relative=gain.mean() / q.loss.mean(),
                    wins=sum(gain > 1e-12),
                    ties=sum(abs(gain) <= 1e-12),
                    losses=sum(gain < -1e-12),
                    halves=sum(gain.reshape(4, 6).mean(1) > 1e-12),
                    largest=b.month.iloc[j],
                    contribution=gain[j] / 24,
                )
                for k, ix in draws.items():
                    rec[f"low_{k}"], rec[f"high_{k}"] = np.quantile(
                        gain[ix].mean(1), [0.025, 0.975]
                    )
                for k in [1, 6]:
                    remain = (gain.sum() - gain.reshape(-1, k).sum(1)) / (24 - k)
                    rec[f"drop{k}_min"] = remain.min()
                    rec[f"drop{k}_max"] = remain.max()
                joint = accepted & q.status.eq("accepted").to_numpy()
                both = ~(b.fallback.to_numpy() | q.fallback.to_numpy())
                for label, mask in [
                    ("joint", joint),
                    ("other", ~joint),
                    ("matched", both),
                    ("wide_joint", joint & both & (b.fields.to_numpy() > 4)),
                ]:
                    rec[label + "_n"] = sum(mask)
                    for k, a in [
                        ("mae", e),
                        ("ref", q.loss.to_numpy()),
                        ("gain", gain),
                    ]:
                        rec[label + "_" + k] = a[mask].mean() if mask.any() else None
                pairs.append(rec)
                monthly.extend(
                    dict(**key, month=t, reference=ref, gain=g, joint=h, matched=w)
                    for t, g, h, w in zip(dates[12:], gain, joint, both)
                )
    s = pd.DataFrame(scores)
    r = pd.DataFrame(pairs)

    def screen(m):
        t = r[(r.model == m) & r.reference.isin(["B0", "B2"])]
        z = t[t.policy == "strict"]
        return (
            len(t) == 4
            and ((z.relative >= 0.05) & (z.halves >= 3) & (z.low_4 > 0)).all()
            and (t[t.policy == "context"].gain > 0).all()
        )

    s["screen"] = s.model.map(screen)
    for name, t in [
        ("extended_predictions", df),
        ("extended_model_scores", s),
        ("paired_model_comparisons", r),
        ("prediction_domain_comparison", pd.DataFrame(segments)),
        ("extended_feature_ablation", pd.DataFrame(monthly)),
    ]:
        t.to_csv(out / (name + ".csv"), index=False)
    return s, r, df


def stability(out):
    c = pd.read_csv(out / "extended_coefficients_by_fold.csv")
    h = pd.read_csv(out / "hyperparameter_selection.csv")
    d = pd.read_csv(out / "deletions.csv")
    keys = ["policy", "model"]
    h.groupby(keys + ["group", "parameter", "fallback"]).size().rename("months").to_csv(
        out / "frequencies.csv"
    )
    stats = c.groupby(keys + ["field"]).agg(
        fitted=("slope", "size"),
        positive=("slope", lambda a: sum(a > 1e-12)),
        negative=("slope", lambda a: sum(a < -1e-12)),
        zero=("state", lambda a: sum(a == "zero")),
        minimum=("slope", "min"),
        maximum=("slope", "max"),
        sd=("slope", "std"),
        mean=("slope", "mean"),
    )
    stats["absent"] = 24 - stats.fitted
    stats["inclusion"] = (stats.fitted - stats.zero) / 24
    for length, sub in d.groupby("length"):
        melted = (
            sub.melt(
                id_vars=keys + ["month"], value_vars=c.field.unique(), var_name="field"
            )
            .dropna()
            .merge(c, on=keys + ["month", "field"])
        )
        melted["delta"] = (melted.value - melted.slope).abs()
        stats[f"max_shift_{length}"] = melted.groupby(keys + ["field"]).delta.max()
    stats.to_csv(out / "coefficient_stability.csv")
    return stats.reset_index(), h
