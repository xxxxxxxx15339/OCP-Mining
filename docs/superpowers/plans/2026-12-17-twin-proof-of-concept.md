# Mine-to-Chemistry Twin Proof of Concept: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local web platform where the whole chain, from mine to acid plant, runs day by day on synthetic data, with one small replaceable model per agent, a coordinator that respects a Cs ceiling, and counter-offers.

**Architecture:** A pure-Python engine (`twin/`) holds parameters, lots, agents, two planners (yearly for client orders, rolling 28 days for daily runs) and a deterministic simulation. A Streamlit app (`webapp/`) only reads engine results. Every agent implements one interface and is created through a registry, so a better model can replace it later without touching anything else.

**Tech Stack:** Python 3.14, numpy 2.5.5, scipy 1.18.1 (HiGHS via `scipy.optimize.milp`), pandas 3.1.2, streamlit 1.68.0, plotly 7.2.0, pytest 9.2.0. All are already installed in `.venv`.

**Spec:** `docs/superpowers/specs/2026-12-17-mine-to-chemistry-twin-design.md`

## Global Constraints

- Work on branch `twin-poc`. Never push. Never commit to `main`.
- Stage files by explicit path. Never `git add .`, `-A` or `-a`: the repository root holds confidential untracked archives.
- Every commit message ends with a blank line and `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- Run everything from the repository root with `.venv/bin/python`. Tests: `.venv/bin/python -m pytest tests/twin -q`.
- Do not modify any existing Python file. `simulator.py` is imported as is. Day 1 to day 5 modules are frozen by checksum.
- Do not read the raw OCP workbooks and do not copy values from them. All numbers come from this plan and the spec.
- Public interfaces use **dry tonnes** and **days**. Chemistry is % of dry mass; Cd is in ppm. Yearly capacities in the parameter file are in Mt/y; `per_day = Mt × 1e6 / 365`.
- Cs is t H₂SO₄ per t P₂O₅ everywhere. Sulfur is only a display value: `cs × 32/98`.
- A plan above a client's ceiling is never executed. It is only shown as a counter-offer.
- Minimise total cost with sulfuric acid included. Never push Cs down for its own sake.
- Ratios (CaO/P₂O₅) are recomputed after mixing, never averaged.
- Labels are exactly `Provided`, `Measured`, `Published`, `Science`, `Assumed`.
- Every page shows the text `Synthetic data. Costs are assumptions, not OCP figures.`
- Same seed and same parameters give identical results. Use `numpy.random.Generator` objects passed in; no global random state.
- Simple code over general code. This is a proof of concept.

**Differences from the spec, decided for the proof of concept:** Streamlit instead of React; flat demand instead of the 2023 monthly profile; 7 elements instead of 17; a fixed one-day pipeline lead; no mine ramp limit; investigator is a fixed text, no LLM; protective extraction, public mode, calcination, "look inside" models and the blending benchmark come later. SciPy was timed: the full 28-day problem (10,704 unknowns, 24 binaries) solves in under 1 second, so the spec's 28-day horizon is kept.

## Review Focus

1. A client asks for an impossible or meaningless ceiling (2.0, or 4.0): expect a clear status and a counter-offer or a normal plan, never a traceback. Owner: Task 4.
2. An outage longer than the stocks last (pipeline stopped 20 days): the run finishes and reports missing tonnes. Owner: Task 6.
3. A slider value that makes a washing reject negative: refused with the element's name. Owner: Task 2.
4. Zero tonnes (empty pile, zero feed in "try it alone", a client that received nothing in a week): no division by zero and no NaN shown. Owner: Tasks 1, 3 and 5.
5. The user changes scenario, policy or length while looking at a late day: the page clamps the day and does not crash. Owner: Task 7.

## File map

```
requirements-twin.txt          -r requirements.txt + streamlit, plotly
twin/constants.py              names: elements, families, mines, plants, arcs, routes, clients, corridors
twin/params.py  twin/data/*.csv   parameter file, tables, validation, overrides
twin/chemistry.py              OCP formula, prediction, ceiling conversion, sulfur view
twin/lot.py                    Lot, blend, Pile
twin/ledger.py                 events, balance checks, lot trace
twin/agents/base.py            Agent, Offer, Target, registry
twin/agents/{deposit,extraction,screening,raw_stock,washing,drying,blending,transport,client,investigator}.py
twin/planner/network.py        one description of the chain shared by both planners
twin/planner/yearly.py  order.py  rolling.py  checker.py
twin/policies.py  scenarios.py  world.py  run.py  bench.py  export.py
webapp/app.py  common.py  chain_map.py  views/{chain,component,order,bench,trace,parameters}.py
tests/twin/test_*.py
```

---

### Task 1: Parameters, chemistry, lots and ledger

**Files:**
- Modify: `.gitignore` (append `/twin_private/`, `/*.zip`, `/twin/saved/`)
- Create: `requirements-twin.txt`, `twin/__init__.py`, `twin/constants.py`, `twin/params.py`, `twin/chemistry.py`, `twin/lot.py`, `twin/ledger.py`, `twin/data/parameters.csv`, `twin/data/families.csv`, `twin/data/washing.csv`, `twin/data/mixes.csv`
- Test: `tests/twin/test_params.py`, `tests/twin/test_chemistry.py`, `tests/twin/test_lot.py`

**Interfaces:**
- Consumes: `simulator.simulate` (repository root).
- Produces:

```python
# constants.py
ELEMENTS = ("P2O5", "CaO", "MgO", "SO4", "SiO2", "CO2", "Cd")
FAMILIES = ("THT", "HTN-HTM", "MT", "BTR", "BT", "TBT")
MINES = ("SC", "BA", "MEA")                       # Sidi Chennane, Beni Amir, MEA
PLANTS = ("Daoui", "BeniAmir", "MEA")
ARCS = (("SC", "Daoui"), ("SC", "BeniAmir"), ("BA", "BeniAmir"), ("MEA", "MEA"))
ROUTES = ("bypass", "LS", "LF")
CLIENTS = ("A", "B", "EXPORT")                    # A = client under negotiation, B = all others
CORRIDORS = ("pipeline", "rail")
SITE_NAMES: dict[str, str]                        # display names
# a product class is ("Daoui", "BT", "LS") or ("direct", "SC", "BT")

# params.py
class Params:
    table: pd.DataFrame                            # parameters.csv, indexed by id
    families: dict[str, np.ndarray]                # family -> shape (7, 2): low, high
    washing: dict[tuple[str, str, str], np.ndarray]  # (plant, family, "LS"|"LF") -> 7 signed changes
    mixes: dict[str, np.ndarray]                   # mine -> 6 shares summing to 1
    def __getitem__(self, id: str) -> float
    def with_overrides(self, changes: dict[str, float]) -> "Params"   # new object; ValueError outside [min, max] or unknown id
    def base_chem(self, family: str) -> np.ndarray  # middle of the range
def load(folder: Path | None = None) -> Params     # ValueError if a row has no unit, label or source, or an unknown label

# chemistry.py
def cs_formula(chem: np.ndarray, p: Params) -> float
def predict_cs(chem: np.ndarray, p: Params) -> float           # level + phi * (formula - reference)
def ceiling_on_formula(ceiling: float, p: Params, margin: float = 0.0) -> float
def max_ratio(ceiling: float, p: Params, so4_ratio: float = 0.0625) -> float
def acid_coefficients(p: Params) -> tuple[float, float, tuple[float, float, float]]  # A, B, (H32, H35, H38)
def to_sulfur(cs: float) -> float

# lot.py
@dataclass(frozen=True)
class Lot:
    id: str; stage: str; site: str; family: str; route: str
    day_made: int; day_available: int; tonnes: float
    chem: np.ndarray; cost_usd: float
    parents: tuple[tuple[str, float], ...] = (); history: tuple[str, ...] = ()
def blend(parts: list[tuple[Lot, float]]) -> tuple[np.ndarray, float, float]   # chem, tonnes, cost; zeros if no tonnes
class Pile:
    def add(self, lot: Lot) -> None
    def tonnes(self, day: int | None = None) -> float           # only lots available on `day` if given
    def average(self) -> np.ndarray | None                      # None when empty
    def withdraw(self, tonnes: float, day: int, mode: str = "oldest") -> list[tuple[Lot, float]]  # "oldest"|"newest"|"mixed"; gives what exists

# ledger.py
class BalanceError(ValueError): ...
class Ledger:
    lots: dict[str, Lot]; events: list[dict]
    def new_id(self, prefix: str, day: int) -> str              # deterministic, e.g. "LAV-MEA-0021-03"
    def register(self, lot: Lot) -> Lot
    def event(self, day: int, stage: str, kind: str, text: str, **data) -> None
    def check_transform(self, inputs, outputs, rejects, where: str) -> None   # lists of (Lot, tonnes); dry mass and each element, relative error < 1e-6
    def trace(self, lot_id: str) -> list[dict]                  # the lot and every ancestor, with "depth", "share_t", and the Lot fields
```

`parameters.csv` columns: `id,component,name,value,unit,min,max,label,source,confidence,confidential,note`. `component` is the part of the id before the first dot. `confidence` is `high`, `medium` or `low`. Use exactly these rows (source wording from spec section 8):

| id | value | unit | min | max | label |
|---|---|---|---|---|---|
| deposit.variation | 1 | × | 0 | 2 | Measured |
| deposit.slow_persistence | 0.985 | per day | 0.9 | 0.999 | Measured |
| deposit.fast_multiplier | 2.0 | × | 0 | 4 | Measured |
| deposit.reach_days | 120 | days | 5 | 365 | Assumed |
| extraction.capacity.SC / .BA / .MEA | 19.0 / 5.5 / 10.0 | Mt/y | 0 | 40 | Assumed / Published / Assumed |
| extraction.min_rate | 0.40 | fraction | 0 | 0.8 | Assumed |
| extraction.tilt | 0.50 | fraction | 0 | 1 | Assumed |
| extraction.cost.THT … .TBT | 30, 28, 26, 24, 22, 20 | $/t | 5 | 80 | Assumed |
| screening.loss | 0 | fraction | 0 | 0.10 | Assumed |
| raw_stock.capacity.SC / .BA / .MEA | 725 / 900 / 690 | kt | 50 | 2000 | Published |
| raw_stock.start | 0.50 | fraction | 0.1 | 0.9 | Assumed |
| raw_stock.holding | 0.02 | $/t/day | 0 | 0.1 | Assumed |
| washing.capacity.Daoui / .BeniAmir / .MEA | 6.7 / 12.0 / 11.3 | Mt/y | 0 | 20 | Published |
| washing.link.Daoui / .BeniAmir | 11.0 / 11.0 | Mt/y | 0 | 20 | Published |
| washing.recovery.LS / .LF | 0.902 / 0.80 | fraction | 0.5 | 0.99 | Published |
| washing.cost.bypass / .LS / .LF | 2 / 5 / 12 | $/t ore | 0 | 40 | Assumed |
| washing.gain_scale | 1 | × | 0.3 | 1.2 | Provided |
| washing.variation | 0.10 | fraction | 0 | 0.3 | Assumed |
| washing.stock_capacity | 1200 | kt | 100 | 3000 | Published |
| washing.stock_start | 0.25 | fraction | 0.05 | 0.9 | Assumed |
| drying.capacity | 16.9 | Mt/y | 0 | 40 | Published |
| drying.cost | 4.5 | $/t | 1 | 20 | Published |
| blending.floor.acid / .export | 30.2 / 31.0 | % P₂O₅ | 26 | 34 | Provided / Published |
| transport.pipeline_capacity | 31.0 | Mt/y | 0 | 40 | Published |
| transport.pipeline_volume | 106000 | m³ | 50000 | 200000 | Published |
| transport.pipeline_flow | 4000 | m³/h | 2700 | 4000 | Published |
| transport.solids | 0.60 | fraction | 0.55 | 0.62 | Published |
| transport.grain_density | 2.6 | t/m³ | 2.4 | 3.2 | Published |
| transport.cost.pipeline / .rail | 1 / 8 | $/t | 0 | 30 | Published |
| transport.rail_same_day / .rail_next_day | 0.75 / 0.24 | probability | 0 | 1 | Measured |
| transport.rail_to_acid | 1 | 0 or 1 | 0 | 1 | Assumed |
| transport.export_rail_min | 0.50 | fraction | 0 | 1 | Assumed |
| transport.water.pipeline / .rail | 1.60 / 0.25 | m³/t | 0 | 5 | Published |
| transport.power.pipeline / .rail | 27.7 / 16.7 | kWh/t | 0 | 100 | Published |
| transport.fuel.pipeline / .rail | 1.4 / 16.0 | L/t | 0 | 50 | Published |
| client.eta | 0.925 | fraction | 0.90 | 0.941 | Provided |
| client.phi | 0.42 | × | 0.1 | 1 | Measured |
| client.level | 3.155 | t/t | 3.0 | 3.3 | Measured |
| client.reference | 3.141 | t/t | 3.0 | 3.3 | Measured |
| client.density | 1270 | g/L | 1200 | 1350 | Provided |
| client.k | 0.25 | – | 0.2 | 0.3 | Provided |
| client.noise | 0.013 | t/t | 0 | 0.03 | Measured |
| client.noise_persistence | 0.85 | per week | 0 | 0.99 | Measured |
| client.hidden | 0 | t/t | -0.1 | 0.1 | Assumed |
| client.demand | 5.098 | Mt P₂O₅/y | 2 | 7 | Published |
| client.share_A | 0.40 | fraction | 0.05 | 0.95 | Assumed |
| client.export | 4.2 | Mt/y | 0 | 8 | Published |
| client.stock_capacity / .stock_start | 137 / 90 | kt | 10 | 1000 | Assumed |
| client.export_capacity / .export_start | 250 / 30 | kt | 5 | 1000 | Published / Assumed |
| client.ceiling | 3.08 | t/t | 2.5 | 3.5 | Provided |
| coordinator.acid_price | 112 | $/t | 60 | 400 | Published |
| coordinator.replan_days | 7 | days | 1 | 14 | Assumed |
| coordinator.counter_step | 0.05 | t/t | 0 | 0.10 | Assumed |
| coordinator.min_saving | 0.5 | $/t P₂O₅ | 0 | 20 | Assumed |
| coordinator.margin | 0 | t/t | 0 | 0.05 | Measured |
| coordinator.missing_cost | 2000 | $/t P₂O₅ | 500 | 10000 | Assumed |

`families.csv` (`family,element,low,high`) and `washing.csv` (`plant,family,element,LS,LF`) come from spec Appendix A. Use 24.7117 as the low P₂O₅ of TBT. P₂O₅ changes are points; the others are signed fractions. Daoui and BeniAmir share one table. For MEA, P₂O₅ is the MEA column and every other fraction is the common value × 1.1. `mixes.csv` (`mine,family,share`) is in spec section 8.1 (percent, divide by 100).

- [ ] **Step 1: Write the failing tests**

```python
# test_params.py
def test_defaults_load():  p = load(); assert p["client.phi"] == 0.42 and p["washing.recovery.LS"] == 0.902
def test_every_row_is_documented():  t = load().table; assert t[["unit", "label", "source"]].notna().all().all() and set(t["label"]) <= {"Provided","Measured","Published","Science","Assumed"}
def test_mixes_sum_to_one():  assert all(abs(m.sum() - 1) < 1e-12 for m in load().mixes.values())
def test_override_returns_a_new_object():  p = load(); q = p.with_overrides({"client.phi": 1.0}); assert (p["client.phi"], q["client.phi"]) == (0.42, 1.0)
def test_override_refuses_unknown_and_out_of_range():  # {"client.ph": 1} and {"client.phi": 3} each raise ValueError naming the id
def test_missing_source_is_refused(tmp_path):  # copy twin/data, blank one source, load(tmp_path) raises ValueError naming the id

# test_chemistry.py   chem order is ELEMENTS
def test_contractual_point():  chem = [30.2, 50.5, 0.4, 1.7, 0, 0, 0]; assert cs_formula(chem, load()) == pytest.approx(3.12152523, abs=1e-8)
def test_case_1():  p = load().with_overrides({"client.eta": 0.94}); assert cs_formula([30, 45, 0.8, 1.7, 0, 0, 0], p) == pytest.approx(2.77024796, abs=1e-8)
def test_prediction_at_reference():  # for any chem c: predict_cs(c, p) == 3.155 + 0.42 * (cs_formula(c, p) - 3.141)
@pytest.mark.parametrize("ceiling, ratio", [(3.12, 1.6412), (3.08, 1.5893), (3.06, 1.5634)])
def test_ceiling_to_ratio(ceiling, ratio):  assert max_ratio(ceiling, load()) == pytest.approx(ratio, abs=1e-4)
def test_acid_coefficients():  # A 1.699565, B 1.020833, H (0.102887, 0.112533, 0.122178), abs 1e-6
def test_zero_p2o5_is_refused():  # cs_formula with P2O5 = 0 raises ValueError

# test_lot.py
def test_blend_is_mass_weighted():  # 100 t at 30 % and 300 t at 32 % P2O5 -> 31.5 %, 400 t, costs added pro rata
def test_blend_of_nothing():  chem, t, cost = blend([]); assert t == 0 and cost == 0 and not np.isnan(chem).any()
def test_pile_oldest_first_and_availability():  # lot made day 1 available day 2 is not given on day 1; on day 2 the oldest leaves first
def test_pile_gives_only_what_exists():  # asking 500 t of a 100 t pile returns 100 t and leaves the pile empty
def test_empty_pile_average_is_none()
def test_mixed_withdrawal_keeps_the_average():  # average before == blend of the withdrawn parts == average after, 1e-9
def test_transform_balance_is_enforced():  # a correct split passes; losing 1 t or 1 % of CaO raises BalanceError naming the place and the element
def test_trace_reaches_the_mine():  # three generations: trace returns all ancestors with increasing depth
```

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/twin -q`. Expected: collection errors, `twin` not found.
- [ ] **Step 3: Implement** the files. `cs_formula` calls `simulator.simulate(e1=P2O5, e4=CaO, e15=SO4, e3=MgO, d=client.density, k=client.k, eta=client.eta, scenario="C", unit="fraction").cs`. `ceiling_on_formula = reference + (ceiling − margin − level)/phi`.
- [ ] **Step 4: Run** the tests. Expected: all pass. Also run `git status --short` and confirm the two zip files no longer appear.
- [ ] **Step 5: Commit** `feat(twin): parameters, chemistry, lots and ledger`

---

### Task 2: Upstream agents

**Files:**
- Create: `twin/agents/__init__.py` (imports every agent module so they register), `twin/agents/base.py`, `deposit.py`, `extraction.py`, `screening.py`, `raw_stock.py`, `washing.py`, `drying.py` in `twin/agents/`
- Test: `tests/twin/test_upstream_agents.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:

```python
# base.py
@dataclass(frozen=True)
class Offer:   stage: str; option: str; max_t_day: float; cost_t: float; chem: np.ndarray | None = None; delay_days: int = 0
@dataclass(frozen=True)
class Target:  max_ratio: float; min_p2o5: float; max_mgo: float; tonnes_day: float; note: str = ""
class Agent(ABC):
    key: str; title: str; model_name: str; role: str; decides: str; equations: str   # plain-text, shown on the page
    inputs: dict[str, dict]                           # widgets for "try it alone": {"family": {"type": "choice", "options": [...]}, "tonnes": {"type": "number", "default": 10000}}
    def __init__(self, params: Params, rng: np.random.Generator | None = None)
    def parameter_ids(self) -> list[str]              # every id whose component is self.key
    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]
    def translate(self, target: Target) -> Target     # what this stage asks of the stage before it; default returns target unchanged
    def try_once(self, **inputs) -> dict              # {"summary": str, "table": list[dict], "balance_ok": bool}
MODELS: dict[str, dict[str, type[Agent]]]
def register(key: str, model_name: str)               # class decorator
def create(key: str, params, rng=None, model: str | None = None) -> Agent   # default = first registered; ValueError lists known models

# stage methods used by the world and the planners
Deposit.day_chem(day: int) -> dict[tuple[str, str], np.ndarray]                 # (mine, family) -> chem; call once per day in order
Extraction.capacity(mine) -> float; .unit_cost(family) -> float                  # t/day, $/t
Extraction.step(day, orders, chem, availability, ledger) -> list[Lot]            # orders {(mine, family): t}, scaled down to capacity × availability
Screening.step(day, lots, ledger) -> list[Lot]
RawStock(params, rng).piles: dict[tuple[str, str], Pile]; .capacity(mine); .add(lots); .reclaim(mine, family, tonnes, day) -> list[tuple[Lot, float]]
Washing.capacity(plant) -> float; .unit_cost(route) -> float
Washing.transform(chem, plant, family, route, factor=1.0) -> tuple[np.ndarray, float]   # product chem, mass yield
Washing.step(day, plant, family, route, parts, ledger) -> Lot | None             # product lot, available day + 1; reject registered in the ledger
Washing.routing(family) -> str                                                   # published routing by grade
Drying.capacity() -> float; .unit_cost() -> float
```

Registered models: deposit `two-layer variation` (default) and `constant ore`; washing `LS/LF table` (default) and `table with lower recovery` (LS and LF recovery × 0.95, to prove that models can be swapped); one model for each other agent.

- [ ] **Step 1: Write the failing tests**

```python
def test_washing_matches_appendix_a():  # at base chem, plant Daoui, for all 6 families: P2O5 abs 0.01, cs_formula abs 0.001, yield abs 0.001 against spec "Expected results for test 2" (LS and LF columns)
def test_bypass_changes_nothing():  # chem unchanged, yield 1.0
def test_washing_step_closes_the_balance():  # with washing.variation 0, 10,000 t of BT, LS, MEA: product 8,223 t ±1, 31.125 % P2O5; ledger has product and reject; check_transform passed
def test_negative_reject_is_refused():  # a family whose LS gain is 0 for P2O5 and a recovery of 0.99 with a +5 % CaO change -> ValueError containing "CaO"
def test_routing_by_grade():  assert [w.routing(f) for f in FAMILIES] == ["bypass", "bypass", "bypass", "LS", "LS", "LF"]
def test_variation_size():  # 4000 days, default: std of log(P2O5 / base) for SC-BT within 15 % of 0.0339; MgO within 15 % of 0.2355
def test_two_seeds_differ_and_one_seed_repeats()
def test_constant_model_has_no_variation():  d = create("deposit", p, rng, model="constant ore"); assert day_chem equals base_chem on days 0 and 50
def test_extraction_respects_capacity_and_outage():  # asking 2 × capacity gives capacity; availability {"mine.SC": 0} gives no SC lot
def test_screening_loss():  # loss 0.05 -> 5 % of mass removed, same chemistry, balance closed
def test_unknown_model_is_refused():  # ValueError listing the registered names
@pytest.mark.parametrize("key", ["deposit", "extraction", "screening", "raw_stock", "washing", "drying"])
def test_every_agent_can_be_tried_alone(key):  # try_once() with the defaults of .inputs returns summary, non-empty table, balance_ok True; with tonnes = 0 no exception and no NaN
def test_offers():  # washing offers at least 18 options, none above capacity; with availability {"plant.MEA": 0} every MEA offer has max_t_day == 0
```

- [ ] **Step 2: Run** the file. Expected: import error.
- [ ] **Step 3: Implement.**
  - `Deposit`: spec Appendix C. `log multiplier = variation × (slow + fast_multiplier × fast) / 100` on the 5 elements P₂O₅, CaO, MgO, SO₄, SiO₂; CO₂ and Cd stay at base. Slow: one AR(1) vector shared by the mines, started from its stationary law. Fast: new draw per mine and day. Correlated draws with `np.linalg.cholesky` of `D·R·D` using the Appendix C tables.
  - `Washing.transform`: change = table × `washing.gain_scale` × factor. P₂O₅ out = in + change; others = in × (1 + change). Yield = recovery × P₂O₅ in ÷ P₂O₅ out. Reject = (feed − yield × product)/(1 − yield); if any element is below −1e-9, raise `ValueError(f"reject would contain negative {element}")`. In `step`, factor = `clip(normal(1, washing.variation), 0.7, 1.3)`.
  - `RawStock` starts each pile at `raw_stock.start × capacity × natural share` as 18 equal daily lots of base chemistry dated day −18 to −1.
  - `Extraction` lots carry `cost_usd = tonnes × unit cost`; `Washing` adds `unit_cost(route) × feed`.
- [ ] **Step 4: Run** the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat(twin): deposit, extraction, screening, stock, washing and drying agents`

---

### Task 3: Downstream agents

**Files:**
- Create: `twin/agents/blending.py`, `transport.py`, `client.py`, `investigator.py`
- Modify: `twin/agents/__init__.py`
- Test: `tests/twin/test_downstream_agents.py`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces:

```python
Blending.floor(client) -> float
Blending.step(day, client, corridor, parts, ledger) -> Lot | None              # one mixed batch per client, corridor and day; None if no tonnes
Transport.capacity(corridor) -> float; .unit_cost(corridor, client) -> float    # pipeline 1 (+ drying.cost for EXPORT); rail 8 + drying.cost
Transport.pipeline_hours() -> float                                             # volume / flow = 26.5
Transport.dry_density() -> float                                                # t dry per m³ of slurry, 0.951
Transport.ship(day, lot, corridor, client) -> None
Transport.arrivals(day, pipeline_up: bool) -> list[tuple[str, Lot]]             # (client, lot)
Transport.in_transit(client=None) -> float
Transport.footprint(corridor, tonnes) -> dict[str, float]                       # water_m3, power_kwh, fuel_l, co2_kg (0.82 kg/kWh, 2.96 kg/L)
Client.need(client) -> float                                                    # t P2O5 in rock per day for A and B; t rock per day for EXPORT
Client.receive(client, lot); Client.consume(day, client) -> tuple[float, float] # used, missing, in the units of need()
Client.stock: dict[str, Pile]
Client.weekly_cs(client, chem) -> float                                         # predict_cs with this agent's own parameters
Client.measure(week, client, cs_from_rock) -> float                             # + client.hidden + persistent noise
class Alert:                                                                    # one per client
    def __init__(self, sd=0.013, persistence=0.85, allowance=0.5, threshold=4.0)
    def update(self, measured: float, predicted: float) -> bool                 # True in the week the alarm fires, then it resets
    def correction(self) -> float                                               # mean miss of the last 4 weeks
Investigator.report(day, client, ledger, recent_weeks: list[dict]) -> str       # plain-text list of facts: what changed, when, which stage, size of the miss
```

- [ ] **Step 1: Write the failing tests**

```python
def test_pipeline_facts():  assert t.pipeline_hours() == pytest.approx(26.5) and t.dry_density() == pytest.approx(0.951, abs=0.001)
def test_pipeline_lead_is_one_day():  # shipped day 3 arrives day 4, not day 3
def test_stopped_pipeline_holds_its_content():  # arrivals(4, False) == [] and the lot arrives on day 5 once it is up
def test_rail_delays():  # 5000 shipments: 75 % ±2 arrive after 1 day, 24 % ±2 after 2, the rest after 3; none lost
def test_blending_batch():  # two lots -> one batch, mass-weighted chem, parents recorded, balance closed; no parts -> None
def test_need():  # A: 5.098e6*0.4/0.925/365; EXPORT: 4.2e6/365; rel 1e-9
def test_consume_reports_missing():  # empty stock -> (0, need); enough stock -> (need, 0), P2O5 balance closed
def test_weekly_cs_and_noise():  # weekly_cs == predict_cs; measure() with noise 0 and hidden 0.03 adds exactly 0.03; std of 4000 noisy weeks within 10 % of 0.013
def test_alert_false_alarm_rate():  # 1000 simulated years (52 weeks, noise only, one-sided rises counted): between 5 % and 20 % of years
def test_alert_catches_a_shift():  # shift +0.03 from week 8: alarm within 4 weeks in at least 65 % of 1000 runs
def test_investigator_mentions_the_facts():  # ledger with an outage event: report contains the stage, the day and the miss with a sign
@pytest.mark.parametrize("key", ["blending", "transport", "client", "investigator"])
def test_every_agent_can_be_tried_alone(key)   # same contract as Task 2, including zero tonnes
```

- [ ] **Step 2: Run** the file. Expected: import error.
- [ ] **Step 3: Implement.**
  - `Alert.update`: miss = measured − predicted; surprise = (miss − persistence × last miss)/(sd × √(1 − persistence²)), first week miss/sd; two running sums `s = max(0, s ± surprise − allowance)`; alarm when one exceeds the threshold. A measured value of NaN (nothing received that week) is skipped.
  - Rail arrival day = day + 1, + 2 or + 3 with probabilities same_day, next_day, rest.
  - `Client.consume` withdraws with mode `"mixed"`. `try_once` of `client` takes P₂O₅, CaO, MgO, SO₄ and returns formula Cs, predicted Cs at φ 0.25, 0.42 and 1, and the sulfur view.
- [ ] **Step 4: Run** the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat(twin): blending, transport, client and investigator agents`

---

### Task 4: Yearly coordinator and client orders

**Files:**
- Create: `twin/planner/__init__.py`, `twin/planner/network.py`, `twin/planner/yearly.py`, `twin/planner/order.py`
- Test: `tests/twin/test_yearly.py`, `tests/twin/test_order.py`

**Interfaces:**
- Consumes: agents' `capacity`, `unit_cost`, `transform`, `floor`, `need`; `acid_coefficients`, `ceiling_on_formula`, `max_ratio`.
- Produces:

```python
# network.py
@dataclass
class Network:                              # everything a planner needs, read from the agents, so a swapped model reaches the planner
    classes: list[tuple]                    # 54 treated (plant, family, route) then 18 ("direct", mine, family)
    chem: np.ndarray                        # (72, 7)
    yields: np.ndarray                      # (72,), 1.0 for direct
    mine_capacity, link_capacity, plant_capacity: dict; dryer_capacity, pipeline_capacity: float    # t/day after availability
    min_rate, tilt: float; mixes: dict; ore_cost: dict; route_cost: dict; corridor_cost: dict[tuple[str, str], float]
    need: dict[str, float]; floor: dict[str, float]; rail_to_acid: bool; export_rail_min: float
def build_network(params, agents: dict[str, Agent] | None = None, raw_chem: dict | None = None, treated_chem: dict | None = None, availability: dict[str, float] | None = None) -> Network
def make_agents(params, seed: int = 0, models: dict[str, str] | None = None) -> dict[str, Agent]

# yearly.py
@dataclass
class YearPlan:
    cs: dict[str, float]; cs_all: float                       # A, B, tonnage-weighted
    rock_cost, acid_cost, total: float                        # $ per t of P2O5 in acid (divide by client.demand)
    ore_mt, product_mt, rail_mt: float
    washed: dict[str, float]                                  # share of ore on "bypass", "LS", "LF", "direct"
    mines: dict[str, float]; plants: dict[str, float]         # Mt/y
    profile: dict[str, np.ndarray]                            # delivered chemistry per client
    flows: dict[tuple, float]                                 # (class, corridor, client) -> Mt/y
    limits: list[str]                                         # readable names of the limits reached
def solve_year(params, ceilings: dict[str, float] | None, *, goal: str = "cost", allow=None, availability=None, acid_price=None) -> YearPlan | None
    # goal "cost" or "cs_A" (lowest Cs for client A); allow(class) -> bool; None when infeasible
def fixed_recipe_year(params) -> YearPlan                     # arithmetic, no optimiser

# order.py
@dataclass
class OrderAnswer:
    status: str                                               # "meets ceiling" | "cannot deliver"
    ceiling: float; needs_ratio: float
    plan: YearPlan | None; counter: YearPlan | None; counter_ceiling: float | None
    saving_t: float; saving_year: float; extra_acid_t: float  # counter-offer against plan; 0 when there is no plan
    blocking: list[str]; alternatives: list[dict]             # {"name", "cs", "total", "note"}
    other_response: dict[float, float]                        # phi -> Cs of client A under the same plan, for 0.25, 0.42, 1.0
def answer(params, ceiling: float, others: float = 3.12) -> OrderAnswer
```

**The yearly model** (spec 6.3 without time, spec 12 "What tests 6 to 10 contain"). Unknown: tonnes of class k by corridor c to client j. Ore = tonnes ÷ yield. Two acid clients A (40%) and B (60%), plus EXPORT.
- Equalities: P₂O₅ delivered to A and B = need; tonnes to EXPORT = need.
- Limits: mine capacity; mine ≥ `min_rate` × original capacity, or the reduced capacity if that is lower; family share of each mine within ±tilt of the natural mix; plant capacity in ore; each Sidi Chennane link; dryers = all rail tonnes; pipeline; EXPORT at least half by rail; direct ore only by rail; P₂O₅ floors; MgO class; Cs ceiling.
- Cost: ore cost ÷ yield + route cost ÷ yield (none for direct) + corridor cost + acid price × acid.
- Acid per tonne of rock: `{φ·[A·CaO − B·SO4 + H_g·P] + η·(level − φ·reference)·P}/100`.
- The sulfate class is one of 3 per acid client: solve the 9 combinations as plain linear programs (`scipy.optimize.linprog`, `method="highs"`) and keep the cheapest. MgO upper bounds are 0.6, 0.8, none.

- [ ] **Step 1: Write the failing tests** (cost rel 0.005, Cs abs 0.002)

```python
def test_fixed_recipe():  # ore 23.30, product 22.45 (abs 0.05), P2O5 of acid rock 30.2, CaO 50.2 (abs 0.05), cs_all 3.139
@pytest.mark.parametrize("ceiling, cs, rock, acid, total", [(None, 3.126, 129.2, 350.1, 479.3), (3.12, 3.120, 130.1, 349.4, 479.5), (3.08, 3.080, 141.1, 345.0, 486.0), (3.06, 3.060, 151.8, 342.7, 494.5), (3.04, 3.040, 170.7, 340.5, 511.2)])
def test_ceiling_table(...)                                   # same ceiling for A and B
def test_unreachable():  assert solve_year(load(), {"A": 3.02, "B": 3.02}) is None
@pytest.mark.parametrize("price, cs", [(210, 3.113), (360, 3.085)])
def test_expensive_acid_lowers_cs(price, cs)                  # no ceiling
@pytest.mark.parametrize("phi, cs", [(1.0, 3.034), (0.25, 3.141)])
def test_plant_response(phi, cs);   def test_weak_response_cannot_reach_306()   # phi 0.25, 3.06 -> None
def test_mea_plant_stopped():  # availability {"plant.MEA": 0}, ceiling 3.08: total 492.4, BeniAmir 12.0, rail 4.9 (abs 0.1)
def test_plan_respects_every_limit():  # recompute capacities, floors, ceiling and mix from .flows, tolerance 1e-6

# test_order.py
def test_order_306():  a = answer(load(), 3.06)
    # status "meets ceiling"; plan.total 483.1; plan.cs["A"] 3.060; counter_ceiling 3.11; counter.cs["A"] 3.110; counter.total 479.9
    # saving_year 16.5e6 (rel 0.03); extra_acid_t 102e3 (rel 0.03); needs_ratio 1.563 (abs 0.001); other_response[1.0] 2.93, [0.25] 3.10 (abs 0.01)
def test_alternatives():  # names exactly "No washing", "Lowest possible Cs", "Fixed recipe", "Cheapest rock, ignoring acid"; lowest possible Cs 3.012 (abs 0.003)
def test_loose_ceiling_has_no_counter_offer():  a = answer(load(), 3.12); # meets ceiling, counter is None (saving below 0.5)
def test_impossible_ceiling():  a = answer(load(), 2.95);  # "cannot deliver", plan None, counter not None with counter.cs["A"] == lowest possible Cs (abs 0.003), blocking non-empty
@pytest.mark.parametrize("ceiling", [0.0, 2.0, 4.0])
def test_meaningless_ceiling_does_not_crash(ceiling)          # 0 and 2 -> "cannot deliver"; 4 -> "meets ceiling"
```

- [ ] **Step 2: Run** both files. Expected: import error.
- [ ] **Step 3: Implement.** `fixed_recipe_year`: mines in proportion to capacity at the natural mix. Acid ore: LS for all TBT and the share of BT that brings P₂O₅ to 30.2 (bisection, ≈6.6%). Export ore: LS for all TBT, all BT and the share of BTR that brings P₂O₅ to 31.0 (≈28.6%). Everything else bypasses. `answer`: follow spec 6.4; when nothing works within +0.05, the counter-offer is the `goal="cs_A"` plan. `blocking`: relax, one at a time, P₂O₅ floors, plant capacities, mine mix, dryer capacity, and list those that make the ceiling reachable; if none does, return `["washing cannot go further with the current table"]`.
- [ ] **Step 4: Run** the tests. Expected: all pass, `answer()` under 5 seconds.
- [ ] **Step 5: Commit** `feat(twin): yearly coordinator, client orders and counter-offers`

---

### Task 5: The daily world and two simple policies

**Files:**
- Create: `twin/world.py`, `twin/policies.py`, `twin/scenarios.py`, `twin/run.py`
- Test: `tests/twin/test_world.py`

**Interfaces:**
- Consumes: Tasks 1 to 4.
- Produces:

```python
# world.py
@dataclass
class DayOrders:  mine: dict[tuple[str, str], float]; feed: dict[tuple[str, str, str, str], float]   # (mine, plant, family, route)
                  direct: dict[tuple[str, str], float]; ship: dict[tuple[tuple, str, str], float]   # (class, corridor, client); direct ore also appears in ship
class World:
    params: Params; agents: dict[str, Agent]; ledger: Ledger; day: int; availability: dict[str, float]; ceilings: dict[str, float]
    treated: dict[tuple, Pile]; reach: dict[tuple[str, str], float]; shipped_week: dict[str, list[tuple[Lot, float]]]
    def __init__(self, params, seed=0, models=None, ceilings=None)
    def run_day(self, orders: DayOrders) -> dict              # the map state of the day, see below
    def total_mass(self) -> tuple[float, np.ndarray]          # stocks + transit, dry t and element t

# policies.py
@dataclass
class Plan:  day: int; reason: str; status: str; orders: list[DayOrders]; predicted: dict[str, float]; cost: dict[str, float]; limits: list[str]; counter: dict | None
class Policy(ABC):  name: str;  def plan(self, world: World, params: Params, reason: str) -> Plan     # params = what the planner believes
class FixedRecipe(Policy); class LocalRules(Policy)
POLICIES: dict[str, type[Policy]]                              # "Fixed recipe", "Local rules"; Task 6 adds two

# scenarios.py
@dataclass(frozen=True)
class Change:    day: int; kind: str; target: str; value: float; until: int | None = None      # kind: outage, price, ceiling, demand, hidden, reach
@dataclass(frozen=True)
class Scenario:  key: str; title: str; shows: str; ceiling: float = 3.08; changes: tuple[Change, ...] = (); world: dict = {}; planner: dict = {}
SCENARIOS: dict[str, Scenario]

# run.py
@dataclass
class Run:
    scenario: str; policy: str; seed: int
    days: pd.DataFrame     # day, ore_t, shipped_t, missing_p2o5_t, cost_usd, acid_t, acid_p2o5_t, water_m3, power_kwh, fuel_l, co2_kg, raw_stock_t, treated_stock_t, jorf_stock_t
    weeks: pd.DataFrame    # week, client, cs, ceiling, above, predicted, measured, alarm, P2O5, CaO, MgO, SO4, ratio
    flows: pd.DataFrame    # day, src, dst, tonnes, P2O5, ratio
    states: list[dict]; plans: list[Plan]; ledger: Ledger
    def summary(self) -> dict      # total_cost_t, cs_mean, weeks_above, missing_t, washed_share, acid_t
def simulate(scenario="normal", policy="Fixed recipe", days=90, seed=0, overrides=None, ceiling_changes=(), models=None, on_day=None) -> Run
    # ceiling_changes: ((day, client, ceiling), ...) used when a client accepts a counter-offer; day 0 entries replace the scenario's starting ceiling; on_day(day, days) for a progress bar
```

**Map state** (one dict per day, the only thing the chain page reads): `mines[m] = {t, capacity, available}`; `raw[m] = {t, capacity, P2O5, ratio}`; `plants[p] = {t, capacity, available, routes: {bypass, LS, LF}, P2O5_in, P2O5_out, reject_t}`; `treated = {t, capacity}`; `dryers = {t, capacity, available}`; `pipeline = {t, capacity, available}`; `rail = {t}`; `jorf[j] = {t, days, missing_t, cs_week, ceiling}`; `links = {(src, dst): {t, P2O5, ratio}}`. Missing chemistry is `None`, never NaN.

**One day, downstream first:** arrivals → clients consume → ship from treated stock and direct ore from raw stock → feed the plants from raw stock → mine, screen, add to raw stock → open new ore (`capacity × natural mix`, capped at the starting reach). Each step does what it can and logs a `gap` event if it did less than 99% of the order. Washed product is available the next day. After each day, check that mined mass = change in stocks and transit + consumed + rejects + losses, for dry mass and each element (relative error < 1e-6), and raise `BalanceError` otherwise.

**Weeks:** Cs is computed once per client (A and B) and 7-day week on the average rock shipped to that client that week. `above` compares it with the ceiling in force at the end of that week (tolerance 0.0005). A week with nothing shipped has `cs = NaN`, `above = False`, and is left out of averages.

**Start:** the fixed recipe's normal state. Raw stock as in Task 2. Treated stock = `stock_start × stock_capacity`, split like the fixed recipe's daily production, at standard cost. Jorf stock and one day in transit hold the recipe's blends.

**Costs:** lots carry their cost, so the cost of a day = accumulated cost of what was shipped + corridor cost + holding + acid price × acid. `acid = Cs of the batch × η × P₂O₅ shipped`. `total_cost_t` = sum ÷ t of P₂O₅ in acid.

**Fixed recipe:** daily version of `fixed_recipe_year`; Sidi Chennane ore is split between Daoui and BeniAmir in proportion to their free capacity (Daoui's full capacity against BeniAmir's capacity minus the Beni Amir ore); export half by rail. It ignores outages and ceilings, so its shortfalls appear as gaps.

**Local rules:** each agent alone, no look-ahead. (1) Client ceiling → `max_ratio`, passed up with `translate`. (2) Blending: a small linear program picks the cheapest mix of classes in stock that meets today's ratio, P₂O₅ floor and need; if impossible, drop the ratio first, then the floor, and record "cannot meet the target". (3) Pipeline first, rail for the rest; export half by rail. (4) Washing: published routing; after a day that could not meet the target, the family with the highest CaO/P₂O₅ after treatment moves one step up (bypass → LS → LF); after 7 days with room to spare, the last step is undone. (5) Plants refill treated stock to its starting level. (6) Mines refill each raw pile to its starting level.

**Scenarios** (keys, changes; outages start on day 14):

| key | title | content |
|---|---|---|
| normal | Normal operation | none |
| mea_stop | MEA plant stopped 7 days | outage `plant.MEA` = 0, days 14–20 |
| pipe_2 / pipe_5 | Pipeline stopped 2 / 5 days | outage `pipeline` = 0 |
| tighter | Ceiling drops from 3.12 to 3.06 | ceiling 3.12, then 3.06 on day 14 |
| acid | Sulfuric acid jumps to $360 | ceiling 3.12; price 360 on day 14 |
| demand | Demand +15% | demand × 1.15 on day 14, acid and export |
| rich_ore | Rich ore running out | two `reach` changes on day 0: THT and HTN-HTM have 20 days of capacity × natural mix left at every mine, and no new ore of these families is opened |
| weak_plants | Plants respond less than believed | world φ 0.25, planner φ 0.42 |
| weak_washing | Washing works 30% less well | world gain_scale 0.7, planner 1.0 |
| water | Hidden water change adds 0.03 to Cs | hidden +0.03 on day 28 |

- [ ] **Step 1: Write the failing tests**

```python
def test_thirty_days_close_every_balance():  # simulate("normal", days=30) raises nothing; days has 30 rows, no NaN
def test_fixed_recipe_matches_the_yearly_arithmetic():  # models={"deposit": "constant ore"}, washing.variation 0, 60 days: mean ore per day × 365 = 23.30 Mt ±3 %; weekly Cs of A and B = 3.139 ±0.004; missing 0
def test_same_seed_same_run():  # summary() and weeks identical for seed 1, different for seed 2
def test_no_lot_used_before_it_is_available_or_twice():  # over the ledger: for every lot, sum of tonnes taken by children ≤ tonnes + 1e-6; child.day_made ≥ parent.day_available
def test_outage_hurts_the_fixed_recipe():  # mea_stop, 30 days: MEA plant t == 0 on days 14–20; gap events logged
def test_pipeline_stop_longer_than_stocks_finishes():  # fixed recipe with a 20-day pipeline outage (custom Scenario): missing_p2o5_t > 0, no exception, weeks with nothing shipped are handled
def test_local_rules_adapt():  # tighter, 60 days, constant ore: LS+LF share after day 21 is higher than before day 14
def test_hidden_change_reaches_only_the_measurement():  # water: cs unchanged against normal with the same seed, measured higher by 0.03 from day 28
def test_accepted_counter_offer_changes_the_ceiling():  # ceiling_changes=((14, "A", 3.11),): weeks for A show 3.11 from that day, B unchanged
def test_every_scenario_runs():  # all keys, fixed recipe, 21 days
```

- [ ] **Step 2: Run** the file. Expected: import error.
- [ ] **Step 3: Implement.** `simulate` plans on day 0, every `coordinator.replan_days`, and on any day with a change known to the planner (reasons `"planning day"`, `"outage"`, `"price"`, `"ceiling"`, `"demand"`). `hidden` changes are never told to the planner. Alerts run per client; an alarm logs an `alert` event with the investigator's text, and 7 days later the planner's `client.level` moves by `Alert.correction()` (event `correction`).
- [ ] **Step 4: Run** the tests. Expected: all pass; a 90-day fixed-recipe run under 10 seconds.
- [ ] **Step 5: Commit** `feat(twin): daily world, scenarios, fixed recipe and local rules`

---

### Task 6: Rolling coordinator

**Files:**
- Create: `twin/planner/rolling.py`, `twin/planner/checker.py`
- Modify: `twin/policies.py` (add `"Coordinator"` and `"Coordinator with margin"`)
- Test: `tests/twin/test_rolling.py`

**Interfaces:**
- Consumes: `build_network` with `raw_chem` and `treated_chem` from the world's real stocks, `World`, `Plan`, `DayOrders`.
- Produces:

```python
# rolling.py
BUCKETS = (1, 1, 1, 1, 1, 1, 1, 7, 7, 7)
def solve_rolling(world: World, params: Params, ceilings: dict[str, float], *, buckets=BUCKETS, margin=0.0) -> RollingResult
@dataclass
class RollingResult: orders: list[DayOrders]; cs: dict[tuple[str, int], float]; missing: dict[str, float]; objective: float; seconds: float; limits: list[str]; raw: dict
# checker.py
def check_plan(result: RollingResult, network: Network, world: World, params: Params, ceilings: dict[str, float]) -> list[str]   # broken limits in plain words; empty = fine; shares no code with rolling.py
# policies.py
class Coordinator(Policy)                  # margin = params["coordinator.margin"]
class CoordinatorWithMargin(Coordinator)   # margin 0.015
```

**The problem** is spec section 6.3, word for word, with the 72 classes, 2 acid clients × 3 sulfate classes × 4 weeks = 24 binaries. A working timing spike of these equations is at `/private/tmp/claude-501/s/941365658545/scratchpad/spike/roll.py`: use it as a reference for the row structure, not as code to copy. It solves in under 1 second. Additions and choices:
- Work in kt inside the planner. Build with `scipy.sparse`, solve with `scipy.optimize.milp`, `mip_rel_gap=1e-3`, `time_limit=20`.
- **No same-day use in daily buckets:** shipments of a class ≤ its stock at the end of the previous day; ore taken from a raw pile ≤ its stock at the end of the previous day.
- Real start: raw piles, treated piles, Jorf stock and transit from the world. Class chemistry = average of the treated pile if it holds more than 1 kt, else `Washing.transform` of the raw pile average.
- Weeks are the world's calendar weeks. Tonnes already shipped this week stay in the week's floor, MgO and ceiling sums. If the problem is infeasible with them, solve again without them.
- End-of-horizon stock rules are soft: a shortfall costs $60/t. Mine minimum rates become 0 if the problem is still infeasible.
- Availability is known for planned outages until their announced end.
- Missing P₂O₅ costs `coordinator.missing_cost`; missing export rock costs $600/t.
- Status: `"meets ceiling"` if missing is below 0.1% of need, else `"cannot deliver"`. The plan that respects the ceiling runs in both cases.
- Counter-offer: solve again with client A's ceiling + `coordinator.counter_step`. Keep it if it saves at least `min_saving` per t P₂O₅ or removes missing tonnes: `{"client": "A", "ceiling", "saving_usd", "extra_acid_t", "missing_before", "missing_after", "text"}`. Skipped when `Coordinator(counter_offers=False)`.
- Every plan goes through `check_plan`; a non-empty answer raises `RuntimeError` with the list.

- [ ] **Step 1: Write the failing tests**

```python
def test_plan_is_fast_and_passes_the_checker():  # fresh world, ceilings 3.08: seconds < 5, check_plan == [], missing 0, every cs ≤ 3.0805
def test_checker_catches_planted_violations():   # for each: ship 2 × pipeline capacity, take more ore than the pile, replace LS ore by bypass TBT -> message names pipeline / raw stock / Cs ceiling
def test_coordinator_is_cheaper_than_the_fixed_recipe():  # normal, constant ore, variation 0, ceiling 3.12, 42 days: total_cost_t lower, weeks_above 0
def test_ceiling_is_respected_with_steady_ore():          # constant ore, ceiling 3.06, 42 days: every weekly cs after week 0 ≤ 3.062
def test_mea_stop_is_absorbed():                          # mea_stop, 35 days: missing 0 for A and B, BeniAmir feed higher on days 14–20 than before
def test_expensive_acid_lowers_cs_by_itself():            # acid, constant ore, 56 days: mean cs of weeks 4–7 at least 0.015 below weeks 0–1
def test_unreachable_ceiling_is_reported():               # ceiling 2.95: status "cannot deliver", counter not None with fewer missing tonnes, run continues
def test_long_pipeline_stop():                            # 20 days: finishes, missing > 0, no exception
def test_correction_after_an_alert():                     # water, client.noise 0.002, 90 days: an alert after day 28, then a correction event, then the planner's level is higher
```

- [ ] **Step 2: Run** the file. Expected: import error.
- [ ] **Step 3: Implement.** Split each weekly bucket evenly if its orders are ever needed; only the first 7 daily buckets are executed between plans.
- [ ] **Step 4: Run** the whole suite. Expected: all pass. Report the time of a 30-day coordinator run with counter-offers (target: under 1 minute).
- [ ] **Step 5: Commit** `feat(twin): rolling coordinator with checker and live counter-offers`

---

### Task 7: Platform, part 1: the chain and its components

**Files:**
- Create: `webapp/app.py`, `webapp/common.py`, `webapp/chain_map.py`, `webapp/views/chain.py`, `webapp/views/component.py`, `.streamlit/config.toml`
- Test: `tests/twin/test_webapp_chain.py`

**Interfaces:**
- Consumes: `simulate`, `SCENARIOS`, `POLICIES`, `MODELS`, `create`, `load`.
- Produces:

```python
# common.py
BANNER = "Synthetic data. Costs are assumptions, not OCP figures."
def page_header(title: str, subtitle: str) -> None            # title, one-line subtitle, banner
def current_params() -> Params                                # defaults + st.session_state["overrides"]
def get_run(scenario, policy, days, seed) -> Run              # cached by (scenario, policy, days, seed, overrides, ceiling changes), with a progress bar
def run_controls() -> tuple[str, str, int, int]               # sidebar: scenario, policy, days (30, 60, 90), seed; shared by all pages
# chain_map.py
def chain_svg(state: dict, colour_by: str = "ratio") -> str   # pure function, no Streamlit
```

`app.py` puts the repository root on `sys.path`, calls `st.set_page_config(layout="wide")` and uses `st.navigation` with the pages Chain, Components, Client order, Test bench, Lot trace, Parameters (the last four are added in Task 8; register only pages that exist).

**Chain page** (spec 10.1): a row of indicators for the selected day (Cs this week and ceiling for client A, total cost per t P₂O₅, missing t, acid per day, water per day); the map; a day slider with Play and Pause; the events of the last days in plain words; below, two line charts (weekly Cs against the ceiling, stocks by day). When the plan in force has a counter-offer, a box shows its text with the button `Client accepts`, which adds `(day, "A", ceiling)` to the ceiling changes and reruns. Default: scenario `mea_stop`, policy `Coordinator`, 30 days, seed 0, opened on day 15.

**Map:** one inline SVG, about 1200 × 520, left to right: 3 mines, 3 raw piles with fill level, 3 plants with a load bar, head tanks (treated stock), pipeline on top, dryers and rail below, Jorf with clients A, B and export. Line width grows with the square root of tonnes per day (1.5 to 14 px). Colour follows CaO/P₂O₅ or P₂O₅ on a fixed sequential scale with a legend. A stopped stage is drawn in the alert colour with the word `STOPPED`. Every node shows its name and tonnes. Text must stay readable at 1200 px in light and dark themes.

**Component page** (spec 10.2): choose an agent; its role, what it decides and its equations; `Now` (its part of the day's state); its parameters with slider, unit, label and source, and a ⚠ for `Assumed`; a model selector when several are registered; `Try it alone` built from `Agent.inputs`. A changed slider writes to `st.session_state["overrides"]` and affects every page; `Reset to defaults` clears them. A refused value shows the engine's message with `st.error`.

- [ ] **Step 1: Write the failing tests**

```python
def test_svg_contains_every_site_and_marks_the_stop():  # state of mea_stop day 15: parses with xml.etree, has the 3 mines, 3 plants, "STOPPED" once for MEA; normal state has none
def test_svg_accepts_missing_chemistry():               # ratio None everywhere, zero tonnes: still valid XML, no "nan" or "None"
def test_chain_page_renders():                          # AppTest.from_file("webapp/app.py"), timeout 180: no exception, BANNER present, at least 5 metrics
def test_day_is_clamped_when_the_run_gets_shorter():    # session day = 85, then days = 30: no exception, day ≤ 29
def test_component_page_try_alone():                    # washing: run with BT, 10,000 t, LS -> no exception, text contains "Balance closed"
def test_bad_slider_value_shows_a_message():            # force an override refused by the engine: st.error shown, page still renders
```

- [ ] **Step 2: Run** the file. Expected: file not found.
- [ ] **Step 3: Implement.** In `.streamlit/config.toml` set `gatherUsageStats = false` under `[browser]` (nothing leaves the laptop). Use one sequential blue-green scale for chemistry and one red reserved for stops and ceilings broken. Keep computed data out of the views.
- [ ] **Step 4: Run** the tests, then `.venv/bin/python -m streamlit run webapp/app.py --server.headless true --server.port 8599`, request `http://localhost:8599/_stcore/health`, expect `ok`, and stop the server you started.
- [ ] **Step 5: Commit** `feat(webapp): chain map and component pages`

---

### Task 8: Platform, part 2: orders, test bench, lot trace, parameters, data export

**Files:**
- Create: `twin/bench.py`, `twin/export.py`, `twin/data/bench_results.csv` (generated), `webapp/views/order.py`, `bench.py`, `trace.py`, `parameters.py` in `webapp/views/`, `twin/README.md`
- Modify: `webapp/app.py`
- Test: `tests/twin/test_bench_export.py`, `tests/twin/test_webapp_more.py`

**Interfaces:**
- Consumes: `answer`, `simulate`, `Run`, `Ledger.trace`, `common.py`.
- Produces:

```python
# bench.py     python -m twin.bench --repeats 5 --days 90 [--scenarios normal,mea_stop]
def run_bench(scenarios, policies, repeats, days, workers=None) -> pd.DataFrame   # scenario, policy, seed, total_cost_t, cs_mean, weeks_above, missing_t, washed_share
def summarise(results) -> pd.DataFrame                                            # mean, 5 % and 95 % per scenario and policy
# export.py    python -m twin.export --scenario normal --policy Coordinator --days 90 --seed 0 --out twin/saved/normal
def export_run(run: Run, folder: Path) -> list[Path]    # days.csv, weeks.csv, flows.csv, lots.csv, events.csv, parameters.csv, README.txt saying the data is synthetic
def export_zip(run: Run) -> bytes
```

**Client order page** (spec 10.3): inputs for client A's ceiling (default 3.06), other clients (3.12), acid price presets 99 / 112 / 210 / 360, plant response 0.42 measured / 1 OCP formula / 0.25 weak. Two cards side by side, `Plan` and `Counter-offer`, with Cs, rock side, acid, total, washed shares, and the Cs under the other two responses with ✕ when above the ceiling. A `Why` line with the needed ratio, the blocking limits, the alternatives table and a stacked bar of the cost split. Cs is shown with its sulfur value next to it.

**Test bench page** (spec 10.4): the saved results as a scenario × policy table with mean and range, one chart per indicator, and the date, repeats and days of the saved file. No live computation.

**Lot trace page** (spec 10.5): pick a batch shipped to a client in the current run; a Sankey diagram (plotly) from mines to the batch, and a table of ancestors with day, tonnes and chemistry.

**Parameters page** (spec 10.6): filterable table, a counter of how many values are assumed, the current overrides, and a download of the synthetic data of the current run (`export_zip`).

- [ ] **Step 1: Write the failing tests**

```python
def test_small_bench():                  # scenarios ["normal"], both simple policies, 2 repeats, 14 days: 4 rows, same seeds across policies
def test_saved_results_cover_the_bench():# bench_results.csv has all 11 scenarios × 4 policies
def test_export(tmp_path):               # 7 files; lots.csv tonnes > 0; README.txt contains "synthetic"
def test_order_page_shows_plan_and_counter_offer():  # default inputs: no exception; text contains "3.060", "3.110", "Counter-offer"
def test_order_page_impossible_ceiling():            # ceiling 2.95: no exception, "cannot deliver" shown
def test_other_pages_render()                        # bench, trace, parameters through AppTest: no exception, BANNER present
```

- [ ] **Step 2: Run** the files. Expected: import error.
- [ ] **Step 3: Implement**, then generate the results: `.venv/bin/python -m twin.bench --repeats 5 --days 90`. Use a process pool. If the projected time exceeds 20 minutes, use 3 repeats and 60 days, and say so in `twin/README.md`.
- [ ] **Step 4: Run** the whole suite. Expected: all pass.
- [ ] **Step 5: Write `twin/README.md`**: how to start the platform in two commands; one line per agent with its model and the file to change; how to add a new model (decorator, `try_once`, tests); how to run the bench and export synthetic data; a 5-minute demo script with the three demos (whole chain, client order with counter-offer, MEA plant stop); what is assumed.
- [ ] **Step 6: Commit** `feat(webapp): orders, test bench, lot trace, parameters and synthetic data export`
