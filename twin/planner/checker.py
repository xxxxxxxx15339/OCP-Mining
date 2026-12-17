"""An independent check of a rolling plan: replays its daily orders against the world's
stocks and the limits the world enforces. It shares no code with rolling.py, so that a
modelling mistake in one is caught by the other."""

from __future__ import annotations

import numpy as np

from twin.chemistry import client_cs
from twin.constants import ARCS, ELEMENTS, EXPORT, FAMILIES, MINES, PLANTS, SITE_NAMES
from twin.params import Params
from twin.planner.network import Network

CS_TOLERANCE = 1e-4
PLANT_NAMES = {"Daoui": "Daoui", "BeniAmir": "Beni Amir", "MEA": "MEA"}


def check_plan(result, network: Network, world, params: Params, ceilings: dict[str, float]) -> list[str]:
    """Broken limits in plain words; an empty list means the plan is fine."""
    return _Check(result, network, world, params, ceilings).run()


def _mean(entry):
    """Chemistry of [tonnes, chemistry x tonnes], None below 1 t."""
    return entry[1] / entry[0] if entry and entry[0] > 1.0 else None


def _over(used: float, limit: float) -> bool:
    return used > limit + 1.0 + 1e-6 * abs(limit)  # 1 t and solver rounding


class _Check:
    def __init__(self, result, network, world, params, ceilings):
        self.orders = result.orders
        self.missing = result.raw.get("missing_daily", result.missing)  # over the single days
        self.net, self.world, self.p, self.ceilings = network, world, params, ceilings
        self.counted = result.raw.get("this_week", "counted") == "counted"  # False: the limits hold on the planned tonnes
        self.declared = result.raw.get("above_ceiling", {})  # clients the plan says are above this week
        lengths = result.raw.get("buckets", (1,) * len(self.orders))
        self.daily = next((i for i, n in enumerate(lengths) if n != 1), len(lengths))  # days in single-day buckets
        self.start = world.day
        # A bucket of several days is split evenly, so its days share the bucket's mean availability.
        self.spans = [range(sum(lengths[:b]), sum(lengths[: b + 1])) for b in range(len(lengths))]
        self.found: dict[tuple[str, str], list] = {}  # (rule, site) -> [first day, text, count]

    def flag(self, rule: str, site: str, day: int, text: str) -> None:
        entry = self.found.setdefault((rule, site), [day, text, 0])
        entry[2] += 1

    def run(self) -> list[str]:
        raw = {k: pile.tonnes() for k, pile in self.world.agents["raw_stock"].piles.items()}
        treated = {k: pile.tonnes() for k, pile in self.world.treated.items()}
        reach = dict(self.world.reach)
        for t, orders in enumerate(self.orders):
            day = self.start + t
            avail = self.mean_availability(t)
            self.check_routes(day, orders)
            self.check_corridors(day, orders, avail)
            self.check_treated(day, t < self.daily, orders, treated)  # shipping comes first in a day
            self.check_plants(day, orders, avail)
            self.check_raw(day, t < self.daily, orders, raw)
            self.check_mines(day, orders, avail, reach)
        self.check_weeks()
        self.check_jorf()
        return [
            f"{text} ({count} day{'s' if count > 1 else ''}, first on day {day})" if count > 1 else f"{text} (day {day})"
            for day, text, count in self.found.values()
        ]

    def mean_availability(self, t: int) -> dict[str, float]:
        span = next(span for span in self.spans if t in span)
        days = [self.availability(self.start + d) for d in span]
        keys = {k for a in days for k in a}
        out = {k: float(np.mean([a.get(k, 1.0) for a in days])) for k in keys}
        if "drying" in keys or "transport.rail" in keys:
            out["rail"] = float(np.mean([min(a.get("drying", 1.0), a.get("transport.rail", 1.0)) for a in days]))
        return out

    def availability(self, day: int) -> dict[str, float]:
        if day == self.world.day:
            return dict(self.world.availability)
        out = {}
        for target, running in self.world.outages.items():
            now = [value for value, last in running if last is None or day <= last]
            if now:
                out[target] = min(now)
        return out

    def check_routes(self, day, orders) -> None:
        for (m, plant, _, _) in orders.feed:
            if (m, plant) not in ARCS:
                self.flag("route", f"{m}-{plant}", day, f"No link from {SITE_NAMES[m]} mine to {PLANT_NAMES.get(plant, plant)}")
        for (cls, corridor, client), t in orders.ship.items():
            if t <= 0:
                continue
            if cls[0] == "direct" and corridor != "rail":
                self.flag("route", "direct", day, "Unwashed ore sent by pipeline: it can only go to the dryers")
            if corridor == "rail" and client != EXPORT and not self.net.rail_to_acid:
                self.flag("route", "rail", day, f"Rail to {self.p.name(client)} is not allowed")

    def check_corridors(self, day, orders, avail) -> None:
        pipe = sum(t for (_, c, _), t in orders.ship.items() if c == "pipeline")
        rail = sum(t for (_, c, _), t in orders.ship.items() if c == "rail")
        pipe_cap = self.net.pipeline_capacity * avail.get("transport.pipeline", 1.0)
        rail_cap = self.net.dryer_capacity * avail.get("rail", 1.0)
        if _over(pipe, pipe_cap):
            self.flag("pipeline", "", day, f"Pipeline over capacity: {pipe:,.0f} t of {pipe_cap:,.0f} t")
        if _over(rail, rail_cap):
            self.flag("dryers", "", day, f"Dryers and rail over capacity: {rail:,.0f} t of {rail_cap:,.0f} t")
        export = sum(t for (_, _, j), t in orders.ship.items() if j == EXPORT)
        export_rail = sum(t for (_, c, j), t in orders.ship.items() if j == EXPORT and c == "rail")
        if _over(self.net.export_rail_min * export, export_rail):
            self.flag(
                "export rail", "", day,
                f"Export rail share below {self.net.export_rail_min:.0%}: {export_rail:,.0f} t of {export:,.0f} t",
            )

    def check_treated(self, day, single, orders, treated) -> None:
        shipped = {}
        for (cls, _, _), t in orders.ship.items():
            if cls[0] != "direct":
                shipped[cls] = shipped.get(cls, 0.0) + t
        for cls, t in shipped.items():
            if single and _over(t, treated[cls]):
                name = " ".join(cls)
                self.flag("treated", name, day, f"Treated stock of {name}: {t:,.0f} t shipped from {treated[cls]:,.0f} t ready")
            treated[cls] -= t
        fed = sum(orders.feed.values())
        room = self.world.treated_capacity - sum(treated.values())
        if single and _over(fed, room):
            self.flag("treated room", "", day, f"Treated stock full: {fed:,.0f} t fed with room for {room:,.0f} t")
        index = {k: i for i, k in enumerate(self.net.classes)}
        for (_, plant, f, r), t in orders.feed.items():
            treated[(plant, f, r)] += t * self.net.yields[index[(plant, f, r)]]
        for cls, t in treated.items():
            if t < -1.0:
                name = " ".join(cls)
                self.flag("treated", name, day, f"Treated stock of {name} below zero: {t:,.0f} t")
        if not single and _over(sum(treated.values()), self.world.treated_capacity):
            self.flag("treated room", "", day, "Treated stock above its capacity")

    def check_plants(self, day, orders, avail) -> None:
        for plant in PLANTS:
            fed = sum(t for (_, pl, _, _), t in orders.feed.items() if pl == plant)
            cap = self.net.plant_capacity[plant] * avail.get(f"plant.{plant}", 1.0)
            if _over(fed, cap):
                self.flag("plant", plant, day, f"{PLANT_NAMES[plant]} washing plant over capacity: {fed:,.0f} t of {cap:,.0f} t")
        for (m, plant), cap in self.net.link_capacity.items():
            used = sum(t for (mm, pl, _, _), t in orders.feed.items() if (mm, pl) == (m, plant))
            if _over(used, cap):
                self.flag("link", plant, day, f"{SITE_NAMES[m]} to {PLANT_NAMES[plant]} link over capacity")

    def check_raw(self, day, single, orders, raw) -> None:
        taken = {}
        for (m, _, f, _), t in orders.feed.items():
            taken[(m, f)] = taken.get((m, f), 0.0) + t
        for (cls, _, _), t in orders.ship.items():
            if cls[0] == "direct":
                taken[(cls[1], cls[2])] = taken.get((cls[1], cls[2]), 0.0) + t
        for key, t in taken.items():
            name = f"{SITE_NAMES[key[0]]} {key[1]}"
            if single and _over(t, raw[key]):
                self.flag("raw", name, day, f"Raw stock of {name}: {t:,.0f} t taken from a pile of {raw[key]:,.0f} t")
            raw[key] -= t
        loss = self.p["screening.loss"]
        for m in MINES:
            mined = sum(orders.mine.get((m, f), 0.0) for f in FAMILIES)
            held = sum(raw[(m, f)] for f in FAMILIES)
            cap = self.p[f"raw_stock.capacity.{m}"] * 1000
            if _over(held + mined, cap):
                self.flag("raw room", m, day, f"Raw stock of {SITE_NAMES[m]} full: {mined:,.0f} t mined with room for {cap - held:,.0f} t")
            for f in FAMILIES:
                raw[(m, f)] += orders.mine.get((m, f), 0.0) * (1 - loss)
                if raw[(m, f)] < -1.0:  # days of a weekly bucket: the stock at the end of the day
                    name = f"{SITE_NAMES[m]} {f}"
                    self.flag("raw", name, day, f"Raw stock of {name} below zero: {raw[(m, f)]:,.0f} t")

    def check_mines(self, day, orders, avail, reach) -> None:
        for m in MINES:
            mined = sum(orders.mine.get((m, f), 0.0) for f in FAMILIES)
            cap = self.net.mine_capacity[m] * avail.get(f"mine.{m}", 1.0)
            if _over(mined, cap):
                self.flag("mine", m, day, f"{SITE_NAMES[m]} mine over capacity: {mined:,.0f} t of {cap:,.0f} t")
            for i, f in enumerate(FAMILIES):
                t = orders.mine.get((m, f), 0.0)
                if _over(t, reach[(m, f)]):
                    self.flag("reach", f"{m} {f}", day, f"{SITE_NAMES[m]} {f}: {t:,.0f} t mined with {reach[(m, f)]:,.0f} t in reach")
                reach[(m, f)] -= t
                if (m, f) not in self.world.no_refill:
                    per = self.net.mine_capacity[m] * self.net.mixes[m][i]
                    reach[(m, f)] = min(reach[(m, f)] + per, self.world.reach_start[(m, f)])

    def promised(self, client: str, week: int):
        """The accepted request of a client in a week, or None."""
        for d in self.world.agents["client"].deliveries:
            if d.request.client == client and d.request.first_week <= week <= d.request.last_week:
                return d.request
        return None

    def check_rock(self, j: str, week: int, chem) -> None:
        """P2O5 floor, or the composition limits of the accepted request."""
        request = self.promised(j, week)
        limits = {"P2O5": [self.net.floor[j], None]} if request is None else request.limits
        for element, (low, high) in limits.items():
            value = chem[ELEMENTS.index(element)]
            if low is not None and value < low - 1e-6 or high is not None and value > high + 1e-6:
                rule = "floor" if request is None else "limit"
                self.flag("rock", f"{j} {element}", week * 7, f"{self.p.name(j)} {element} {rule} broken in week {week}: {value:.2f}")

    def check_weeks(self) -> None:
        """Limits of each client and calendar week. The Cs always counts the tonnes already shipped this week:
        above its limit is a fault unless the plan declares it, and then the planned tonnes alone must keep it."""
        index = {k: i for i, k in enumerate(self.net.classes)}
        planned: dict[tuple[str, int], list] = {}
        for t, orders in enumerate(self.orders):
            week = (self.start + t) // 7
            for (cls, _, j), tonnes in orders.ship.items():
                entry = planned.setdefault((j, week), [0.0, np.zeros(7)])
                entry[0] += tonnes
                entry[1] = entry[1] + self.net.chem[index[cls]] * tonnes
        whole = {k: list(v) for k, v in planned.items()}
        if self.start % 7:  # the week already started
            for j in self.p.everyone:
                for lot, t in self.world.shipped_week[j]:
                    entry = whole.setdefault((j, self.start // 7), [0.0, np.zeros(7)])
                    entry[0] += t
                    entry[1] = entry[1] + lot.chem * t
        for (j, week), (tonnes, chem_t) in sorted(whole.items()):
            if tonnes <= 1.0:
                continue
            chem, alone = chem_t / tonnes, _mean(planned.get((j, week)))
            first = week == self.start // 7
            rock = chem if self.counted or not first else alone
            if rock is not None:
                self.check_rock(j, week, rock)
            if j == EXPORT:
                continue
            request, name = self.promised(j, week), self.p.name(j)
            limit = self.ceilings[j] if request is None else request.cs
            cs, whose = client_cs(chem, self.p, j), ""
            if cs > limit + CS_TOLERANCE and first and j in self.declared:
                cs = client_cs(alone, self.p, j) if alone is not None else -np.inf
                whose = " by the planned tonnes"
            if cs > limit + CS_TOLERANCE:
                self.flag("ceiling", f"{j} {week}", week * 7,
                          f"{name} Cs ceiling broken{whose} in week {week}: {cs:.4f} above {limit:.3f}")

    def check_jorf(self) -> None:
        """Replay each Jorf stock day by day; over the single days, the ones carried out, it may
        not run shorter than the plan admits. Inside a long bucket the plan only balances totals."""
        index = {k: i for i, k in enumerate(self.net.classes)}
        days = len(self.orders)
        down = [self.availability(self.start + t).get("transport.pipeline", 1.0) <= 0 for t in range(days)]

        def arrival(t: int, corridor: str) -> int:  # the world holds pipeline batches while it is down
            while corridor == "pipeline" and t < days and down[t]:
                t += 1
            return t

        def amount(j: str, chem, tonnes: float) -> float:
            return tonnes * chem[0] / 100 if j != EXPORT else tonnes

        incoming = {j: np.zeros(days + 1) for j in self.p.everyone}
        for j, corridor, day, lot in self.world.agents["transport"].travelling():
            incoming[j][min(arrival(max(day, self.start) - self.start, corridor), days)] += amount(j, lot.chem, lot.tonnes)
        for t, orders in enumerate(self.orders):
            for (cls, corridor, j), tonnes in orders.ship.items():
                incoming[j][min(arrival(t + 1, corridor), days)] += amount(j, self.net.chem[index[cls]], tonnes)
        for j in self.p.everyone:
            pile = self.world.agents["client"].stock[j]
            held = amount(j, pile.average(), pile.tonnes()) if pile.tonnes() > 0 else 0.0
            short = 0.0
            for t in range(self.daily):
                request = self.promised(j, (self.start + t - 1) // 7)  # used from the day after it starts to leave
                used = self.net.need[j] if request is None else request.p2o5_t / (7 * request.weeks)
                held += incoming[j][t] - used
                if held < 0:
                    short, held = short - held, 0.0
            allowed = self.missing.get(j, 0.0) + max(1.0, 1e-3 * self.net.need[j])
            if short > allowed:
                self.flag(
                    "jorf", j, self.start,
                    f"{self.p.name(j)} Jorf stock runs short: {short:,.0f} t missing on replay, "
                    f"{self.missing.get(j, 0.0):,.0f} t in the plan",
                )
