# Mine-to-Chemistry twin: proof of concept

**An internal document.** This file and the platform contain values that come from OCP files. Pages that
show internal values: Parameters and Components (the parameters), and Chain, Client order and Test bench
(the ceilings). The synthetic data export leaves internal values out of `parameters.csv` only. Before
sharing the repository: `twin/data/families.csv` and `twin/data/washing.csv` also come from a provided
workbook, and these values are in every commit of the history, so a cleaned last version is not enough.

A simulated digital twin of a phosphate chain: three mines of Khouribga, crushing and screening, raw stocks,
three washing plants, dryers, head tanks, the slurry pipeline and the rail line, and the clients at
Jorf Lasfar. Every day it moves lots of rock through the chain, keeps their chemistry and their history,
and computes Cs, the sulfuric acid the clients' plants need per tonne of P₂O₅. A planner chooses each
day's orders to minimise the total cost, sulfuric acid included, under each client's Cs ceiling.

**The runs are synthetic. Costs are assumptions, not OCP figures.** The platform says so on every page.
Some parameters are confidential OCP values: see the first lines and the last section before showing the
platform outside the project.

## Start the platform

From the project folder, with Python 3.14:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements-twin.txt
.venv/bin/python -m streamlit run webapp/app.py
```

The browser opens http://localhost:8501. The platform only answers this machine (`.streamlit/config.toml`).
Tests: `.venv/bin/python -m pytest tests/twin -q`.

## The pages

| Page | What it shows |
|---|---|
| Chain | The run of the sidebar: indicators, the map of the chain, the day's events, weekly Cs and stocks |
| Components | One agent: what it does now, its parameters (sliders) and a run on its own |
| Client order | Client A's ceiling: the plan, the counter-offer, why, and the cost split. Opens at once |
| Cs model | Both directions: a rock's elements to its Cs; a demanded Cs to the possible rocks, with the cheapest one |
| Test bench | The saved results of every scenario under every policy. Opens at once, computes nothing |
| Lot trace | One batch shipped to a client, followed back to the mines |
| Parameters | Every number, its source and label, the changes in force, and the run's synthetic data |

## The agents

Each agent is a class in `twin/agents/`, registered under a key and a model name. The platform's
Components page lists them in this order.

| Agent | Model (first is the default) | File to change |
|---|---|---|
| Deposit | two-layer variation; constant ore | `twin/agents/deposit.py` |
| Extraction | capacity and cost | `twin/agents/extraction.py` |
| Crushing and screening | mass loss | `twin/agents/screening.py` |
| Raw stock | oldest first | `twin/agents/raw_stock.py` |
| Washing plants | LS/LF table; table with lower recovery | `twin/agents/washing.py` |
| Drying | dryer | `twin/agents/drying.py` |
| Blending tanks | mixed tank | `twin/agents/blending.py` |
| Pipeline and rail | pipeline and rail | `twin/agents/transport.py` |
| Clients | stock and plant | `twin/agents/client.py` |
| Investigator | fixed text | `twin/agents/investigator.py` |
| Coordinator (the planner) | Fixed recipe, Local rules, Coordinator, Coordinator with margin | `twin/policies.py`, `twin/planner/` |

## Add a new model of an agent

1. In the agent's file, write a class that inherits from the current model and overrides only what changes.
   Register it with the decorator, under the same key and a name of its own. The example below is the
   second washing model that already exists; a new model needs a new class name and a new model name:

   ```python
   @register("washing", "table with lower recovery")
   class LowerRecoveryWashing(Washing):
       equations = Washing.equations + "\nThis model multiplies both recoveries by 0.95."

       def recovery(self, route: str) -> float:
           return 0.95 * super().recovery(route)
   ```

2. Keep `try_once(**inputs)` working: it runs the agent alone and returns
   `{"summary": str, "table": list[dict], "balance_ok": bool}`. The Components page calls it with the
   widgets of `inputs`. A model must conserve every tonne and every element: `balance_ok` says so.
3. Add tests in `tests/twin/` (see `test_upstream_agents.py` and `test_downstream_agents.py`): the balance
   closes, the new model differs from the old one where it should, and a whole run still works with
   `simulate(..., models={"washing": "table with lower recovery"})`.
4. The model appears in the `Model` list of its Components page, and every page then uses it.

New parameters go in `twin/data/parameters.csv`, with unit, range, one of the labels `Provided`,
`Measured`, `Published`, `Science`, `Assumed`, and a source.

## Test bench and synthetic data

```
.venv/bin/python -m twin.bench --repeats 3 --days 90            # all 11 scenarios x 4 policies
.venv/bin/python -m twin.bench --repeats 2 --days 30 --scenarios normal,mea_stop --out /tmp/try.csv
.venv/bin/python -m twin.export --scenario normal --policy Coordinator --days 90 --seed 0 --out twin/saved/normal
```

The bench runs in a process pool, on seeds 0 to repeats − 1, the same for every policy, and saves
`twin/data/bench_results.csv`, which the Test bench page reads. A run that fails is printed with its
scenario, policy and seed; the others are saved and the command ends with an error code.

**Saved results: 3 repeats of 90 days, not 5.** Measured on an 8-core laptop, a 90-day coordinator run
takes about 2 minutes when 8 run side by side, so 5 repeats were projected at about 32 minutes, over the
20-minute budget. 3 repeats of 90 days took 19.9 minutes (`--workers 8`); the last bench, with `--workers 6`
on a machine in use, took 29.8 minutes, and all 132 runs finished. 90 days
were kept because the hidden changes start on day 28 and need weeks to show.

The export writes `days.csv`, `weeks.csv`, `flows.csv`, `lots.csv`, `events.csv`, `parameters.csv` and a
`README.txt` that explains every column. Confidential parameters keep their name, unit and label, but not
their value or source, in `parameters.csv` only: the weekly ceilings, the predicted Cs and the correction
events still reveal internal values, so the files are for internal use and must not leave the project
without authorization. The Parameters page offers the same files as a zip for the run of the sidebar.

## Five-minute demo

**Before the audience arrives** (a first run takes 25 to 75 s; the last 8 runs stay in memory):

1. Open the Chain page (MEA plant stopped 7 days, Coordinator with margin, 30 days): about 25 s.
2. Open Client order and click `Client accepts: run it`; wait for the Chain page (about 25 s).
3. Click `Reset to defaults` in the sidebar: it puts back the scenario, policy, days, seed and day, and
   clears every parameter, model and ceiling change.
4. Open Components and choose `Washing plants`: the page then opens on it during the demo (the Deposit
   page shows internal values). The choice stays after `Reset to defaults`.
5. Open Test bench and Lot trace once.

Compare policies on 90 days, not on 30: a 30-day run still lives on the good ore of the opening stock.

**The script**

| Time | Click | Say |
|---|---|---|
| 0:00 | Chain page, day slider on 13 | "From three mines to the acid plants at Jorf Lasfar. Every line is rock moving today; its colour is CaO/P₂O₅. Cs, the sulfuric acid per tonne of P₂O₅, is decided days earlier by the rock we choose. This week Client A is at 3.070, under its ceiling, at $478 /t P₂O₅, nothing missing. The data are synthetic and the costs assumed." |
| 0:45 | Components, Washing plants, `Run` under Try it alone | "Every stage is an agent with its own parameters and sources. Each one runs alone, and the balance of tonnes and elements must close." |
| 1:30 | Client order | "Client A asks for 3.060. The cheapest plan for the whole chain, acid included, costs $483.1 /t P₂O₅ and washes 25 % of the ore lightly. Why: 3.060 needs CaO/P₂O₅ of at most 1.563, and without washing the best we can do is 3.134." |
| 2:15 | Point at the Counter-offer card | "If Client A accepts 3.110, the whole chain saves $3.2 /t P₂O₅, about $16.4M a year, to be shared. The client's plants use 102 kt more acid a year, about $11.4M, which the client pays. It is a proposal: it never runs until the client accepts." |
| 2:45 | `Weak` under Plant response | "If the plants follow the rock less than we measured, 3.060 cannot be delivered: the page says so and proposes 3.110 instead. One measurement of the plant response would settle it." |
| 3:15 | `Measured` again, then `Client accepts: run it` | "Accepted: the Chain page now runs with ceilings of 3.110 for Client A and 3.120 for the others." |
| 3:45 | Sidebar `Reset to defaults` | "Back to the reference run. The MEA washing plant stopped on day 14 for 7 days." |
| 4:00 | Day slider on 13, then on 15 | "Before the stop, Daoui runs at 100 %, the Beni Amir plant at 46 %, Sidi Chennane mines 27.6 kt/day and rail carries 5.8 kt/day. On day 14 the MEA plant stops and the planner replans the same day: the Beni Amir plant goes to 100 %, Sidi Chennane to 52.1 kt/day, rail to 7.6 kt/day. Client A stays under its ceiling every week, nothing is missing." |
| 4:30 | Test bench, row Normal operation | "The same disturbances under four policies. Today's fixed recipe looks cheapest at $486, but it is above the ceiling in 24 of 24 weekly checks. The coordinator with margin costs $491 and is above in 0 of 24. A cheap policy that breaks the ceiling is not better." |
| 5:00 | Lot trace (optional) | "Any batch can be followed back to the mines, lot by lot." |

If a run fails or takes too long, stay on Client order and Test bench: they compute nothing live.

## What is assumed, and the limits

- The runs are synthetic, but the model is not: 18 of the 83 parameters come from OCP files or were
  measured on OCP data. They are marked `confidential` in `twin/data/parameters.csv`; the Parameters
  and Components pages show their values, and the Chain, Client order, Cs model and Test bench
  pages show the ceilings. Do not show these pages outside the project without authorization. The synthetic data
  export leaves those values out of `parameters.csv` only, and its README asks not to share the files
  outside the project without authorization.
- Costs are assumptions: rock, washing, transport and holding costs are placeholders, and the acid price is
  a public import price. Read differences between plans, not the absolute dollars.
- 32 of the 83 parameters are labelled `Assumed`; the Parameters page lists them.
- The alert compares measured and predicted Cs; with noisy measurements it sometimes fires without a real
  change.
- A new run takes 25 to 75 s (a coordinator plans every few days). The last 8 runs are kept in memory.
- Do not edit files in `webapp/` during a demo: Streamlit reloads the code and the saved runs are lost.
- Simplifications decided for the proof of concept: flat demand, 7 elements, a fixed one-day pipeline lead,
  no mine ramp limit, a fixed-text investigator, Streamlit instead of a web application.
