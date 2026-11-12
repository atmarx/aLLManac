"""The help site's maps: a short data file in, an animated picture out.

A page says `<!-- map: one-message -->` and the build puts a figure there,
drawn from docs/maps/one-message.yaml.  The layouts are fixed and drawn by
hand, so every picture lines up and they all look like one family; a data
file supplies only the words.  Nothing runs in the reader's browser but CSS,
and nothing is loaded from anywhere.

Two layouts:

  line  one thing travels along a line of stops and comes back
        (a message; docs/maps/one-message.yaml)
  fan   one request reaches a stop that makes several things, and each
        appears as it is made (a new course, a roster change)

Each map is drawn twice from the same data: wide, for a screen with room,
and tall, for a phone, where the line runs down the page.  CSS shows one.

The guides cannot see a picture.  `describe(name)` returns the map's own
prose, and docs/corpus.py puts that where the marker was.
"""

import html
import pathlib
import re
import textwrap

import yaml

MAPS = pathlib.Path(__file__).parent / "maps"
MARKER = re.compile(r"<!-- map: ([a-z0-9-]+) -->")
W = 1000
TALL = 380      # the tall drawing's width; a phone shows it at about its own size


def _load(name: str) -> dict:
    return yaml.safe_load((MAPS / f"{name}.yaml").read_text())


def describe(name: str) -> str:
    return " ".join(_load(name)["describe"].split())


def _e(s) -> str:
    return html.escape(str(s), quote=False)


def _lines(cls, x, y, lines, anchor="middle", step=18):
    """Stacked lines of text.  One <text>, a <tspan> a line."""
    if isinstance(lines, str):
        lines = [lines]
    spans = "".join(f'<tspan x="{x}" y="{y + i * step}">{_e(l)}</tspan>' for i, l in enumerate(lines))
    return f'<text class="{cls}" text-anchor="{anchor}">{spans}</text>'


def _anchor(i, n):
    return "start" if i == 0 else "end" if i == n - 1 else "middle"


def _pct(t, total):
    return f"{100 * t / total:.2f}%"


def _line(m: dict, uid: str):
    stops = m["stops"]
    n = len(stops)
    x0, x1, y = 60, 940, 132
    xs = [round(x0 + i * (x1 - x0) / (n - 1)) for i in range(n)]
    o = []
    for i, (s, x) in enumerate(zip(stops, xs)):
        a = _anchor(i, n)
        if s.get("name"):
            o.append(f'<text class="map-name" x="{x}" y="50" text-anchor="{a}">{_e(s["name"])}</text>')
        o.append(_lines("map-gloss", x, 73, s.get("gloss", []), a))
    o.append(f'<line class="map-line" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}"/>')
    for s, x in zip(stops, xs):
        if s.get("gate"):
            o.append(f'<line class="map-gate" x1="{x - 7}" y1="{y - 16}" x2="{x - 7}" y2="{y + 16}"/>'
                     f'<line class="map-gate" x1="{x + 7}" y1="{y - 16}" x2="{x + 7}" y2="{y + 16}"/>')
        else:
            keeps = " map-keeps" if s.get("keeps") else ""
            o.append(f'<circle class="map-stop{keeps}" cx="{x}" cy="{y}" r="11"/>')
    o.append(f'<circle class="map-traveller {uid}-t" cx="{x0}" cy="{y}" r="6"/>')
    for i, (s, x) in enumerate(zip(stops, xs)):
        if s.get("soft"):
            o.append(f'<text class="map-soft" x="{x}" y="172" text-anchor="{_anchor(i, n)}">{_e(s["soft"])}</text>')
    rows = max((len(s.get("entry", [])) for s in stops), default=0)
    top, bottom = 248, 248 + 27 + rows * 19 + 14
    o.append(f'<text class="map-head" x="{x0}" y="{top - 16}">{_e(m["ledger"])}</text>')
    o.append(f'<line class="map-rule" x1="{x0}" y1="{top}" x2="{x1}" y2="{top}"/>')
    o.append(f'<line class="map-rule" x1="{x0}" y1="{bottom}" x2="{x1}" y2="{bottom}"/>')
    writes = []
    for i, (s, x) in enumerate(zip(stops, xs)):
        if not s.get("entry"):
            continue
        a = _anchor(i, n)
        quiet = "" if s.get("keeps") or s.get("gate") else " map-quiet"
        o.append(_lines("map-entry" + quiet, x, top + 27, s["entry"], a, 19))
        if s.get("keeps") or s.get("gate"):
            o.append(f'<line class="map-drop" x1="{x}" y1="184" x2="{x}" y2="{top - 4}"/>')
        if s.get("keeps"):
            o.append(f'<line class="map-written {uid}-w{i}" x1="{x - 65}" y1="{bottom}" x2="{x + 65}" y2="{bottom}" pathLength="100"/>')
            writes.append(i)
    key_y = bottom + 38
    o.append(_key(m.get("key", []), x0, key_y))

    # The loop: out along the line pausing at each real stop, a longer pause
    # at the far end where the answer is made, and back.
    real = [i for i, s in enumerate(stops) if not s.get("gate")]
    total, t, travel, arrive = 0.0, 0.5, [], {}
    travel.append((0.0, 0)), travel.append((t, 0))
    for a, b in zip(real, real[1:]):
        t += 0.9 + (xs[b] - xs[a]) / 400
        travel.append((t, xs[b] - x0)); arrive[b] = t
        t += 1.0 if b == real[-1] else 0.5
        travel.append((t, xs[b] - x0))
    turned = t - 0.5
    for a, b in zip(real[::-1], real[::-1][1:]):
        t += 0.9 + (xs[a] - xs[b]) / 400
        travel.append((t, xs[b] - x0))
        if b != real[0]:
            t += 0.3
            travel.append((t, xs[b] - x0))
    total = t + 0.4
    css = [f"@keyframes {uid}-go {{" + " ".join(f"{_pct(tt, total)} {{ transform: translateX({dx}px); }}" for tt, dx in travel)
           + " 100% { transform: translateX(0); } }",
           f"@keyframes {uid}-fill {{ 0%, {_pct(turned - 0.2, total)} {{ fill: var(--map-paper); }} "
           f"{_pct(turned + 0.2, total)}, {_pct(total - 0.4, total)} {{ fill: var(--map-message); }} 100% {{ fill: var(--map-paper); }} }}"]
    anim = [f".{uid}-t {{ animation: {uid}-go {total:.1f}s cubic-bezier(.45,0,.25,1) infinite, {uid}-fill {total:.1f}s linear infinite; }}"]
    for i in writes:
        at = arrive[i]
        css.append(f"@keyframes {uid}-w{i} {{ 0%, {_pct(at - 0.1, total)} {{ stroke-dashoffset: 100; }} "
                   f"{_pct(at + 0.5, total)}, {_pct(total - 0.5, total)} {{ stroke-dashoffset: 0; }} 100% {{ stroke-dashoffset: 100; }} }}")
        anim.append(f".{uid}-w{i} {{ animation: {uid}-w{i} {total:.1f}s linear infinite; }}")
    return key_y + 22, o, css, anim, ""


def _fan(m: dict, uid: str):
    app, eff = m["approach"], m["effects"]
    x0, hub, trunk, ex, y0, row = 60, 470, 545, 620, 132, 78
    xs = [round(x0 + i * (hub - x0) / (len(app) - 1)) for i in range(len(app))]
    ys = [y0 + i * row for i in range(len(eff))]
    o = []
    for i, (s, x) in enumerate(zip(app, xs)):
        a = "start" if i == 0 else "middle"
        o.append(f'<text class="map-name" x="{x}" y="50" text-anchor="{a}">{_e(s["name"])}</text>')
        o.append(_lines("map-gloss", x, 73, s.get("gloss", []), a))
        if s.get("soft"):
            o.append(f'<text class="map-soft" x="{x}" y="172" text-anchor="{a}">{_e(s["soft"])}</text>')
    o.append(f'<line class="map-line" x1="{x0}" y1="{y0}" x2="{ex}" y2="{y0}"/>')
    o.append(f'<line class="map-line" x1="{trunk}" y1="{y0}" x2="{trunk}" y2="{ys[-1]}"/>')
    for i, (s, yy) in enumerate(zip(eff, ys)):
        if i:
            o.append(f'<line class="map-line" x1="{trunk}" y1="{yy}" x2="{ex}" y2="{yy}"/>')
        o.append(f'<circle class="map-stop map-keeps {uid}-s{i}" cx="{ex}" cy="{yy}" r="11"/>')
        o.append(f'<g class="{uid}-x{i}"><text class="map-name map-made" x="{ex + 28}" y="{yy - 3}">{_e(s["name"])}'
                 + (f'<tspan class="map-soft" dx="10">{_e(s["soft"])}</tspan>' if s.get("soft") else "") + "</text>"
                 + _lines("map-entry", ex + 28, yy + 18, s.get("entry", []), "start", 18) + "</g>")
    for x in xs:
        o.append(f'<circle class="map-stop" cx="{x}" cy="{y0}" r="11"/>')
    o.append(f'<circle class="map-traveller {uid}-t" cx="{x0}" cy="{y0}" r="6"/>')
    for i in range(len(eff)):
        o.append(f'<circle class="map-traveller map-answer {uid}-d{i}" cx="{hub}" cy="{y0}" r="6"/>')
    if m.get("note"):
        o.append(_lines("map-gloss", x0, y0 + 96, m["note"], "start", 19))
    key_y = max(ys[-1] + 74, y0 + 150)
    o.append(_key(m.get("key", []), x0, key_y))

    # The request walks the approach, then one dot per thing leaves the hub,
    # each a beat after the last, and each thing appears as its dot arrives.
    t, go = 0.5, [(0.0, 0), (0.5, 0)]
    for a, b in zip(xs, xs[1:]):
        t += 0.9 + (b - a) / 400
        go.append((t, b - x0)); t += 0.7; go.append((t, b - x0))
    start = t
    leave = [start + 0.45 * i for i in range(len(eff))]
    land = [leave[i] + 0.7 + (ys[i] - y0) / 260 for i in range(len(eff))]
    total = land[-1] + 3.2
    P = lambda tt: _pct(tt, total)
    css = [f"@keyframes {uid}-go {{" + " ".join(f"{P(tt)} {{ transform: translateX({dx}px); opacity: 1; }}" for tt, dx in go)
           + f" {P(start + 0.3)}, 100% {{ transform: translateX({hub - x0}px); opacity: 0; }} }}"]
    anim = [f".{uid}-t {{ animation: {uid}-go {total:.1f}s cubic-bezier(.45,0,.25,1) infinite; }}"]
    for i, yy in enumerate(ys):
        dy, mid = yy - y0, leave[i] + (land[i] - leave[i]) * 0.3
        turn = leave[i] + (land[i] - leave[i]) * (0.3 + 0.5 * (dy / max(dy + 80, 1)))
        css.append(f"@keyframes {uid}-d{i} {{ 0%, {P(leave[i])} {{ transform: translate(0,0); opacity: 0; }} "
                   f"{P(leave[i] + 0.05)} {{ transform: translate(0,0); opacity: 1; }} "
                   f"{P(mid)} {{ transform: translate({trunk - hub}px,0); opacity: 1; }} "
                   f"{P(turn)} {{ transform: translate({trunk - hub}px,{dy}px); opacity: 1; }} "
                   f"{P(land[i])} {{ transform: translate({ex - hub}px,{dy}px); opacity: 1; }} "
                   f"{P(land[i] + 0.25)}, 100% {{ transform: translate({ex - hub}px,{dy}px); opacity: 0; }} }}")
        css.append(f"@keyframes {uid}-s{i} {{ 0%, {P(land[i])} {{ fill: var(--map-paper); stroke-dasharray: 3 5; }} "
                   f"{P(land[i] + 0.2)}, {P(total - 0.5)} {{ fill: var(--map-ink); stroke-dasharray: none; }} "
                   f"100% {{ fill: var(--map-paper); stroke-dasharray: 3 5; }} }}")
        css.append(f"@keyframes {uid}-x{i} {{ 0%, {P(land[i])} {{ opacity: .28; }} "
                   f"{P(land[i] + 0.35)}, {P(total - 0.5)} {{ opacity: 1; }} 100% {{ opacity: .28; }} }}")
        anim += [f".{uid}-d{i} {{ animation: {uid}-d{i} {total:.1f}s linear infinite; }}",
                 f".{uid}-s{i} {{ animation: {uid}-s{i} {total:.1f}s linear infinite; }}",
                 f".{uid}-x{i} {{ animation: {uid}-x{i} {total:.1f}s linear infinite; }}"]
    return key_y + 22, o, css, anim, f".{uid}-t, [class*='{uid}-d'] {{ opacity: 0; }}"


def _rewrap(lines, width):
    """A data file breaks its lines for the wide drawing.  The tall one has
    one column, so the words are joined and broken again to fit it."""
    if isinstance(lines, str):
        lines = [lines]
    return textwrap.wrap(" ".join(" ".join(lines).split()), width) if lines else []


def _line_tall(m: dict, uid: str):
    """The line, turned to run down the page: a stop, its words beside it,
    and what it writes down under them, marked by the ledger's rule."""
    stops = m["stops"]
    lx, tx = 30, 58
    o, ys, blocks = [], [], {}
    o.append(f'<line class="map-rule map-rule-tall" x1="{tx + 1}" y1="14" x2="{tx + 1}" y2="32"/>'
             f'<text class="map-head" x="{tx + 13}" y="28">{_e(m["ledger"])}</text>')
    y = 78
    for i, s in enumerate(stops):
        ys.append(y)
        b = y + 7
        if s.get("name"):
            o.append(f'<text class="map-name" x="{tx}" y="{b}">{_e(s["name"])}</text>')
            b += 22
        else:
            b -= 2
        for cls, words in (("map-gloss", s.get("gloss", [])), ("map-soft", s.get("soft", []))):
            got = _rewrap(words, 46)
            if got:
                o.append(_lines(cls, tx, b, got, "start"))
                b += 18 * len(got)
        entry = _rewrap(s.get("entry", []), 44)
        if entry:
            top = b + 2
            quiet = "" if s.get("keeps") or s.get("gate") else " map-quiet"
            o.append(_lines("map-entry" + quiet, tx + 13, top + 14, entry, "start", 19))
            bottom = top + 19 * len(entry) + 2
            o.append(f'<line class="map-rule map-rule-tall" x1="{tx + 1}" y1="{top}" x2="{tx + 1}" y2="{bottom}"/>')
            if s.get("keeps"):
                o.append(f'<line class="map-written {uid}-w{i}" x1="{tx + 1}" y1="{top}" x2="{tx + 1}" y2="{bottom}" pathLength="100"/>')
                blocks[i] = True
            b = bottom
        y = b + 40
    first, last = ys[0], ys[-1]
    line = [f'<line class="map-line" x1="{lx}" y1="{first}" x2="{lx}" y2="{last}"/>']
    for s, yy in zip(stops, ys):
        if s.get("gate"):
            line.append(f'<line class="map-gate" x1="{lx - 16}" y1="{yy - 7}" x2="{lx + 16}" y2="{yy - 7}"/>'
                        f'<line class="map-gate" x1="{lx - 16}" y1="{yy + 7}" x2="{lx + 16}" y2="{yy + 7}"/>')
        else:
            keeps = " map-keeps" if s.get("keeps") else ""
            line.append(f'<circle class="map-stop{keeps}" cx="{lx}" cy="{yy}" r="11"/>')
    line.append(f'<circle class="map-traveller {uid}-t" cx="{lx}" cy="{first}" r="6"/>')
    o = line + o
    key_y = y - 4
    key, height = _key_tall(m.get("key", []), lx - 12, key_y)
    o.append(key)

    # The same loop as the wide drawing, measured down the page.
    real = [i for i, s in enumerate(stops) if not s.get("gate")]
    t, travel, arrive = 0.5, [(0.0, 0), (0.5, 0)], {}
    for a, b in zip(real, real[1:]):
        t += 0.9 + (ys[b] - ys[a]) / 400
        travel.append((t, ys[b] - first)); arrive[b] = t
        t += 1.0 if b == real[-1] else 0.5
        travel.append((t, ys[b] - first))
    turned = t - 0.5
    for a, b in zip(real[::-1], real[::-1][1:]):
        t += 0.9 + (ys[a] - ys[b]) / 400
        travel.append((t, ys[b] - first))
        if b != real[0]:
            t += 0.3
            travel.append((t, ys[b] - first))
    total = t + 0.4
    css = [f"@keyframes {uid}-go {{" + " ".join(f"{_pct(tt, total)} {{ transform: translateY({dy}px); }}" for tt, dy in travel)
           + " 100% { transform: translateY(0); } }",
           f"@keyframes {uid}-fill {{ 0%, {_pct(turned - 0.2, total)} {{ fill: var(--map-paper); }} "
           f"{_pct(turned + 0.2, total)}, {_pct(total - 0.4, total)} {{ fill: var(--map-message); }} 100% {{ fill: var(--map-paper); }} }}"]
    anim = [f".{uid}-t {{ animation: {uid}-go {total:.1f}s cubic-bezier(.45,0,.25,1) infinite, {uid}-fill {total:.1f}s linear infinite; }}"]
    for i in blocks:
        at = arrive[i]
        css.append(f"@keyframes {uid}-w{i} {{ 0%, {_pct(at - 0.1, total)} {{ stroke-dashoffset: 100; }} "
                   f"{_pct(at + 0.5, total)}, {_pct(total - 0.5, total)} {{ stroke-dashoffset: 0; }} 100% {{ stroke-dashoffset: 100; }} }}")
        anim.append(f".{uid}-w{i} {{ animation: {uid}-w{i} {total:.1f}s linear infinite; }}")
    return height, o, css, anim, ""


def _fan_tall(m: dict, uid: str):
    """The fan, turned: the request walks down to the stop that does the
    making, the line carries on below it, and each thing made hangs off it."""
    app, eff = m["approach"], m["effects"]
    lx, tx, bx, ex = 30, 58, 62, 86
    o, ays, eys = [], [], []
    y = 34
    for s in app:
        ays.append(y)
        b = y + 7
        o.append(f'<text class="map-name" x="{tx}" y="{b}">{_e(s["name"])}</text>')
        b += 22
        for cls, words in (("map-gloss", s.get("gloss", [])), ("map-soft", s.get("soft", []))):
            got = _rewrap(words, 46)
            if got:
                o.append(_lines(cls, tx, b, got, "start"))
                b += 18 * len(got)
        y = b + 34
    if m.get("note"):
        note = _rewrap(m["note"], 44)
        o.append(_lines("map-gloss", tx, y - 14, note, "start", 19))
        y += 19 * len(note) + 16
    for i, s in enumerate(eff):
        eys.append(y)
        b = y + 6
        g = [f'<text class="map-name map-made" x="{ex}" y="{b}">{_e(s["name"])}</text>']
        b += 20
        for cls, words, step in (("map-soft", s.get("soft", []), 18), ("map-entry", s.get("entry", []), 19)):
            got = _rewrap(words, 42)
            if got:
                g.append(_lines(cls, ex, b, got, "start", step))
                b += step * len(got) + 2
        o.append(f'<g class="{uid}-x{i}">' + "".join(g) + "</g>")
        y = b + 30
    hub = ays[-1]
    line = [f'<line class="map-line" x1="{lx}" y1="{ays[0]}" x2="{lx}" y2="{eys[-1]}"/>']
    for i, yy in enumerate(eys):
        line.append(f'<line class="map-line" x1="{lx}" y1="{yy}" x2="{bx}" y2="{yy}"/>'
                    f'<circle class="map-stop map-keeps {uid}-s{i}" cx="{bx}" cy="{yy}" r="11"/>')
    for yy in ays:
        line.append(f'<circle class="map-stop" cx="{lx}" cy="{yy}" r="11"/>')
    line.append(f'<circle class="map-traveller {uid}-t" cx="{lx}" cy="{ays[0]}" r="6"/>')
    for i in range(len(eff)):
        line.append(f'<circle class="map-traveller map-answer {uid}-d{i}" cx="{lx}" cy="{hub}" r="6"/>')
    o = line + o
    key, height = _key_tall(m.get("key", []), lx - 12, y + 4)
    o.append(key)

    t, go = 0.5, [(0.0, 0), (0.5, 0)]
    for a, b in zip(ays, ays[1:]):
        t += 0.9 + (b - a) / 400
        go.append((t, b - ays[0])); t += 0.7; go.append((t, b - ays[0]))
    start = t
    leave = [start + 0.45 * i for i in range(len(eff))]
    land = [leave[i] + 0.7 + (eys[i] - hub) / 260 for i in range(len(eff))]
    total = land[-1] + 3.2
    P = lambda tt: _pct(tt, total)
    css = [f"@keyframes {uid}-go {{" + " ".join(f"{P(tt)} {{ transform: translateY({dy}px); opacity: 1; }}" for tt, dy in go)
           + f" {P(start + 0.3)}, 100% {{ transform: translateY({hub - ays[0]}px); opacity: 0; }} }}"]
    anim = [f".{uid}-t {{ animation: {uid}-go {total:.1f}s cubic-bezier(.45,0,.25,1) infinite; }}"]
    for i, yy in enumerate(eys):
        dy = yy - hub
        turn = leave[i] + (land[i] - leave[i]) * 0.8
        css.append(f"@keyframes {uid}-d{i} {{ 0%, {P(leave[i])} {{ transform: translate(0,0); opacity: 0; }} "
                   f"{P(leave[i] + 0.05)} {{ transform: translate(0,0); opacity: 1; }} "
                   f"{P(turn)} {{ transform: translate(0,{dy}px); opacity: 1; }} "
                   f"{P(land[i])} {{ transform: translate({bx - lx}px,{dy}px); opacity: 1; }} "
                   f"{P(land[i] + 0.25)}, 100% {{ transform: translate({bx - lx}px,{dy}px); opacity: 0; }} }}")
        css.append(f"@keyframes {uid}-s{i} {{ 0%, {P(land[i])} {{ fill: var(--map-paper); stroke-dasharray: 3 5; }} "
                   f"{P(land[i] + 0.2)}, {P(total - 0.5)} {{ fill: var(--map-ink); stroke-dasharray: none; }} "
                   f"100% {{ fill: var(--map-paper); stroke-dasharray: 3 5; }} }}")
        css.append(f"@keyframes {uid}-x{i} {{ 0%, {P(land[i])} {{ opacity: .28; }} "
                   f"{P(land[i] + 0.35)}, {P(total - 0.5)} {{ opacity: 1; }} 100% {{ opacity: .28; }} }}")
        anim += [f".{uid}-d{i} {{ animation: {uid}-d{i} {total:.1f}s linear infinite; }}",
                 f".{uid}-s{i} {{ animation: {uid}-s{i} {total:.1f}s linear infinite; }}",
                 f".{uid}-x{i} {{ animation: {uid}-x{i} {total:.1f}s linear infinite; }}"]
    return height, o, css, anim, f".{uid}-t, [class*='{uid}-d'] {{ opacity: 0; }}"


def _key(items, x, y) -> str:
    """The legend.  Each item is [mark, words]; marks are the picture's own."""
    marks = {"keeps": 'class="map-stop map-keeps"', "passes": 'class="map-stop"',
             "out": 'class="map-traveller"', "back": 'class="map-traveller map-answer"'}
    o = []
    for mark, words in items:
        r = 6 if mark in ("keeps", "passes") else 5
        o.append(f'<circle {marks[mark]} cx="{x + 7}" cy="{y - 4}" r="{r}" style="stroke-width:2.5"/>'
                 f'<text class="map-key" x="{x + 21}" y="{y}">{_e(words)}</text>')
        x += 36 + round(len(words) * 6.9)
    return "".join(o)


def _key_tall(items, x, y):
    """The legend with one item to a row.  Returns it and where it ends."""
    o = []
    for mark, words in items:
        o.append(_key([[mark, words]], x, y))
        y += 24
    return "".join(o), y - 6


LAYOUTS = {"line": (_line, _line_tall), "fan": (_fan, _fan_tall)}


def render(name: str) -> str:
    m = _load(name)
    uid = "map-" + name
    describe = " ".join(m["describe"].split())
    rules, svgs = [], []
    for draw, tag, width in zip(LAYOUTS[m["layout"]], ("", "-tall"), (W, TALL)):
        u = uid + tag
        height, body, keyframes, anim, still = draw(m, u)
        rules.append(" ".join(keyframes) + " @media (prefers-reduced-motion: no-preference) { " + " ".join(anim) + " }"
                     + (f" @media (prefers-reduced-motion: reduce) {{ {still} }}" if still else ""))
        svgs.append(f'<svg class="map-{"tall" if tag else "wide"}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="{u}-title {u}-desc">'
                    f'<title id="{u}-title">{_e(m["title"])}</title><desc id="{u}-desc">{_e(describe)}</desc>'
                    + "".join(body) + "</svg>")
    # One line, no blank lines: Markdown passes a block of raw HTML through
    # only if nothing in it looks like the start of a paragraph.
    return (f'<figure class="map"><style>{" ".join(rules)}</style>' + "".join(svgs)
            + (f'<figcaption>{_e(m["caption"])}</figcaption>' if m.get("caption") else "") + "</figure>")


def place(markdown: str) -> str:
    """Every marker in a page becomes its figure."""
    return MARKER.sub(lambda mm: render(mm.group(1)), markdown)


def tell(markdown: str) -> str:
    """Every marker becomes the map's own prose, for a reader with no eyes."""
    return MARKER.sub(lambda mm: describe(mm.group(1)), markdown)
