"""V3: prefix-fitted ridge arms and calibration on prior rolling predictions."""

import numpy as np
import pandas as pd

from simulator import simulate

FIELDS = ["P2O5", "CaO", "SO4", "CO2", "MgO"]
ARMS = {
    "Core": ["P2O5", "CaO", "SO4"],
    "Process": ["physics", "P2O5", "carbonate"],
    "Interaction": ["calcium", "sulfate", "carbonate", "MgO", "cross"],
}
ARMS["Additive"] = ARMS["Interaction"][:-1]
ARMS["Density"] = [*ARMS["Process"], "density"]
PENALTIES = (4.0, 1.0, 0.25, 16.0)


def features(frame, settings, centers):
    z = frame.copy()
    for key, label in zip(
        ["CaO", "SO4", "CO2"], ["calcium", "sulfate", "carbonate"], strict=True
    ):
        z[label] = z[key] / z.P2O5
    z["cross"] = (z.MgO - centers["MgO"]) * (z.CO2 - centers["CO2"])
    z["physics"] = simulate(
        e1=z.P2O5,
        e4=z.CaO,
        e15=z.SO4,
        e3=z.MgO,
        scenario="C",
        unit="fraction",
        **settings,
    ).cs
    return z


def gain(past):
    if not past:
        return 1.0
    x, y = np.array(past).T
    penalty = 4 * np.mean(x * x)
    return (
        float(np.clip((x @ y + penalty) / (x @ x + penalty), 0.5, 2))
        if penalty
        else 1.0
    )


def fit(frame, y, settings):
    """Return monthly errors and a final snapshot without using a future test row."""
    if (
        len(frame) != len(y)
        or len(y) < 13
        or not np.isfinite(y).all()
        or not np.isfinite(frame[FIELDS + ["density"]]).all().all()
    ):
        raise ValueError("Complete monthly measurements required")
    losses = {arm: np.zeros(len(PENALTIES)) for arm in ARMS}
    rows = []
    past = []
    for i in range(6, len(y) + 1):
        centers = frame.iloc[:i][["MgO", "CO2"]].mean().to_dict()
        z = features(frame.iloc[: i + 1], settings, centers)
        mean = float(y[:i].mean())
        arms = {}
        values = {}
        for name, cols in ARMS.items():
            x = z[cols].to_numpy(float)
            mu = x[:i].mean(axis=0)
            sd = x[:i].std(axis=0)
            scale = np.where(sd > 1e-12, sd, 1.0)
            a = (x[:i] - mu) / scale
            slopes = np.array(
                [
                    np.linalg.solve(
                        a.T @ a + i * k * np.eye(len(cols)), a.T @ (y[:i] - mean)
                    )
                    / scale
                    for k in PENALTIES
                ]
            )
            best = int(losses[name].argmin())
            arms[name] = {
                "center": mu.tolist(),
                "slope": slopes[best].tolist(),
                "penalty": PENALTIES[best],
            }
            if i < len(y):
                preds = mean + slopes @ (x[i] - mu)
                values[name] = preds[best]
                losses[name] += (preds - y[i]) ** 2
        slope = gain(past)
        if i == len(y):
            return pd.DataFrame(rows), dict(
                settings=settings,
                centers=centers,
                mean=mean,
                gain=slope,
                arms=arms,
                low=frame[FIELDS].min().to_dict(),
                high=frame[FIELDS].max().to_dict(),
            )
        raw = (values["Core"] + values["Process"] + values["Interaction"]) / 3
        if i >= 12:
            values["Raw"] = raw
            values["V3"] = mean + slope * (raw - mean)
            for name, p in values.items():
                rows.append(
                    dict(
                        month=str(frame.index[i]),
                        model=name,
                        actual=y[i],
                        prediction=p,
                        error=p - y[i],
                        prior_mean=mean,
                        gain=slope,
                        penalty=arms.get(name, {}).get("penalty"),
                    )
                )
        if i >= 10:
            past.append((raw - mean, y[i] - mean))


def predict(profile, snapshot):
    x = pd.Series(profile, dtype=float).reindex(FIELDS)
    if not np.isfinite(x).all() or any(
        not snapshot["low"][k] - 1e-10 <= x[k] <= snapshot["high"][k] + 1e-10
        for k in FIELDS
    ):
        raise ValueError("Profile outside historical ranges or incomplete")
    z = features(x.to_frame().T, snapshot["settings"], snapshot["centers"]).iloc[0]
    out = {}
    for name in ("Core", "Process", "Interaction"):
        arm = snapshot["arms"][name]
        out[name] = (
            float((z[ARMS[name]].to_numpy() - arm["center"]) @ arm["slope"])
            * snapshot["gain"]
            / 3
        )
    return snapshot["mean"] + sum(out.values()), out
