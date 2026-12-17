# Mine-to-Chemistry twin: implementation plan

**Status:** proof of concept being built on the local branch `twin-poc`, see `docs/superpowers/plans/2026-12-17-twin-proof-of-concept.md`.
**Date:** 17 December 2026.
**Internal document.** It contains figures derived from OCP data. Do not publish it.

**Contents:** [1 One page](#1-the-plan-in-one-page) · [2 Why](#2-why-and-what-success-looks-like) · [3 Constraints](#3-constraints) · [4 Approaches](#4-approaches-considered) · [5 The chain](#5-the-chain-we-simulate) · [6 Planning rule](#6-the-planning-rule) · [7 Shared objects](#7-what-travels-between-stages) · [8 Agents and parameters](#8-the-agents-and-their-parameters) · [9 Parameter file](#9-the-parameter-file) · [10 Platform](#10-the-platform) · [11 Test bench](#11-the-test-bench) · [12 Acceptance tests](#12-acceptance-tests) · [13 Code](#13-code-layout-and-tools) · [14 Order of work](#14-order-of-work) · [15 Demo](#15-the-demo) · [16 Who decided what](#16-who-decided-what) · [17 Open questions](#17-open-questions) · [18 Sources](#18-sources) · [Appendices](#appendix-a-ore-families-and-washing-table)

| Word | Meaning here |
|---|---|
| Cs | Tonnes of sulfuric acid (H₂SO₄) used per tonne of P₂O₅ produced as phosphoric acid. About 3.1 to 3.2. |
| Client | A phosphoric acid plant at Jorf Lasfar. |
| Ceiling | The highest Cs a client accepts. |
| Rock side | Mining, washing, drying, transport and stock costs together. |
| LS / LF | The two washing intensities in the team's table. Read here as light wash (simple washing) and full wash (washing + flotation). To be confirmed. |
| BPL | Grade unit. BPL = P₂O₅ × 2.1852. |
| Lot | A traceable quantity of material with its own chemistry and history. |

---

## 1. The plan in one page

We build a web platform on which OCP's Khouribga to Jorf Lasfar chain runs day by day, from the mine to the phosphoric acid plant. Every stage is a component that can be opened, changed and tested alone. A client order goes in (tonnes, and a maximum Cs). The cheapest complete plan comes out, with its reasons, and the twin keeps running it while things go wrong.

```
      ◀━━━━━━━━━━━━━━  targets go up: "this is the rock I need"  ━━━━━━━━━━━━━━

 ┌────────┐  ┌──────────┐  ┌──────────┐  ┌───────┐  ┌─────────┐  ┌────────┐  ┌────────────┐  ┌───────────┐
 │Deposit │─▶│Extraction│─▶│Crushing, │─▶│ Raw   │─▶│ Washing │─▶│Blending│─▶│Pipeline, or│─▶│Acid plants│
 │        │  │          │  │screening │  │ stock │  │ plants  │  │ tanks  │  │dry and rail│  │   (Cs)    │
 └────────┘  └──────────┘  └──────────┘  └───────┘  └─────────┘  └────────┘  └────────────┘  └───────────┘

      ━━━━━━━━  lots go down: tonnes, chemistry, cost, uncertainty  ━━━━━━━━━━▶

          every stage sends offers to, and takes orders from, the coordinator
 ┌─────────────────────────────────────────────────────────────────────────────────────────────┐
 │ COORDINATOR  lowest total cost, sulfuric acid included, with each client's Cs ≤ its ceiling │
 └─────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Question | Answer |
|---|---|
| Which architecture? | Mine-to-Chemistry's structure with Alae's simplifications, and no trained agents in version 1. |
| What is an agent? | A stage's model, its limits, one simple rule of its own, and a page on the platform. |
| Who decides? | The coordinator, an exact optimiser. |
| What does it minimise? | Total cost, with sulfuric acid counted in it. |
| What is the client's Cs? | A ceiling. Below it, Cs may rise whenever the total cost falls. |
| And above the ceiling? | Never planned. Shown as a counter-offer that the client can accept. |
| Which Cs model chooses the rock? | OCP's formula, scaled by how strongly the real plants responded in 2021–2023. |
| What happens to the team's fitted equation? | It gives a second opinion and raises the alert when reality drifts. |

**What already checks out.** The default values were tested with throwaway scripts outside the repository. Those scripts are not part of the product.

| Check | With the plan's defaults | Real or published value |
|---|---|---|
| Ore needed per year by a fixed recipe | 23.3 Mt | 22.8 Mt extracted at Khouribga in 2023 |
| Product ÷ ore | 0.963 | 0.964 (2022–2024) |
| Cs with that recipe | 3.139 | 3.147 (2023), 3.155 (2022–2023) |
| Acid output of the eight clients, 2022 and 2023 | 4,975 and 5,099 kt | 4,973 and 5,098 kt |
| Published Ben Guerir blending case (TBT) | 37.61% / 62.39% | 37.61% / 62.39% |
| Variation of slurry P₂O₅ over time (standard deviation) | 2.4% | 2.7% |

The first three rows depend on an assumed ore mix. It is tied only to the published average grade.

**A finding that changes the project.** Over 36 real months, the plants' Cs moved about **0.42 times** as much as OCP's formula predicts (90% range 0.26 to 0.54, positive for all eight clients). Taking the formula literally would overstate every saving by more than two. This one number drives most conclusions, so it is a visible switch on the platform.

---

## 2. Why, and what success looks like

The acid plants at Jorf use about 16 Mt of sulfuric acid a year. A change of 0.01 in Cs is about 51,000 t of acid a year. The rock decides part of that, and the rock is decided earlier: at the mine, in the washing plant and in the blending tanks. OCP already optimises its supply chain (Becker et al., 2022, cited in `Codex (1).md`). What we add is the acid used downstream, counted inside the upstream decision.

It matters more now. Sulfur cost OCP $113/t in 2024. In December 2026 it trades around $560/t.

**Goals**

1. Run the whole chain day by day, with every mass balance closed.
2. Answer a client order in seconds: cheapest plan, reasons, rejected alternatives, counter-offer.
3. Let anyone open, change and test each component alone.
4. Compare ways of deciding on exactly the same disturbances.
5. Show where every parameter comes from.

**Not in version 1:** trained agents; a live link to OCP systems; pipeline hydraulics; 3D geology; the Gantour to Safi axis; fertiliser plants and shipping; an LLM that decides anything.

**It would be a failure, even if it runs, if:**

- assumed numbers are presented as OCP facts or as savings;
- nobody can see why a plan was chosen;
- a plan above a client's ceiling is executed without that client's agreement;
- the live demo depends on something slow or unpredictable;
- client-level OCP data leaks.

---

## 3. Constraints

- **Data.** OCP's files cover slurry and train chemistry, Cs, tonnages and yields. They contain no measurement of mines, stocks, washing performance or costs. Those use published values, or assumptions labelled as such.
- **Confidentiality.** The yearly total of the eight anonymised clients matches public figures to within 0.04%, so the anonymisation is weak. Client-level values stay out of documents, screenshots and the public mode. This document uses a made-up client with 40% of the demand.
- **2024.** The team has already seen the 2024 results, so they cannot serve as a blind test. The 2024 tonnages in the workbook are also 9.5% below the published figure. Calibration uses 2021–2023 only.
- **Existing code.** The day 1 to day 5 modules are frozen by checksums. New code goes in its own package and only imports `simulator.py`.
- **Tools.** Python 3.14 with the versions already pinned in `requirements.txt`. SciPy includes the HiGHS optimiser, so no extra solver is needed.
- **Demo.** Everything runs on one laptop, without internet.

---

## 4. Approaches considered

| | A. Alae's design as written | B. Mine-to-Chemistry as written | **C. B's structure, A's simplifications, no learning** |
|---|---|---|---|
| How it decides | Each agent learns its own policy; no chief | A coordinator plus local and global learning | An exact optimiser; agents are models with limits |
| Strength | Two-way flow, very readable agents | Strict contracts and balances | Realizable, exact, explainable |
| Weakness | Thousands of training runs on a synthetic chain; plans can break limits | The learning layers are most of the work | Agents look less "intelligent"; results depend on parameter quality |

**Chosen: C.** The request was for the most realizable option, with the choice left open. The agents keep one common interface, so a learned policy can replace any rule later and be compared with the optimiser. Both documents ask for that comparison.

**What each document contributes**

| Source | What we keep |
|---|---|
| Mine-to-Chemistry PDF | Typed lots, ledger, daily loop, offers, coordinator, fidelity levels, "aggregate or unit models, never both" |
| Alae's PDF | Targets up and predictions down, stock as layers, one washing agent that includes grinding and flotation, investigator with human validation |
| Scientific debrief (14 agents) | Responsibilities, equations, common lot, labels for every parameter |
| Inverse optimiser (Mouad El Ansari) | One problem per free-sulfate class, independent check, naming the blocking limits |
| Extraction plan | Keeping future orders possible, with its worked example as a test |
| PHOS-STOCK | Stock with chemical memory, reclaim choices |
| Catalogue | Scenario list, value of each missing measurement |

In the PDF's own milestones this plan covers M0, M1, M2 and M4. M3 (trained agents) is postponed. Fidelity is "literature-informed ranges" (L2) for most stages, and "locally calibrated" (L3) for Cs, demand and ore variability.

---

## 5. The chain we simulate

### 5.1 Sites and links

```
 MINES                 RAW STOCK        WASHING PLANTS            TANKS                        JORF LASFAR
                                                                                             ┌▶ acid plants
 Sidi Chennane ──┬──▶ [ 725 kt ] ──┬──▶ Daoui       6.7 Mt/y ──┐                             │  (8 clients)
   19.0 Mt/y     │                 │                           │   head        pipeline      │
                 │                 └──▶ Beni Amir  12.0 Mt/y ──┼─▶ 4 tanks ══ 26.5 hours ══▶ 8 tanks
 Beni Amir ──────┼──▶ [ 900 kt ] ─────▶ Beni Amir              │                             │
    5.5 Mt/y     │                                             │                             └▶ drying ─▶ ships
 MEA ────────────┼──▶ [ 690 kt ] ─────▶ MEA        11.3 Mt/y ──┘
   10.0 Mt/y     │
                 └──▶ drying 16.9 Mt/y ──▶ rail ──▶ Casablanca (export), or Jorf as a backup
```

- OCP's picture (`WhatsApp Image…jpeg`) shows four mine-to-plant arrows without naming them. Beni Amir → Beni Amir plant and Sidi Chennane → Beni Amir plant are stated in OCP's 2015 report. MEA → MEA plant is self-evident. **Sidi Chennane → Daoui plant is inferred**, from the 11 Mt/y conveyor link and the Daoui mine being nearly exhausted.
- The MEA plant can only be fed by the MEA mine, so losing either one has almost the same effect.
- Washed rock normally goes to the tanks. It can also drain, be dried and leave by rail.
- The three train clients in the data are not the same as the eight slurry clients, and they have no tonnage. They are probably supplied from another mining site. We use their delays as a proxy for rail, and do not connect them to this chain.

### 5.2 Where the debrief's 14 responsibilities live

| Debrief | In the twin | Version 1 |
|---|---|---|
| 1 Deposit | Deposit | yes |
| 2 Extraction | Extraction | yes |
| 3 Crushing, 4 Screening | Crushing and screening | yes, mass loss only; sizing curves later |
| 5 Raw stock | Raw stock | yes |
| 6 Washing, 7 Desliming, 8 Grinding, 9 Flotation | Washing plants | one table for the whole plant; "look inside" models later |
| 10 Drying, calcination | Drying | yes; calcination available but off |
| 11 Blending | Blending tanks + coordinator | yes |
| 12 Slurry and transport | Pipeline and rail | yes |
| 13 CS evaluator | Client and Cs | yes |
| 14 Global coordinator | Coordinator | yes |
| (Alae) Investigator | Investigator | optional, last |

### 5.3 One simulated day

```
for each day:
    read what changed (outage, price, order, hidden effect)
    if it is planning day, or something changed:
        collect every stage's offer
        make the plan (depends on the policy being tested)
        recheck the plan with separate code; stop if any limit is broken
    carry out the plan, downstream first:
        acid plants ─▶ pipeline and rail ─▶ tanks ─▶ dryers ─▶ washing plants ─▶ raw stock ─▶ mines
    close every balance; stop the run if one does not close
    update the indicators
```

- Going downstream first means nothing is used on the day it is made.
- If a stage has less material than planned, it does what it can and logs the gap.
- Planning happens every 2 days (a weekly plan cannot correct the week it is in), and immediately after an outage, a price change, a new order, or a weekly Cs above its ceiling.
- The simulated world and the planner have **separate copies of the parameters**. A scenario can change the world without telling the planner. That is how we test whether the twin notices.
- Cs is computed once per client and week, on the week's average rock. The daily value on screen is indicative.
- Every run starts from the fixed recipe's normal state: same products in the stocks, the tanks and the pipeline.

### 5.4 Targets go up, predictions come down

Example: the current OCP target, 3.08.

1. **Client:** "Cs at most 3.08" becomes a rock zone: **CaO/P₂O₅ ≤ 1.589**, P₂O₅ ≥ 30.2%, MgO < 0.6%.
2. **Transport:** it must leave one to two days earlier, as slurry at 60% solids or dried to 2% water.
3. **Blending and washing:** which ore can serve this order?

| CaO/P₂O₅ | As mined | Light wash | Full wash |
|---|---|---|---|
| THT | 1.521 ✓ | 1.499 ✓ | 1.485 ✓ |
| HTN-HTM | 1.579 ✓ | 1.532 ✓ | 1.502 ✓ |
| MT | 1.639 in a blend | 1.571 ✓ | 1.517 ✓ |
| BTR | 1.675 in a blend | 1.578 ✓ | 1.530 ✓ |
| BT | 1.745 in a blend | 1.620 in a blend | 1.544 ✓ |
| TBT | 1.821 in a blend | 1.658 in a blend | 1.549 ✓ |

4. **Stock and extraction:** which piles hold it, and what must be mined.
5. On the way down, each stage announces the chemistry it will deliver and its uncertainty. The client agent turns that into a predicted Cs.

The conversion in step 1, for a ceiling `τ`:

```
T         = 3.141 + (τ − 3.155) / φ                           the ceiling on OCP's formula scale
CaO/P₂O₅ ≤ [ η·T − B·S/(k·d) + B·(SO₄/P₂O₅) ] / A             symbols in section 8.9; SO₄/P₂O₅ = 0.0625 here
```

This upward pass explains the need on the map. The coordinator makes the actual decision, because it sees all stages at once.

---

## 6. The planning rule

### 6.1 In words (decided by the requester)

1. Minimise **total cost**: mining + washing + drying + transport + stock + **sulfuric acid**.
2. The client's Cs is a **ceiling**. Cs is not pushed lower for its own sake: it may rise towards the ceiling whenever that makes the total cheaper.
3. A plan above the ceiling is never chosen. It is shown as a **counter-offer**, with what it saves and what it costs the client.

The acid price replaces the arbitrary weight λ in the debrief's formula. If acid is expensive, low Cs pays for itself.

### 6.2 What it gives with the default parameters

Yearly steady state, acid at $112/t, the same ceiling for all Jorf clients. Costs are per tonne of P₂O₅ in acid and include the exported rock. **The mining and washing costs are placeholders: use these figures to test the code, never as savings.**

| Ceiling | Plan's Cs | Rock side | Acid | **Total** | Ore washed light / full | Counter-offer |
|---|---|---|---|---|---|---|
| none | 3.126 | 129.2 | 350.1 | **479.3** | 0% / 0% | |
| 3.12 | 3.120 | 130.1 | 349.4 | **479.5** | 4% / 0% | none (would save 0.2, below the display threshold) |
| 3.08 | 3.080 | 141.1 | 345.0 | **486.0** | 49% / 0% | 3.126, saves 6.7 |
| 3.06 | 3.060 | 151.8 | 342.7 | **494.5** | 72% / 5% | 3.110, saves 14.0 |
| 3.04 | 3.040 | 170.7 | 340.5 | **511.2** | 48% / 37% | 3.090, saves 27.5 |
| 3.02 | not reachable (lowest: 3.022) | | | | | 3.070, at 489.5 |

How the picture changes:

| | Cheapest Cs | Can all three OCP targets (3.12, 3.08, 3.06) be met? |
|---|---|---|
| Acid at $210/t | 3.113 | yes |
| Acid at $360/t | 3.085 (40% of ore washed) | yes, and 3.06 costs only 3.6 more than the cheapest plan |
| OCP's formula taken literally (φ = 1) | 3.034 | yes, all three for free |
| Weak response (φ = 0.25) | 3.141 | 3.06 is **not reachable** (lowest: 3.076) |

### 6.3 The optimisation problem

One mixed-integer linear program. These equations were checked on a small multi-day chain with stocks, transport delay and outages.

**Time.** 28 days ahead: 7 single days, then 3 weeks. Bucket `b` lasts `L_b` days. Delivery weeks `w` = days 1–7, then each week.

**Clients in one problem.** The client being looked at, all other Jorf clients together, and export.

**Unknowns** (dry tonnes per bucket)

| Symbol | Meaning |
|---|---|
| `x[m,f,b]` | ore of family `f` mined at mine `m` |
| `u[a,f,r,b]` | ore sent on link `a` (mine → plant) and treated by route `r` (bypass, LS, LF) |
| `d[m,f,b]` | ore sent straight to the dryers |
| `s[k,c,j,g,b]` | product class `k` shipped by corridor `c` to client `j`, in free-sulfate class `g` |
| `I[…,b]`, `Q[k,b]` | raw stock and treated stock at the end of the bucket |
| `J[j,b]`, `short[j,b]` | P₂O₅ held at Jorf for client `j`, and P₂O₅ not delivered |
| `y[j,g,w]` | 0 or 1: the free-sulfate class of client `j`'s rock in week `w` |

A product class `k` is plant × family × route, or direct ore × mine × family. Its chemistry is fixed inside one plan and refreshed from the real stock at the next plan.

**Rules**

```
Raw stock       I[m,f,b] = I[m,f,b−1] + (1−loss)·x[m,f,b] − Σ u − d
Treated stock   Q[k,b]   = Q[k,b−1] + ρ_k·(ore fed to class k) − Σ s[k,…,b]          direct ore: ρ = 1
Arrivals        arr[b]   = (1 − lead/L_b)·s[b] + (lead/L_{b−1})·s[b−1]                 lead = 1 day
                           the first bucket adds what is already travelling
At Jorf         J[j,b]   = J[j,b−1] + Σ_k (P_k/100)·arr[k,j,b] − need[j,b] + short[j,b]
                           need = acid P₂O₅ ÷ η for a client; tonnes of rock for export (P_k/100 → 1)
Ore in reach    Σ_b x[m,f,b] ≤ ore in reach now + ore opened during the horizon
Capacities      mines, links, plants, dryers, pipeline, stocks, daily ramp
Ore mix         (1−t)·n[m,f]·Σ_f x ≤ x[m,f,b] ≤ (1+t)·n[m,f]·Σ_f x                     t = 0.5
Quality         Σ_k (30.2 − P_k)·s ≤ 0, and the same form for any other limit          per client and week
Sulfate class   Σ_k (MgO_k − ub_g)·s ≤ 0,  Σ_g y = 1,  Σ_k s ≤ M·y                    ub = 0.6, 0.8, none
Cs ceiling      Σ_k [ A·CaO_k − B·SO4_k + (H_g − η·C_j)·P_k ]·s ≤ 0                   per client and week
                           C_j = 3.141 + (ceiling_j − margin − 3.155)/φ
                           H_g = 0.102887, 0.112533, 0.122178 for the three classes
End             raw stock per mine, treated stock, and Jorf stock + tonnes travelling:
                           no lower than at the start. Each raw pile keeps at least half of its level
```

- `A`, `B`, `η` and `φ` are defined in section 8.9. `P_k`, `CaO_k`, `SO4_k` and `MgO_k` are the chemistry of class `k`, in % of dry mass. `H_g` is the free-sulfate term `B·S/(k·d)` of OCP's formula.
- When planning in mid-week, the tonnes already shipped that week stay in the quality and ceiling sums.
- **The tonnes still travelling at the end must be counted.** Without that, the plan rushes shipments just before the horizon ends. The first draft of these equations had this flaw.

**Minimise**

```
Σ  mining·x + treatment·u + drying + corridor·s + holding·stock
 + acid price × Σ { φ·[A·CaO_k − B·SO4_k + H_g·P_k] + η·(3.155 − φ·3.141)·P_k }/100 · s
 + 2,000 × short
```

**Size:** about 11,000 unknowns and 24 yes/no choices. Timed on this laptop with SciPy 1.18.1: under 1 second per plan. If one plan ever takes more than 5 seconds, merge the daily buckets in pairs.

### 6.4 Counter-offers

An unreachable ceiling does not make the problem fail. It appears as **missing tonnes** (`short > 0`). A plan with missing tonnes is never presented as meeting the order.

| Situation | What the twin does |
|---|---|
| Ceiling met, and no cheaper plan up to +0.05 | Shows the plan alone |
| Ceiling met, and a plan up to +0.05 saves at least $0.5/t P₂O₅ | Shows the plan, with the cheaper one next to it as a counter-offer |
| Ceiling not reachable, but reachable within +0.05 | Says so, names the blocking limits, shows the cheapest plan within +0.05 as a counter-offer |
| Not reachable even at +0.05 | Shows the lowest Cs that delivers every tonne, as a counter-offer |

- Every counter-offer shows who pays and who gains: the client's extra acid, and the rock side's saving.
- It runs only after someone clicks "client accepts". The ceiling of that order then changes from that day, and the ledger keeps the event.
- Until then, the twin runs the plan that respects the ceiling, even if tonnes are missing.
- In automatic tests, counter-offers are never accepted.

This also covers emergencies. When the pipeline stops, the answer can be "all tonnes by rail, at a Cs above your ceiling".

### 6.5 Explaining a plan

| Question | How it is answered |
|---|---|
| What limits this plan? | Fix the yes/no choices, solve again with `linprog`, read the value of each limit |
| Why is this ceiling unreachable? | Relax one group of limits at a time and report which ones would deliver the missing tonnes |
| What else was tried? | Four standard alternatives: no washing, lowest possible Cs, fixed recipe, cheapest rock ignoring acid |
| Is it safe if the plants respond differently? | Recompute the plan's Cs at φ = 0.25, 0.42 and 1 |

---

## 7. What travels between stages

Five objects, agreed before anyone codes. They let the four workstreams work in parallel.

**Lot**

```json
{
  "lot_id": "LAV-MEA-0021-03",
  "parents": [{"lot_id": "RAW-MEA-BT-0019", "dry_t": 8200}],
  "stage": "washing", "site": "MEA", "day_made": 21, "day_available": 22,
  "dry_t": 6743, "moisture": 0.18,
  "chem_pct_dry": {"P2O5": 31.1, "CaO": 50.1, "MgO": 0.91, "SO4": 1.79, "SiO2": 3.95, "CO2": 6.94},
  "chem_sd": {"P2O5": 0.4, "CaO": 0.3},
  "chem_ppm": {"Cd": 19.5},
  "p80_um": null,
  "history": ["mined BT", "light wash"],
  "cost_usd": 221400, "water_m3": 0, "electricity_kwh": 0, "fuel_l": 0,
  "labels": {"P2O5": "assumed", "gain": "provided"}
}
```

| Object | Content |
|---|---|
| **Offer** | stage, option, family or class, route, maximum tonnes per day, expected chemistry and spread, cost per tonne, water, energy, delay |
| **Order** | client, tonnes of P₂O₅ per period, Cs ceiling, other limits (minimum or maximum per element), start and end day |
| **Plan** | day made, reason, status (meets ceiling, counter-offer, cannot deliver), flows, Cs per client and week, cost split, limits reached, alternatives, counter-offer |
| **Event** | day, stage, type (moved, transformed, shipped, outage, alert, accepted), lots in, lots out, rejects, losses |

**Rules for every object**

- Tonnes are dry. Chemistry is % of dry mass. Water is separate: `wet = dry ÷ (1 − moisture)`.
- Mixing averages elements by dry mass. Ratios such as CaO/P₂O₅ are recomputed after mixing, never averaged.
- Dry feed = products + rejects + losses. The same holds for each element.
- A lot cannot be used twice, or before it is available.
- Cost is added at each stage. Water, electricity and fuel are added when a lot ships, because the published figures cover whole routes.

**One interface for all stages**

```python
offer(day)               # what I can supply, at what cost, with what chemistry
translate(target)        # what I need from the stage before me, or why I cannot
decide_alone(day)        # my own simple rule, used by the "local rules" policy
step(day, orders)        # carry out today's orders on real lots
state()                  # what my page shows
try_once(inputs)         # run me alone, from my page
```

---

## 8. The agents and their parameters

Labels: **Provided** (OCP or team files), **Measured** (computed from OCP data), **Published** (public source), **Science** (established equation), **Assumed** (placeholder to replace). A value computed from others carries the weakest label among them.

### 8.1 Deposit (*gisement*)

- **Role:** what is in the ground, and how it varies. It decides nothing.
- **Model:** six ore families with a range per element ([appendix A](#appendix-a-ore-families-and-washing-table)). The base chemistry is the middle of the range. Each mine offers a natural mix of families.
- **Variation:** each day, every mine's ore is multiplied by `exp(slow drift + 2.0 × fast noise)`. The drift is common to all mines and lasts months. The fast noise is independent per mine and per day. Elements are drawn together, with the correlations measured in the real slurry ([appendix C](#appendix-c-ore-variability)).

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Family chemistry | appendix A | min–max | Provided | `Classeur6 (1).xlsx` |
| Lowest P₂O₅ of TBT | 24.71% (54 BPL) | 22–26 | Published | Ben Guerir product specification |
| Natural mix, Sidi Chennane (THT, HTN-HTM, MT, BTR, BT, TBT) | 3, 11, 22, 24, 28, 12% | free | Assumed | the three mixes average 29.76% P₂O₅, against 29.75% published |
| Natural mix, Beni Amir | 1, 7, 18, 24, 33, 17% | free | Assumed | same |
| Natural mix, MEA | 5, 15, 26, 24, 22, 8% | free | Assumed | same |
| Ore within reach, per mine and family | 120 days at full capacity, at the natural mix | 20–365 | Assumed | |
| New ore opened | each day, capacity × natural mix, never above the starting level | 0–200% | Assumed | so a family runs down only if it is mined faster than its natural share |
| Size of the variation | ×1 | 0–2 | Measured | about 1,900 days of slurry analyses |

### 8.2 Extraction

- **Decides:** tonnes per mine, family and day.
- **Limits:** capacity, minimum rate, daily change, and how far the mix can be tilted towards the families we want.
- **Protecting future orders** (from the team's extraction plan): "Économique" serves known orders only. "Prévoyante" and "Protectrice" also keep selected, or all, possible future orders feasible with what is left. In the optimiser, each protected order adds one extra blend made from the remaining ore.
- **Own rule:** refill each raw pile to its starting level, at the natural mix.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Capacity, Khouribga total | 34.5 Mt/y | | Published | prospectus 2025 |
| Beni Amir | 5.5 Mt/y | 5–6 | Published | OCP report 2015 |
| MEA / Sidi Chennane | 10.0 / 19.0 Mt/y | ±30% | Assumed | split of the rest; MEA mined 9.5 Mt in 2015 |
| Minimum rate | 40% of capacity | 0–80% | Assumed | |
| Daily change | 20% of capacity | 5–100% | Assumed | |
| Tilt of the mix `t` | ±50% of each natural share | 0–100% | Assumed | |
| Ore cost, THT to TBT | 30, 28, 26, 24, 22, 20 $/t | ±50% | Assumed | team placeholder; a published chart puts OCP near $20–35/t of product |

### 8.3 Crushing and screening (*épierrage, criblage*)

- **Model:** removes a share of the mass. Chemistry changes only if the removed stone has its own chemistry. It is then recomputed by balance.
- **Own rule:** none.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Mass removed | 0% | 0–10% | Assumed | washing losses alone already explain the published product ÷ ore ratio |
| Chemistry of the stone | same as the ore | free | Assumed | |

### 8.4 Raw stock

- **Decides:** which pile feeds which plant, and how it is reclaimed.
- **Model:** one pile per mine and family, stored as dated layers. Reclaim oldest first, newest first, or across the whole pile, which averages it.
- **Own rule:** oldest first, from the pile that brings the blend closest to the target.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Capacity: Sidi Chennane + Daoui yard / Beni Amir / MEA | 725 / 900 / 690 kt | | Published | prospectus 2025 (600 + 125, 900, 690) |
| Starting level | 50% (about 18 days) | 10–90% | Assumed | |
| Holding cost | $0.02/t per day | 0–0.1 | Assumed | |

### 8.5 Washing plants (*laveries*)

- **Decides:** for each family, bypass, light wash (LS) or full wash (LF), and how much.
- **Model:** the team's table, which covers the whole plant.

```
P₂O₅ out      = P₂O₅ in + gain                      gain in points
other element = in × (1 ± fraction)                 sign in the table
mass yield ρ  = P₂O₅ recovery × (P₂O₅ in ÷ P₂O₅ out)
rejects       = feed − product, for mass and for every element; never negative
```

- Reading P₂O₅ in points and the rest as fractions is the only reading that keeps element sums realistic (97 to 100%). It also closes every balance for 6 families × 17 elements × 3 plants × 2 routes.
- **Never add a separate desliming, grinding or flotation gain.** They are already inside the table.
- If a slider would make a reject negative, the engine refuses the value and names the element.
- "Look inside" (later, for exploring only): flotation grade–recovery pairs, `R = R∞·(1 − e^(−k·t))`, and Bond energy `10·Wi·(1/√P80 − 1/√F80)`.
- **Own rule:** OCP's published routing by grade: 68 BPL and above bypass (THT, HTN-HTM, MT), 61 to 68 light wash (BTR, BT), below 61 full wash (TBT). If the tanks say they cannot meet the target, the family with the highest CaO/P₂O₅ after treatment moves one step up (bypass → light → full). After a week with room to spare, the last step is undone.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Capacity Daoui / Beni Amir / MEA | 6.7 / 12.0 / 11.3 Mt/y of ore fed | | Published | prospectus 2025; "ore fed" to be confirmed |
| Lines | 1 / 2 / 2 | | Provided | OCP picture |
| Gains LS and LF | appendix A | ×0.5–1.2 | Provided | `Classeur6 (1).xlsx` |
| P₂O₅ recovery, LS | 0.902 | 0.85–0.95 | Published | Khouribga average 2014–2016, from `Phosphate_Supply_Chain_Data.xlsx` |
| P₂O₅ recovery, LF | 0.80 | 0.62–0.90 | Published | Tunisian design (75–80%), not OCP |
| Cost bypass / LS / LF | 2 / 5 / 12 $/t of ore | ±60% | Assumed | 5 is the team's placeholder; a Tunisian washing–flotation study gives 17.6 |
| Day-to-day variation of the gains | ±10% | 0–30% | Assumed | |
| Treated stock, all plants together | 1,200 kt | | Published | prospectus: 600 + 220 + 160 + 220 |
| Treated stock at the start | 25% (about 5 days) | 5–90% | Assumed | |

### 8.6 Drying and calcination

- **Decides:** nothing. The coordinator chooses the corridor.
- **Model:** drying removes water and leaves dry chemistry unchanged. Washed rock drains for a week before drying. Direct ore does not.
- Calcination is available but **off**: P₂O₅ ×1.09, CO₂ −53% to −57% at 800 °C. There is no cost for it yet.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Capacity before rail | 16.9 Mt/y | | Published | Benidir 10.0 + Oued-Zem 6.9 |
| Capacity at Jorf | 6.5 Mt/y | | Published | prospectus 2025 |
| Water: ore / slurry / dried | 15% / 40% / 2% | | Published | trade press; prospectus |
| Cost | $4.5/t | 4–20 | Published | $4–5/t, old figure |
| Fuel, whole rail route | 16 L/t | 12–20 | Published | from Lee et al. 2020; a dryer heat balance gives 15–17.5 |

### 8.7 Blending tanks

- **Decides:** the recipe pumped for each client.
- **Model:** perfectly mixed tanks, before and after the pipeline.
- **Own rule:** the cheapest mix of the classes in stock that meets today's target.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Tanks at Jorf | 8 × 5,500 m³ (42 kt dry) | | Published | press 2014; OCP picture |
| Tanks at the head | 4 × 5,500 m³ (21 kt dry) | 10–60 kt | Assumed | 4 tanks in OCP's picture, same size assumed |
| P₂O₅ floor, acid plants | 30.2% | 28–32 | Provided | OCP's "Contractuelle" profile |
| P₂O₅ floor, export | 31.0% | 30–33 | Published | average washed product at Khouribga |

### 8.8 Pipeline and rail

- **Decides:** tonnes per corridor, and the order of the batches.
- **Pipeline model:** a queue of batches inside a fixed volume. What is pushed in pushes the same volume out. Chemistry does not change. Two products are separated by water. The line never stops: water fills the gaps.
- **Rail model:** dried rock, with the arrival delay drawn from the measured distribution.
- **Own rule:** pipeline first, rail for what does not fit.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Volume, flow | 106,000 m³, 4,000 m³/h (26.5 h) | flow 2,700–4,000 | Published | Sidki et al. 2023 |
| Solids | 60% by mass; grain 2.6 t/m³ → 0.951 t dry/m³ | 55–62% | Published | trade press; Fluids 2021 |
| Daily capacity | 91 kt × 94% = 86 kt | 80–96% | Published | capacity from the two rows above; use 91–96% |
| Lowest flow | 2,700 m³/h | | Assumed | gives 2.8 Mm³ of water a year, against 2.5 published |
| Water between two products | 2,000 m³ | 500–5,000 | Assumed | |
| Cost pipeline / rail | 1 / 8 $/t | | Published | OCP report 2010 |
| Rail delay | same day 75%, next day 24%, later 1% | | Measured | trains of another axis, used as a proxy |
| Rail to Jorf acid plants | allowed | on/off | Assumed | common before 2014; to be confirmed |
| Water, electricity, fuel per tonne | slurry: 1.60 m³, 27.7 kWh, 1.4 L; rail: 0.25 m³, 16.7 kWh, 16.0 L | | Published | from Lee et al. 2020; whole route, including washing |
| CO₂ | 0.82 kg/kWh, 2.96 kg/L → 27 and 61 kg/t | | Published | same |

### 8.9 Client and Cs

This is where the team's existing models sit, between the client and the chain.

```
Cs_formula = [ A·CaO/P₂O₅ − B·SO₄/P₂O₅ + B·S/(k·d) ] / η                  OCP's formula
             A = 98/56 × 0.991 × 0.98 = 1.699565      B = 98/96 = 1.020833
             S = 32 if MgO < 0.6;  35 if 0.6 to 0.8;  38 above

Cs         = 3.155 + φ × (Cs_formula − 3.141)                             what the twin predicts
```

- **3.155** is the real Cs of 2022–2023 (tonnage-weighted). **3.141** is what the formula gives for the rock really delivered in those two years.
- **φ is the plant response.** It says how much real Cs moves when the formula moves by 1.

| Response | φ | Where it comes from |
|---|---|---|
| **Measured (default)** | **0.42** | Real monthly Cs against the formula, 36 months, 2021–2023. Correlation 0.73, 90% range 0.26 to 0.54 |
| OCP formula taken literally | 1 | OCP's simulator |
| Weak | 0.25 | low end of the measured range; close to the 24% in the team's presentation |

The measurement was repeated on month-to-month changes only (0.42), without the time trend (0.44), on 3-month averages (0.38) and client by client (median 0.39, all eight positive). It is still an observation, not an experiment. It covers the average of eight plants, and other things changed in those years. It also matches what OCP calls "case C, compensation": richer rock, but part of the gain is lost in yield.

**How each existing model is used**

| Model | Job | Why |
|---|---|---|
| OCP's formula (`simulator.py`) | Sets the direction: target zone, comparison of rocks, optimiser | Right direction when the rock changes |
| Measured level and response | Scale the formula to the real plants | Avoids overstating savings |
| Team's fitted equation (Ridge_A) | Second opinion and alert | Best monthly error (0.25%), but its CaO sign is reversed, so it must not choose rock. The team's own note says the same |
| Inverse optimiser | Method of the coordinator | One problem per sulfate class, independent check |

As a pure monthly forecast, the scaled formula is only slightly better than the past average (0.35% against 0.38% error over 24 months). Its job is comparing rocks, not forecasting.

**Units trap.** The debrief and the deck express Cs in **sulfur** (about 0.9 to 1.0). OCP's data, simulator and targets are in **sulfuric acid** (about 3.1). Mixing them is a factor of three. The twin uses sulfuric acid everywhere and shows sulfur next to it (`sulfur = acid × 32/98`).

**The second opinion** works on the scale of OCP's files: `Cs = 4.1676 − 0.00472·P₂O₅ − 0.01574·CaO − 0.01761·SO₄`. In those files "P₂O₅" looks like a BPL, and the first two columns look multiplied by the same 0.858 as Cs: rescaled, they give 30.1% P₂O₅ and 51.3% CaO, close to OCP's contractual profile. So we convert with `BPL × 0.858` and `CaO × 0.858`. We show only the **change from the fixed recipe**, because the family table has less SO₄ (about 2%) than the slurry (about 3.6%).

**What the simulated plants return.** Two values per client and week:

- **Cs from the rock:** the formula above with the world's own φ. The ceiling and all comparisons use this one.
- **Measured Cs:** the same, plus any hidden effect, plus plant noise. Only the alert uses it.

**The alert.** Real Cs misses the prediction by about 0.013, and a miss lasts: one month resembles the next (correlation 0.5). A simple running sum would raise a false alarm in half of all years. So the test works on the **surprise** of each week: the miss, minus 0.85 times last week's miss, divided by 0.0068. The running sum (CUSUM) removes 0.5 per week and raises the alarm at 4, in either direction. In simulation, for a rise in Cs, it gives a false alarm in about 12% of years and catches a shift of 0.03 within four weeks 80% of the time.

**After an alert,** the twin proposes one correction: move the level (3.155) by the average miss since the running sum started to climb, over four weeks at most. The stored misses are then shifted by the same amount, so the correction is not mistaken for a new change. A person accepts or refuses it, and the next plan uses the new level. In the test bench it is accepted after one week.

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Yield η | 92.5% | 90.0–94.1% | Provided | contractual; the real monthly median is 93.0% |
| Density d, coefficient k | 1,270 g/L, 0.25 | | Provided | OCP simulator |
| Ceilings | 3.12 (Jan–Mar), 3.06 (Apr–Jun), 3.08 (Jul–Nov) | 2.8–3.3 | Provided | "Objectif" row of `dataset_02.xlsx`; year 2026 inferred |
| Period of the ceiling | weekly average | day, week, month | Assumed | |
| Plant noise on measured Cs | 0.013, with 0.85 week-to-week persistence | 0–0.03 | Measured | monthly misses of 2022–2023, persistence converted from months to weeks |
| Demand, acid plants | 5.098 Mt P₂O₅/y, 2023 monthly profile | ±30% | Provided | named workbook, matches the prospectus |
| Demand, export | 4.2 Mt of rock/y | 2–8 | Published | 22 Mt processed in 2023 minus the rock for acid |
| Stock at Jorf usable by the acid plants | 137 kt, 90 kt at the start | 42–1,000 | Assumed | tanks 42 kt + 10% of the 950 kt yard |

### 8.10 Coordinator

Section 6 describes the rule. Its settings:

| Parameter | Default | Range | Label | Source |
|---|---|---|---|---|
| Acid price | $112/t | 60–400 | Published | OCP import price 2024 |
| Price presets | 99 (2023), 112 (2024), 210 (made from sulfur at $560), 360 (bought, Sept 2026) | | Published | prospectus; market reports; 0.33 t sulfur per t of acid + $25 |
| Look-ahead, replanning | 28 days, every 2 days | | Assumed | |
| Highest counter-offer | ceiling + 0.05 | 0–0.10 | Assumed | one reading of "slightly"; today's Cs is about 0.04 above target |
| Smallest saving shown | $0.5/t P₂O₅ | | Assumed | |
| Safety margin on the ceiling | 0 (0.010 for the "with margin" policy) | 0–0.05 | Assumed | simulated: with a plan every 2 days, 0.010 kept 151 of 156 weekly checks under the ceiling with no missing tonnes; 0.015 left tonnes undelivered at a tight ceiling |
| Cost of a missing tonne of P₂O₅ | $2,000 | | Assumed | only has to exceed any real cost |
| Solver precision, time limit | 0.1%, 10 s | | Assumed | |

### 8.11 Investigator (optional, last)

When the alert fires, it collects the facts from the ledger: what changed, which lots, which stage. An LLM then proposes explanations, with references from the team's `rock_knowledge` base. A person accepts or rejects them. It cannot change a parameter or a plan. Without internet, a fixed text lists the same facts.

---

## 9. The parameter file

- One CSV, readable in Excel, one row per parameter: `id, component, name, value, unit, min, max, label, source, confidence, confidential, note`.
- Tables (families, washing gains, ore mixes, monthly demand) are separate CSV files with the same source columns.
- The engine refuses to start if a parameter has no unit, label or source.
- Moving a slider changes only the current run. Every run stores the full set it used.
- **Confidential rows** live in `twin_private/`, a folder ignored by git. Two lines must be added to `.gitignore` before anything else: `/twin_private/` and `/*.zip`. Today only Excel files at the repository root are covered, while `Implementation.zip` and `OCP_Inverse_Optimization.zip` contain raw OCP workbooks and would be pushed by a `git add .`.
- **Public mode:** one switch replaces site names by "Mine A, Plant B", uses flat demand and the published variability, and hides client-level pages.

---

## 10. The platform

Six pages. Interface in English, with all texts in one file so that French can be added. The sketches show content and layout. Visual style is open.

### 10.1 Chain (home)

```
┌ Mine-to-Chemistry twin ────────────  Day 23 of 90  [▶] [❚❚]   Scenario: MEA plant stopped ▾  Policy: Coordinator ▾ ┐
│ Cs this week 3.080 │ ceiling 3.080 ✓ │ Total $492/t P₂O₅ │ Missing 0 t │ Acid 43 kt/day │ Water 76,000 m³/day      │
├────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│  Sidi Chennane  ━━━━▶ [▓▓▓░░ 360 kt] ━━┳━▶ Daoui      ██████ 100%  ━┓                                              │
│   48 kt/day                            ┗━▶ Beni Amir  ██████ 100%  ━╋▶ [▓▓░░] ════ 26.5 h ════▶ [▓▓▓░░░] ━▶ Clients│
│  Beni Amir      ━━━━▶ [▓▓▓▓░ 610 kt] ━━━━▶ Beni Amir                ┃                              ▲               │
│  MEA            ━━━━▶ [▓▓▓▓▓ 660 kt] ━━━━▶ MEA        ✕ STOPPED     ┃                              ┆               │
│                             ┗━━━━━━━━━━━━▶ Dryers     ███░░░  ━━━ rail ━━━▶ Casablanca, export ┄┄┄┄┘ backup        │
├────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Day 21  MEA plant stopped. New plan: Sidi Chennane +56%, Beni Amir plant full, rail ×2.3. Cost +$6.4/t P₂O₅.       │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Line width is tonnes per day. Line colour is P₂O₅ or CaO/P₂O₅, as selected. A click opens the component.

### 10.2 Component page (same layout for every agent)

```
┌ Washing plants ▸ MEA ────────────────────────────────────────────────────────────────────────────┐
│ NOW                          │ PARAMETERS                                                        │
│ Feeding 27 of 31 kt/day      │ Capacity            11.3 Mt/y   Published   prospectus 2025       │
│ Bypass 9 · light 18 · full 0 │ Recovery, light     [==●===] 0.902  Published  Khouribga 2014–16  │
│ In   30.0% P₂O₅  ratio 1.67  │ Recovery, full      [=●====] 0.80   Published  Tunisia, not OCP   │
│ Out  31.7% P₂O₅  ratio 1.59  │ Cost, light wash    [==●===] $5/t   ⚠ Assumed                     │
│ Rejects 3.1 kt at 17% P₂O₅   │                                                                   │
├──────────────────────────────┴───────────────────────────────────────────────────────────────────┤
│ TRY IT ALONE   Ore: BT ▾  10,000 t   Route: light ▾   [ Run ]                                    │
│ Out 8,220 t at 31.1% P₂O₅   Rejects 1,780 t at 15.6%   Balance closed ✓   Equations ▸  History ▸ │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.3 Client order

```
┌ Client order ─────────────────────────────────────────────  Acid $112/t ▾   Plant response: measured ▾ ┐
│ Client: example (40% of demand)     Cs at most [ 3.06 ]     Others: 3.12       [ Find the plan ]       │
├──────────────────────────────────────────────┬─────────────────────────────────────────────────────────┤
│ PLAN  meets your limit                       │ COUNTER-OFFER  above your limit                         │
│ Cs            3.060                          │ Cs            3.110   (+0.050)                          │
│ Rock side     $136.4 /t P₂O₅                 │ Rock side     $130.9                                    │
│ Acid          $346.7                         │ Acid          $349.0                                    │
│ TOTAL         $483.1                         │ TOTAL         $479.9    saves $3.2/t                    │
│ 25% of ore washed lightly, 2% fully          │ 7% of ore washed lightly                                │
│ If plants follow OCP's formula: 2.93         │ You use 102 kt more acid a year ($11.4M).               │
│ If they respond weakly: 3.10  ✕ over limit   │ The whole chain saves $16.5M a year, to be shared.      │
│ [ Run this plan ]                            │ [ Client accepts: run it ]                              │
├──────────────────────────────────────────────┴─────────────────────────────────────────────────────────┤
│ Why: your limit needs CaO/P₂O₅ ≤ 1.563. Without washing, the best this network can do for you is 3.136.│
│ Also tried: lowest possible Cs 3.012 → $504.3 · no washing → over your limit · fixed recipe → over     │
│ Costs marked ⚠ are assumptions ▸                                                                       │
└────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.4 Test bench

```
┌ Test bench ────────────────────────────  30 repeats · 90 days · saved 14:02 ───────────────────┐
│ Scenario              │ Fixed recipe │ Local rules │ Coordinator │ Coordinator + margin        │
│ Normal                │   $   Cs  ✕  │  $   Cs  ✕  │  $   Cs  ✕  │  $   Cs  ✕                  │
│ MEA plant stopped 7 d │   …          │  …          │  …          │  …                          │
│ Pipeline stopped 5 d  │   …          │  …          │  …          │  …                          │
│ $ total cost per t P₂O₅ (5%–95% range)   Cs weekly average   ✕ weeks above the ceiling         │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.5 Lot trace

```
┌ Lot JORF-0024-02    5,200 t   Cs 3.10 ───────────────────────────────────────────────────────────┐
│ Mine            Raw pile         Plant                Tank          Pipeline        Client       │
│ MEA BT    d19 ─▶ layer 12  ─▶ MEA light wash d21 ─┐                                              │
│ SC  MT    d20 ─▶ layer 31  ─▶ Daoui bypass   d22 ─┼─▶ head 3  d23 ─▶ d23–24 ─▶ terminal 5  d24   │
│ SC  HTN   d20 ─▶ layer 29  ─▶ Daoui bypass   d22 ─┘                                              │
│ P₂O₅  27.9 · 31.2 · 32.6      30.6 · 31.2 · 32.6       31.2           31.2          31.1         │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.6 Parameters

A filterable table of the parameter file: component, value, unit, label, source, confidence. A counter at the top shows how many values are assumed. A filter lists the assumptions that change the plan most.

**Calls the interface needs from the engine:** list the chain; read a component; read and change parameters; start a run (scenario, policy, seed, days); read one day of a run; submit an order; accept a counter-offer; trace a lot; try a component alone; read saved test results.

---

## 11. The test bench

**Four policies, on identical disturbances**

| Policy | How it decides |
|---|---|
| Fixed recipe | Mines run in proportion to their capacity, at the natural mix. For the acid plants: light-wash all TBT and 6.6% of BT, bypass the rest. For export: light-wash all TBT, all BT and 28.6% of BTR, half by rail. Sidi Chennane's ore is split between Daoui and Beni Amir by free capacity. Stands in for today |
| Local rules | Each agent applies its own rule in turn, without looking ahead. This is Alae's "no chief" idea, without the learning |
| Coordinator | Section 6, with φ = 0.42 and no margin |
| Coordinator with margin | The same, with the ceiling lowered by 0.010 |

**Scenarios.** Unless stated otherwise: 90 days, ceiling 3.08 for all Jorf clients, acid at $112.

| # | Scenario | What it should show |
|---|---|---|
| 1 | Normal | Reference |
| 2 | MEA plant stopped 7 days | Sidi Chennane and the Beni Amir plant take over |
| 3 | Pipeline stopped 2 days, then 5 days | Stocks absorb the first; the second needs rail or a counter-offer |
| 4 | Ceiling drops from 3.12 to 3.06 | Washing rises sharply, then a counter-offer |
| 5 | Acid from $112 to $360, ceiling 3.12 | Cs falls by itself, from 3.120 to 3.085 |
| 6 | Demand +15% | Still feasible at almost the same cost per tonne |
| 7 | Rich ore running out (THT, HTN-HTM: 20 days left) | Value of protecting future orders |
| 8 | Plants respond at 0.25 while the planner believes 0.42 | The alert fires; what one measurement is worth |
| 9 | Washing gains 30% below the table | Robustness to the table we know least |
| 10 | Process-water change adds 0.03 to Cs, hidden from the planner | Alert, then the investigator (made-up effect) |

**Indicators**

- **Main:** total cost per t P₂O₅, weekly Cs against the ceiling, weeks above it, missing tonnes.
- **Also:** acid, washed share, days of stock, rich ore left, water, electricity, fuel, CO₂.

Every result is a 5%–95% range over 30 repeats. Scenarios 1, 2 and 4 are repeated with φ = 0.25 and 1 in both the world and the planner.

The table is computed once and saved; only single runs are live in the demo. It needs about 8,000 plans (2 planning policies × 10 scenarios × 30 repeats × 13 weeks). At about 1 second each that is a little over 2 hours on one core, so run it in parallel, and start with 10 repeats.

**Which measurement is worth asking OCP for?** For each uncertain parameter, run the best plan with and without knowing its true value. The cost difference is the value of measuring it. This gives a ranked list to show OCP.

---

## 12. Acceptance tests

Each number below comes from OCP's simulator, a published source, the team's documents, or the checks made for this plan.

| # | Test | Expected |
|---|---|---|
| 1 | OCP's formula, "Contractuelle" (CaO 50.5, P₂O₅ 30.2, SO₄ 1.7, MgO 0.4, η 0.925) | 3.12152523 |
| | Same, "Case 1" (45, 30, 1.7, 0.8, η 0.94) | 2.77024796 |
| 2 | Washing table at the middle of each range | [appendix A](#appendix-a-ore-families-and-washing-table), to 0.001 on Cs; no negative reject |
| 3 | Published blending benchmark | [appendix B](#appendix-b-blending-benchmark) |
| 4 | Team's protective-extraction example: A1 100 t at 28%, cost 5; A2 100 t at 30%, cost 8; B1 50 t at 36%, cost 6; C1 100 t at 30%, cost 9. Order: 100 t at 30% or more | 525.00 without protection (75 t A1, 25 t B1); 616.67 if a future 100 t at 32% must stay possible (50 t A1, 33.33 t A2, 16.67 t B1) |
| 5 | Fixed recipe, one year | ore 23.30 Mt, product 22.45 Mt; acid rock 30.2% P₂O₅, 50.2% CaO, 0.70% MgO; formula 3.103, Cs 3.139 |
| 6 | Coordinator, one year, no ceiling, acid at $112 | Cs 3.126, total 479.3, ore 22.2 Mt (±0.5%) |
| 7 | Coordinator with ceilings and counter-offers | table in 6.2 (±0.5% on cost, ±0.002 on Cs) |
| 8 | Same at φ = 1 and φ = 0.25 | cheapest Cs 3.034 and 3.141; 3.06 not reachable at 0.25 |
| 9 | One client at 3.06 (40% of demand), others at 3.12 | total 483.1; counter-offer at 3.110, total 479.9 |
| 10 | MEA plant stopped all year, ceiling 3.08 | total 492.4; Beni Amir plant at its 12.0 limit; rail 2.1 → 4.9 Mt |
| 11 | Yearly acid output from the named workbook | 4,975 kt (2022), 5,099 kt (2023) |
| 12 | Delivered slurry variation over a long run | [appendix C](#appendix-c-ore-variability): spread within ±20%, day-to-day correlation within ±0.10 |
| 13 | Pipeline at 4,000 m³/h | a marked batch leaves after 26.5 h; volume in = volume out |
| 14 | Every balance, every stage, every day | relative error below 10⁻⁶ for dry mass and each element |
| 15 | No lot used before it is available, or twice | zero cases |
| 16 | The separate checker, given a plan broken on purpose | refuses it and names the limit |
| 17 | An unreachable ceiling | status "cannot deliver", with a counter-offer; never "meets ceiling" |
| 18 | Same seed, same parameters | identical results |
| 19 | One plan / one 30-day run | under 5 s / under 1 minute on a laptop (target) |

**What tests 6 to 10 contain.** One 365-day period, without stocks, ramps or losses.

- Demand: 5.098 Mt of P₂O₅ as acid and 4.2 Mt of export rock. The acid demand is two clients, 40% and 60%, each with its own sulfate class. In tests 6 to 8 and 10 they have the same ceiling.
- Costs are divided by 5.098 Mt.
- Export goes at least half by rail. The part sent by pipeline also pays the drying cost at Jorf.
- Pipeline limited to 31.0 Mt (never reached here), dryers to 16.9 Mt, each Sidi Chennane link to 11.0 Mt. Mines run at 40% of capacity or more, with the mix tilted by at most ±50%.
- Rail pays $8 + $4.5. Direct ore pays no plant cost.

---

## 13. Code layout and tools

```
twin/                     new engine package
  lot.py  ledger.py       lots, mixing, balances
  registry.py  data/      parameter files and checks
  chemistry.py            OCP formula (imports simulator.py), level, response, sulfur view, second opinion
  stages/                 deposit, extraction, screening, raw_stock, washing, drying, blending, transport, client
  coordinator/            problem, checker, counter_offer, explain
  policies.py  scenarios.py  run.py  bench.py
webapp/                   server (api) and interface
tests/twin/               the 19 tests
twin_private/             confidential inputs, ignored by git
```

| Need | Choice | Why |
|---|---|---|
| Engine | Python 3.14, NumPy, pandas, SciPy | already pinned in the repository |
| Optimiser | `scipy.optimize.milp` (HiGHS) | included in SciPy |
| Saved runs | SQLite | part of Python |
| Server | FastAPI | small, typed, documents itself |
| Interface | React, with React Flow for the map | made for clickable flow diagrams |
| Fallback | Streamlit on the same engine | faster to write, weaker map; use it if nobody on the team is comfortable with React |

- The web folder must not be called `platform`: that name hides a standard Python module.
- **Reused:** `simulator.py` (imported as is); the method of `day4/inverse.py` (rewritten, because that file states it must never receive an industrial model); the inverse optimiser's problem structure; the `rock_knowledge` evidence base for the investigator.
- **Files to collect first** into `twin_private/`: `Data_to_Complete_hackathon (2).xlsx`; `dataset_02.xlsx` (today only in a Downloads folder); `Classeur6 (1).xlsx` (only inside `OCP_Inverse_Optimization.zip`); `dataset_Axe_01_.xlsx` and `dataset_Axe_02_.xlsx` (only inside `Implementation.zip`).

---

## 14. Order of work

This is several projects in one. Each step ends with something that runs, and gets its own detailed build plan, starting with step 1.

| Step | What is built | Finished when |
|---|---|---|
| **1. Thin slice** | The shared objects, ledger, parameter file, formula; one mine → one plant → pipeline → one client, with the fixed recipe | Tests 1, 2, 13, 14, 15, 18 pass; one saved run can be read by the interface |
| **2. Whole chain** | All mines, plants, dryers, rail, export, stocks; ore variability; fixed recipe and local rules | Tests 5, 11, 12 pass |
| **3. Coordinator** | Yearly version, then rolling 28 days; checker; counter-offers; explanations | Tests 3, 4, 6–10, 16, 17, 19 pass |
| **4. Platform** | Chain, component, client order, parameters, lot trace | Someone who did not build it can place an order, read why, and trace a lot |
| **5. Test bench** | 4 policies × 10 scenarios, ranges, value of each measurement | The table is complete and every claim has a range |
| **6. Demo** | Script, public mode, saved fallback run | The whole demo runs twice in a row without internet |
| **7. Optional** | Investigator, then "look inside" washing, then a trained agent compared with the coordinator | Each is shown only if it adds something to step 5 |

```
step 1 ──▶ step 2 ──▶ step 3 ──▶ step 5 ──▶ step 6 ──▶ step 7
   └─────▶ step 4 (starts on the saved run of step 1, connects to each new step) ──▲
```

| Workstream (from the alignment note) | Takes |
|---|---|
| Supply chain / OR | Stages (steps 1–2), coordinator (step 3) |
| Inverse design | Coordinator, checker, counter-offers |
| ML | Ore variability, plant response φ, second opinion, alert |
| Integration and demo | Shared objects, parameter file, platform, script |

**Main risks**

| Risk | Answer |
|---|---|
| φ = 0.42 is an observation, not an experiment | Switch on the platform, results at three values, first question to OCP |
| LS and LF mean something else | Scenario 9, question 2 to OCP |
| The optimiser is slow | Timed first in step 3; fewer buckets |
| The interface takes too long | Streamlit fallback, decided after the first page |
| Confidential data leaks | Private folder, public mode, no client-level values in documents |

---

## 15. The demo

Five to seven minutes, for OCP and a jury.

1. **The problem.** Acid use is decided by rock chosen days earlier. 0.01 of Cs is 51,000 t of acid a year.
2. **What the data shows.** Real Cs stays about 0.04 above target. Real plants follow OCP's formula at about 40% of its strength.
3. **The chain running.** Open one component and try it alone.
4. **A client order.** Ceiling 3.06: the plan, why it needs washing, and the counter-offer at 3.11.
5. **Something breaks.** Stop the MEA plant. Watch the plan change.
6. **What if we are wrong?** Switch the plant response to weak: 3.06 can no longer be reached. One measurement would settle it.
7. **What we need from OCP.** The ranked list of measurements.

Synthetic data is labelled on screen. A saved run replaces the live one if anything fails. We do not say OCP has never built such a system.

---

## 16. Who decided what

**Decided by the requester**

- Follow Alae's PDF and the Mine-to-Chemistry PDF, choosing the most realizable option.
- The existing models sit between the client and the supply chain, and each part of the chain is a stage.
- The goal is a proof of concept of an approximate digital twin for OCP, on a platform where every component can be seen and tested.
- Agents are models, not strong learners.
- Sulfuric acid is in the total cost. The client's Cs is a ceiling. Cs may rise when the total cost falls. Plans above the ceiling are counter-offers.

**Chosen while writing this plan, most important first. Any of these can be corrected.**

1. The plant response is 0.42 by default, not OCP's formula taken literally.
2. "Slightly" means a counter-offer goes at most 0.05 above the ceiling.
3. The ceiling applies to the weekly average.
4. The default acid price is $112/t (2024), with presets up to today's prices.
5. The ore mixes, the mining and washing costs, and the stock levels marked Assumed.
6. Only the Khouribga to Jorf axis.
7. Rail can serve the acid plants as a backup.
8. Each plan handles one chosen client, the other Jorf clients together, and export.
9. React with a Streamlit fallback; interface in English.
10. LS is simple washing, LF is washing plus flotation.

**Left to the builder:** visual style, chart library, class and function names, database layout, solver settings beyond those listed, and how tests are organised.

---

## 17. Open questions

Nothing here blocks the start. Each question has a default.

**For OCP, most valuable first**

| # | Question | Default used | What it changes |
|---|---|---|---|
| 1 | Daily Cs linked to the rock consumed | φ = 0.42 | Whether 3.06 is reachable, and every saving |
| 2 | What LS and LF are, and whether P₂O₅ gains are in points | light wash / washing + flotation; points | All washing decisions |
| 3 | Real costs: mining by family, LS, LF, drying; internal value of acid | placeholders; $112/t | When washing pays |
| 4 | P₂O₅ recovery of LS and LF | 0.902 / 0.80 | Ore needed, rejects |
| 5 | Ore mix and tonnes within reach, by mine | section 8.1 | Which mine serves which client |
| 6 | Can the Jorf acid plants take rock by rail, or from the wet yard, when the pipeline stops? | yes / 10% of the yard | How long the chain survives a stop |
| 7 | Is the Cs target a daily, weekly or monthly average? | weekly | Number of plans that pass |
| 8 | Are plant capacities in ore fed or in product? | ore fed | Whether plants are a bottleneck |
| 9 | Size of the head tanks; usual stock levels | 5,500 m³ each; 50% | Quality smoothing |
| 10 | Scale of the anonymised elements (is Element 1 a BPL?) | yes, × 0.858 | The second opinion only |
| 11 | Year and scope of the "Objectif" row | 2026, all clients | The demo's targets |
| 12 | Export tonnage and specification from Khouribga | 4.2 Mt, ≥ 31% P₂O₅ | Competition for rich ore |

**For the team**

| Question | Default used |
|---|---|
| Demo date and who is available | none assumed |
| Where the platform runs | a laptop, or a private server; never a public site with OCP data |
| Who can download the pipeline scheduling dataset by hand (zenodo.org/record/7850304 refuses automated downloads) | not needed for version 1 |

---

## 18. Sources

**Team and OCP files (repository root):** `Architecture multi-agents réalisable de la mine à l'acide.pdf`, `Mine_to_Chemistry_Architecture (1).pdf`, `About_Hackathon (1).pptx`, `WhatsApp Image 2026-12-15 at 20.18.36 (1).jpeg`, `OCP_Team_Alignment.md`, `Catalogue_Supply_Chain_Miniere_Optimisation.pdf`, `PHOS_STOCK_Agent.pdf`, `Plan_optimisation_extraction.docx`, `Phosphate_Supply_Chain_Data.xlsx`, `OCP_Inverse_Optimization.zip`, `Implementation.zip`, `presentation/`.

**OCP public documents**

- [Eurobond prospectus 2025](https://ocpsiteprodsa.blob.core.windows.net/media/2025-04/OCP%20Eurobond%202025-%20Prospectus.pdf), pages 115 and 131–153: capacities, stocks, grades, volumes, prices.
- OCP annual reports 2010, 2013 and 2015: transport costs, pipeline lines, mine and plant links.

**Pipeline and transport**

- [Sidki et al. 2023](https://collection-numerique.uqtr.ca/id/eprint/2086/1/CIGI_QUALITA_MOSIM_2023_paper_5782.pdf): volume, flow, water batches, use of the line.
- [Lee et al. 2020](https://hess.copernicus.org/articles/24/4727/2020/): water, electricity and fuel of the slurry and rail routes.
- [Fluids 2021](https://www.mdpi.com/2311-5521/6/5/178): grain density.
- [Le Matin 2014](https://lematin.ma/express/2014/grace-au-projet-du-slurry-pipeline_l-infrastructure-industrielle-de-khouribga-renforcee-en-2014/214694.html): terminal tanks.
- [Energy Efficiency Magazine](https://energyefficiencymagazine.com/index.php/2022/01/13/the-slurry-pipeline-the-pipe-that-has-revolutionized-the-energy-approach-in-morocco/): slurry water content, ore moisture, old drying cost.

**Blending and treatment**

- [Cahier du LAMSADE 381](https://www.lamsade.dauphine.fr/CahiersLAMSADE/CahiersLamsade381.pdf) and [ILS 2018](https://www.lamsade.dauphine.fr/~giard/ILS2018_Blending_Dynamique.pdf): blending at Ben Guerir on real OCP data.
- [EIB environmental study](https://www.eib.org/attachments/pipeline/20100236_nts_fr.pdf): the four sections of a Khouribga washing plant (washing, wet grinding, flotation, sludge and water recovery).
- [Flotation of coarse rejects, Sustainability 2024](https://www.mdpi.com/2071-1050/16/19/8614): grade–recovery pairs. Check them against the PDF before use.
- [Calcination at 800 °C, IJDNE](https://www.iieta.org/journals/ijdne/paper/10.18280/ijdne.150413).
- [Bond work index, 36 phosphate tests](https://www.911metallurgist.com/blog/table-of-bond-work-index-by-minerals): about 10.9 kWh/t.
- [EPA AP-42, section 8.9](https://www.epa.gov/sites/production/files/2020-09/documents/final_background_document_for_phosphoric_acid_section_8.9.pdf): phosphoric acid chemistry.

**Prices**

- [Sulfur, December 2026, SMM](https://news.metal.com/newscontent/L6MQATULVOQ245EE6ZA7SDAFUTSLABFIHQJCS4I-middle-east-sulfur-official-prices-slashed-by-over-100mt-for-december).
- [Sulfuric acid, September 2026, Epignosis](https://epignosisinsights.com/reports/europe-sulphuric-acid-price-tracker).

---

## Appendix A. Ore families and washing table

Source: `Classeur6 (1).xlsx` (17 elements; the other ten are in the file). Ranges are % of dry mass. Cd is in ppm.

| Family | P₂O₅ | CaO | MgO | SO₄ | SiO₂ total | CO₂ | Cd |
|---|---|---|---|---|---|---|---|
| THT | 33.41–34.32 | 50.5–52.5 | 0.25–0.44 | 1.5–2.2 | 1.6–3.6 | 3.5–6.3 | 10–20 |
| HTN-HTM | 31.58–33.41 | 50.3–52.3 | 0.25–0.48 | 1.5–2.2 | 2.2–3.8 | 4.5–7 | 5–10 |
| MT | 30.66–31.58 | 50–52 | 0.1–0.5 | 1.8–2.64 | 2.2–3.8 | 5–7 | 15–18.66 |
| BTR | 29.29–30.66 | 48.44–52 | 0.3–0.95 | 1.44–2.64 | 2–4 | 5.5–8 | 20–24 |
| BT | 27.46–29.29 | 48.44–50.61 | 0.48–1.7 | 1.67–2.11 | 2.8–9 | 6.1–9.5 | 15–24 |
| TBT | 24.71*–27.46 | 44–51 | 0.8–2.5 | 1.4–2.5 | 5–15 | 7–12 | 10–25 |

\* Missing in the workbook. 24.71% is the published 54 BPL.

The same names mean different grades in the Ben Guerir papers. Use this table.

**Change by washing, LS / LF.** P₂O₅ in points added, the others as fractions (− removed, + added). Daoui and Beni Amir share the same values. MEA is about 10% stronger (33% stronger for TBT P₂O₅).

| Family | P₂O₅ | P₂O₅ at MEA | CaO | MgO | SO₄ | SiO₂ total | CO₂ | Cd |
|---|---|---|---|---|---|---|---|---|
| THT | +0.5 / +1.0 | +0.5 / +1.0 | 0 / +0.005 | −0.04 / −0.10 | −0.01 / −0.03 | −0.10 / −0.25 | −0.03 / −0.08 | 0 / −0.01 |
| HTN-HTM | +1.0 / +2.0 | +1.1 / +2.2 | 0 / +0.01 | −0.06 / −0.15 | −0.02 / −0.05 | −0.15 / −0.35 | −0.05 / −0.15 | 0 / −0.02 |
| MT | +1.5 / +3.0 | +1.65 / +3.3 | +0.005 / +0.015 | −0.08 / −0.18 | −0.03 / −0.06 | −0.20 / −0.40 | −0.06 / −0.18 | 0 / −0.02 |
| BTR | +2.0 / +3.5 | +2.2 / +3.85 | +0.005 / +0.02 | −0.10 / −0.22 | −0.04 / −0.08 | −0.25 / −0.45 | −0.08 / −0.22 | 0 / −0.02 |
| BT | +2.5 / +4.5 | +2.75 / +4.95 | +0.01 / +0.025 | −0.15 / −0.30 | −0.05 / −0.10 | −0.30 / −0.55 | −0.10 / −0.25 | 0 / −0.02 |
| TBT | +3.0 / +5.5 | +4.0 / +7.0 | +0.015 / +0.03 | −0.20 / −0.35 | −0.06 / −0.12 | −0.35 / −0.60 | −0.12 / −0.30 | 0 / −0.02 |

**Expected results for test 2** (middle of each range, Daoui or Beni Amir, recovery 0.902 for LS and 0.80 for LF, OCP's formula with η = 0.925)

| Family | As mined: P₂O₅, formula | LS: P₂O₅, formula, mass yield | LF: P₂O₅, formula, mass yield | P₂O₅ in rejects LS / LF |
|---|---|---|---|---|
| THT | 33.86, 2.845 | 34.36, 2.806, 0.889 | 34.86, 2.782, 0.777 | 29.9 / 30.4 |
| HTN-HTM | 32.49, 2.949 | 33.49, 2.866, 0.875 | 34.49, 2.815, 0.754 | 25.5 / 26.4 |
| MT | 31.12, 3.044 | 32.62, 2.926, 0.861 | 34.12, 2.831, 0.730 | 21.9 / 23.0 |
| BTR | 29.97, 3.125 | 31.97, 2.944, 0.846 | 33.47, 2.861, 0.716 | 19.0 / 21.1 |
| BT | 28.38, 3.265 | 30.88, 3.045, 0.829 | 32.88, 2.902, 0.690 | 16.3 / 18.3 |
| TBT | 26.09, 3.395 | 29.09, 3.108, 0.809 | 31.59, 2.918, 0.661 | 13.4 / 15.4 |

## Appendix B. Blending benchmark

Ben Guerir, Cahier 381, tables 1 and 2. Minimise the BPL of the blend.

| Ore | BPL | MgO | SiO₂ | CO₂ | Cd |
|---|---|---|---|---|---|
| C3sup | 50.01 | 0.99 | 26.61 | 3.70 | 8 |
| SA2 | 57.87 | 0.65 | 8.00 | 7.74 | 15 |
| C3G | 58.95 | 0.94 | 17.19 | 5.36 | 9 |
| C1 | 59.50 | 1.15 | 9.50 | 4.50 | 15 |
| C0 | 59.50 | 1.20 | 8.61 | 5.20 | 13 |
| C4 | 59.50 | 1.49 | 11.74 | 4.83 | 10 |
| C5 | 59.60 | 1.70 | 9.79 | 7.72 | 16 |
| C2sup | 60.00 | 0.91 | 11.50 | 5.08 | 12 |
| SB | 61.50 | 0.80 | 8.00 | 5.24 | 10 |
| SX | 63.00 | 0.80 | 11.00 | 5.50 | 10 |
| C3inf | 64.00 | 1.12 | 10.00 | 4.95 | 8 |
| C1Exp | 65.50 | 1.13 | 7.50 | 4.25 | 12 |
| C2Exp | 65.50 | 0.65 | 8.00 | 4.61 | 13 |
| C6 | 65.72 | 1.23 | 6.00 | 4.95 | 9 |

| Product | Limits | Expected |
|---|---|---|
| TBT | BPL 54–56, MgO ≤ 2, SiO₂ ≤ 15 | the published blend exactly: C3sup 37.61%, SA2 62.39% (BPL 54.91) |
| YCC | BPL ≥ 64, MgO ≤ 1, SiO₂ ≤ 8, CO₂ 5–6, Cd 12–18 | BPL 64.00. Several blends tie, so check the value. The published one (SA2 19.78, C1Exp 67.73, C2Exp 8.19, C6 4.29) must pass the checker |
| BG | BPL = 57.90, MgO ≤ 1.4, SiO₂ ≤ 13.5, Cd ≤ 11.5 | feasible. The published blend (C3sup 7.50, SA2 40.99, C3G 39.95, C4 11.56) must pass the checker |

Allow 0.005 on limits for the published blends, which are rounded.

## Appendix C. Ore variability

Measured on about 1,900 days of real slurry analyses, as relative deviations, so the scale of the files does not matter. "Slow" is what remains after removing the fast part, measured against a ±45-day average.

| | P₂O₅ | CaO | MgO | SO₄ | SiO₂ |
|---|---|---|---|---|---|
| Slow part, spread | 2.4% | 0.7% | 9.4% | 8.0% | 5.9% |
| Fast part, spread | 1.2% | 0.6% | 10.8% | 4.9% | 3.5% |

| Correlations | Slow: P₂O₅ | CaO | MgO | SO₄ | SiO₂ | Fast: P₂O₅ | CaO | MgO | SO₄ | SiO₂ |
|---|---|---|---|---|---|---|---|---|---|---|
| P₂O₅ | 1 | 0.93 | −0.77 | −0.35 | −0.73 | 1 | 0.65 | −0.51 | 0.12 | −0.36 |
| CaO | 0.93 | 1 | −0.58 | −0.38 | −0.77 | 0.65 | 1 | −0.35 | 0.08 | −0.27 |
| MgO | −0.77 | −0.58 | 1 | −0.17 | 0.38 | −0.51 | −0.35 | 1 | −0.05 | 0.18 |
| SO₄ | −0.35 | −0.38 | −0.17 | 1 | 0.71 | 0.12 | 0.08 | −0.05 | 1 | −0.04 |
| SiO₂ | −0.73 | −0.77 | 0.38 | 0.71 | 1 | −0.36 | −0.27 | 0.18 | −0.04 | 1 |

**Generator.** The slow part is one random walk shared by all mines, with a day-to-day correlation of 0.985. The fast part is drawn fresh each day for each mine and multiplied by 2.0. That makes up for averaging over three mines and mixing in the tanks. The other elements keep their family value until someone calibrates them the same way.

**Target for test 12** (fixed recipe, tanks of 21 and 42 kt, about 55 kt/day)

| | P₂O₅ | CaO | MgO | SO₄ | SiO₂ | CaO/P₂O₅ |
|---|---|---|---|---|---|---|
| Real spread | 2.7% | 0.9% | 14.3% | 9.4% | 6.9% | 1.9% |
| Generator, spread | 2.4% | 0.8% | 13.6% | 8.3% | 6.6% | 1.8% |
| Real day-to-day correlation | 0.88 | 0.74 | 0.71 | 0.83 | 0.80 | 0.84 |
| Generator, day-to-day correlation | 0.85 | 0.66 | 0.64 | 0.79 | 0.84 | 0.85 |

Drawing each family's elements independently inside its range gives only 0.4% variation in P₂O₅. The twin would look far too calm.
