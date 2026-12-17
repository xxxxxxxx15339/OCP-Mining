"""The chain map: one inline SVG drawn from a day's state dict. Pure function, no Streamlit.

Text and outlines use currentColor, so the map follows the page's light or dark theme.
Colour carries chemistry only (one blue-green scale); red is kept for stops and broken ceilings.
"""

from __future__ import annotations

import math
from html import escape

from twin.constants import MINES, PLANTS, SITE_NAMES

WIDTH, HEIGHT = 1200, 520
STOP = "#dc3c3d"
NO_DATA = "#8c8c8c"
# Blue-green sequential scale, light to dark: low value to high value.
STOPS = ("#6cc08b", "#3aa596", "#2387a8", "#2867b2", "#3b4aa8")
SCALES = {
    "ratio": {"name": "CaO/P₂O₅", "title": "CaO/P₂O₅ of the flow", "low": 1.45, "high": 1.85, "fmt": "{:.2f}"},
    "P2O5": {"name": "P₂O₅ %", "title": "P₂O₅ of the flow, %", "low": 26.0, "high": 34.0, "fmt": "{:.0f}"},
}
WIDTH_MIN, WIDTH_MAX, WIDTH_REF_T = 1.5, 14.0, 90_000.0  # line width at 0 and at 90 kt/day
NAME, VALUE, SMALL = 16, 14, 13  # font sizes: the map is drawn at about 0.8 of its size in a wide page

# Node boxes: x, y (top left), width, height.
MINE_Y = {"SC": 96, "BA": 216, "MEA": 336}
PLANT_Y = {"Daoui": 80, "BeniAmir": 200, "MEA": 336}
CLIENT_Y = {"A": 112, "B": 206, "EXPORT": 300}
BOX = {
    **{f"mine.{m}": (14, y, 164, 64) for m, y in MINE_Y.items()},
    **{f"raw.{m}": (220, y + 2, 90, 58) for m, y in MINE_Y.items()},
    **{f"plant.{p}": (416, y, 184, 64) for p, y in PLANT_Y.items()},
    "treated": (676, 150, 100, 150),
    "dryers": (644, 436, 164, 64),
    **{f"jorf.{j}": (1004, y, 188, 76) for j, y in CLIENT_Y.items()},
}
PIPE_Y, RAIL_Y, FAN_X = 58, 468, 900
CLIENT_NAMES = {"A": "Client A", "B": "Other clients", "EXPORT": "Export"}


# ----- small helpers -----
def _num(value) -> float | None:
    """A finite float, or None for missing values (None or NaN)."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _kt(t, digits: int = 1) -> str:
    t = _num(t) or 0.0
    return f"{t / 1000:,.{digits}f} kt"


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


def _text(x, y, body, size=VALUE, weight=400, anchor="start", fill="currentColor", opacity=1.0) -> str:
    dim = f' fill-opacity="{opacity}"' if opacity < 1 else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}"{dim}>{escape(str(body))}</text>')


def _box(key, stopped=False, rx=8) -> str:
    x, y, w, h = BOX[key]
    stroke, opacity, width = (STOP, 1, 2) if stopped else ("currentColor", 0.35, 1)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="currentColor" fill-opacity="0.05" '
            f'stroke="{stroke}" stroke-opacity="{opacity}" stroke-width="{width}"/>')


def _bar(x, y, w, share, stopped=False) -> str:
    fill, opacity = (STOP, 1) if stopped else ("currentColor", 0.6)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="5" rx="2.5" fill="currentColor" fill-opacity="0.15"/>'
            f'<rect x="{x}" y="{y}" width="{w * share:.1f}" height="5" rx="2.5" fill="{fill}" '
            f'fill-opacity="{opacity}"/>')


def _stopped(state_part) -> bool:
    available = _num(state_part.get("available"))
    return available is not None and available <= 0


# ----- links -----
def _edge(key, side) -> tuple[float, float]:
    x, y, w, h = BOX[key]
    return {"left": (x, y + h / 2), "right": (x + w, y + h / 2),
            "top": (x + w / 2, y), "bottom": (x + w / 2, y + h)}[side]


def _curve(a, b) -> str:
    (x1, y1), (x2, y2) = a, b
    mid = (x1 + x2) / 2
    return f"M{x1:.1f},{y1:.1f} C{mid:.1f},{y1:.1f} {mid:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"


def _paths() -> dict[tuple[str, str], str]:
    """SVG path of every link the map draws, keyed like state["links"]."""
    paths = {}
    for m in MINES:
        paths[(f"mine.{m}", f"raw.{m}")] = _curve(_edge(f"mine.{m}", "right"), _edge(f"raw.{m}", "left"))
    for m, p in (("SC", "Daoui"), ("SC", "BeniAmir"), ("BA", "BeniAmir"), ("MEA", "MEA")):
        paths[(f"raw.{m}", f"plant.{p}")] = _curve(_edge(f"raw.{m}", "right"), _edge(f"plant.{p}", "left"))
    tx, ty, _, _ = BOX["treated"]
    for i, p in enumerate(PLANTS):
        paths[(f"plant.{p}", "treated")] = _curve(_edge(f"plant.{p}", "right"), (tx, ty + 30 + 40 * i))
    (top_x, top_y), (bottom_x, bottom_y) = _edge("treated", "top"), _edge("treated", "bottom")
    paths[("treated", "pipeline")] = (f"M{top_x:.1f},{top_y:.1f} L{top_x:.1f},{PIPE_Y + 20} "
                                      f"Q{top_x:.1f},{PIPE_Y} {top_x + 20:.1f},{PIPE_Y} L{FAN_X},{PIPE_Y}")
    paths[("treated", "rail")] = f"M{bottom_x:.1f},{bottom_y:.1f} L{bottom_x:.1f},{BOX['dryers'][1]}"
    rx, ry, rw, rh = BOX["raw.MEA"]
    dx, dy, dw, dh = BOX["dryers"]
    paths[("raw.MEA", "rail")] = _curve((rx + rw, ry + rh - 10), (dx, dy + dh / 2))
    paths[("dryers", "rail")] = f"M{dx + dw},{RAIL_Y} L{FAN_X},{RAIL_Y}"
    for j in CLIENT_Y:
        end_x, end_y = _edge(f"jorf.{j}", "left")
        paths[("pipeline", f"jorf.{j}")] = _curve((FAN_X, PIPE_Y), (end_x, end_y - 12))
        paths[("rail", f"jorf.{j}")] = _curve((FAN_X, RAIL_Y), (end_x, end_y + 12))
    return paths


PATHS = _paths()


def _mix(flows: list[dict]) -> dict:
    """Tonnes and chemistry of flows put together; the ratio is recomputed from CaO and P2O5."""
    t = sum(_num(v.get("t")) or 0.0 for v in flows)
    moving = [v for v in flows if (_num(v.get("t")) or 0.0) > 0]
    if t <= 0 or any(_num(v.get("P2O5")) is None or _num(v.get("ratio")) is None for v in moving):
        return {"t": t, "P2O5": None, "ratio": None}
    p2o5 = sum(v["t"] * v["P2O5"] for v in moving)
    cao = sum(v["t"] * v["P2O5"] * v["ratio"] for v in moving)
    return {"t": t, "P2O5": p2o5 / t, "ratio": cao / p2o5 if p2o5 > 0 else None}


def _name(node: str) -> str:
    kind, _, site = node.partition(".")
    if kind == "jorf":
        return CLIENT_NAMES.get(site, site)
    if kind == "treated":
        return "Head tanks"
    if not site:
        return kind.capitalize()
    return f"{SITE_NAMES.get(site, site)} {({'mine': 'mine', 'raw': 'raw stock', 'plant': 'plant'})[kind]}"


def _links(state, colour_by) -> list[str]:
    links = dict(state.get("links", {}))
    # The rail leaving the dryers carries what came in from the head tanks and from MEA's raw stock.
    links[("dryers", "rail")] = _mix([links.get(("treated", "rail"), {}), links.get(("raw.MEA", "rail"), {})])
    scale, out = SCALES[colour_by], []
    for (src, dst), path in PATHS.items():
        v = links.get((src, dst), {})
        t, chem = _num(v.get("t")) or 0.0, _num(v.get(colour_by))
        tip = f"{_name(src)} to {_name('dryers' if dst == 'rail' and src != 'dryers' else dst)}: {_kt(t)}/day"
        if chem is not None:
            tip += f", {scale['name']} {scale['fmt'].format(chem)}"
        title = f"<title>{escape(tip)}</title>"
        if t <= 1e-6:
            out.append(f'<path d="{path}" fill="none" stroke="currentColor" stroke-opacity="0.3" '
                       f'stroke-width="{WIDTH_MIN}" stroke-dasharray="4 4">{title}</path>')
        else:
            out.append(f'<path d="{path}" fill="none" stroke="{colour(chem, colour_by)}" '
                       f'stroke-width="{line_width(t):.1f}" stroke-linecap="round" stroke-opacity="0.9">{title}</path>')
    return out


# ----- nodes -----
def _tank(key, s, colour_by) -> str:
    """A stock: a tank filled to its level, in the colour of its chemistry."""
    x, y, w, h = BOX[key]
    inner = (h - 4) * _share(s.get("t"), s.get("capacity"))
    return (_box(key, rx=10) +
            f'<rect x="{x + 2}" y="{y + h - 2 - inner:.1f}" width="{w - 4}" height="{inner:.1f}" rx="8" '
            f'fill="{colour(s.get(colour_by), colour_by)}" fill-opacity="0.55"/>')


def _stock_label(x, y, s, anchor="middle") -> str:
    capacity = _num(s.get("capacity"))
    of = f'<tspan font-weight="400" fill-opacity="0.75"> of {_kt(capacity, 0)}</tspan>' if capacity else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{VALUE}" font-weight="600" text-anchor="{anchor}" '
            f'fill="currentColor">{escape(_kt(s.get("t"), 0))}{of}</text>')


def _unit(key, label, s) -> str:
    """A mine, a plant or the dryers: name, tonnes per day and a load bar, or STOPPED."""
    x, y, w, _ = BOX[key]
    stopped = _stopped(s)
    share = _share(s.get("t"), s.get("capacity"))
    parts = [_box(key, stopped), _text(x + 12, y + 24, label, NAME, 600)]
    if stopped:
        parts.append(_text(x + 12, y + 44, "STOPPED", VALUE, 700, fill=STOP))
    else:
        parts.append(_text(x + 12, y + 44, f"{_kt(s.get('t'))}/day", VALUE, opacity=0.8))
        parts.append(_text(x + w - 12, y + 44, f"{share:.0%}", VALUE, 600, "end"))
    parts.append(_bar(x + 12, y + 52, w - 24, share, stopped))
    return "".join(parts)


def _client(j, s, week_done: bool) -> str:
    key = f"jorf.{j}"
    x, y, _, _ = BOX[key]
    parts = [_box(key), _text(x + 12, y + 22, CLIENT_NAMES[j], NAME, 600)]
    days = _num(s.get("days"))
    stock = f"{_kt(s.get('t'))} held" + (f", {days:.1f} days" if days is not None else "")
    parts.append(_text(x + 12, y + 45, stock, VALUE, opacity=0.8))
    missing = _num(s.get("missing_t")) or 0.0
    cs, ceiling = _num(s.get("cs_week")), _num(s.get("ceiling"))
    if missing > 0.5:
        parts.append(_text(x + 12, y + 66, f"{missing:,.0f} t missing today", VALUE, 700, fill=STOP))
    elif cs is not None and ceiling is not None:
        above = cs > ceiling + 5e-4
        if above and not week_done:  # the ceiling is judged on the whole week: not broken yet
            line, above = f"Cs {cs:.3f} so far, ceiling {ceiling:.3f}", False
        else:
            line = f"Cs {cs:.3f} {'>' if above else '≤'} ceiling {ceiling:.3f}"
        parts.append(_text(x + 12, y + 66, line, VALUE, 700 if above else 400,
                           fill=STOP if above else "currentColor", opacity=1 if above else 0.8))
    return "".join(parts)


def _labels(state) -> list[str]:
    pipe = state.get("pipeline", {})
    x = _edge("treated", "top")[0] + 36
    if _stopped(pipe):
        pipe_value = _text(x + 70, PIPE_Y - 12, "STOPPED", VALUE, 700, fill=STOP)
    else:
        share = _share(pipe.get("t"), pipe.get("capacity"))
        pipe_value = _text(x + 70, PIPE_Y - 12, f"{_kt(pipe.get('t'))}/day, {share:.0%} of capacity", VALUE,
                           opacity=0.8)
    rail_x = BOX["dryers"][0] + BOX["dryers"][2] + 16
    tx, ty, tw, _ = BOX["treated"]
    header = {"Mines": _edge("mine.SC", "top")[0], "Raw stock": _edge("raw.SC", "top")[0],
              "Washing plants": _edge("plant.Daoui", "top")[0], "Head tanks": tx + tw / 2}
    return [
        _text(x, PIPE_Y - 12, "Pipeline", NAME, 600), pipe_value,
        _text(rail_x, RAIL_Y + 26, "Rail", NAME, 600),
        _text(rail_x + 38, RAIL_Y + 26, f"{_kt(state.get('rail', {}).get('t'))}/day", VALUE, opacity=0.8),
        *(_text(hx, 22, name, VALUE, 600, "middle", opacity=0.6) for name, hx in header.items()),
        _stock_label(tx + tw + 12, ty + 70, state.get("treated", {}), "start"),
        ('<rect x="994" y="82" width="204" height="304" rx="12" fill="none" stroke="currentColor" '
        'stroke-opacity="0.3" stroke-dasharray="2 4"/>'),
        _text(1096, 101, "Jorf Lasfar", VALUE, 600, "middle", opacity=0.6),
    ]


def _legend(colour_by) -> str:
    scale = SCALES[colour_by]
    x, y, w = 20, 456, 230
    stops = "".join(f'<stop offset="{i / (len(STOPS) - 1):.2f}" stop-color="{c}"/>' for i, c in enumerate(STOPS))
    parts = [f'<defs><linearGradient id="chem-scale">{stops}</linearGradient></defs>',
             _text(x, y, scale["title"], SMALL, 600, opacity=0.8),
             f'<rect x="{x}" y="{y + 8}" width="{w}" height="10" rx="3" fill="url(#chem-scale)"/>']
    for k in range(5):
        value = scale["low"] + (scale["high"] - scale["low"]) * k / 4
        parts.append(_text(x + w * k / 4, y + 34, scale["fmt"].format(value), SMALL, anchor="middle", opacity=0.75))
    lx = x + w + 40
    parts.append(_text(lx, y, "Line width, t/day", SMALL, 600, opacity=0.8))
    for i, t in enumerate((5_000, 30_000, 80_000)):
        yy = y + 14 + i * 14
        parts.append(f'<line x1="{lx}" y1="{yy}" x2="{lx + 34}" y2="{yy}" stroke="currentColor" '
                     f'stroke-opacity="0.6" stroke-width="{line_width(t):.1f}"/>')
        parts.append(_text(lx + 42, yy + 4, f"{t // 1000} kt", SMALL, opacity=0.75))
    lx2 = lx + 100
    parts.append(f'<line x1="{lx2}" y1="{y + 14}" x2="{lx2 + 34}" y2="{y + 14}" stroke="currentColor" '
                 f'stroke-opacity="0.3" stroke-width="{WIDTH_MIN}" stroke-dasharray="4 4"/>')
    parts.append(_text(lx2 + 42, y + 18, "nothing moved", SMALL, opacity=0.75))
    parts.append(f'<line x1="{lx2}" y1="{y + 30}" x2="{lx2 + 34}" y2="{y + 30}" stroke="{NO_DATA}" '
                 f'stroke-width="4"/>')
    parts.append(_text(lx2 + 42, y + 34, "no analysis", SMALL, opacity=0.75))
    return "".join(parts)


def chain_svg(state: dict, colour_by: str = "ratio") -> str:
    """The whole chain for one day, left to right, as an SVG string."""
    if colour_by not in SCALES:
        raise ValueError(f"colour_by must be one of {', '.join(SCALES)}")
    body = _links(state, colour_by)
    for m in MINES:
        raw = state.get("raw", {}).get(m, {})
        rx, ry, rw, rh = BOX[f"raw.{m}"]
        body += [_unit(f"mine.{m}", SITE_NAMES[m], state.get("mines", {}).get(m, {})),
                 _tank(f"raw.{m}", raw, colour_by), _stock_label(rx + rw / 2, ry + rh + 18, raw)]
    for p in PLANTS:
        body.append(_unit(f"plant.{p}", SITE_NAMES[p], state.get("plants", {}).get(p, {})))
    treated = dict(state.get("treated", {}))
    treated[colour_by] = state.get("links", {}).get(("treated", "pipeline"), {}).get(colour_by)
    body.append(_tank("treated", treated, colour_by))
    body.append(_unit("dryers", "Dryers", state.get("dryers", {})))
    week_done = state.get("day", 0) % 7 == 6
    body += [_client(j, state.get("jorf", {}).get(j, {}), week_done) for j in CLIENT_Y]
    body += _labels(state)
    body.append(_legend(colour_by))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" role="img" '
            f'aria-label="Supply chain map" style="max-width:{WIDTH}px;font-family:inherit">'
            + "".join(body) + "</svg>")
