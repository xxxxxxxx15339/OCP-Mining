# The twin that learns: design

Second phase of the mine-to-chemistry twin. It extends `2026-12-17-mine-to-chemistry-twin-design.md`
and replaces its section 4 ("no learning"). Internal document: it holds OCP figures.

## 1. What the user asked for

- "We intend to make our models online, I mean they learn from entering data, Reinforcement learning."
- "I want for each Component to record its history."
- "We have 2 sources of data, PI sensors and Données LIMS that records quality, but LIMS only does
  échantillonnage today but sends the result tomorrow."
- "For mines add Daoui."
- "I want the model of Cs to be forward and backward, and include a section that simulates Cs from the
  chemical elements, and simulate the possible profiles and the best one from a demanded Cs."

It stays a proof of concept on synthetic data. A visible platform matters more than accuracy.

## 2. Goals, non-goals, anti-goals

Goals: the five points above, visible on the platform and reproducible (same seed, same result).

Non-goals: connection to the real PI or LIMS; learning on real OCP data; deep networks; new packages.

Anti-goals: a learned strategy executed although it does worse than the coordinator; a plan above a
client's ceiling executed; a planner that sees chemistry nobody has measured yet; learned values that
cannot be explained or undone.

## 3. Approaches considered for reinforcement learning

| | What RL decides | Trade-off |
|---|---|---|
| **A (chosen by the user)** | The weekly strategy: Cs margin, stock level, value of rich ore kept. The optimizer still sets the tonnes | Every limit stays guaranteed; small action space; trains on a laptop |
| B | Daily modes of each component | More freedom, many more runs to train, hard to explain |
| C | The tonnes themselves | Loses the optimizer's guarantees on capacity, balance and ceiling |

Both team architectures agree with A: RL chooses modes and priorities, exact quantities come from the
solver, invalid actions are masked, training happens only in the twin.

## 4. Daoui mine

- New mine, key `DA`, shown as "Daoui" (the plant keeps the name Daoui). Last in `MINES`.
- One arc: `("DA", "Daoui")`. No link limit of its own; the Daoui plant's capacity limits it.
- Capacity 2 Mt/y, **Assumed**, taken from Sidi Chennane (19 becomes 17), so Khouribga stays at 34.5.
- Raw stock 125 kt, **Published** (prospectus 2025); Sidi Chennane goes from 725 to 600 kt, **Published**.
- Ore mix equal to Sidi Chennane's, **Assumed**.
- The prospectus calls the mine "in depletion": new scenario `daoui_ends`, "The Daoui mine runs out of ore"
  (20 days of ore left, nothing new opened). In the other scenarios the mine behaves like the others.
- Consequence to keep: the yearly reference costs do not move (same total ore, mix and costs).

## 5. PI and LIMS

Corrected by the user on 2026-12-17: "PI gives real-time data of tonnage"; "LIMS: today's results are
yesterday's échantillonnage."

| Source | What | Sampled | Known |
|---|---|---|---|
| PI (sensors) | tonnes, flows, levels, stops, arrivals | continuously | at once |
| LIMS (laboratory) | chemistry of every ore lot, plant product and shipped batch; weekly Cs at the client's plant | day d | day d + 1, in time for that day's plan |

So the plan of day d uses the stock levels of that moment (PI) and the samples taken up to d - 1 (LIMS).
What nobody knows on day d is the quality of the rock mined, washed and shipped that same day: the twin
shows an **estimate**, and the next day's result confirms or corrects it. Each sample keeps the estimate
made the day before, so the platform can show both. The same estimate is used for planning when a result
is late (delay of 2 days or more): ore from the last known results of that mine and family (or the learned
ore state), product from the estimated feed and the believed washing gains, batches from their parts.
The physical world, the mass balance and the reported costs and Cs always use the truth.

- `sensing.lims_delay` = 1 day, **Provided** (OCP). `sensing.lims_error` = 1, **Assumed**: multiplies a
  relative error per element (P2O5 0.3 %, CaO 0.3 %, MgO, SO4, SiO2, CO2 2 %, Cd 5 %).
- PI readings are taken as exact (**Assumed**; my call, keeps the planner simple).
- Starting stocks are already analysed.
- With delay 0 and error 0 every run is identical to a planner that sees everything: the regression test.
- With the normal one-day delay, planning loses little: the lab error, and the weekly Cs one day later. A
  delay of 2 or 3 days (a slider) shows what late results cost.
- Sampling points (ore after screening, plant outlet, before shipping) are **Assumed**: open question to OCP.

## 6. History

- A local SQLite file, `twin/saved/history.db` (git-ignored). Each run simulated on the platform is saved.
- One long table: run, component, source (`PI`, `LIMS`, `decision`, `event`, `learned`), tag, site,
  value, unit, day (sampled), day_known, text. A second table lists the runs, a third the versions of
  learned values.
- The last 30 runs are kept; versions are never deleted automatically.
- Every component's page gets a History tab: choose the tag, see the curve, the events and the decisions.
  A "What was known on day" switch hides what had not arrived yet.

## 7. Online learning

Small Bayesian updates, each with a value and an uncertainty. Every day the planner's parameters are
replaced by the current beliefs.

| Learned | From | Model | Used for |
|---|---|---|---|
| Ore chemistry per mine (5 elements) | LIMS, ore | Kalman filter on log(result ÷ base) with the measured drift and noise | estimate of ore not analysed yet |
| Washing gain per plant and route | LIMS, feed and product | Normal update of a factor on the table's gain | estimate of product, planner's washing table |
| Rail delay (1, 2, 3 days) | PI, arrivals | Counts (Dirichlet) | arrival days in the plan |
| Cs response (level, φ) | LIMS, weekly Cs | Bayesian line, persistent noise | ceiling row of the plan |

**Why a Kalman filter for quality.** Tested on the 1,090 real slurry analyses of 2021 to 2023 (settings chosen
on 2021 and 2022, error measured on 2023, one result ahead; P2O5, CaO, SO4). Error against "same as the last
result": Kalman filter -18 %, Gaussian process -18 %, online regression -17 %, average of the last 7 -16 %,
boosted trees -6 %. The Kalman filter is the simplest of the best, updates with one result and gives its
uncertainty.

- The alert stays. With learning on, an alert widens the uncertainty of the Cs level (it then learns
  faster) instead of moving the level by itself.
- Guardrails: learned values stay inside the minimum and maximum of the parameter file. The gain factor
  stays in [0.3, 1.2].
- **Versions.** The values learned in a run can be saved as a numbered version. Runs start from the
  parameter file or from the version the user picks: this is how to go back. Nothing becomes the
  starting point without a click.
- Learning is off by default in the engine (existing tests) and on by default on the platform.

## 8. Reinforcement learning

- **Step:** one calendar week. **Action:** margin ∈ {0.004, 0.007, 0.010, 0.015} t/t; stock level ∈
  {0.85, 1.00, 1.15} × the starting level for head tanks and Jorf; value of rich ore (THT, HTN-HTM) left
  in the ground ∈ {0, 4, 8} $/t. Today's coordinator is (0.010, 1.00, 0): one of the choices.
- **State:** only known data: Jorf days held, head tanks, rich ore left, tightness of the ceiling, last
  measured Cs against the ceiling, stops running, uncertainty of the predicted Cs.
- **Masks:** no margin below 0.010 for 14 days after an alert or when the uncertainty of the Cs level
  exceeds 0.010; no stock level above 1 when a stock is over 90 % full.
- **Reward per week:** minus the total cost per tonne of P2O5 in acid, minus 20 $/t for each client-week
  above its ceiling, minus the missing tonnes at their planner cost; measured as a difference with
  today's coordinator on the same seed, which removes most of the noise. Stock left at the end is valued.
- **Method:** fitted Q-iteration, linear in the state, additive over the three parts of the action.
  NumPy only. Rounds of runs: first random, then 30 % exploration.
- **Speed:** training plans use shorter buckets (2, 2, 3, 7, 7 days): 0.3 s instead of 1 s each.
- **Trial:** full plans, every scenario, seeds never used in training. **Promoted only if** the mean cost
  is lower, with no more client-weeks above the ceiling and no more missing tonnes than the coordinator
  with margin. Otherwise the policy is not offered, and the trial's result is shown as it is.

**Washing trials (Thompson sampling), approved by the user on 2026-12-17.** A washing gain is learned only for
the routes in use. Once a week the planner draws each gain from what it believes, instead of taking the mean:
uncertain routes get tried, well-known ones hardly change. The plan is used only if it also keeps every
ceiling and every tonne with the mean beliefs. LIMS gives the answer the next day. It has its own trial and
its own verdict.

**Best fit per model, agreed with the user.** RL for the models that decide over time: rich ore to keep
(mines), stock level (stocks), margin (coordinator) by fitted Q-iteration; washing routes by Thompson
sampling. Blending and corridors stay with the optimizer, which guarantees the ceiling. Predictions are
learned by the updates of section 7, not by RL. MAPPO, named in the team's documents, needs far more runs than
this laptop can simulate: kept for later.

## 9. Cs model, forward and backward

A page "Cs model" with two tabs, and one `CsModel` used by both (and by the learned values when a version
is in use).

**Forward: elements → Cs.** Inputs: P2O5, CaO, MgO, SO4 (SiO2, CO2 and Cd are shown but do not enter
OCP's formula, and the page says so). Output: OCP's formula, the predicted Cs at the plant with its 90 %
range, the sulfur view, what each element contributes, and how much Cs moves when one element changes.
Second part: simulate many rocks around this one and show the spread of Cs.

**Backward: demanded Cs → profiles.** The user gives a Cs. Two readings: "at most" (default: the client's
Cs is a ceiling) and "close to" (± tolerance, as in the team's inverse report). The page simulates rock
profiles the chain can really make: linear programs over the yearly chain in random directions and at each
element's extremes, then mixtures of them. It shows the cloud of profiles coloured by cost, the range of
each element, and three picks: **best = lowest total cost, acid included**; lowest Cs; closest to today's
rock. For the chosen one: the recipe (mine, family, washing route) and a button that runs it in the chain.
If the Cs cannot be reached, the page gives the lowest reachable one instead of an empty chart.

This builds on the team's inverse work (same set "profiles whose Cs is the demanded one"), with the whole
chain's capacities instead of a list of routes, and cost first instead of second.

## 10. Order and milestones

1. Daoui mine and Cs model page. 2. PI, LIMS and history. 3. Online learning and versions.
4. Reinforcement learning and its trial. 5. New bench, README, demo, both PDFs.
The open platform stays on the last milestone that passed its tests and its review.

## 11. Open questions

- For OCP: Daoui mine's capacity and ore mix; where LIMS samples are taken.
- For the user: the "exactly 3.00" check in `tests/twin/test_rolling.py`. Nobody edits it without a yes.

## 12. Limits to say out loud

The learners know the form of the noise that the twin uses, so they learn better here than on real data.
The trial is run in the same twin that trained the strategy: it proves the method, not a gain at OCP.
