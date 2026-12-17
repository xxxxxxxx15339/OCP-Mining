# Mine-to-Chemistry twin: proof of concept

**An internal document.** This file and the platform contain values that come from OCP files. Pages that
show internal values: Parameters and Components (the parameters), and Chain, Client requests, Cs model,
Configure the chain and Test bench (the Cs limits). The synthetic data export leaves internal values out of `parameters.csv` only. Before
sharing the repository: `twin/data/families.csv` and `twin/data/washing.csv` also come from a provided
workbook, and these values are in every commit of the history, so a cleaned last version is not enough.

A simulated digital twin of a phosphate chain: four mines of Khouribga, crushing and screening, raw stocks,
three washing plants, dryers, head tanks, the slurry pipeline and the rail line, and the clients at
Jorf Lasfar. Every day it moves lots of rock through the chain, keeps their chemistry and their history,
and computes Cs, the sulfuric acid the clients' plants need per tonne of P₂O₅. A planner chooses each
day's orders to minimise the total cost, sulfuric acid included, under each client's own Cs limit. Each client
is one entity: it sends requests, gets an answer, and keeps its history.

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
| Chain | The run of the sidebar: indicators and the map of the chain. Click a part for its day, history and statistics; a request's recipe can be drawn from mine to client |
| Components | One agent: what it does now, its parameters (sliders) and a run on its own |
| Client requests | One client: its history, its request, our answer (yes, no, counter-offer), then its decision. Clients are added, renamed and removed here |
| Cs model | For one client, both directions: a rock's elements to its Cs; a demanded Cs to the possible rocks, with the cheapest one |
| Configure the chain | Loading points, washing lines, tanks and clients. Saved in `twin/saved/layout.json` |
| Test bench | The saved results of every scenario under every policy. Opens at once, computes nothing |
| Lot trace | One batch shipped to a client, followed back to the mines |
| Parameters | Every number, its source and label, the changes in force, and the run's synthetic data |

## Client requests: the rules

- A request: a client, a quantity (t of P₂O₅ in the rock), a period, a maximum Cs, and optional limits on each
  of the 7 elements. It replaces the client's usual consumption during its period.
- The answer is worked out in this order: the rocks that keep the limits, those the whole chain can deliver
  while it serves the other clients, then the lowest total cost, acid included (`twin/desk.py`).
- A counter-offer is made when a higher Cs costs less in all. Its Cs is the cheapest one, not a fixed step.
- An accepted request is reserved before the next one is checked. The two coordinators deliver it; Fixed recipe
  and Local rules only know the usual needs.
- A plan stays 0.010 under the Cs accepted. If a stop makes a delivery impossible, the run delivers less and
  says so: it never goes above the Cs or the composition accepted.
- The usual gap of a client (measured minus predicted Cs, over 26 weeks) is counted when its rock is chosen.
- Requests, answers and decisions are kept in `twin/saved/history.db`.

The map draws the pipe as one mix. The calculation still gives each client its own recipe, in batches one after
the other. If the real pipe mixes the batches, this must change: a question for OCP.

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
.venv/bin/python -m twin.bench --repeats 3 --days 90            # all 12 scenarios x 4 policies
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
their value or source, in `parameters.csv` only: the weekly limits, the predicted Cs and the correction
events still reveal internal values, so the files are for internal use and must not leave the project
without authorization. The Parameters page offers the same files as a zip for the run of the sidebar.

## Five-minute demo

**Before the audience arrives** (a first run takes 25 to 75 s; the last 8 runs stay in memory): open Chain
(MEA plant stopped 7 days, Coordinator with margin, 30 days), then Client requests, Cs model and Test bench once.

| Click | Say |
|---|---|
| Chain, day 13, then 15 | "From the loading points to twelve clients. The MEA washing plant stops on day 14: the chain is planned again the same day, Beni Amir takes over, no client is above its limit and nothing is missing." |
| Click a mine, a washing plant, the pipe, a client | "Every part has its quality, its washing steps, its meters and its history." |
| Client requests, AB, Cs 3.110 | "Yes: the rock, the recipe and the cost." |
| Client requests, JFC 1, Cs 3.060 | "A counter-offer. 3.060 is possible, but up to 3.074 the rock costs $3.3 /t less and the acid $1.6 /t more: $1.8 /t to share." |
| Client requests, E, Cs 3.110, Cd at most 4 | "No: cadmium blocks it. At 7.4 ppm we can deliver." |
| Accept the counter-offer, then Show it on the chain map | "Its rock is reserved, and this is its way from mine to client." |
| Test bench | "The same disturbances under four policies." |

These numbers are for day 15, a delivery of 4 weeks from day 21, the usual quantity, P₂O₅ at least 30.2 %, seed 0,
before any other request is accepted.

## What is assumed, and the limits

- The runs are synthetic, but the model is not: 17 of the 80 parameters come from OCP files or were
  measured on OCP data. They are marked `confidential` in `twin/data/parameters.csv`; the Parameters
  and Components pages show their values, and the Chain, Client requests, Cs model, Configure the chain
  and Test bench pages show the Cs limits. Do not show these pages outside the project without authorization. The synthetic data
  export leaves those values out of `parameters.csv` only, and its README asks not to share the files
  outside the project without authorization.
- Costs are assumptions: rock, washing, transport and holding costs are placeholders, and the acid price is
  a public import price. Read differences between plans, not the absolute dollars.
- 30 of the 80 parameters are labelled `Assumed`; the Parameters page lists them.
- The alert compares measured and predicted Cs; with noisy measurements it sometimes fires without a real
  change.
- A new run takes 25 to 75 s (a coordinator plans every few days). The last 8 runs are kept in memory.
- Do not edit files in `webapp/` during a demo: Streamlit reloads the code and the saved runs are lost.
- Simplifications decided for the proof of concept: flat demand, 7 elements, a fixed one-day pipeline lead,
  no mine ramp limit, a fixed-text investigator, Streamlit instead of a web application.
