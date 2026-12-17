"""Policies: who decides the day's orders. Two simple ones, and the rolling coordinator."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from twin.agents.base import Target, create, per_day
from twin.agents.washing import ROUTING
from twin.chemistry import acid_coefficients, ceiling_on_formula, max_ratio, predict_cs
from twin.constants import CLIENTS, CS_MARGIN, FAMILIES, MINES, PLANTS
from twin.params import Params
from twin.planner.checker import check_plan
from twin.planner.rolling import RollingResult, solve_rolling
from twin.planner.yearly import fixed_recipe_year
from twin.world import ACID, DayOrders, World, cap_feed, fixed_recipe_orders

# The ceiling row uses the lowest sulfate class, which needs MgO strictly below 0.6:
# at exactly 0.6 OCP's formula already uses the next class. An LP has no strict "<".
MAX_MGO = 0.6 - 1e-6
NEXT_ROUTE = {"bypass": "LS", "LS": "LF"}
PREVIOUS_ROUTE = {"LS": "bypass", "LF": "LS"}
EASY_DAYS = 7
SHORT_PENALTY = 1e5  # $ per t not shipped, only when the stock cannot cover the need
ABOVE_THIS_WEEK = "above ceiling this week"  # tonnes already shipped put this week's ceiling out of reach
COUNTER_STEPS, COUNTER_HALVINGS = 10, 3  # search for the lowest ceiling that delivers every tonne


@dataclass
class Plan:
    day: int
    reason: str
    status: str
    orders: list[DayOrders]
    predicted: dict[str, float]  # Cs per acid client, with the planner's parameters
    cost: dict[str, float]  # $ per t of P2O5 in acid: rock, acid, total
    limits: list[str]
    counter: dict | None = None


class Policy(ABC):
    name: str
    daily = False  # True: planned every day; False: every coordinator.replan_days

    @abstractmethod
    def plan(self, world: World, params: Params, reason: str) -> Plan:
        """params is what the planner believes, not the world's truth."""


class FixedRecipe(Policy):
    """Today's recipe by arithmetic. It ignores outages and ceilings."""

    name = "Fixed recipe"

    def plan(self, world: World, params: Params, reason: str) -> Plan:
        year = fixed_recipe_year(params)
        above = [j for j in ACID if year.cs[j] > world.ceilings[j] + 5e-4]
        return Plan(
            day=world.day,
            reason=reason,
            status="above ceiling, executed anyway" if above else "meets ceiling",
            orders=[fixed_recipe_orders(params, year)],
            predicted={j: float(year.cs[j]) for j in ACID},
            cost={"rock": year.rock_cost, "acid": year.acid_cost, "total": year.total},
            limits=list(year.limits),
        )


class LocalRules(Policy):
    """Each agent applies its own rule, in turn, without looking ahead."""

    name = "Local rules"
    daily = True

    def __init__(self) -> None:
        self.routing = dict(ROUTING)
        self.steps: list[str] = []  # families moved up, last first to undo
        self.failed = False  # yesterday's blend could not meet the target
        self.easy_days = 0  # days in a row with room to spare

    def plan(self, world: World, params: Params, reason: str) -> Plan:
        wash = create("washing", params)
        self._adjust_washing(wash, params)
        targets = self._targets(world, params)
        limit = {j: ceiling_on_formula(world.ceilings[j], params, params["coordinator.margin"]) for j in ACID}
        mix, tier = self._blend(world, params, wash, targets, limit)
        self.failed = tier > 1
        room = tier == 1 and all(
            (chem := _mix_chem(mix[j])) is None or _formula(chem, params) < limit[j] - 1e-4 for j in ACID
        )
        self.easy_days = self.easy_days + 1 if room else 0
        orders = DayOrders()
        orders.ship = self._corridors(world, params, mix)
        orders.feed = self._plants(world, params, wash, sum(orders.ship.values()))
        orders.mine = self._mines(world, params, orders.feed)
        predicted, cost = _outlook(params, mix)
        limits = [] if tier == 1 else ["cannot meet the target: " + TIER_NOTES[tier]]
        return Plan(
            day=world.day,
            reason=reason,
            status="meets ceiling" if tier == 1 else "cannot meet the target",
            orders=[orders],
            predicted=predicted,
            cost=cost,
            limits=limits,
        )

    # (1) client ceiling -> rock target, passed up the chain
    def _targets(self, world: World, params: Params) -> dict[str, Target]:
        blending, client = create("blending", params), create("client", params)
        targets = {}
        for j in CLIENTS:
            if j in ACID:
                target = Target(max_ratio(world.ceilings[j], params), blending.floor(j), MAX_MGO, client.need(j))
            else:
                target = Target(np.inf, blending.floor(j), np.inf, client.need(j))
            for key in ("transport", "blending"):
                target = world.agents[key].translate(target)
            targets[j] = target
        return targets

    # (2) blending: the cheapest mix of classes in stock that meets the target
    def _blend(self, world: World, params: Params, wash, targets, limit) -> tuple[dict, int]:
        classes, stock, chem, cost = [], [], [], []
        for k, pile in world.treated.items():
            t = pile.tonnes(world.day)
            if t > 1.0:
                classes.append(k)
                stock.append(t)
                chem.append(pile.average())
                _, y = wash.transform(params.base_chem(k[1]), *k)
                cost.append((params[f"extraction.cost.{k[1]}"] + wash.unit_cost(k[2])) / y)
        chem_a = np.array(chem).reshape(-1, 7)
        a, b, h = acid_coefficients(params)
        eta = params["client.eta"]
        # OCP's formula on today's tank chemistry, lowest sulfate class: formula <= limit
        ceiling_rows = {
            j: a * chem_a[:, 1] - b * chem_a[:, 3] + (h[0] - eta * limit[j]) * chem_a[:, 0] for j in ACID
        }
        for tier in (1, 2, 3, 4):
            x = _solve_blend(np.array(stock), chem_a, np.array(cost), targets, ceiling_rows, tier)
            if x is not None:
                break
        mix = {
            j: [(classes[i], chem[i], float(x[i, n])) for i in range(len(classes)) if x[i, n] > 1e-6]
            for n, j in enumerate(CLIENTS)
        }
        return mix, tier

    # (3) pipeline first, rail for the rest; export at least half by rail
    def _corridors(self, world: World, params: Params, mix) -> dict:
        a = world.agents
        pipe_cap = a["transport"].capacity("pipeline") * world.avail("transport.pipeline")
        tonnes = {j: sum(t for _, _, t in mix[j]) for j in CLIENTS}
        rail_min = {j: params["transport.export_rail_min"] if j == "EXPORT" else 0.0 for j in CLIENTS}
        wanted = {j: tonnes[j] * (1 - rail_min[j]) for j in CLIENTS}
        total = sum(wanted.values())
        pipe_share = min(1.0, pipe_cap / total) if total > 0 else 0.0
        rail_ok = bool(round(params["transport.rail_to_acid"]))
        ship = {}
        for j in CLIENTS:
            if tonnes[j] <= 0:
                continue
            on_pipe = wanted[j] * pipe_share
            on_rail = tonnes[j] - on_pipe if (j == "EXPORT" or rail_ok) else 0.0
            for k, _, t in mix[j]:
                for c, share in (("pipeline", on_pipe), ("rail", on_rail)):
                    if share > 0:
                        ship[(k, c, j)] = t * share / tonnes[j]
        return ship

    # (4) washing: published routing, one step up after a day that failed
    def _adjust_washing(self, wash, params: Params) -> None:
        if self.failed:
            movable = [f for f in FAMILIES if self.routing[f] in NEXT_ROUTE]
            if movable:
                def ratio_after(f):
                    out = [wash.transform(params.base_chem(f), pl, f, self.routing[f])[0] for pl in PLANTS]
                    return np.mean([c[1] / c[0] for c in out])

                worst = max(movable, key=ratio_after)
                self.routing[worst] = NEXT_ROUTE[self.routing[worst]]
                self.steps.append(worst)
        elif self.easy_days >= EASY_DAYS and self.steps:
            family = self.steps.pop()
            self.routing[family] = PREVIOUS_ROUTE[self.routing[family]]
            self.easy_days = 0

    # (5) plants refill the treated stock to its starting level
    def _plants(self, world: World, params: Params, wash, shipped: float) -> dict:
        product = max(world.start.treated - (world.treated_tonnes() - shipped), 0.0)
        # Daoui and Beni Amir share one washing table, so the yield of a tonne of ore does
        # not depend on how Sidi Chennane ore is split between them.
        unit = self._natural_feed(world, params, wash, 1.0)
        unit_product = sum(
            t * wash.transform(params.base_chem(f), pl, f, r)[1] for (_, pl, f, r), t in unit.items()
        )
        if unit_product <= 0:
            return {}
        feed = self._natural_feed(world, params, wash, product / unit_product)
        return cap_feed(feed, params, world.availability)  # a plant knows its own limits

    def _natural_feed(self, world: World, params: Params, wash, ore: float) -> dict:
        """Ore from each mine in proportion to its capacity, at its natural mix, through
        the plants that are running; Sidi Chennane split by free plant capacity."""
        plant_cap = {pl: wash.capacity(pl) * world.avail(f"plant.{pl}") for pl in PLANTS}
        reachable = {
            "SC": plant_cap["Daoui"] + plant_cap["BeniAmir"] > 0,
            "BA": plant_cap["BeniAmir"] > 0,
            "MEA": plant_cap["MEA"] > 0,
        }
        weight = {
            m: per_day(params[f"extraction.capacity.{m}"]) * world.avail(f"mine.{m}") * reachable[m]
            for m in MINES
        }
        total = sum(weight.values())
        if total <= 0:
            return {}
        by_mine = {m: ore * w / total for m, w in weight.items()}
        free_d = plant_cap["Daoui"]
        free_b = max(plant_cap["BeniAmir"] - by_mine["BA"], 0.0)
        share_d = free_d / (free_d + free_b) if free_d + free_b > 0 else 0.0
        plant_of = {
            "SC": {"Daoui": share_d, "BeniAmir": 1 - share_d},
            "BA": {"BeniAmir": 1.0},
            "MEA": {"MEA": 1.0},
        }
        feed = {}
        for m in MINES:
            for i, f in enumerate(FAMILIES):
                for pl, share in plant_of[m].items():
                    t = by_mine[m] * params.mixes[m][i] * share
                    if t > 0:
                        feed[(m, pl, f, self.routing[f])] = t
        return feed

    # (6) mines refill each raw pile to its starting level
    def _mines(self, world: World, params: Params, feed: dict) -> dict:
        piles = world.agents["raw_stock"].piles
        orders = {}
        for m in MINES:
            for i, f in enumerate(FAMILIES):
                start = world.start.raw[(m, f)]
                taken = sum(t for (mm, _, ff, _), t in feed.items() if (mm, ff) == (m, f))
                orders[(m, f)] = max(start - (piles[(m, f)].tonnes() - taken), 0.0)
            # a mine knows its own capacity
            limit = per_day(params[f"extraction.capacity.{m}"]) * world.avail(f"mine.{m}")
            total = sum(t for (mm, _), t in orders.items() if mm == m)
            if total > limit:
                for f in FAMILIES:
                    orders[(m, f)] *= limit / total
        return orders


TIER_NOTES = {
    2: "Cs ceiling and MgO targets dropped",
    3: "Cs ceiling, MgO and P2O5 floor dropped",
    4: "not enough rock in stock",
}


def _solve_blend(stock, chem, cost, targets: dict[str, Target], ceiling_rows, tier: int):
    """x[class, client] in t. Tier 1: every target; 2: no ceiling or MgO; 3: no floor either;
    4: ship what the stock allows. None when infeasible."""
    n, m = len(stock), len(CLIENTS)
    if n == 0:
        return np.zeros((0, m)) if tier == 4 else None
    nx = n * m + (m if tier == 4 else 0)  # tier 4 adds a shortfall per client

    def col(i, j):
        return j * n + i

    a_ub, b_ub, a_eq, b_eq = [], [], [], []
    for i in range(n):
        row = np.zeros(nx)
        row[[col(i, j) for j in range(m)]] = 1.0
        a_ub.append(row)
        b_ub.append(stock[i])
    for j, client in enumerate(CLIENTS):
        target = targets[client]
        row = np.zeros(nx)
        cols = [col(i, j) for i in range(n)]
        row[cols] = chem[:, 0] / 100 if client in ACID else 1.0
        if tier == 4:
            row[n * m + j] = 1.0
        a_eq.append(row)
        b_eq.append(target.tonnes_day)
        limits = []
        if tier <= 2:
            limits.append(target.min_p2o5 - chem[:, 0])
        if tier == 1 and client in ACID:
            limits.append(ceiling_rows[client])
            limits.append(chem[:, 2] - target.max_mgo)
        for coef in limits:
            row = np.zeros(nx)
            row[cols] = coef
            a_ub.append(row)
            b_ub.append(0.0)
    objective = np.concatenate([np.tile(cost, m), np.full(nx - n * m, SHORT_PENALTY)])
    result = linprog(
        objective, A_ub=np.array(a_ub), b_ub=np.array(b_ub), A_eq=np.array(a_eq), b_eq=np.array(b_eq),
        bounds=(0, None), method="highs",
    )
    if result.status != 0:
        return None
    return result.x[: n * m].reshape(m, n).T


def _formula(chem, params: Params) -> float:
    """OCP's formula in the lowest sulfate class."""
    a, b, h = acid_coefficients(params)
    return (a * chem[1] - b * chem[3] + h[0] * chem[0]) / (params["client.eta"] * chem[0])


def _mix_chem(parts):
    tonnes = sum(t for _, _, t in parts)
    if tonnes <= 0:
        return None
    return sum(c * t for _, c, t in parts) / tonnes


def _outlook(params: Params, mix) -> tuple[dict, dict]:
    """Predicted Cs per acid client and the cost of the day's blend, per t of P2O5 in acid."""
    wash = create("washing", params)
    eta, price = params["client.eta"], params["coordinator.acid_price"]
    predicted, rock, acid, p2o5 = {}, 0.0, 0.0, 0.0
    for j in CLIENTS:
        for k, _, t in mix[j]:
            _, y = wash.transform(params.base_chem(k[1]), *k)
            rock += t * (params[f"extraction.cost.{k[1]}"] + wash.unit_cost(k[2])) / y
        chem = _mix_chem(mix[j])
        if j in ACID and chem is not None:
            predicted[j] = float(predict_cs(chem, params))
            t = eta * sum(tt for _, _, tt in mix[j]) * chem[0] / 100
            p2o5 += t
            acid += predicted[j] * t
    if p2o5 <= 0:
        return predicted, {}
    return predicted, {"rock": rock / p2o5, "acid": price * acid / p2o5, "total": (rock + price * acid) / p2o5}


class Coordinator(Policy):
    """The rolling plan: 28 days ahead, remade every 2 days, total cost with acid included."""

    name = "Coordinator"

    def __init__(self, counter_offers: bool = True) -> None:
        self.counter_offers = counter_offers
        self._kept: tuple[int, dict, dict | None] | None = None  # (week, ceilings, counter) last computed
        self._world: World | None = None  # the run the memory belongs to

    def margin(self, params: Params) -> float:
        return params["coordinator.margin"]

    def plan(self, world: World, params: Params, reason: str) -> Plan:
        if world is not self._world:  # a new run: forget the last run's counter-offer
            self._world, self._kept = world, None
        ceilings = dict(world.ceilings)
        result = self._solve(world, params, ceilings)
        counter = self._counter_for(world, params, ceilings, result, reason) if self.counter_offers else None
        short = any(self._short(result, j) for j in CLIENTS)
        money = result.raw
        p2o5 = money["acid_p2o5_t"]
        cost = {}
        if p2o5 > 0:
            cost = {
                "rock": money["rock_usd"] / p2o5,
                "acid": money["acid_usd"] / p2o5,
                "total": (money["rock_usd"] + money["acid_usd"]) / p2o5,
            }
        first_week = world.day // 7
        return Plan(
            day=world.day,
            reason=reason,
            status=_status(short, result),
            orders=result.orders,
            predicted={j: result.cs[(j, first_week)] for j in ACID if (j, first_week) in result.cs},
            cost=cost,
            limits=result.limits,
            counter=counter,
        )

    def _solve(self, world: World, params: Params, ceilings: dict[str, float]) -> RollingResult:
        result = solve_rolling(world, params, ceilings, buckets=None, margin=self.margin(params))
        problems = check_plan(result, result.raw["network"], world, params, ceilings)
        if problems:
            raise RuntimeError(f"plan of day {world.day} breaks limits: " + "; ".join(problems))
        return result

    def _counter_for(self, world, params, ceilings, result, reason) -> dict | None:
        """A counter-offer costs a second solve: computed for the first plan of each calendar week
        and for any plan with a reason; other plans carry it forward while ceilings are unchanged."""
        week = world.day // 7
        if reason == "planning day" and self._kept and self._kept[0] == week and self._kept[1] == ceilings:
            return self._kept[2]
        counter = self._counter(world, params, ceilings, result)
        self._kept = (week, dict(ceilings), counter)
        return counter

    def _counter(self, world: World, params: Params, ceilings, result: RollingResult) -> dict | None:
        """Client A's ceiling raised by one step: kept if it saves enough or delivers more.
        If one step still leaves tonnes missing, the lowest ceiling that delivers them (spec 6.4)."""
        asked, step = ceilings["A"], params["coordinator.counter_step"]
        proposed = round(asked + step, 6)
        other = self._solve(world, params, {**ceilings, "A": proposed})
        if self._short(other, "A") and step > 0:
            proposed, other = self._lowest_delivering(world, params, ceilings, proposed, other)
        before, after = _per_tonne(result), _per_tonne(other)
        saving_t = before - after if np.isfinite(before) and np.isfinite(after) else 0.0
        missing_before, missing_after = result.missing["A"], other.missing["A"]
        delivers_more = missing_after < missing_before - 1.0
        if saving_t < params["coordinator.min_saving"] and not delivers_more:
            return None
        days = len(result.orders)
        if delivers_more:
            # Per-tonne differences would bill the new tonnes at the old price: compare the totals.
            saving = _total(result) - _total(other)
            extra_acid = other.raw["acid_t_by"]["A"] - result.raw["acid_t_by"]["A"]
            more = f"{missing_before - missing_after:,.0f} t more P2O5"
            money = (
                f"cost ${-saving:,.0f} more in total over the next {days} days because it delivers {more}"
                if saving < 0 else f"save ${saving:,.0f} in total over the next {days} days and deliver {more}"
            )
        else:
            p2o5_a = other.raw["acid_p2o5_t_by"]["A"]
            extra_acid = (_mean_cs(other, "A", proposed) - _mean_cs(result, "A", asked)) * p2o5_a
            saving = saving_t * other.raw["acid_p2o5_t"]
            net = "net of the extra acid" if extra_acid >= 0 else "including the acid saved"
            money = (
                f"save ${saving:,.0f} over the next {days} days (${saving_t:.2f} per t of P2O5, {net})" if saving_t >= 0
                else f"cost ${-saving:,.0f} more over the next {days} days (${-saving_t:.2f} per t of P2O5, {net})"
            )
        acid = f"{extra_acid:,.0f} t more" if extra_acid >= 0 else f"{-extra_acid:,.0f} t less"
        text = (
            f"Raising Client A's Cs ceiling from {asked:.3f} to {proposed:.3f} would {money}; "
            f"Client A's plants would use {acid} sulfuric acid."
        )
        return {
            "client": "A", "ceiling": proposed, "saving_usd": saving, "extra_acid_t": extra_acid,
            "missing_before": missing_before, "missing_after": missing_after, "text": text,
        }

    def _short(self, result: RollingResult, client: str) -> bool:
        return result.missing[client] >= 1e-3 * result.raw["need"][client]

    def _lowest_delivering(self, world, params, ceilings, low, at_low):
        """Raise A's ceiling step by step until every tonne is delivered, then narrow it down."""
        step = params["coordinator.counter_step"]
        high, at_high = low, at_low
        for _ in range(COUNTER_STEPS):
            low, at_low = high, at_high
            high = round(low + step, 6)
            at_high = self._solve(world, params, {**ceilings, "A": high})
            if not self._short(at_high, "A"):
                break
        else:
            return high, at_high  # still short: the best found within the search
        for _ in range(COUNTER_HALVINGS):
            mid = round((low + high) / 2, 6)
            at_mid = self._solve(world, params, {**ceilings, "A": mid})
            if self._short(at_mid, "A"):
                low = mid
            else:
                high, at_high = mid, at_mid
        return high, at_high


class CoordinatorWithMargin(Coordinator):
    """The same plan, kept CS_MARGIN below each ceiling to absorb week-to-week variation."""

    name = "Coordinator with margin"

    def margin(self, params: Params) -> float:
        return CS_MARGIN


def _status(short: bool, result: RollingResult) -> str:
    if short:
        return "cannot deliver"
    return ABOVE_THIS_WEEK if result.raw["above_ceiling"] else "meets ceiling"


def _total(result: RollingResult) -> float:
    """Real cost of the plan, rock and acid, over its horizon."""
    return result.raw["rock_usd"] + result.raw["acid_usd"]


def _per_tonne(result: RollingResult) -> float:
    """Real cost of the plan, rock and acid, per t of P2O5 in acid."""
    p2o5 = result.raw["acid_p2o5_t"]
    return _total(result) / p2o5 if p2o5 > 0 else np.inf


def _mean_cs(result: RollingResult, client: str, default: float) -> float:
    p2o5 = result.raw["acid_p2o5_t_by"][client]
    return result.raw["acid_t_by"][client] / p2o5 if p2o5 > 0 else default


POLICIES: dict[str, type[Policy]] = {
    FixedRecipe.name: FixedRecipe,
    LocalRules.name: LocalRules,
    Coordinator.name: Coordinator,
    CoordinatorWithMargin.name: CoordinatorWithMargin,
}
