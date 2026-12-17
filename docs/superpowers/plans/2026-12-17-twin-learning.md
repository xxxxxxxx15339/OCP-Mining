# The twin that learns: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Daoui mine, a two-way Cs model, PI/LIMS information delays, a history per component, online learning and a reinforcement-learned weekly strategy to the existing twin, all visible on the platform.

**Architecture:** The physical world stays as it is. A `LabBook` stands between the world and every planner, so plans use only chemistry already measured (or estimated). Learners turn results into beliefs that replace the planner's parameters each morning. Reinforcement learning chooses three weekly settings of the existing optimizer; the optimizer keeps every limit.

**Tech stack:** Python 3.14, numpy, scipy (HiGHS), pandas, Streamlit 1.68, plotly 7.2, sqlite3 (standard library), pytest. No new package.

**Spec:** `docs/superpowers/specs/2026-12-17-twin-learning-design.md` (and the first design it extends).

## Global constraints

- Work on branch `twin-learning`, in its worktree. Never push. Never commit to `main` or `twin-poc`.
- Run from the worktree's root with `/Users/mohammedmad/OCP-Minin/.venv/bin/python -B`. Tests: `... -m pytest tests/twin -q`. The whole suite takes about 7 minutes: run the focused files while working, the whole suite once before the last commit.
- Stage files by explicit path. Never `git add .`, `-A` or `-a`. Commit messages end with a blank line and `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- Only files under `twin/`, `webapp/` and `tests/twin/` change. `simulator.py` and the Day 1 to Day 6 modules are frozen. Do not read the raw OCP workbooks. No network, no package installation.
- The whole suite passes before each task starts. A test that fails afterwards is yours to explain.
- **Existing expected numbers do not change.** If an existing test of the planner's logic breaks because the planner now sees less (Task 4), pass it `overrides=PERFECT` with `PERFECT = {"sensing.lims_delay": 0, "sensing.lims_error": 0}`. Any other existing expectation that breaks: stop and report it, with both values and the reason. Task 1 names the only ones it may update.
- Dry tonnes and days everywhere. Chemistry in % of dry mass, order `ELEMENTS` (P2O5, CaO, MgO, SO4, SiO2, CO2, Cd). Cs in t H2SO4 per t P2O5; sulfur only as a display value, × 32/98.
- A plan above a client's ceiling is never executed unless the tonnes already shipped force it and the plan declares it (existing behaviour). Minimise total cost with sulfuric acid included.
- A planner, a learner or a strategy never reads a lot's true chemistry (`lot.chem`, `pile.average()`) or `predict_cs(..., world.params)`. Only the world, the balance, the reported results and the tests do.
- Labels are exactly `Provided`, `Measured`, `Published`, `Science`, `Assumed`. Every page shows `BANNER`.
- Same seed, same parameters, same beliefs: identical results. Random numbers only from `numpy.random.Generator` objects built from the seed.
- Page texts: plain words, short, P₂O₅ with subscripts (`subscripts()`), no internal name shown (`DA`, `LS`, `lims_delay`).
- Simple code over general code. Small files. No logic twice.

## Review focus

Inputs and situations the spec implies and that are most likely to bite; each has its test in the task named.

1. A demanded Cs nobody can reach (2.90), or so high that it binds nothing (3.30): the page answers in words, no empty chart (Tasks 2 and 3).
2. A run shorter than the laboratory's delay, or ending on a week whose result is not back yet: no crash, the result reads "not known yet" (Tasks 4 and 5).
3. A history file that is missing, locked or from an older version: the platform still opens and says what happened (Task 5).
4. A saved version of learned values whose mines or plants no longer match, or with values outside the limits: refused with a sentence, the run starts from the file (Tasks 6 and 7).
5. No trained strategy file, or a trial that failed: the policy is not offered, everything else works (Task 9).

---

### Task 1: The Daoui mine

**Files:**
- Modify: `twin/constants.py`, `twin/data/parameters.csv`, `twin/data/mixes.csv`, `twin/planner/network.py`, `twin/planner/yearly.py`, `twin/planner/rolling.py`, `twin/planner/rolling_rows.py`, `twin/planner/checker.py`, `twin/policies.py`, `twin/world.py`, `twin/run.py`, `twin/scenarios.py`, `webapp/chain_map.py`, `webapp/views/component.py`, `webapp/views/bench.py` (only if a scenario without saved results breaks it)
- Test: create `tests/twin/test_daoui_mine.py`; update in `tests/twin/test_upstream_agents.py` only the raw-stock lines that state `725_000` and `3 * 6 * 18`

**Interfaces, produced:**
- `MINES = ("SC", "BA", "MEA", "DA")`; `ARCS` gains `("DA", "Daoui")`; `SITE_NAMES["DA"] = "Daoui"`.
- `twin.planner.network.plant_split(capacity: dict[str, float], to_daoui: float, to_beni_amir: float) -> dict[str, dict[str, float]]`: for each mine, the share of its ore sent to each plant. Sidi Chennane goes by free capacity (Daoui's minus the Daoui mine's ore, Beni Amir's minus Beni Amir's ore). It replaces the copies of this rule in `yearly.fixed_recipe_year`, `world.fixed_recipe_orders` and `policies._natural_feed`.
- `World.no_refill: set[tuple[str, str]]` holds (mine, family) pairs.
- `Change(kind="reach")` target: a family (all mines, as today) or `"mine.DA"` (all families of one mine).
- Scenario key `daoui_ends`.

**Values:** `extraction.capacity.SC` 17.0 and `extraction.capacity.DA` 2.0 (Mt/y, Assumed, note "taken from Sidi Chennane; OCP calls the mine in depletion; capacity not published"); `raw_stock.capacity.SC` 600 and `raw_stock.capacity.DA` 125 (kt, Published, "OCP prospectus 2025"); the Daoui mine's mix rows equal Sidi Chennane's.

- [ ] **Step 1: Write the failing tests** in `tests/twin/test_daoui_mine.py`

```python
def test_khouribga_total_and_costs_do_not_move(p):
    assert sum(p[f"extraction.capacity.{m}"] for m in MINES) == pytest.approx(34.5)
    plan = solve_year(p, {"A": 3.06, "B": 3.06})
    assert plan.total == pytest.approx(494.5, rel=0.005)
    assert plan.mines["DA"] > 0

def test_daoui_mine_only_feeds_the_daoui_plant(p):
    assert [pl for m, pl in ARCS if m == "DA"] == ["Daoui"]
    net = build_network(p)
    assert len(net.classes) == 54 + 24 and net.chem.shape == (78, 7)

def test_plant_split_shares_add_up():
    split = plant_split({"Daoui": 100.0, "BeniAmir": 200.0, "MEA": 50.0}, to_daoui=40.0, to_beni_amir=80.0)
    assert split["SC"] == pytest.approx({"Daoui": 60 / 180, "BeniAmir": 120 / 180})
    assert split["DA"] == {"Daoui": 1.0} and split["BA"] == {"BeniAmir": 1.0} and split["MEA"] == {"MEA": 1.0}

@pytest.mark.parametrize("policy", ["Fixed recipe", "Local rules"])
def test_simple_policies_use_the_new_mine(policy):
    run = simulate("normal", policy, days=10)
    assert all(s["mines"]["DA"]["t"] > 0 for s in run.states)
    assert run.summary()["missing_t"] == 0

def test_mine_runs_out_without_missing_tonnes(p):
    ends = Scenario("ends", "Ends", "", changes=(Change(0, "reach", "mine.DA", 8.0),))  # 8 days of ore at full capacity
    run = simulate(ends, Coordinator(counter_offers=False), days=35)
    mined = [s["mines"]["DA"]["t"] for s in run.states]
    assert sum(mined) <= 8 * p["extraction.capacity.DA"] * 1e6 / 365 + 1
    assert mined[-1] < 1 and run.summary()["missing_t"] == 0
    assert not any("mine minimum rates dropped" in text for plan in run.plans for text in plan.limits)

def test_map_names_the_mine_and_the_plant():
    run = simulate("normal", "Fixed recipe", days=2)
    svg = chain_svg(run.states[1])   # same call as tests/twin/test_webapp_chain.py
    assert svg.count(">Daoui") == 2   # the mine and the plant, as Beni Amir
```

- [ ] **Step 2: Run them; they fail** (`KeyError: 'DA'` or an assertion).
- [ ] **Step 3: Constants, data, `plant_split`, shapes.** Replace every literal 3 that means "number of mines" in `rolling_rows.py` by `len(MINES)`, and the comments that say 72 or 18.
- [ ] **Step 4: Running out.** `_start` in `run.py` accepts `"mine.DA"`; the planner's refill, the checker and the world read `(mine, family)` pairs. In `rolling_rows._mine_rows`, a mine whose ore in reach plus refill over the horizon is below its minimum rate over the horizon has no minimum rate.
- [ ] **Step 5: Scenario** `daoui_ends`, title "The Daoui mine runs out of ore", `Change(0, "reach", "mine.DA", 20.0)`; `shows` says in one sentence what the run really shows.
- [ ] **Step 6: Map and pages.** Four mine boxes without overlap, the Daoui mine next to the Daoui plant; names in `NAMES` (`run.py`) and `WORDS` (`component.py`). Open the Chain page on a free port (never 8501), take a screenshot, look at it, stop your server.
- [ ] **Step 7: Focused tests, then the whole suite; commit** `feat(twin): the Daoui mine and the scenario where it runs out`.

---

### Task 2: Cs model, forward and backward (engine)

**Files:**
- Create: `twin/cs_model.py`, `twin/planner/profiles.py`, `tests/twin/test_cs_model.py`
- Modify: `twin/planner/yearly.py` (split `_solve_combo` into building the program and solving it), `twin/data/parameters.csv`

**Interfaces, produced:**

```python
# twin/cs_model.py
@dataclass(frozen=True)
class CsForecast:
    formula: float            # OCP's formula
    mean: float               # predicted Cs at the plant
    sd: float                 # uncertainty of level and phi, and plant noise, together
    low: float                # mean - 1.645 sd
    high: float               # mean + 1.645 sd
    parts: dict[str, float]   # "CaO", "SO4", "Free acid (set by MgO)", "Plant level"; they add up to mean

class CsModel:
    def __init__(self, params: Params, mean=None, cov=None): ...  # mean (level, phi), cov 2x2; default: the parameter file
    def forward(self, chem) -> CsForecast                          # ValueError when P2O5 <= 0
    def sensitivity(self, chem) -> dict[str, float]                # change of Cs when one element rises by 1 % of its value
    def around(self, chem, spread: dict[str, float], n: int, seed: int) -> tuple[np.ndarray, np.ndarray]
        # n rocks (n, 7), each element normal with a relative sd in %, cut at 3 sd, and their predicted Cs (n,)

# twin/planner/profiles.py
@dataclass(frozen=True)
class Profile:
    chem: np.ndarray          # rock delivered to client A, 7 elements
    cs: float                 # predicted Cs, client A
    total: float              # $ per t of P2O5 in acid, whole chain, acid included
    plan: YearPlan

@dataclass
class Backward:
    demand: float
    mode: str                 # "at most" | "close to"
    reachable: bool
    lowest: float | None      # lowest Cs the chain can give client A; None when nothing delivers
    profiles: list[Profile]   # cheapest first
    best: Profile | None      # lowest total cost
    lowest_cs: Profile | None
    closest: Profile | None   # nearest to today's rock
    today: Profile            # the fixed recipe
    ranges: dict[str, tuple[float, float]]  # element -> lowest and highest over the set

def backward(params, demand, *, mode="at most", tolerance=0.005, others=3.12, n=300, seed=0, models=None) -> Backward
```

**Parameters:** `client.level_sd` 0.008 (t/t, min 0.001, max 0.03, Assumed); `client.phi_sd` 0.085 (×, min 0.01, max 0.3, Measured, "90 % range 0.26 to 0.54 over 36 months", confidential yes, as `client.phi`).

**How backward works.** For each pair of sulfate classes the plans form a polytope, so `n` profiles come from linear programs: (a) lowest cost; (b) lowest Cs of A; (c) smallest and largest value of each element of A's rock (a ratio: iterate on `sum t (c - v)` until v stops moving, 1e-6, at most 12 times); (d) random directions over the 7 elements, each scaled by its spread among the product classes, until a third of `n` is reached; (e) the rest: mixtures of 2 to 4 plans **of the same class pair** with Dirichlet weights. Evaluate each with `_evaluate`, drop duplicates (chemistry equal to 1e-6). "close to" adds the row `Cs of A >= demand - tolerance` and uses `demand + tolerance` as the ceiling. `closest`: among the simulated profiles, the one with the smallest sum over the elements of |difference with today's rock| ÷ today's value.

- [ ] **Step 1: Write the failing tests**

```python
def test_forward_matches_the_planner_and_its_parts_add_up(p):
    rng = np.random.default_rng(0)
    for _ in range(200):
        chem = p.base_chem("BT") * rng.uniform(0.9, 1.1, 7)
        f = CsModel(p).forward(chem)
        assert f.mean == pytest.approx(predict_cs(chem, p), abs=1e-12)
        assert f.formula == pytest.approx(cs_formula(chem, p), abs=1e-12)
        assert sum(f.parts.values()) == pytest.approx(f.mean, abs=1e-12)
        assert f.low < f.mean < f.high

def test_uncertainty_grows_away_from_the_reference(p): ...   # sd at F = reference + 0.2 is larger than at the reference
def test_only_four_elements_count(p):
    s = CsModel(p).sensitivity(ROCK)          # ROCK = [30.2, 50.0, 0.5, 2.0, 5.0, 6.0, 10.0]
    assert s["SiO2"] == s["CO2"] == s["Cd"] == 0 and s["CaO"] > 0 > s["P2O5"] and s["SO4"] < 0
def test_no_p2o5_is_refused(p): ...            # ValueError
def test_around_is_reproducible_and_centred(p): ...  # same seed equal; mean within 0.005 of forward(chem).mean for spreads of 1 %

def test_yearly_plans_are_unchanged(p): ...    # solve_year totals before and after the split of _solve_combo, 1e-9, written as literals

def test_backward_at_most(p, b306):            # b306 = backward(p, 3.06), module fixture
    assert b306.reachable and len(b306.profiles) >= 150
    assert all(x.cs <= 3.06 + 1e-6 and x.chem[0] >= 30.2 - 1e-6 for x in b306.profiles)
    assert all(CsModel(p).forward(x.chem).mean == pytest.approx(x.cs, abs=1e-6) for x in b306.profiles)
    assert b306.best.total == min(x.total for x in b306.profiles)
    assert b306.best.total == pytest.approx(solve_year(p, {"A": 3.06, "B": 3.12}).total, rel=1e-6)
    assert b306.lowest_cs.cs == pytest.approx(b306.lowest, abs=1e-6) and b306.lowest == pytest.approx(3.012, abs=0.002)
    for i, e in enumerate(ELEMENTS):
        low, high = b306.ranges[e]
        assert low < high and all(low - 1e-6 <= x.chem[i] <= high + 1e-6 for x in b306.profiles)

def test_backward_close_to(p): ...             # 3.10 +- 0.005: every Cs in [3.095, 3.105]
def test_backward_unreachable(p):              # 2.95
    b = backward(p, 2.95)
    assert not b.reachable and b.best is None and b.lowest == pytest.approx(3.012, abs=0.002)
    assert [x.cs for x in b.profiles] == pytest.approx([b.lowest])   # the nearest possible rock
def test_a_loose_demand_gives_the_cheapest_plan(p): ...  # 3.30: best.total equals solve_year(p, {"B": 3.12}).total
def test_backward_is_reproducible_and_quick(p): ...      # same seed, same chemistry; under 15 s
```

- [ ] **Step 2: Run; they fail.** - [ ] **Step 3: Forward.** - [ ] **Step 4: Split `_solve_combo`, then backward.**
- [ ] **Step 5: Focused tests (`test_cs_model.py`, `test_yearly.py`, `test_order.py`), whole suite, commit** `feat(twin): Cs model, forward from the elements and backward from a demanded Cs`.

---

### Task 3: Cs model page

**Files:** Create `webapp/views/cs_model.py`, `tests/twin/test_webapp_cs.py`; modify `webapp/app.py` (page "Cs model", after "Client order").

**Interfaces, consumed:** everything Task 2 produces; `run_order(ceiling_a, ceiling_b, acid_price, phi)` from `webapp/common.py`.

**The page.** `page_header("Cs model", ...)`, then two tabs.

*Elements → Cs.* Number inputs for the seven elements (keys `cs.P2O5` ... `cs.Cd`), a "Start from" choice (today's rock, or one of the six families) that fills them. Results: predicted Cs with its 90 % range, OCP's formula, sulfur view, a check against the ceiling in force. A bar chart of the four parts. A table "If this element rises by 1 %". A sentence: SiO₂, CO₂ and Cd do not enter OCP's formula. Below, "Simulate rocks around this one": one slider per element group (P₂O₅ and CaO; MgO and SO₄), 2,000 rocks, a histogram of Cs with the ceiling as a line and the share under it.

*Cs → profiles.* Number input "Cs demanded" (key `cs.demand`, 2.90 to 3.30, start 3.06), choice "At most" / "Close to", the other clients' ceiling. Chart: P₂O₅ against CaO of every profile, colour = total cost, the line of rocks whose Cs is exactly the demand (at the best profile's MgO and SO₄), marks for best, lowest Cs, closest, today's rock. Three cards with Cs, cost, CaO/P₂O₅, washed share. Table of the ranges, with the best profile's value and today's. The chosen card's recipe (mine, family, washing, Mt a year). Button "Run the best profile in the chain". If unreachable: one sentence with the lowest reachable Cs and a button that puts it, rounded up to 0.01 above, into the input.

Charts follow the existing pages (plotly, `theme="streamlit"`, same colours) and the `dataviz` skill: load it before writing a chart.

- [ ] **Step 1: Failing tests** with `AppTest`, as in `tests/twin/test_webapp_more.py`: opens without exception and shows `BANNER`; raising CaO raises the Cs shown; P₂O₅ at 0 gives a sentence, not an exception; demand 3.06 shows "3.060" and three cards; demand 2.95 shows "3.012" and no chart of profiles; demand 3.30 opens; "Run the best profile in the chain" opens the Chain page with `(0, "A", 3.06)` in `ceiling_changes`.
- [ ] **Step 2: Build the page.** Cache `backward` with `st.cache_resource(max_entries=32)`, keyed like `_answer` in `order.py`.
- [ ] **Step 3: Look at it**: both tabs, light and dark, 1,280 and 800 px wide, screenshots on a free port. Fix what reads badly.
- [ ] **Step 4: Tests, whole suite, commit** `feat(webapp): Cs model page, forward and backward`.

---

### Task 4: PI in real time, LIMS the next day

**Files:**
- Create: `twin/lab.py`, `tests/twin/test_lab.py`
- Modify: `twin/world.py`, `twin/run.py`, `twin/planner/rolling.py`, `twin/planner/checker.py`, `twin/policies.py`, `twin/data/parameters.csv`, `webapp/common.py` and the pages only where `weeks` gains empty values
- Test: existing tests of the planner's logic may receive `PERFECT` (see Global constraints)

**Interfaces, produced:**

```python
# twin/lab.py
LIMS_SD = np.array([0.3, 0.3, 2.0, 2.0, 2.0, 2.0, 5.0])  # relative error, %, per element (Assumed)

@dataclass(frozen=True)
class Sample:
    lot: str; stage: str; site: str; family: str; route: str
    day: int; day_known: int; chem: np.ndarray
    estimate: np.ndarray                                    # what the twin expected on the sampling day

class LabBook:
    """What the laboratory has told the planner, and its best estimate until then."""
    def __init__(self, params, seed, ledger): ...
    def take(self, lot: Lot, day: int) -> None                  # result = chem x (1 + error), known on day + lims_delay
    def known(self, lot: Lot) -> None                           # opening stock: analysed before the run, exact
    def believe(self, washing: Agent, ore=None) -> None         # each morning; ore(mine, family) -> chem or None
    def chem(self, lot: Lot, morning: int) -> np.ndarray        # the result if day_known <= morning, else the estimate
    def average(self, pile: Pile, morning: int) -> np.ndarray | None
    def mix(self, parts, morning: int) -> np.ndarray | None
    def results(self, day: int) -> list[Sample]                 # what became known on this day
    samples: list[Sample]
```

`World.lab`. `weeks` gains the column `day_known`; `measured`, `predicted` are NaN and `alarm` False until the result is in.

**Rules**
- New parameters, component `sensing`: `sensing.lims_delay` 1 (days, 0 to 7, Provided, "OCP: LIMS samples today, result the next day"); `sensing.lims_error` 1 (×, 0 to 5, Assumed).
- The error draws come from their own generator, `np.random.default_rng([seed, 2])`: the physical world does not change with the laboratory.
- PI is real time: the plan of day d reads the stock levels, stops and arrivals of that moment. LIMS: the plan of day d uses the results that came in that day, that is the samples of day d - 1. With the normal delay every lot in stock this morning has its result; the estimate serves the rock made today (shown, and kept in `Sample.estimate`) and planning when `lims_delay` is 2 or more.
- Estimate of a lot whose result is not in: ore → `ore(mine, family)` when given, else the last result known this morning for that mine and family, else the base chemistry; product → `washing.transform` of the mix of its parents' estimates; batch → the mix of its parents.
- `World.run_day` takes a sample of every lot of stage `screening`, `washing` and `blending` made that day.
- `_network`, `_horizon`, `LocalRules`, the checker and the weekly prediction read chemistry only through `world.lab`.
- The weekly Cs result of the week closed on day d is treated at the end of day d + delay: prediction from what the laboratory knows by then, alarm, correction a week after the alarm, as today. `Run` gets `lab: LabBook = field(repr=False)`.
- The planner expects rail delays: `_horizon` spreads rail arrivals over t + 1, t + 2 and t + 3 with `transport.rail_same_day`, `rail_next_day` and the rest; the checker replays the same expectation in its own code.

- [ ] **Step 1: The rail expectation first**, with its test, in a commit of its own. Then, before the laboratory exists, record `summary()` of `simulate("normal", "Coordinator with margin", 21, 0)`, `simulate("mea_stop", "Local rules", 30, 0)` and `simulate("weak_plants", "Fixed recipe", 84, 1)` as literals.
- [ ] **Step 2: Write the failing tests**

```python
def test_perfect_laboratory_gives_the_old_runs(): ...   # PERFECT: the three literals of step 1, rel 1e-9
def test_todays_result_is_yesterdays_sample():          # a lot sampled on day 4: estimate during day 4, result on the morning of day 5;
                                                         # with lims_delay 2, estimate on day 5, result on day 6
def test_estimates_before_results(p): ...               # ore: last known result; product: transform of the parents; batch: mix
def test_planner_is_blind_to_unmeasured_chemistry():    # lims_delay 2, two worlds, same seed; in one, the true chemistry and the pending
                                                         # result of yesterday's lots are changed by 5 %: solve_rolling gives the same orders
def test_planner_reads_results_not_the_truth():         # lims_delay 1: the true chemistry of the stocks changed by 5 %, results unchanged: same orders
def test_the_physical_world_ignores_the_laboratory(): ...  # "Fixed recipe": days equal for lims_error 0 and 5
def test_weekly_result_arrives_the_next_day():          # days=7: one week, measured is NaN; days=8: measured is a number, day_known == 7
def test_no_weekly_result_when_the_run_is_shorter(): ... # days=1 and days=6 finish, weeks is empty
def test_delay_costs_something_but_not_much(): ...      # normal, 42 days: cost with the default laboratory within 2 % of PERFECT
def test_rail_delays_are_expected(): ...                # share of rail arrivals in _horizon: 0.75, 0.24, 0.01
```

- [ ] **Step 3: Implement.** - [ ] **Step 4: Existing tests; `PERFECT` where the planner's logic is tested.** List in the report every test that received it and why.
- [ ] **Step 5: Pages with empty results** say "not known yet". - [ ] **Step 6: Whole suite, commit** `feat(twin): plans use only what PI and LIMS have reported`.

---

### Task 5: History of every component

**Files:** Create `twin/history.py`, `webapp/history_tab.py`, `tests/twin/test_history.py`; modify `webapp/common.py` (save after a new run), `webapp/views/component.py` (tabs), `tests/twin/test_webapp_more.py` if a label moves.

**Interfaces, produced:**

```python
COLUMNS = ["component", "source", "tag", "site", "value", "unit", "day", "day_known", "text"]
SOURCES = ("PI", "LIMS", "decision", "event", "learned")

def records(run: Run) -> pd.DataFrame        # everything one run recorded, COLUMNS
class Store:
    def __init__(self, path: Path = DEFAULT)  # twin/saved/history.db; creates folder and tables; schema number in user_version
    def save(self, run: Run, key: str) -> int # same key replaces; keeps the last KEEP = 30 runs
    def runs(self) -> pd.DataFrame            # id, scenario, policy, seed, days, saved
    def read(self, run_id: int, component: str, known_by: int | None = None) -> pd.DataFrame
```

**What each component records** (PI same day, LIMS on `day_known`): deposit: LIMS ore chemistry per mine and family; extraction: PI mined, decision ordered; screening: PI out; raw stock: PI level per mine; washing: PI fed, per route, rejects, running, decision ordered feed, LIMS product; drying: PI dried; blending: PI shipped per client, LIMS batch chemistry; transport: PI per corridor, running; client: PI stock, days held, missing, LIMS weekly Cs, decision predicted Cs; investigator: event texts; coordinator: decision rows of each plan (reason, status, predicted Cs, cost). Ledger events go to their component. The `washed` events are left out (already in PI).

- [ ] **Step 1: Failing tests:** every component of `CHAIN_ORDER` has at least one record in an 8-day run; LIMS rows have `day_known == day + 1`, PI rows `day_known == day`; mined tonnes of the records add up to `days.ore_t`; `save` then `read` gives the same rows; the same key replaces; run 31 removes the oldest; `known_by=3` hides later results; a file with another schema number is renamed to `history.old.db` and a new one starts; a file that cannot be opened makes `save` return 0 after one warning, and `get_run` still returns the run; two stores on the same file can write one after the other.
- [ ] **Step 2: Engine.** - [ ] **Step 3: Page.** The component page gets tabs: Now, History, Parameters, Try it alone. History: choose tag and site, line chart over the days (LIMS as points), "What was known on day" slider with the not-yet-known points hollow, the estimate of the sampling day next to the result that came the next day, events and decisions as a table, a choice of earlier saved runs to compare, a CSV download. The other tabs keep their widgets and keys.
- [ ] **Step 4: Look at it** (free port, screenshots of washing, deposit and client). - [ ] **Step 5: Whole suite, commit** `feat(twin): every component records its history`.

---

### Task 6: Online learning (engine)

**Files:** Create `twin/learning.py`, `tests/twin/test_learning.py`; modify `twin/run.py`, `twin/history.py` (learned rows, versions), `twin/policies.py` only if a policy needs the beliefs.

**Interfaces, produced:**

```python
# twin/learning.py
@dataclass
class Beliefs:
    ore: dict[str, tuple[np.ndarray, np.ndarray]]   # mine -> mean and sd of log(result / base), 5 elements
    gain: dict[str, tuple[float, float]]            # "Daoui LS" -> mean and sd of the factor on the table's gain
    delay: tuple[float, float, float]               # counts of 1, 2 and 3 days
    cs_mean: tuple[float, float]; cs_cov: np.ndarray  # (level, phi), 2 x 2
    @classmethod
    def start(cls, params) -> Beliefs               # the parameter file, with its uncertainty
    def apply(self, params) -> Params               # washing table x gain, rail shares, client.level, client.phi, inside min and max
    def rows(self) -> list[dict]                    # component, name, value, sd, unit
    def to_json(self) -> str
    @classmethod
    def from_json(cls, text, params) -> Beliefs     # ValueError in plain words: unknown or missing mine or plant, value not finite or out of limits

class Learner:
    def __init__(self, params, beliefs: Beliefs | None = None)
    beliefs: Beliefs
    trace: list[dict]                               # day, component, name, value, sd, results (count so far)
    def morning(self, world, day) -> None           # takes in what became known up to this morning and was not taken yet
    def cs_result(self, client, formula, measured) -> None
    def alert(self) -> None                         # sd of the Cs level back to 0.03
    def ore(self, mine, family) -> np.ndarray
    def cs_sd(self, formula: float) -> float        # sd of level + phi (formula - reference), without plant noise

# twin/run.py
simulate(..., learning: bool = False, beliefs: Beliefs | None = None)
Run.learner: Learner | None

# twin/history.py, class Store
save_version(beliefs, note, run) -> int; versions() -> pd.DataFrame; version(id, params) -> Beliefs
```

**The models**
- *Ore*, per mine and element, on y = mean over the day's families of log(result ÷ base): state persistence `deposit.slow_persistence`, stationary sd `SLOW_SD`, observation sd = √((`deposit.fast_multiplier` × `FAST_SD`)² + LIMS² ÷ families), all × `deposit.variation`, in %. `ore()` = base × exp(mean); CO2 and Cd stay at base. Missing days: predict only.
- *Gain*, per plant and route: observation = (P2O5 of the product's result − P2O5 of the feed's mix) ÷ the table's gain, for products whose parents all have results; sd = √(`washing.variation`² + (LIMS error of both ÷ gain)²); prior N(1, 0.15²); drift 0.005 per day; kept in [0.3, 1.2].
- *Delay*: prior counts 20 × (0.75, 0.24, 0.01) from the file; + 1 per rail batch arrived.
- *Cs*: prior mean (`client.level`, `client.phi`), sd (`client.level_sd`, `client.phi_sd`). Result t of a client: use y_t − ρ y_{t−1} against (1 − ρ) and F_t − ρ F_{t−1} (first result: plain), noise sd `client.noise` × √(1 − ρ²), ρ = `client.noise_persistence`; F from the laboratory's chemistry minus the reference; level drift 0.002 per week.
- In `_Loop`: each morning `learner.morning`, then planner = `beliefs.apply(base planner)`; `world.lab.believe(washing with the planner's parameters, learner.ore)`. With learning, `_correct` is not used: an alarm calls `learner.alert()` and logs an event of kind "learning".
- A price, demand or other announced change still reaches the planner.

- [ ] **Step 1: Failing tests**

```python
# Simulations below use "Fixed recipe" or "Local rules" unless a planner is named: they are fast.
def test_ore_estimate_beats_yesterdays_result(): ...     # normal, 60 days, seeds 0 to 2: rms error on P2O5 of the same day's ore (no result yet) at
                                                          # least 10 % below that of the last known result
def test_learns_weak_washing(): ...                      # weak_washing, 42 days: every gain used more than 10 days within 0.08 of 0.70,
                                                          # sd below 0.06
def test_learns_the_rail_delays(): ...                   # simulated arrivals 0.5 / 0.4 / 0.1, 2,000 batches: shares within 0.05
def test_learns_a_shifted_cs_level(): ...                # 40 results made with level + 0.04: level within 2 sd and 0.015
def test_weak_plants_keeps_the_ceiling_better(): ...     # weak_plants, coordinator with margin, 56 days, seed 0: not more weeks above
                                                          # with learning than without (84 days, seeds 0 to 2: once, in the report)
def test_uncertainty_shrinks_and_alert_widens_it(): ...
def test_learned_values_stay_in_their_limits(): ...      # absurd results (gain 5, Cs 4.5) never leave min and max
def test_learning_is_reproducible_and_off_by_default(): ...  # two runs equal; learning=False has learner None and the Task 4 results
def test_a_version_starts_the_next_run(tmp_path): ...    # save, read, start: first plan uses the saved gain
def test_bad_versions_are_refused(p): ...                # missing mine, NaN, gain 3: ValueError, each with its own sentence
```

- [ ] **Step 2: Implement.** - [ ] **Step 3: Learned rows in `records()`** (source `learned`, `text` = "± sd"). - [ ] **Step 4: Whole suite, commit** `feat(twin): models learn online from PI and LIMS results`.

---

### Task 7: Learning on the platform

**Files:** Create `webapp/views/learning.py`, `webapp/learned_chart.py`, `tests/twin/test_webapp_learning.py`; modify `webapp/app.py` (page "Learning", after "Components"), `webapp/common.py`, `webapp/views/component.py`, `webapp/views/cs_model.py` (uses the version's Cs response when one is chosen).

**The platform.** Sidebar: switch "Models learn during the run" (key `learning`, on by default) and "Start from" (parameter file, or a saved version). Both are part of the run's cache key and of "Reset to defaults". Page "Learning": what was learned in this run (table: value at the start, value on the chosen day ± sd, number of results, source PI or LIMS); chart of one value over the days with its 90 % band, the file's value as a line, and the twin's true value as a dashed line labelled "true value in the twin, hidden from the planner"; versions: note + "Save as a version", table of versions, "Start the next runs from this version", "Back to the parameter file". Components page: the same chart under a "Learning" tab for the four components that learn (deposit, washing, transport, clients).

- [ ] **Step 1: Failing tests:** the page opens with learning on and off; saving makes version 1 and choosing it changes the run's start; a broken version row shows its sentence and the run starts from the file; reset goes back to the file and learning on; tests use a temporary store (`TWIN_HISTORY` environment variable, read in `twin/history.py`).
- [ ] **Step 2: Build.** - [ ] **Step 3: Look at it** (screenshots, light and dark). - [ ] **Step 4: Whole suite, commit** `feat(webapp): learned values over time, versions and the way back`.

---

### Task 8: Trying uncertain washing routes (Thompson sampling)

**Files:** Modify `twin/learning.py`, `twin/run.py`, `twin/policies.py`, `twin/planner/rolling.py`, `webapp/common.py`, `webapp/views/learning.py`; create `tests/twin/test_washing_trials.py`.

**Why.** A washing gain is only learned for routes in use. A route the plan avoids stays uncertain for ever, even if it became better.

**Interfaces, produced:**
- `Beliefs.draw(rng: np.random.Generator) -> Beliefs`: the same beliefs with each washing gain drawn from its normal law, kept in [0.3, 1.2]. Everything else unchanged.
- `simulate(..., explore: bool = False)`; needs `learning=True`, else ValueError in plain words.
- `Plan.trial: dict[str, float] | None`: the drawn gains the plan used; None when the plan used the mean.

**Rules**
- The draw is made at the first plan of each calendar week and kept for that week. Generator: `np.random.default_rng([seed, 3])`.
- The draw changes only the planner's washing table, that is what it expects of ore not washed yet. Rock already analysed keeps its result.
- **Guard:** the plan made with the draw is checked with the mean beliefs. If any client-week of its horizon is above the ceiling with them, or tonnes are missing that the mean plan delivers, the plan made with the mean is used and an event says "washing trial not used this week".
- Only the coordinators explore. Event kind "trial" when a plan sends ore to a route that the mean plan does not use.

- [ ] **Step 1: Failing tests:** a draw changes only the gains and stays in the limits; same seed, same run; `explore=False` gives exactly the runs of Task 6; `explore=True` without learning is refused; a made-up belief whose optimistic draw would break the ceiling falls back to the mean plan and logs it; with a route made truly better than the file says (gain 1.2 for full washing, prior 1.0, sd 0.15), 56 days with trials end with a smaller sd on that route than without; over those 56 days no client-week is above the ceiling that is not above without trials.
- [ ] **Step 2: Engine.** - [ ] **Step 3: Platform:** under "Models learn during the run", a switch "Try uncertain washing routes" (off by default), and on the Learning page the list of trials: week, route, what was expected, what LIMS found.
- [ ] **Step 4: Whole suite, commit** `feat(twin): washing plants try uncertain routes to learn them`.

---

### Task 9: Reinforcement learning of the weekly strategy

**Files:** Create `twin/strategy.py`, `twin/train_strategy.py`, `tests/twin/test_strategy.py`; modify `twin/planner/rolling.py`, `twin/planner/rolling_rows.py`, `twin/policies.py`, `twin/run.py`.

**Interfaces, produced:**

```python
# twin/strategy.py
MARGINS, STOCKS, RICH = (0.004, 0.007, 0.010, 0.015), (0.85, 1.0, 1.15), (0.0, 4.0, 8.0)
@dataclass(frozen=True)
class Strategy: margin: float = 0.010; stock: float = 1.0; rich: float = 0.0
TODAY = Strategy()
FEATURES: tuple[str, ...]     # "bias", "jorf_days", "head_tanks", "rich_left", "tightness", "last_cs", "pipeline_stop", "other_stop", "cs_uncertainty"
@dataclass
class Known:                  # kept by the run loop, data known this morning
    measured: dict[str, float | None]; last_alert: int | None; cs_sd: float
def observe(world, params, known) -> np.ndarray
def allowed(world, known) -> list[Strategy]
class LinearQ:                # Q(s, a) = s . (w_margin[a1] + w_stock[a2] + w_rich[a3])
    def value(self, obs, strategy) -> float
    def best(self, obs, options) -> Strategy          # ties go to TODAY, then to the first
    @classmethod
    def fit(cls, transitions, gamma=0.95, ridge=1.0, iterations=40) -> LinearQ   # transition = (obs, strategy, reward, next_obs, next_options | None)
def load_strategy(path=DATA) -> LinearQ | None       # None when missing, unreadable or not promoted

# twin/policies.py
class LearnedStrategy(Coordinator): name = "Learned strategy"   # chooses at the first plan of each calendar week, keeps it for the week
Plan.strategy: Strategy | None
# twin/planner/rolling.py
solve_rolling(..., strategy: Strategy | None = None, quick: bool = False)
quick_buckets(day) -> tuple[int, ...]   # this week in steps of 2 (a last step of 1), then the next week in 2, 2, 3 if nothing finer, then weeks, about 28 days; no bucket crosses a week
```

In the rows: `stock` multiplies the treated and Jorf targets (cut at 95 % of capacity); `rich` is added to the cost of mining THT and HTN-HTM in the objective only, never in the money reported. `POLICIES` contains `LearnedStrategy` only when `load_strategy()` gives one.

**Training** (`python -m twin.train_strategy --rounds 4 --episodes 64 --days 84 --workers 8 --out twin/data/strategy.json`): scenarios drawn evenly from all, seeds from 1,000 up, learning on, quick plans, no counter-offers. Reward of a week = −[Δcost per t + 20 × Δclient-weeks above + missing cost per t] against `TODAY` on the same scenario and seed (Δ = this run − that run; "above" is the twin's truth); the last week adds the value of the difference in stocks (treated and Jorf tonnes × 30 $/t ÷ the week's P2O5). Round 1 random among `allowed`, then 30 % random. Transitions are appended to `twin/saved/training/` after each round, so a stopped training goes on where it was (`--resume`).

**Trial** (`python -m twin.train_strategy --trial --repeats 5 --days 90`): full plans, every scenario, seeds 0 to 4 (never used in training), against "Coordinator with margin", both with learning on. A third arm, "Coordinator with margin" with washing trials, is measured the same way; its own verdict `trials_promoted` follows the same rule and decides whether the platform's switch is on by default. Writes `trial` (per scenario: cost, weeks above, missing, both policies) and `promoted` into the file: true only if the mean cost is lower, total client-weeks above not higher and total missing tonnes not higher by more than 0.1 %.

- [ ] **Step 1: Failing tests:** `LearnedStrategy` with weights that always pick `TODAY` gives exactly the orders of "Coordinator with margin"; `LinearQ.fit` finds the known best action in a made-up two-state problem; masks (no margin below 0.010 within 14 days of an alert or with `cs_sd` above 0.010; no stock above 1 when a stock is over 90 % full); `observe` gives the same numbers when the unmeasured chemistry changes; `stock=1.15` raises the stocks and `rich=8` lowers the tonnes of THT and HTN-HTM mined over 28 days without missing tonnes; reported cost does not contain the rich-ore value; `quick_buckets(d)` for d = 0 to 13 covers 26 to 31 days and no bucket crosses a week; a 2-episode, 1-round, 14-day training writes a file that `load_strategy` reads as None (not promoted); no file: `POLICIES` has four policies and the platform opens.
- [ ] **Step 2: Planner settings and `LearnedStrategy`.** - [ ] **Step 3: `LinearQ`, training, trial.** - [ ] **Step 4: Whole suite, commit** `feat(twin): reinforcement learning of the weekly strategy`.

---

### Task 10: Training, trial and result on the platform

**Files:** `twin/data/strategy.json` (made by the commands above), `webapp/views/bench.py` or `webapp/views/learning.py` (section "Learned strategy"), tests.

- [ ] **Step 1:** Run the training, then the trial (long: in the background, with the log in the workspace). No tuning on the trial's seeds: if the trial fails, at most one change of the training set-up, decided from the training runs alone, then one last trial on seeds 5 to 9. The result is kept as it is.
- [ ] **Step 2:** Section "Learned strategy": what it decides, the reward per round, the trial against the coordinator per scenario, the verdict in one sentence (promoted or not, and why). On the Chain page the plan in force shows the week's three settings when the policy has them.
- [ ] **Step 3:** Tests for both verdicts with small files; look at the page; commit `feat(twin): trained weekly strategy and its trial`.

---

### Task 11: Bench, README, documents

- [ ] **Step 1:** `twin/bench.py`: learning on (column `learning`), the learned strategy if promoted; run every scenario, 90 days, 3 seeds; commit the new `bench_results.csv`. Correct each scenario's `shows` text from these runs.
- [ ] **Step 2:** README: the mine, PI and LIMS, history, learning, versions, strategy, Cs model, commands, limits (spec section 12), a 10-minute demo.
- [ ] **Step 3:** Both PDFs (`docs/`, untracked) updated from their sources in the first workspace: new agents' models; sets with four mines, the estimate of unknown chemistry, the backward problem, the learning updates, the Q-function. No confidential value printed; formulas checked against the code as before.
- [ ] **Step 4:** Whole suite; commit `docs(twin): learning, history, Cs model and new results`.

## Self-review

Spec sections 4 to 9 map to Tasks 1, 4, 5, 6 and 7, 8 to 10, 2 and 3; section 10 to the order of tasks (milestones after Tasks 3, 5, 7, 10, 11). Types used by later tasks (`LabBook`, `Beliefs`, `Learner`, `Known`, `Strategy`, `Store`) are defined where first produced.
