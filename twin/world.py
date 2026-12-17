"""The simulated world: real lots in real stocks, one day at a time, downstream first."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from twin.agents.base import Agent, create, per_day
from twin.chemistry import client_cs
from twin.constants import CORRIDORS, EXPORT, FAMILIES, MINES, PLANTS, ROUTES
from twin.ledger import BalanceError, Ledger
from twin.lot import Lot, Pile
from twin.params import Params
from twin.planner.network import make_agents, plant_split
from twin.planner.yearly import YearPlan, fixed_recipe_year
from twin.request import Delivery
from twin.world_state import Links, day_state

GAP_SHARE = 0.99  # a step that does less than this share of its order logs a gap
TOLERANCE = 1e-6
# t of each element per t of rock and per unit of chemistry (% of dry mass; Cd in ppm)
TO_TONNES = np.array([1e-2] * 6 + [1e-6])


@dataclass
class StartLevels:
    """Stocks at the start of the run: the levels the planners refill to."""

    raw: dict[tuple[str, str], float]  # (mine, family) -> t
    treated: float  # t in the head tanks
    jorf: dict[str, tuple[float, np.ndarray]]  # client -> t at Jorf and travelling, and their chemistry


@dataclass
class DayOrders:
    mine: dict[tuple[str, str], float] = field(default_factory=dict)
    feed: dict[tuple[str, str, str, str], float] = field(default_factory=dict)  # (mine, plant, family, route)
    direct: dict[tuple[str, str], float] = field(default_factory=dict)  # (mine, family), also in ship
    ship: dict[tuple[tuple, str, str], float] = field(default_factory=dict)  # (class, corridor, client)


def mass(parts) -> np.ndarray:
    """[dry t, t of each element] of (Lot, tonnes) parts."""
    out = np.zeros(8)
    for lot, t in parts:
        out[0] += t
        out[1:] += lot.chem * TO_TONNES * t
    return out


def pile_mass(pile: Pile) -> np.ndarray:
    tonnes = pile.tonnes()
    if tonnes <= 0:
        return np.zeros(8)
    return np.concatenate(([tonnes], pile.average() * TO_TONNES * tonnes))


def _scale(amounts: dict, keys: list, limit: float) -> None:
    """Scale amounts[keys] down, pro rata, so their sum stays within limit."""
    total = sum(amounts[k] for k in keys)
    if total > limit:
        for k in keys:
            amounts[k] *= max(limit, 0.0) / total


def cap_feed(feed: dict, p: Params, availability: dict[str, float]) -> dict:
    """Plant feed within each plant's capacity x availability and the Sidi Chennane links."""
    wash = create("washing", p)
    asked = {k: t for k, t in feed.items() if t > 0}
    for pl in PLANTS:
        limit = wash.capacity(pl) * availability.get(f"plant.{pl}", 1.0)
        _scale(asked, [k for k in asked if k[1] == pl], limit)
    for pl in ("Daoui", "BeniAmir"):
        _scale(asked, [k for k in asked if k[:2] == ("SC", pl)], per_day(p[f"washing.link.{pl}"]))
    return asked


def fixed_recipe_orders(p: Params, year: YearPlan | None = None) -> DayOrders:
    """The fixed recipe for one day. Sidi Chennane ore goes to Daoui and Beni Amir by free
    capacity: each plant's capacity minus the ore the other mines send it."""
    year = year or fixed_recipe_year(p)
    ore: dict[tuple[str, str, str], float] = {}
    for (m, _, f, r), mt in year.ore.items():
        ore[(m, f, r)] = ore.get((m, f, r), 0.0) + mt * 1e6 / 365
    wash = create("washing", p)
    mine_ore = {m: sum(t for (mm, _, _), t in ore.items() if mm == m) for m in MINES}
    plant_of = plant_split(
        {pl: wash.capacity(pl) for pl in PLANTS}, to_daoui=mine_ore["DA"], to_beni_amir=mine_ore["BA"]
    )
    orders = DayOrders()
    made: dict[tuple, float] = {}
    for (m, f, r), t in ore.items():
        orders.mine[(m, f)] = orders.mine.get((m, f), 0.0) + t
        for plant, share in plant_of[m].items():
            orders.feed[(m, plant, f, r)] = t * share
            _, y = wash.transform(p.base_chem(f), plant, f, r)
            made[(plant, f, r)] = made.get((plant, f, r), 0.0) + t * share * y
    # Who gets a (family, route) product does not depend on the plant: take it from the year.
    goes: dict[tuple[str, str], dict[tuple[str, str], float]] = {}
    for ((_, f, r), c, j), mt in year.flows.items():
        split = goes.setdefault((f, r), {})
        split[(c, j)] = split.get((c, j), 0.0) + mt
    for (plant, f, r), t in made.items():
        split = goes[(f, r)]
        total = sum(split.values())
        for (c, j), mt in split.items():
            orders.ship[((plant, f, r), c, j)] = t * mt / total
    return orders


class World:
    def __init__(self, params: Params, seed: int = 0, models=None, ceilings=None):
        self.params = params
        self.agents: dict[str, Agent] = make_agents(params, seed, models)
        self.ledger = Ledger()
        self.day = 0
        self.availability: dict[str, float] = {}
        # target -> (value, announced last day or None) of the outages running now
        self.outages: dict[str, list[tuple[float, int | None]]] = {}
        # Highest Cs each client accepts when no delivery is running.
        self.ceilings = {c.id: c.cs_limit for c in params.clients} | dict(ceilings or {})
        self.treated: dict[tuple, Pile] = {
            (pl, f, r): Pile() for pl in PLANTS for f in FAMILIES for r in ROUTES
        }
        extraction = self.agents["extraction"]
        self.reach_start = {
            (m, f): params["deposit.reach_days"] * extraction.capacity(m) * params.mixes[m][i]
            for m in MINES
            for i, f in enumerate(FAMILIES)
        }
        self.reach: dict[tuple[str, str], float] = dict(self.reach_start)
        self.no_refill: set[tuple[str, str]] = set()  # (mine, family) whose new ore is no longer opened
        self.shipped_week: dict[str, list[tuple[Lot, float]]] = {j: [] for j in params.everyone}
        self.delivered: dict[tuple[str, int], float] = {}  # (client, first week) -> t of P2O5 shipped for a delivery
        self.consumed: dict[str, np.ndarray] = {j: np.zeros(8) for j in params.everyone}  # today's rock, as mass() gives it
        # What each opening batch at Jorf or in transit is made of: (class, share of its tonnes, chemistry).
        self.opening: dict[str, list[tuple[tuple, float, np.ndarray]]] = {}
        self.treated_capacity = params["washing.stock_capacity"] * 1000
        self.jorf_capacity = {j: params["client.stock_capacity"] * 1000 * params.share(j) for j in params.acid}
        self.jorf_capacity[EXPORT] = params["client.export_capacity"] * 1000
        for lot in self.agents["raw_stock"].initial_lots:
            self.ledger.register(lot)
        self._start(fixed_recipe_orders(params))
        self.start = self._start_levels()

    # ----- start: the fixed recipe's normal state -----
    def _start(self, orders: DayOrders) -> None:
        p, wash = self.params, self.agents["washing"]
        product, unit_cost, made = {}, {}, {}
        for (m, plant, f, r), t in orders.feed.items():
            chem, y = wash.transform(p.base_chem(f), plant, f, r)
            product[(plant, f, r)] = chem
            unit_cost[(plant, f, r)] = (p[f"extraction.cost.{f}"] + wash.unit_cost(r)) / y
            made[(plant, f, r)] = made.get((plant, f, r), 0.0) + t * y
        total = sum(made.values())
        for k, t in made.items():
            tonnes = p["washing.stock_start"] * self.treated_capacity * t / total
            self.treated[k].add(self._start_lot(f"START-TRT-{'-'.join(k)}", k, tonnes, product[k], unit_cost[k]))
        jorf_start = {j: p["client.stock_start"] * 1000 * p.share(j) for j in p.acid}
        jorf_start[EXPORT] = p["client.export_start"] * 1000
        transport, client = self.agents["transport"], self.agents["client"]
        for j in self.params.everyone:
            parts = [
                (k, t) for (k, c, jj), t in orders.ship.items() if jj == j and t > 0
            ]
            tonnes = sum(t for _, t in parts)
            chem = sum(product[k] * t for k, t in parts) / tonnes
            cost_t = sum(unit_cost[k] * t for k, t in parts) / tonnes
            mix = (j, "mix", "start")
            made_of = [(k, t / tonnes, product[k]) for k, t in parts]
            self.opening[f"START-JORF-{j}"] = made_of
            client.receive(j, self._start_lot(f"START-JORF-{j}", mix, jorf_start[j], chem, cost_t))
            for c in CORRIDORS:
                t = sum(t for (k, cc, jj), t in orders.ship.items() if (cc, jj) == (c, j))
                if t > 0:
                    self.opening[f"START-TRANSIT-{j}-{c}"] = made_of
                    lot = self._start_lot(f"START-TRANSIT-{j}-{c}", (j, "mix", c), t, chem, cost_t)
                    transport._queue.append({"arrival": 0, "corridor": c, "client": j, "lot": lot})

    def _start_levels(self) -> StartLevels:
        jorf = {}
        for j in self.params.everyone:
            pile = self.agents["client"].stock[j]
            parts = [(pile.average(), pile.tonnes())] if pile.tonnes() > 0 else []
            parts += [(lot.chem, lot.tonnes) for jj, _, _, lot in self.agents["transport"].travelling() if jj == j]
            tonnes = sum(t for _, t in parts)
            jorf[j] = (tonnes, sum(chem * t for chem, t in parts) / tonnes if tonnes > 0 else np.zeros(7))
        raw = {k: pile.tonnes() for k, pile in self.agents["raw_stock"].piles.items()}
        return StartLevels(raw, self.treated_tonnes(), jorf)

    def _start_lot(self, id, where, tonnes, chem, cost_t) -> Lot:
        site, family, route = where
        stage = "washing" if id.startswith("START-TRT") else "blending"
        lot = Lot(id, stage, site, family, route, -1, -1, tonnes, np.array(chem, float), tonnes * cost_t)
        return self.ledger.register(lot)

    # ----- helpers -----
    def set_params(self, params: Params) -> None:
        self.params = params
        for agent in self.agents.values():
            agent.p = params

    def delivery(self, client: str, day: int) -> Delivery | None:
        """The accepted request being delivered to this client on this day."""
        return self.agents["client"].delivery(client, day)

    def limit(self, client: str, day: int) -> float:
        """Highest Cs this client accepts on a day: that of its accepted delivery, or its usual one."""
        running = self.delivery(client, day)
        return self.ceilings[client] if running is None else running.request.cs

    def avail(self, key: str) -> float:
        return self.availability.get(key, 1.0)

    def raw_tonnes(self, mine: str | None = None) -> float:
        piles = self.agents["raw_stock"].piles
        return sum(pile.tonnes() for (m, _), pile in piles.items() if mine in (None, m))

    def treated_tonnes(self) -> float:
        return sum(pile.tonnes() for pile in self.treated.values())

    def total_mass(self) -> tuple[float, np.ndarray]:
        """Stocks and transit: dry t, and t of each element."""
        piles = list(self.agents["raw_stock"].piles.values()) + list(self.treated.values())
        piles += list(self.agents["client"].stock.values())
        total = sum((pile_mass(pile) for pile in piles), np.zeros(8))
        total += mass((x["lot"], x["lot"].tonnes) for x in self.agents["transport"]._queue)
        return float(total[0]), total[1:]

    def _gap(self, stage: str, site: str, asked: float, done: float, what: str) -> None:
        if asked > 0 and done < GAP_SHARE * asked:
            self.ledger.event(
                self.day, stage, "gap",
                f"{site}: {what} {done:,.0f} t of the {asked:,.0f} t ordered",
                site=site, asked_t=asked, done_t=done,
            )

    # ----- one day -----
    def run_day(self, orders: DayOrders) -> dict:
        d, a = self.day, self.agents
        if d % 7 == 0:
            self.shipped_week = {j: [] for j in self.params.everyone}
        dry, elements = self.total_mass()
        before = np.concatenate(([dry], elements))
        links = Links(self.params.everyone)
        self.ledger.recent.clear()
        a["client"].withdrawn.clear()
        missing = self._arrive_and_consume(d)
        ship = self._ship(d, orders, links)
        plants = self._feed(d, orders, links)
        mines = self._mine(d, orders, links)
        # The balance terms come from the lots themselves, not from stock differences.
        new = self.ledger.recent

        def made(stage):
            return mass((lot, lot.tonnes) for lot in new if lot.stage == stage)

        mined = made("extraction")
        out = {
            "consumed": mass(a["client"].withdrawn),
            "rejects": made("washing_reject"),
            "losses": made("screening_reject"),
        }
        dry, elements = self.total_mass()
        after = np.concatenate(([dry], elements))
        self._check_balance(d, mined, after - before, out)
        holding = self.params["raw_stock.holding"] * (self.raw_tonnes() + self.treated_tonnes())
        totals = {
            "ore_t": float(mined[0]),
            "shipped_t": ship["tonnes"],
            "missing_p2o5_t": float(
                sum(missing[j] for j in self.params.acid)
                + missing[EXPORT] * self.params["blending.floor.export"] / 100
            ),
            "cost_usd": ship["rock_usd"] + ship["corridor_usd"] + holding
            + self.params["coordinator.acid_price"] * ship["acid_t"],
            "acid_t": ship["acid_t"],
            "acid_p2o5_t": ship["acid_p2o5_t"],
            **ship["footprint"],
            "raw_stock_t": self.raw_tonnes(),
            "treated_stock_t": self.treated_tonnes(),
            "jorf_stock_t": sum(pile.tonnes() for pile in a["client"].stock.values()),
        }
        state = day_state(self, mines, plants, ship, missing, links, totals)
        self.day += 1
        return state

    def _arrive_and_consume(self, d: int) -> dict[str, float]:
        client = self.agents["client"]
        pipeline_up = self.avail("transport.pipeline") > 0
        for j, lot in self.agents["transport"].arrivals(d, pipeline_up):
            client.receive(j, lot)
        missing = {}
        for j in self.params.everyone:
            before = len(client.withdrawn)
            _, short = client.consume(d, j)
            self.consumed[j] = mass(client.withdrawn[before:])
            missing[j] = short if short > 1e-6 else 0.0  # below a gram is rounding
        over = [j for j in self.params.everyone if client.stock[j].tonnes() > self.jorf_capacity[j]]
        if over:
            self.ledger.event(d, "client", "overflow", f"Jorf stock above capacity for {', '.join(map(self.params.name, over))}")
        return missing

    def _ship(self, d: int, orders: DayOrders, links: Links) -> dict:
        a, p = self.agents, self.params
        transport = a["transport"]
        limit = {
            "pipeline": transport.capacity("pipeline") * self.avail("transport.pipeline"),
            "rail": a["drying"].capacity() * min(self.avail("drying"), self.avail("transport.rail")),
        }
        asked = {c: 0.0 for c in CORRIDORS}
        asked_client = {j: 0.0 for j in self.params.everyone}
        for (_, c, j), t in orders.ship.items():
            asked[c] += max(t, 0.0)
            asked_client[j] += max(t, 0.0)
        parts: dict[tuple[str, str], list] = {}
        for (cls, c, j), t in orders.ship.items():
            t = max(t, 0.0) * (min(1.0, limit[c] / asked[c]) if asked[c] > 0 else 0.0)
            if t <= 0:
                continue
            if cls[0] == "direct":
                taken, src = a["raw_stock"].reclaim(cls[1], cls[2], t, d), f"raw.{cls[1]}"
            else:
                taken, src = self.treated[cls].withdraw(t, d, "oldest"), "treated"
            parts.setdefault((j, c), []).extend(taken)
            links.add(src, c, taken)
        result = {
            "tonnes": 0.0, "rock_usd": 0.0, "corridor_usd": 0.0, "acid_t": 0.0, "acid_p2o5_t": 0.0,
            "corridor_t": {c: 0.0 for c in CORRIDORS},
            "footprint": {"water_m3": 0.0, "power_kwh": 0.0, "fuel_l": 0.0, "co2_kg": 0.0},
        }
        done = {j: 0.0 for j in self.params.everyone}
        for (j, c), taken in parts.items():
            batch = a["blending"].step(d, j, c, taken, self.ledger)
            if batch is None:
                continue
            transport.ship(d, batch, c, j)
            self.shipped_week[j].append((batch, batch.tonnes))
            links.add(c, f"jorf.{j}", [(batch, batch.tonnes)])
            done[j] += batch.tonnes
            result["tonnes"] += batch.tonnes
            result["corridor_t"][c] += batch.tonnes
            result["rock_usd"] += batch.cost_usd
            result["corridor_usd"] += batch.tonnes * transport.unit_cost(c, j)
            for key, value in transport.footprint(c, batch.tonnes).items():
                result["footprint"][key] += value
            if j != EXPORT:
                p2o5 = batch.tonnes * batch.chem[0] / 100
                running = self.delivery(j, d)
                if running is not None:
                    key = (j, running.request.first_week)
                    self.delivered[key] = self.delivered.get(key, 0.0) + p2o5
                result["acid_p2o5_t"] += p["client.eta"] * p2o5
                result["acid_t"] += client_cs(batch.chem, p, j) * p["client.eta"] * p2o5
        for j in self.params.everyone:
            self._gap("blending", p.name(j), asked_client[j], done[j], "shipped")
        return result

    def _feed(self, d: int, orders: DayOrders, links: Links) -> dict:
        a, p = self.agents, self.params
        wash = a["washing"]
        ordered = {pl: sum(t for k, t in orders.feed.items() if k[1] == pl and t > 0) for pl in PLANTS}
        asked = cap_feed(orders.feed, p, self.availability)
        # Washing never adds mass, so feed within the free room keeps the stock under capacity.
        _scale(asked, list(asked), max(self.treated_capacity - self.treated_tonnes(), 0.0))
        groups: dict[tuple, list] = {}
        for (m, pl, f, r), t in asked.items():
            taken = a["raw_stock"].reclaim(m, f, t, d)
            groups.setdefault((pl, f, r), []).extend(taken)
            links.add(f"raw.{m}", f"plant.{pl}", taken)
        plants = {
            pl: {"t": 0.0, "routes": dict.fromkeys(ROUTES, 0.0), "in": [], "out": [], "reject_t": 0.0}
            for pl in PLANTS
        }
        for (pl, f, r), taken in groups.items():
            product = wash.step(d, pl, f, r, taken, self.ledger)
            if product is None:
                continue
            self.treated[(pl, f, r)].add(product)
            made = [(product, product.tonnes)]
            fed = sum(t for _, t in taken)
            row = plants[pl]
            row["t"] += fed
            row["routes"][r] += fed
            row["in"] += taken
            row["out"] += made
            row["reject_t"] += fed - product.tonnes
            links.add(f"plant.{pl}", "treated", made)
        for pl in PLANTS:
            self._gap("washing", pl, ordered[pl], plants[pl]["t"], "fed")
        return plants

    def _mine(self, d: int, orders: DayOrders, links: Links) -> dict[str, float]:
        a = self.agents
        chem = a["deposit"].day_chem(d)  # every day, so every policy sees the same ore
        asked = {k: max(t, 0.0) for k, t in orders.mine.items()}
        capped = {k: min(t, max(self.reach[k], 0.0)) for k, t in asked.items()}
        raw = a["raw_stock"]
        for m in MINES:
            keys = [k for k in capped if k[0] == m]
            total, room = sum(capped[k] for k in keys), raw.capacity(m) - self.raw_tonnes(m)
            if total > room:
                for k in keys:
                    capped[k] *= max(room, 0.0) / total
        lots = a["extraction"].step(d, capped, chem, self.availability, self.ledger)
        screened = a["screening"].step(d, lots, self.ledger)
        raw.add(screened)
        mines = {m: 0.0 for m in MINES}
        for lot in lots:
            self.reach[(lot.site, lot.family)] -= lot.tonnes
            mines[lot.site] += lot.tonnes
        for m in MINES:
            links.add(f"mine.{m}", f"raw.{m}", [(s, s.tonnes) for s in screened if s.site == m])
            self._gap("extraction", m, sum(t for k, t in asked.items() if k[0] == m), mines[m], "mined")
        for k, start in self.reach_start.items():
            if k not in self.no_refill:
                per = a["extraction"].capacity(k[0]) * self.params.mixes[k[0]][FAMILIES.index(k[1])]
                self.reach[k] = min(self.reach[k] + per, start)
        return mines

    def _check_balance(self, d: int, mined: np.ndarray, change: np.ndarray, out: dict) -> None:
        gone = out["consumed"] + out["rejects"] + out["losses"]
        scale = np.abs(mined) + np.abs(change) + np.abs(gone)
        error = np.abs(mined - change - gone)
        names = ("dry mass", "P2O5", "CaO", "MgO", "SO4", "SiO2", "CO2", "Cd")
        for name, e, s in zip(names, error, scale):
            if e > TOLERANCE * max(s, 1e-12):
                raise BalanceError(f"day {d}: {name} does not close (error {e:.3g} t of {s:.3g} t)")
