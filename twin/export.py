"""Synthetic data of one run, as CSV files with a README.

python -m twin.export --scenario normal --policy Coordinator --days 90 --seed 0 --out twin/saved/normal
"""

from __future__ import annotations

import argparse
import io
import zipfile
from pathlib import Path

import pandas as pd

from twin.constants import ELEMENTS
from twin.history import past_misses, past_run
from twin.run import Run, simulate

HIDDEN = ["value", "min", "max", "source", "note"]  # left out of confidential rows
EVENT_COLUMNS = ["day", "stage", "kind", "text"]

README = """SYNTHETIC DATA. This folder was made by the Mine-to-Chemistry twin, a proof of concept.
Every number is simulated: these are synthetic data, not OCP measurements, and costs are assumptions,
not OCP figures. But the model behind them was fitted on internal OCP values, and some of those
values still show in these files (see below). They are for internal use: they must not leave the
project without authorization.

Run: scenario {scenario}, policy {policy}, seed {seed}, {days} days (day 0 to day {last}).
The same scenario, policy, seed, days, parameters, configuration of the chain, accepted requests and agent
models give the same files. The requests and the models are not recorded here (the Cs limit in force shows
in weeks.csv); parameters.csv records the parameters.

Internal values: they are left out of parameters.csv only. The weekly ceiling in weeks.csv, the
predicted Cs next to the delivered chemistry in weeks.csv, and the correction events in events.csv
show internal values or let one estimate them.

Units: tonnes are dry tonnes. Chemistry is % of dry mass, except Cd in ppm. Cs is t of sulfuric
acid (H2SO4) per t of P2O5. Costs are US dollars.

days.csv        one row per day, for the whole chain
  ore_t           ore mined (t)                  shipped_t       rock shipped to Jorf Lasfar (t)
  missing_p2o5_t  P2O5 the clients needed and did not get (t)
  cost_usd        rock, washing, transport, holding and sulfuric acid ($)
  acid_t          sulfuric acid the acid plants need for the rock delivered (t)
  acid_p2o5_t     P2O5 delivered to the acid plants (t)
  water_m3, power_kwh, fuel_l, co2_kg   footprint of the day
  raw_stock_t, treated_stock_t, jorf_stock_t   stocks at the end of the day (t)
weeks.csv       one row per week and client
  cs              Cs of the rock delivered that week     ceiling   the client's highest accepted Cs
  above           True when Cs is above the ceiling      predicted the planner's prediction
  measured        the noisy measurement the plant reports alarm     True when the alert fired
  gap             the client's usual measured minus predicted Cs, counted in cs and predicted
  {elements}, ratio = CaO/P2O5 of the delivered rock
flows.csv       one row per day and link of the chain: day, src, dst, tonnes, P2O5 (%), ratio (CaO/P2O5)
lots.csv        every lot of rock: id, stage, site, family, route, day_made, day_available, tonnes,
                cost_usd, one column per element ({elements}), and parents as "lot id=t; ..."
                (the tonnes taken from each parent). Lots RAW0-* and START-* are opening stock.
events.csv      day, stage, kind and text of each event. Kinds: washed (one per washing lot), gap
                (a stage did much less than ordered), limit (mine orders cut), overflow (Jorf stock
                above capacity), outage (a stop starts or ends), plan (a new plan), alert (measured Cs
                far from predicted), correction (the usual Cs gap of a client moved), request (an accepted
                delivery enters the plan), late (a delivery cannot leave in time). Extra columns, filled
                only for the kinds that have them: plant, family, route (washed); site, asked_t, done_t
                (gap); client (alert, correction, request, late)
parameters.csv  every parameter of the run, with the run's changes applied: id, component, name,
                value, unit, min, max, label, source, confidence, confidential, note
                {hidden} row(s) marked confidential = yes keep their name, unit and label, but
                their value, min, max, source and note are left out: they come from OCP data.
"""


def files(run: Run) -> dict[str, str]:
    """File name -> text."""
    lots = pd.DataFrame(
        {
            "id": lot.id, "stage": lot.stage, "site": lot.site, "family": lot.family, "route": lot.route,
            "day_made": lot.day_made, "day_available": lot.day_available, "tonnes": float(lot.tonnes),
            "cost_usd": float(lot.cost_usd), **dict(zip(ELEMENTS, map(float, lot.chem))),
            "parents": "; ".join(f"{pid}={float(t):.3f}" for pid, t in lot.parents),
        }
        for lot in run.ledger.lots.values()
    )
    events = pd.DataFrame(run.ledger.events)
    events = events[EVENT_COLUMNS + [c for c in events.columns if c not in EVENT_COLUMNS]]
    params = run.params.table.copy()
    secret = params.confidential == "yes"
    params[HIDDEN] = params[HIDDEN].astype(object)
    params.loc[secret, HIDDEN] = None
    days = len(run.days)
    readme = README.format(scenario=run.scenario, policy=run.policy, seed=run.seed, days=days, last=days - 1,
                           elements=", ".join(ELEMENTS), hidden=int(secret.sum()))
    return {
        "days.csv": run.days.to_csv(index=False),
        "weeks.csv": run.weeks.to_csv(index=False),
        "flows.csv": run.flows.to_csv(index=False),
        "lots.csv": lots.to_csv(index=False),
        "events.csv": events.to_csv(index=False),
        "parameters.csv": params.to_csv(),
        "README.txt": readme,
    }


def export_run(run: Run, folder: Path) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in files(run).items():
        path = folder / name
        path.write_text(text)
        paths.append(path)
    return paths


def export_zip(run: Run) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files(run).items():
            archive.writestr(name, text)
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="Export the synthetic data of one run.")
    parser.add_argument("--scenario", default="normal")
    parser.add_argument("--policy", default="Coordinator")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    past = past_misses(past_run(seed=args.seed))
    run = simulate(args.scenario, args.policy, args.days, args.seed, past=past)
    for path in export_run(run, args.out):
        print(path)


if __name__ == "__main__":
    main()
