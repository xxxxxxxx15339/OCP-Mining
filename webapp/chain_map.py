"""The chain map: one inline SVG drawn from a run's detailed view. No Streamlit here.

It follows OCP's screen "Vue globale supply chain": mines and their loading points, raw stocks, washing
lines, head station, pipe, terminal station, clients, port. The products of the washing plants arrive apart at
the head station; from the pipe on they are drawn as one mix. Every part is a <g data-node>, so that
webapp/map_click.py can tell which one was clicked.

Text and outlines use currentColor, so the map follows the page's light or dark theme.
Colour carries chemistry only (one blue-green scale); red is kept for stops, broken limits and missing tonnes.
When the recipe of a request is shown, its way through the chain is orange and the rest is faded.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from html import escape

from twin.constants import ARCS, EXPORT, PLANTS, SITE_NAMES
from twin.layout import Layout
from twin.physical import PIPE_KM, Physical, Rock

WIDTH, HEIGHT = 1600, 700
STOP = "#dc3c3d"
NO_DATA = "#8c8c8c"
SEA = "#a9d3ea"
RECIPE = "#f47230"
FADED = 0.28
SMALLEST = 0.002  # part of a recipe under which it is not drawn
# Blue-green sequential scale, light to dark: low value to high value.
STOPS = ("#6cc08b", "#3aa596", "#2387a8", "#2867b2", "#3b4aa8")
SCALES = {
    "ratio": {"name": "CaO/P₂O₅", "title": "CaO/P₂O₅ of the rock", "low": 1.45, "high": 1.85, "fmt": "{:.2f}"},
    "P2O5": {"name": "P₂O₅ %", "title": "P₂O₅ of the rock, %", "low": 26.0, "high": 34.0, "fmt": "{:.1f}"},
}
WIDTH_MIN, WIDTH_MAX, WIDTH_REF_T = 1.5, 16.0, 90_000.0  # line width at 0 and at 90 kt/day
NAME, VALUE, SMALL = 19, 16, 15  # font sizes: the map is drawn at about 0.7 of its size
LETTER = 0.56  # average width of a letter, in font sizes

TOP, BOTTOM = 44, 600  # the main band; the train runs under it
MINE_ORDER = ("DA", "SC", "BA", "MEA")  # the Daoui mine sits next to the Daoui plant
MINE_X, MINE_W = 6, 204
RAW_X, RAW_W, RAW_H = 240, 78, 54
PLANT_X, PLANT_W = 362, 186
HEAD_X, TERMINAL_X, STATION_W = 606, 1078, 124
PIPE_X, PIPE_W, PIPE_H = 752, 304, 40
CLIENT_X, CLIENT_W, COLUMNS = 1244, 350, 3
EXPORT_Y, EXPORT_H = 596, 96
DRYER = (606, 630, 150, 56)
RAIL_Y = DRYER[1] + DRYER[3] / 2


# ----- small helpers -----
def _num(value) -> float | None:
    """A finite float, or None for missing values (None or NaN)."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _kt(t, digits: int = 1) -> str:
    return f"{(_num(t) or 0.0) / 1000:,.{digits}f} kt"


def _share(t, capacity) -> float:
    t, capacity = _num(t) or 0.0, _num(capacity) or 0.0
    return max(0.0, min(1.0, t / capacity)) if capacity > 0 else 0.0


def _rgb(hex_: str) -> tuple[int, ...]:
    return tuple(int(hex_[k:k + 2], 16) for k in (1, 3, 5))


def colour(value, colour_by: str = "ratio") -> str:
    """Colour of a chemistry value on the fixed scale; grey when it is missing."""
    value = _num(value)
    if value is None:
        return NO_DATA
    scale = SCALES[colour_by]
    x = (value - scale["low"]) / (scale["high"] - scale["low"])
    x = max(0.0, min(1.0, x)) * (len(STOPS) - 1)
    i = min(int(x), len(STOPS) - 2)
    a, b, f = _rgb(STOPS[i]), _rgb(STOPS[i + 1]), x - i
    return "#" + "".join(f"{round(p + (q - p) * f):02x}" for p, q in zip(a, b))


def line_width(t) -> float:
    t = max(0.0, _num(t) or 0.0)
    return WIDTH_MIN + (WIDTH_MAX - WIDTH_MIN) * min(1.0, math.sqrt(t / WIDTH_REF_T))


def fit(text: str, width: float, size: float) -> str:
    """The text, cut with an ellipsis when it is wider than the room it has."""
    room = int(width / (size * LETTER))
    return text if len(text) <= room else text[: max(room - 1, 1)].rstrip() + "…"


def _text(x, y, body, size=VALUE, weight=400, anchor="start", fill="currentColor", opacity=1.0) -> str:
    dim = f' fill-opacity="{opacity}"' if opacity < 1 else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}"{dim}>{escape(str(body))}</text>')


def _frame(box, stopped=False, rx=8) -> str:
    x, y, w, h = box
    stroke, opacity, width = (STOP, 1, 2.5) if stopped else ("currentColor", 0.35, 1.2)
    return (f'<rect class="frame" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="currentColor" fill-opacity="0.05" stroke="{stroke}" stroke-opacity="{opacity}" '
            f'stroke-width="{width}"/>')


def _bar(x, y, w, share, stopped=False) -> str:
    fill, opacity = (STOP, 1) if stopped else ("currentColor", 0.6)
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="5" rx="2.5" fill="currentColor" '
            f'fill-opacity="0.15"/><rect x="{x:.1f}" y="{y:.1f}" width="{w * share:.1f}" height="5" rx="2.5" '
            f'fill="{fill}" fill-opacity="{opacity}"/>')


def _stopped(part: dict) -> bool:
    available = _num(part.get("available"))
    return available is not None and available <= 0


def _stack(heights: list[float], top: float, bottom: float) -> list[float]:
    """Top of each box when they share the band with equal gaps."""
    gap = (bottom - top - sum(heights)) / (len(heights) + 1)
    out, y = [], top + gap
    for h in heights:
        out.append(y)
        y += h + gap
    return out


def _curve(a, b) -> str:
    (x1, y1), (x2, y2) = a, b
    mid = (x1 + x2) / 2
    return f"M{x1:.1f},{y1:.1f} C{mid:.1f},{y1:.1f} {mid:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"


def node_names(layout: Layout) -> dict[str, str]:
    """Every part that can be clicked, left to right, with its name."""
    return {
        **{f"mine.{m}": f"{SITE_NAMES[m]} mine" for m in MINE_ORDER},
        **{f"raw.{m}": f"{SITE_NAMES[m]} raw stock" for m in MINE_ORDER},
        **{f"plant.{p}": f"{SITE_NAMES[p]} washing plant" for p in PLANTS},
        "head": "Head station", "pipe": "Pipeline", "terminal": "Terminal station",
        **{f"client.{c.name}": c.name for c in layout.clients},
        "export": "Drying and port", "dryers": "Dryers at the mines",
    }


@dataclass(frozen=True)
class Path:
    """The way of a request's rock through the chain, as parts of its tonnes."""

    client: str
    sources: dict[tuple[str, str], float]  # (mine, loading point)
    arcs: dict[tuple[str, str], float]  # (mine, plant)
    lines: dict[str, float]  # product line of a washing plant
    direct: dict[str, float]  # mine -> dried without washing
    rail: float  # washed, then sent by train

    def mine(self, mine: str) -> float:
        return sum(x for (m, _), x in self.sources.items() if m == mine)

    def plant(self, plant: str) -> float:
        return sum(x for (_, p), x in self.arcs.items() if p == plant)


def recipe_path(recipe: list[dict], client: str, layout: Layout) -> Path:
    """From the recipe of an answer (twin/desk.py)."""
    total = sum(x["rock_t"] for x in recipe)
    sources, arcs, lines, direct = (defaultdict(float) for _ in range(4))
    rail = 0.0
    for x in recipe:
        part = x["rock_t"] / total
        sources[x["mine"], x["source"]] += part
        if x["plant"]:
            arcs[x["mine"], x["plant"]] += part
            lines[layout.line(x["plant"], x["quality"]).label] += part
            rail += part * x["rail"]
        else:
            direct[x["mine"]] += part
    return Path(client, dict(sources), dict(arcs), dict(lines), dict(direct), rail)


class _Map:
    def __init__(self, view: Physical, day: int, colour_by: str, selected: str | None, last_cs: dict, above, path):
        self.path: Path | None = path
        self.v, self.day, self.by, self.selected = view, day, colour_by, selected
        self.last_cs, self.above = last_cs, above
        self.state, self.layout = view.run.states[day], view.layout
        self.names = node_names(view.layout)
        self.scale = SCALES[colour_by]
        sources = {m: self.layout.of_mine(m) for m in MINE_ORDER}
        # One source a line; two a line, without their quality, when that does not fit.
        self.per_row = 1 if sum(64 + 21 * len(x) for x in sources.values()) <= BOTTOM - TOP - 40 else 2
        heights = [64 + 21 * math.ceil(len(sources[m]) / self.per_row) for m in MINE_ORDER]
        self.box = {f"mine.{m}": (MINE_X, y, MINE_W, h)
                    for m, y, h in zip(MINE_ORDER, _stack(heights, TOP, BOTTOM), heights)}
        for m in MINE_ORDER:
            _, y, _, h = self.box[f"mine.{m}"]
            self.box[f"raw.{m}"] = (RAW_X, y + h / 2 - RAW_H / 2 - 8, RAW_W, RAW_H)
        heights = [64 + 25 * len(self.layout.of_plant(p)) for p in PLANTS]
        for p, y, h in zip(PLANTS, _stack(heights, TOP, BOTTOM), heights):
            self.box[f"plant.{p}"] = (PLANT_X, y, PLANT_W, h)
        lines = len(self.layout.lines)
        self.row = min(88.0, (BOTTOM - TOP - 60) / lines)
        height = self.row * lines + 12
        top = (TOP + BOTTOM - height) / 2
        self.box["head"], self.box["terminal"] = (HEAD_X, top, STATION_W, height), (TERMINAL_X, top, STATION_W, height)
        self.box["pipe"] = (PIPE_X, 226, PIPE_W, PIPE_H)
        self.box["dryers"] = DRYER
        self.box["export"] = (CLIENT_X, EXPORT_Y, CLIENT_W, EXPORT_H)
        self._client_boxes()

    def _client_boxes(self) -> None:
        rows, header = math.ceil(len(self.layout.clients) / COLUMNS), 56
        room = EXPORT_Y - 14 - (TOP - 22)
        self.cell_h = min(86.0, (room - header) / rows - 6)
        width, height = (CLIENT_W - 16 - 6 * (COLUMNS - 1)) / COLUMNS, header + rows * (self.cell_h + 6) + 2
        y = TOP - 22 + (room - height) / 2
        self.box["clients"] = (CLIENT_X, y, CLIENT_W, height)
        for i, c in enumerate(self.layout.clients):
            self.box[f"client.{c.name}"] = (CLIENT_X + 8 + (i % COLUMNS) * (width + 6),
                                            y + header + (i // COLUMNS) * (self.cell_h + 6), width, self.cell_h)

    # ----- edges and links -----
    def _edge(self, key, side, at: float = 0.5) -> tuple[float, float]:
        x, y, w, h = self.box[key]
        return {"left": (x, y + h * at), "right": (x + w, y + h * at), "top": (x + w * at, y),
                "bottom": (x + w * at, y + h)}[side]

    def _row_y(self, station: str, i: int) -> float:
        return self.box[station][1] + 8 + self.row * (i + 0.5)

    def _port(self, label: str) -> tuple[float, float]:
        """Where a product line leaves its washing plant."""
        for p in PLANTS:
            x, y, w, _ = self.box[f"plant.{p}"]
            for i, line in enumerate(self.layout.of_plant(p)):
                if line.label == label:
                    return x + w, y + 70 + 25 * i
        raise KeyError(label)

    def _value(self, rock: Rock) -> float | None:
        if rock.chem is None:
            return None
        return rock.ratio if self.by == "ratio" else float(rock.chem[0])

    def _link(self, path: str, tip: str, t, value, part: float = 0.0) -> str:
        """part: what this link carries of the recipe shown."""
        t, value = _num(t) or 0.0, _num(value)
        if self.path is not None:
            if part < SMALLEST:
                return (f'<path d="{path}" fill="none" stroke="currentColor" stroke-opacity="{FADED / 2}" '
                        f'stroke-width="{WIDTH_MIN}"/>')
            return (f'<path class="recipe" d="{path}" fill="none" stroke="{RECIPE}" stroke-linecap="round" '
                    f'stroke-width="{2.5 + 11 * part:.1f}"><title>{escape(tip)}: {part:.0%} of this request</title></path>')
        tip = f"{tip}: {_kt(t)}/day"
        if value is not None:
            tip += f", {self.scale['name']} {self.scale['fmt'].format(value)}"
        title = f"<title>{escape(tip)}</title>"
        if t <= 1e-6:
            return (f'<path d="{path}" fill="none" stroke="currentColor" stroke-opacity="0.3" '
                    f'stroke-width="{WIDTH_MIN}" stroke-dasharray="4 4">{title}</path>')
        return (f'<path d="{path}" fill="none" stroke="{colour(value, self.by)}" stroke-width="{line_width(t):.1f}" '
                f'stroke-linecap="round" stroke-opacity="0.9">{title}</path>')

    def _flow(self, path: str, tip: str, *keys, part: float = 0.0) -> str:
        """A link drawn from one or several flows of the day's state."""
        flow = _mix([self.state["links"].get(k, {}) for k in keys])
        return self._link(path, tip, flow["t"], flow[self.by], part)

    def links(self) -> list[str]:
        out, e, way = [], self._edge, self.path or Path("", {}, {}, {}, {}, 0.0)
        direct = sum(way.direct.values())
        piped, by_train = 1 - direct - way.rail, direct + way.rail
        for m in MINE_ORDER:
            out.append(self._flow(_curve(e(f"mine.{m}", "right", 0.5), (RAW_X, e(f"raw.{m}", "left")[1])),
                                  f"{self.names[f'mine.{m}']} to its raw stock", (f"mine.{m}", f"raw.{m}"), part=way.mine(m)))
        for m, p in ARCS:
            mines = [x for x in MINE_ORDER if (x, p) in ARCS]
            at = (mines.index(m) + 1) / (len(mines) + 1)
            out.append(self._flow(_curve(e(f"raw.{m}", "right"), e(f"plant.{p}", "left", at)),
                                  f"{self.names[f'raw.{m}']} to {self.names[f'plant.{p}']}", (f"raw.{m}", f"plant.{p}"), part=way.arcs.get((m, p), 0.0)))
        for p in PLANTS:
            for label, rock in self.v.washing(self.day, p).lines.items():
                i = self.v.line_names.index(label)
                out.append(self._link(_curve(self._port(label), (HEAD_X, self._row_y("head", i))),
                                      f"{label} to the head station", rock.t, self._value(rock), way.lines.get(label, 0.0)))
        pipe_y = 226 + PIPE_H / 2
        out.append(self._flow(f"M{HEAD_X + STATION_W},{pipe_y} L{PIPE_X},{pipe_y}", "Head station to the pipeline",
                              ("treated", "pipeline"), part=piped))
        out.append(self._flow(f"M{PIPE_X + PIPE_W},{pipe_y} L{TERMINAL_X},{pipe_y}", "Shipped by the pipeline today",
                              ("treated", "pipeline"), part=piped))
        # the train
        dx, dy, dw, _ = DRYER
        head_x, head_bottom = e("head", "bottom", 0.35)
        out.append(self._flow(f"M{head_x:.1f},{head_bottom:.1f} L{head_x:.1f},{dy}", "Head station to the dryers",
                              ("treated", "rail"), part=way.rail))
        raw_x, raw_y = e("raw.MEA", "right", 0.8)
        out.append(self._flow(_curve((raw_x, raw_y), (dx, RAIL_Y)), "MEA raw stock to the dryers", ("raw.MEA", "rail"),
                              part=direct))
        fan = TERMINAL_X + STATION_W
        out.append(self._flow(f"M{dx + dw},{RAIL_Y} L{fan},{RAIL_Y}", "Dryers to the train",
                              ("treated", "rail"), ("raw.MEA", "rail"), part=by_train))
        acid = [c.id for c in self.layout.clients]
        for who, key, at, start, served in (("the clients", "clients", 0.5, pipe_y, acid),
                                            ("drying and port", "export", 0.35, e("terminal", "bottom")[1] - 20, (EXPORT,))):
            end_x, end_y = e(key, "left", at)
            if key == "clients" and self.path is not None:  # to the row of the client
                end_y = e(f"client.{self.layout.client(way.client).name}", "left")[1]
            for how, y, shift in (("pipeline", start, -6), ("rail", RAIL_Y, 10)):
                out.append(self._flow(_curve((fan, y), (end_x, end_y + shift)),
                                      f"{'Pipeline' if how == 'pipeline' else 'Train'} to {who}",
                                      *((how, f"jorf.{j}") for j in served),
                                      part=0.0 if key == "export" else piped if how == "pipeline" else by_train))
        return out

    # ----- nodes -----
    def _part(self, key: str) -> float | None:
        """What this part of the chain carries of the recipe shown; None without a recipe."""
        if self.path is None:
            return None
        way, (kind, _, name) = self.path, key.partition(".")
        direct = sum(way.direct.values())
        if kind == "client":
            return float(name == self.layout.client(way.client).name)
        return {"mine": way.mine(name), "raw": way.mine(name), "plant": way.plant(name), "head": 1 - direct,
                "pipe": 1 - direct - way.rail, "terminal": 1 - direct - way.rail, "dryers": direct + way.rail}.get(kind, 0.0)

    def node(self, key: str, parts: list[str], tip: str) -> str:
        on, part = " on" if key == self.selected else "", self._part(key)
        name = escape(f"{self.names[key]}. {tip}", quote=True)
        extra = ""
        if part is not None and part < SMALLEST:
            extra = f' opacity="{FADED}"'
        elif part is not None:
            x, y, w, h = self.box[key]
            parts = [*parts, f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="none" '
                             f'stroke="{RECIPE}" stroke-width="2.5"/>']
            if key.startswith(("mine.", "plant.")):
                parts.append(f'<rect x="{x + w - 62:.1f}" y="{y - 11:.1f}" width="54" height="21" rx="10" fill="{RECIPE}"/>'
                             + _text(x + w - 35, y + 5, f"{part:.0%}", VALUE, 700, "middle", "white"))
        return (f'<g class="node{on}" data-node="{escape(key, quote=True)}" tabindex="0" role="button" '
                f'aria-label="{name}"{extra}><title>{name}</title>{"".join(parts)}</g>')

    def _tank(self, box, t, capacity, value) -> str:
        x, y, w, h = box
        inner = (h - 4) * _share(t, capacity)
        return (_frame(box, rx=7) + f'<rect x="{x + 2:.1f}" y="{y + h - 2 - inner:.1f}" width="{w - 4:.1f}" '
                f'height="{inner:.1f}" rx="5" fill="{colour(value, self.by)}" fill-opacity="0.65"/>')

    def _unit(self, box, label, part) -> list[str]:
        """Name, tonnes per day and a load bar, or STOPPED."""
        x, y, w, _ = box
        stopped, share = _stopped(part), _share(part.get("t"), part.get("capacity"))
        out = [_frame(box, stopped), _text(x + 12, y + 24, label, NAME, 600)]
        if stopped:
            out.append(_text(x + 12, y + 45, "STOPPED", VALUE, 700, fill=STOP))
        else:
            out.append(_text(x + 12, y + 45, f"{_kt(part.get('t'))}/day", VALUE, opacity=0.8))
            out.append(_text(x + w - 12, y + 45, f"{share:.0%}", VALUE, 600, "end"))
        out.append(_bar(x + 12, y + 52, w - 24, share, stopped))
        return out

    def mines(self) -> list[str]:
        out = []
        for m in MINE_ORDER:
            key = f"mine.{m}"
            x, y, w, _ = box = self.box[key]
            parts = self._unit(box, SITE_NAMES[m], self.state["mines"][m])
            n = self.per_row
            column = (w - 24 - 10 * (n - 1)) / n
            for i, s in enumerate(self.v.sources(self.day, m)):
                share, tone = s.share, 0.9
                if self.path is not None:  # the points of the recipe, as a part of this request's rock
                    share = self.path.sources.get((m, s.name), 0.0)
                    tone = 0.9 if share >= SMALLEST else 0.35
                sx, sy = x + 12 + (i % n) * (column + 10), y + 76 + 21 * (i // n)
                value = self._value(s.rock)
                parts.append(f'<circle cx="{sx + 4:.1f}" cy="{sy - 5:.1f}" r="4" fill="{colour(value, self.by)}"/>')
                room = column - 13 - (88 if n == 1 else 36)
                parts.append(_text(sx + 13, sy, fit(s.name, room, SMALL), SMALL, opacity=tone))
                if n == 1:
                    result = "none" if value is None else self.scale["fmt"].format(value)
                    parts.append(_text(sx + column - 44, sy, f"{share:.0%}", SMALL, 600, "end", opacity=tone + 0.1))
                    parts.append(_text(sx + column, sy, result, SMALL, anchor="end", opacity=0.8))
                else:
                    parts.append(_text(sx + column, sy, f"{share:.0%}", SMALL, 600, "end", opacity=tone + 0.1))
            out.append(self.node(key, parts, "Loading points, their weight and quality."))
        return out

    def raw(self) -> list[str]:
        out = []
        for m in MINE_ORDER:
            key, s = f"raw.{m}", self.state["raw"][m]
            x, y, w, h = box = self.box[key]
            label = f"{(_num(s['t']) or 0) / 1000:,.0f} of {_kt(s['capacity'], 0)}"
            out.append(self.node(key, [self._tank(box, s["t"], s["capacity"], s[self.by]),
                                       _text(x + w / 2, y + h + 18, label, SMALL, 600, "middle")],
                                 "Level, quality and history."))
        return out

    def plants(self) -> list[str]:
        out = []
        for p in PLANTS:
            key = f"plant.{p}"
            x, y, w, _ = box = self.box[key]
            parts = self._unit(box, SITE_NAMES[p], self.state["plants"][p])
            for i, (line, rock) in enumerate(zip(self.layout.of_plant(p), self.v.washing(self.day, p).lines.values())):
                ly, value = y + 75 + 25 * i, self._value(rock)
                result = "none" if value is None else self.scale["fmt"].format(value)
                parts.append(f'<circle cx="{x + w:.1f}" cy="{ly - 5:.1f}" r="6" fill="{colour(value, self.by)}" '
                             f'stroke="currentColor" stroke-opacity="0.35"/>')
                parts.append(_text(x + 12, ly, fit(line.name or "Product", 84, VALUE), VALUE, 600 if line.name else 400))
                parts.append(_text(x + w - 14, ly, f"{self.scale['name'].split(' ')[0]} {result}", SMALL,
                                   anchor="end", opacity=0.8))
            out.append(self.node(key, parts, "Ore received, washing, product lines and rejects."))
        return out

    def head(self) -> str:
        """Each product line keeps its own tanks, on the row where it arrives. The panel gives their content."""
        x, y, w, _ = box = self.box["head"]
        tanks = self.v.head_tanks(self.day)
        parts = [_frame(box, rx=10), _text(x + w / 2, y - 10, "Head station", NAME, 600, "middle")]
        for i, line in enumerate(self.layout.lines):
            own, gap = [t for t in tanks if t.line == line.label], 4
            size = min(38.0, (w - 16 - gap * (len(own) - 1)) / len(own))
            left = x + w / 2 - (size * len(own) + gap * (len(own) - 1)) / 2
            for k, t in enumerate(own):
                parts.append(self._tank((left + k * (size + gap), y + 12 + self.row * i, size, self.row - 12),
                                        t.rock.t, t.capacity_t, self._value(t.rock)))
        return self.node("head", parts, f"{len(tanks)} tanks: level, quality and history.")

    def terminal(self) -> str:
        """The mix that leaves the pipe, shared between the tanks, which fill one after the other."""
        x, y, w, h = box = self.box["terminal"]
        tanks = self.v.terminal_tanks(self.day)
        held, n = _together(t.rock for t in tanks), len(tanks)
        columns = next(c for c in range(2, n + 2) if math.ceil(n / c) * 34 <= h - 12 or c >= n)
        rows, gap = math.ceil(n / columns), 4
        size = min(38.0, (w - 16 - gap * (columns - 1)) / columns)
        tall, left = (h - 12) / rows - 6, x + w / 2 - (size * columns + gap * (columns - 1)) / 2
        parts, rest = [_frame(box, rx=10), _text(x + w / 2, y - 10, "Terminal station", NAME, 600, "middle")], held.t
        for k, t in enumerate(tanks):
            inside = min(rest, t.capacity_t)
            rest -= inside
            parts.append(self._tank((left + (k % columns) * (size + gap), y + 9 + (k // columns) * (tall + 6), size, tall),
                                    inside, t.capacity_t, self._value(held)))
        return self.node("terminal", parts, f"{n} tanks: level, quality and history.")

    def pipe(self) -> str:
        x, y, w, h = self.box["pipe"]
        part, held = self.state["pipeline"], _together(s.rock for s in self.v.pipe(self.day) if s.kind == "slurry")
        parts = [_text(x + w / 2, y - 40, "Pipeline", NAME, 600, "middle")]
        if _stopped(part):
            parts.append(_text(x + w / 2, y - 16, "STOPPED", VALUE, 700, "middle", STOP))
        else:
            load = _share(part["t"], part["capacity"])
            parts.append(_text(x + w / 2, y - 16, f"{_kt(part['t'])}/day, {load:.0%} of capacity", VALUE,
                               anchor="middle", opacity=0.8))
        stroke, width = (STOP, 2.5) if _stopped(part) else ("currentColor", 1.5)
        parts.append(f'<rect class="frame" x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" '
                     f'fill="{colour(self._value(held), self.by)}" stroke="{stroke}" stroke-opacity="0.6" '
                     f'stroke-width="{width}"/>')
        parts += [_text(at, y + h + 20, name, SMALL, anchor=anchor, opacity=0.7) for at, name, anchor in (
            (x, "Khouribga", "start"), (x + w / 2, f"{PIPE_KM:.0f} km", "middle"), (x + w, "Jorf Lasfar", "end"))]
        return self.node("pipe", parts, f"{_kt(held.t)} of rock on its way. Flow, density, quality and history.")

    def clients(self) -> list[str]:
        x, y, w, h = self.box["clients"]
        today = self.v.clients(self.day)
        out = [f'<rect x="{x}" y="{y:.1f}" width="{w}" height="{h:.1f}" rx="10" fill="none" '
               f'stroke="currentColor" stroke-opacity="0.3" stroke-dasharray="3 4"/>',
               _text(x + 12, y + 23, "Clients", NAME, 600)]
        missing = sum(_num(self.state["jorf"][c.id].get("missing_t")) or 0.0 for c in today)
        if missing > 0.5:
            out.append(_text(x + 12, y + 45, f"{missing:,.0f} t missing today", VALUE, 700, fill=STOP))
        else:
            out.append(_text(x + 12, y + 45, f"Consumption {_kt(sum(c.rock.t for c in today))}/day", VALUE, opacity=0.8))
        most = max(c.rock.t for c in today)
        for c in today:
            key = f"client.{c.name}"
            x, y, w, h = box = self.box[key]
            cs, above = _num(self.last_cs.get(c.id)), c.id in self.above
            step = min(20.0, (h - 32) / 2)
            parts = [_frame(box, rx=6), _text(x + 8, y + 20, fit(c.name, w - 12, VALUE + 1), VALUE + 1, 600),
                     _text(x + 8, y + 20 + step, f"{_kt(c.rock.t)}/day", SMALL, opacity=0.8),
                     _text(x + 8, y + 20 + 2 * step, "Cs not known" if cs is None else f"Cs {cs:.3f}", SMALL,
                           700 if above else 400, fill=STOP if above else "currentColor", opacity=1 if above else 0.8),
                     _bar(x + 8, y + h - 9, w - 16, _share(c.rock.t, most))]  # its consumption against the largest one
            out.append(self.node(key, parts, "Consumption, Cs, flow, density and requests."))
        return out

    def port(self) -> str:
        x, y, w, h = box = self.box["export"]
        s = self.state["jorf"][EXPORT]
        days = _num(s.get("days"))
        held = f"{_kt(s['t'])} held" + (f", {days:.1f} days" if days is not None else "")
        parts = [_frame(box), _text(x + 12, y + 24, "Drying and port", NAME, 600),
                 _text(x + 12, y + 46, held, VALUE, opacity=0.8)]
        missing = _num(s.get("missing_t")) or 0.0
        if missing > 0.5:
            parts.append(_text(x + 12, y + 68, f"{missing:,.0f} t missing today", VALUE, 700, fill=STOP))
        for i in range(3):
            sx, sy = x + 172 + 60 * i, y + h - 24
            parts.append(f'<path d="M{sx},{sy} l8,14 h34 l8,-14 z M{sx + 8},{sy - 2} v-9 h14 v9 z" '
                         f'fill="currentColor" fill-opacity="0.45"/>')
        parts.append(f'<path d="M{x + 12},{y + h - 6} h{w - 24}" stroke="{SEA}" stroke-width="4" '
                     'stroke-linecap="round"/>')
        return self.node("export", parts, "Export rock: stock, shipments and quality.")

    def train(self) -> str:
        x, y, w, _ = DRYER
        return (self.node("dryers", self._unit(DRYER, "Dryers", self.state["dryers"]), "Rock dried for the train.")
                + _text(x + w + 14, RAIL_Y + 22, f"Train {_kt(self.state['rail']['t'])}/day", VALUE, opacity=0.8))

    def legend(self) -> str:
        scale, x, y, w = self.scale, PIPE_X + 8, 400, 286
        if self.path is not None:
            name = self.layout.client(self.path.client).name
            return (f'<path d="M{x},{y - 5} h34" stroke="{RECIPE}" stroke-width="7" stroke-linecap="round"/>'
                    + _text(x + 48, y, fit(f"Recipe of {name}", w - 48, SMALL), SMALL, 600)
                    + _text(x, y + 26, "Percentages: part of this request's rock", SMALL, opacity=0.75)
                    + _text(x, y + 48, "Faded: not used by it", SMALL, opacity=0.75))
        stops = "".join(f'<stop offset="{i / (len(STOPS) - 1):.2f}" stop-color="{c}"/>' for i, c in enumerate(STOPS))
        parts = [f'<defs><linearGradient id="chem-scale">{stops}</linearGradient></defs>',
                 _text(x, y, f"Colour: {scale['title']}", SMALL, 600, opacity=0.8),
                 f'<rect x="{x}" y="{y + 9}" width="{w}" height="10" rx="3" fill="url(#chem-scale)"/>']
        for k in range(5):
            value = scale["low"] + (scale["high"] - scale["low"]) * k / 4
            parts.append(_text(x + w * k / 4, y + 36, scale["fmt"].format(value), SMALL, anchor="middle", opacity=0.75))
        y += 66
        parts.append(_text(x, y, "Line width: tonnes a day", SMALL, 600, opacity=0.8))
        for i, t in enumerate((5_000, 30_000, 80_000)):
            lx = x + i * 96
            parts.append(f'<line x1="{lx}" y1="{y + 17}" x2="{lx + 34}" y2="{y + 17}" stroke="currentColor" '
                         f'stroke-opacity="0.6" stroke-width="{line_width(t):.1f}"/>')
            parts.append(_text(lx + 42, y + 22, f"{t // 1000} kt", SMALL, opacity=0.75))
        y += 48
        parts.append(f'<line x1="{x}" y1="{y - 5}" x2="{x + 34}" y2="{y - 5}" stroke="currentColor" '
                     f'stroke-opacity="0.4" stroke-width="{WIDTH_MIN}" stroke-dasharray="4 4"/>')
        parts.append(_text(x + 42, y, "nothing moved", SMALL, opacity=0.75))
        return "".join(parts)

    def draw(self) -> str:
        heads = (("Mines", MINE_X + MINE_W / 2), ("Raw stock", RAW_X + RAW_W / 2),
                 ("Washing plants", PLANT_X + PLANT_W / 2))
        body = [*self.links(), *self.mines(), *self.raw(), *self.plants(),
                self.head(), self.pipe(), self.terminal(), *self.clients(), self.port(), self.train(),
                *(_text(x, 24, name, VALUE, 600, "middle", opacity=0.6) for name, x in heads), self.legend()]
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" role="group" '
                f'aria-label="Supply chain map" style="max-width:{WIDTH}px;font-family:inherit">'
                + "".join(body) + "</svg>")


def _together(rocks) -> Rock:
    """Several rocks as one mix."""
    rocks = [r for r in rocks if r.t > 0 and r.chem is not None]
    t = sum(r.t for r in rocks)
    return Rock(t, sum(r.t * r.chem for r in rocks) / t if t > 0 else None)


def _mix(flows: list[dict]) -> dict:
    """Tonnes and chemistry of flows put together; the ratio is recomputed from CaO and P2O5."""
    t = sum(_num(v.get("t")) or 0.0 for v in flows)
    moving = [v for v in flows if (_num(v.get("t")) or 0.0) > 0]
    if t <= 0 or any(_num(v.get("P2O5")) is None or _num(v.get("ratio")) is None for v in moving):
        return {"t": t, "P2O5": None, "ratio": None}
    p2o5 = sum(v["t"] * v["P2O5"] for v in moving)
    cao = sum(v["t"] * v["P2O5"] * v["ratio"] for v in moving)
    return {"t": t, "P2O5": p2o5 / t, "ratio": cao / p2o5 if p2o5 > 0 else None}


def chain_svg(view: Physical, day: int, colour_by: str = "ratio", selected: str | None = None,
              last_cs: dict[str, float] | None = None, above=(), path: Path | None = None) -> str:
    """The whole chain for one day, left to right, as an SVG string. Clients by identity: last_cs, the last measured
    Cs of each; above, those whose last whole week was above their limit. path: the recipe to show."""
    if colour_by not in SCALES:
        raise ValueError(f"colour_by must be one of {', '.join(SCALES)}")
    return _Map(view, day, colour_by, selected, last_cs or {}, above, path).draw()
