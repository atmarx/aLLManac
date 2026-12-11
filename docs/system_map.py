"""The operators' system maps: a data file in, a still picture out.

The help site's maps (docs/maps.py) follow one thing along a line for a
reader.  These are for the people who run a box: where every container sits,
what reaches what, where the data is and what the backup takes.  They are
drawn by hand: each data file places its zones and boxes on the canvas, and
the lines go between them.  The pictures are committed beside their data
(docs/system-map/*.svg), because docs/ is read in the repository, not on the
help site, and a repository shows an SVG file but runs no build.

    python3 docs/system_map.py            # redraw every map
    python3 docs/system_map.py --check    # what's stale or missing; exit 1 if any

docs/corpus.py runs the check, so `just docs-corpus` (and every deploy) goes
red when a map's picture is older than its data, or when compose.yml has a
service no map shows.
"""

import html
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
MAPS = HERE / "system-map"
COMPOSE = HERE.parent / "compose.yml"

# The help site's maps' palette (apex/stylesheets/maps.css), written out,
# because a picture opened on its own carries no stylesheet.  The accent is
# kept for what leaves the box.
STYLE = """
.bg { fill: #ffffff; }
.zone { fill: #f5f6fa; stroke: #d9dce8; stroke-width: 1.5; }
.zone.dashed { fill: none; stroke: #9aa0b8; stroke-dasharray: 6 5; }
.zone.outside { fill: #fff8ea; stroke: #f0c56a; }
.zhead { font: 650 15px system-ui, sans-serif; fill: #232b5c; }
.znote { font: 400 12px system-ui, sans-serif; fill: #6b7289; }
.box { fill: #ffffff; stroke: #232b5c; stroke-width: 2; }
.box.dashed { stroke-dasharray: 5 4; }
.box.outside { stroke: #c98a00; }
.box.file { fill: #f5f6fa; stroke: #6b7289; stroke-width: 1.5; }
.name { font: 650 14px system-ui, sans-serif; fill: #232b5c; }
.soft { font: 400 11.5px ui-monospace, SFMono-Regular, Menlo, monospace; fill: #6b7289; }
.link { fill: none; stroke: #232b5c; stroke-width: 1.75; }
.link.dashed { stroke-dasharray: 5 4; }
.link.out { stroke: #c98a00; stroke-width: 2.25; }
.label { font: 400 11.5px system-ui, sans-serif; fill: #232b5c; paint-order: stroke; stroke: #ffffff; stroke-width: 4px; stroke-linejoin: round; }
.label.out { fill: #8a5d00; }
.note { font: 400 12.5px system-ui, sans-serif; fill: #6b7289; }
.title { font: 650 20px system-ui, sans-serif; fill: #232b5c; }
.ah { fill: #232b5c; } .ah.out { fill: #c98a00; }
@media (prefers-color-scheme: dark) {
  .bg { fill: #161927; }
  .zone { fill: #1f2335; stroke: #3a3f55; }
  .zone.outside { fill: #2a2418; stroke: #7a5d1f; }
  .zhead, .name, .title { fill: #dfe3f7; }
  .znote, .soft, .note { fill: #a3a9c2; }
  .box { fill: #161927; stroke: #dfe3f7; }
  .box.file { fill: #1f2335; stroke: #a3a9c2; }
  .link { stroke: #dfe3f7; } .ah { fill: #dfe3f7; }
  .label { fill: #dfe3f7; stroke: #161927; }
}
"""


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def _lines(items):
    return [items] if isinstance(items, str) else list(items or [])


class Box:
    def __init__(self, b: dict):
        self.id = b["id"]
        self.x, self.y, self.w = b["x"], b["y"], b.get("w", 170)
        self.name, self.soft = b["name"], _lines(b.get("soft"))
        self.h = b.get("h", 30 + 15 * len(self.soft))
        self.kind = b.get("kind", "")
        self.services = _lines(b.get("services"))

    def side(self, s: str):
        cx, cy = self.x + self.w / 2, self.y + self.h / 2
        return {"n": (cx, self.y), "s": (cx, self.y + self.h),
                "e": (self.x + self.w, cy), "w": (self.x, cy)}[s]

    def svg(self) -> str:
        o = [f'<rect class="box {self.kind}" x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" rx="7"/>',
             f'<text class="name" x="{self.x + 10}" y="{self.y + 20}">{_e(self.name)}</text>']
        for i, line in enumerate(self.soft):
            o.append(f'<text class="soft" x="{self.x + 10}" y="{self.y + 37 + 15 * i}">{_e(line)}</text>')
        return "".join(o)


def _sides(a: Box, b: Box):
    """Which faces a line leaves and enters by, when the data doesn't say."""
    dx = (b.x + b.w / 2) - (a.x + a.w / 2)
    dy = (b.y + b.h / 2) - (a.y + a.h / 2)
    if b.x >= a.x + a.w or b.x + b.w <= a.x:          # side by side
        return ("e", "w") if dx > 0 else ("w", "e")
    return ("s", "n") if dy > 0 else ("n", "s")


def _route(p, q, fs, ts, via):
    pts = [p] + [tuple(v) for v in via] + [q]
    if via:
        return pts
    (x1, y1), (x2, y2) = p, q
    if fs in "ew" and ts in "ew":
        mx = (x1 + x2) / 2
        return [p, (mx, y1), (mx, y2), q]
    if fs in "ns" and ts in "ns":
        my = (y1 + y2) / 2
        return [p, (x1, my), (x2, my), q]
    return [p, (x2, y1), q] if fs in "ew" else [p, (x1, y2), q]


def render(name: str) -> str:
    m = yaml.safe_load((MAPS / f"{name}.yaml").read_text())
    W, H = m["width"], m["height"]
    boxes = {b["id"]: Box(b) for b in m.get("boxes", [])}
    o = [f'<rect class="bg" x="0" y="0" width="{W}" height="{H}"/>']
    if m.get("title"):
        o.append(f'<text class="title" x="24" y="36">{_e(m["title"])}</text>')
    for z in m.get("zones", []):
        o.append(f'<rect class="zone {z.get("kind", "")}" x="{z["x"]}" y="{z["y"]}" width="{z["w"]}" height="{z["h"]}" rx="12"/>')
        o.append(f'<text class="zhead" x="{z["x"] + 14}" y="{z["y"] + 22}">{_e(z["title"])}</text>')
        for i, line in enumerate(_lines(z.get("note"))):
            o.append(f'<text class="znote" x="{z["x"] + 14}" y="{z["y"] + 40 + 15 * i}">{_e(line)}</text>')
    links = []
    for ln in m.get("links", []):
        a, b = boxes[ln["from"]], boxes[ln["to"]]
        fs, ts = ln.get("sides", "").split("-") if ln.get("sides") else _sides(a, b)
        p = tuple(ln["from_at"]) if ln.get("from_at") else a.side(fs)
        q = tuple(ln["to_at"]) if ln.get("to_at") else b.side(ts)
        pts = _route(p, q, fs, ts, ln.get("via", []))
        kind = ln.get("kind", "")
        d = "M" + " L".join(f"{x:.0f},{y:.0f}" for x, y in pts)
        end = "" if ln.get("both") is None else f' marker-start="url(#ah{kind})"'
        links.append(f'<path class="link {kind}" d="{d}" marker-end="url(#ah{kind})"{end}/>')
        if ln.get("label"):
            i = ln.get("label_at", (len(pts) - 1) // 2)
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            lx, ly = (x1 + x2) / 2 + ln.get("dx", 0), (y1 + y2) / 2 + ln.get("dy", -5)
            anchor = ln.get("anchor", "middle")
            for j, line in enumerate(_lines(ln["label"])):
                links.append(f'<text class="label {kind}" x="{lx:.0f}" y="{ly + 14 * j:.0f}" text-anchor="{anchor}">{_e(line)}</text>')
    o += [ln for ln in links if ln.startswith("<path")]
    o += [b.svg() for b in boxes.values()]
    o += [ln for ln in links if ln.startswith("<text")]
    for t in m.get("notes", []):
        for j, line in enumerate(_lines(t["text"])):
            o.append(f'<text class="note" x="{t["x"]}" y="{t["y"] + 16 * j}">{_e(line)}</text>')
    marks = "".join(
        f'<marker id="ah{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path class="ah {k}" d="M0,0 L10,5 L0,10 z"/></marker>' for k in ("", "dashed", "out"))
    desc = " ".join(str(m.get("describe", "")).split())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img">'
            f'<!-- GENERATED by docs/system_map.py from docs/system-map/{name}.yaml.  Edit the YAML, then run it. -->'
            f'<title>{_e(m.get("title", name))}</title><desc>{_e(desc)}</desc>'
            f'<style>{STYLE}</style><defs>{marks}</defs>' + "".join(o) + "</svg>\n")


def names() -> list[str]:
    return sorted(p.stem for p in MAPS.glob("*.yaml"))


def stale() -> list[str]:
    """Each map whose committed picture isn't what its data draws."""
    out = []
    for n in names():
        svg = MAPS / f"{n}.svg"
        if not svg.exists() or svg.read_text() != render(n):
            out.append(f"docs/system-map/{n}.svg is older than its YAML: run python3 docs/system_map.py")
    return out


def unmapped() -> list[str]:
    """Every service in compose.yml must be on a map that says it covers
    compose (covers_compose: true), or the map has drifted from the box."""
    services = set((yaml.safe_load(COMPOSE.read_text()) or {}).get("services", {}))
    shown = set()
    for n in names():
        m = yaml.safe_load((MAPS / f"{n}.yaml").read_text())
        if m.get("covers_compose"):
            for b in m.get("boxes", []):
                shown.update(_lines(b.get("services")))
    return [f"compose.yml service '{s}' is on no system map (docs/system-map/*.yaml, covers_compose)"
            for s in sorted(services - shown)]


if __name__ == "__main__":
    if "--check" in sys.argv:
        problems = stale() + unmapped()
        print("\n".join(problems) or "system maps: current")
        sys.exit(1 if problems else 0)
    for n in names():
        (MAPS / f"{n}.svg").write_text(render(n))
        print(f"docs/system-map/{n}.svg")
