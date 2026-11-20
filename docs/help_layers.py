"""A box's help pages above the base, resolved and filled (docs/help-layers.md).

A page is a path, and the last layer to define it wins.

    1  apex/, filtered by each page's `pillars:` (docs/pillars.py)
    2  help/<pillar>.yaml and help/<pillar>/       the pillar's own pages
    3  <identity>/help.yaml and <identity>/help/   the institution's, every pillar
    4  site/branding/help.yaml and .../help/       the institution's, this pillar
    5  site/help.yaml and site/help/               this box alone

Layers 3 to 5 exist only on a box: `site/branding` is the pillar's overlay
repo, and its `help.yaml` names the identity repo it pins (`identity:`, a
directory inside the overlay).  A layer may replace a page (the same path),
add one, hide one (`hide:`), set the whole menu (`nav:`) or add to the menu
in force (`add_nav:`).  It never patches inside a page.

The site (docs/mkdocs_hooks.py) and the guides' corpora (docs/corpus.py) both
ask this module, so a box's guides read the pages its site serves.

Filling happens only when a box builds.  Every placeholder in a page from
layers 2 to 5 is filled from the box's agent slots (site/agents.yaml, the
same sources as its agents) and its .env, and the build refuses, naming every
hole at once, while any is missing or empty.  A legal page with a hole in it
is not served.

Two things a replacement owes.  It says what it replaces and that page's
hash (`overrides: privacy.md@3f2a9c1e`), so the build can say when the page
underneath has changed; that is a warning, never a failure.  And an
institution's own privacy notice or terms names the counsel who read it
(`read_by:`), or the build refuses (counsel's condition, 2026-11-19).
"""
import hashlib
import os
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "docs"))
import pillars as _pillars  # noqa: E402  which base pages a pillar builds
import site_agents as sa  # noqa: E402  section(), fill() and Refused

# The box's own names, beside the agent slots: the operator, the contact
# and the policy date, plus the platform's and the model's names.
ENV_SLOTS = {"OPERATOR": "OPERATOR_NAME", "CONTACT": "OPERATOR_CONTACT",
             "POLICY_DATE": "POLICY_DATE", "PLATFORM": "PLATFORM_NAME", "MODEL": "CHAT_MODEL"}
LINK = re.compile(r"\]\(([^)#\s]+\.md)(#[^)]*)?\)")
# The two pages an institution's counsel answers for.
LEGAL = ("privacy.md", "terms.md")
KEYS = {"nav", "add_nav", "hide", "sections", "identity"}
NAMES = {2: "the pillar", 3: "the institution", 4: "the institution's pillar", 5: "this box"}


class Page:
    """One page from layers 2 to 5: its path on the site, where its text came
    from, its front matter and its markdown body."""

    def __init__(self, path: str, source: str, meta: dict, body: str,
                 layer: int = 2, file: str = "", sha: str = ""):
        self.path, self.source, self.meta, self.body = path, source, meta, body
        self.layer, self.file, self.sha = layer, file or source, sha

    def text(self) -> str:
        return "---\n" + yaml.safe_dump(self.meta, sort_keys=False, allow_unicode=True) + "---\n\n" + self.body


class Layer:
    """Where one layer keeps its pages and its manifest."""

    def __init__(self, n: int, repo: pathlib.Path, pages: pathlib.Path, manifest: pathlib.Path):
        self.n, self.repo, self.dir, self.manifest_path = n, repo, pages, manifest


class Resolved:
    """What a pillar's build serves above the base, and what it noticed."""

    def __init__(self):
        self.base: dict[str, dict] = {}      # path -> {source, sha} for layer 1
        self.pages: dict[str, Page] = {}     # the winners from layers 2 to 5
        self.hidden: dict[str, str] = {}     # path -> the manifest that hid it
        self.replaced: dict[str, list] = {}  # path -> the sources underneath
        self.gone: set[str] = set()          # tracked files no longer served
        self.nav = None                      # the whole menu, or None for mkdocs.yml's
        self.add_nav: list = []
        self.warnings: list[str] = []

    def record(self, pillar: str) -> dict:
        """Every page served, the layer and file it came from, and its hash.
        Two boxes on one pillar are the same site when their records match."""
        rows = [{"path": path, "layer": 1, "source": b["source"], "sha256": b["sha"]}
                for path, b in self.base.items() if path not in self.pages and path not in self.hidden]
        for path, p in self.pages.items():
            row = {"path": path, "layer": p.layer, "source": p.source, "sha256": p.sha}
            if self.replaced.get(path):
                row["replaces"] = self.replaced[path]
            for key in ("overrides", "read_by"):
                if p.meta.get(key):
                    row[key] = str(p.meta[key])
            rows.append(row)
        return {"pillar": pillar,
                "pages": sorted(rows, key=lambda r: r["path"]),
                "hidden": [{"path": k, "by": v} for k, v in sorted(self.hidden.items())],
                "warnings": list(self.warnings)}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _rel(p: pathlib.Path, root: pathlib.Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def _yaml(p: pathlib.Path) -> dict | None:
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else None


def _front(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.lstrip("\n")


def manifest(pillar: str, root: pathlib.Path = ROOT) -> dict | None:
    """The pillar's own manifest (layer 2), or None."""
    return _yaml(root / "help" / f"{pillar}.yaml")


def layers(pillar: str, root: pathlib.Path = ROOT) -> list[Layer]:
    """The layers above the base that exist here, first to last.  A layer is
    there when its manifest or its directory is."""
    out = []
    if manifest(pillar, root) is not None:
        out.append(Layer(2, root, root / "help" / pillar, root / "help" / f"{pillar}.yaml"))
    overlay = root / "site" / "branding"
    own = _yaml(overlay / "help.yaml")
    if own and own.get("identity"):
        ident = overlay / str(own["identity"])
        if not ident.is_dir():
            raise SystemExit(f"help layers refused:\n  {_rel(overlay / 'help.yaml', root)}: identity names "
                             f"{own['identity']!r}, and there is no such directory in the overlay "
                             "(a submodule not checked out?)")
        if (ident / "help").is_dir() or (ident / "help.yaml").exists():
            out.append(Layer(3, ident, ident / "help", ident / "help.yaml"))
    if own is not None or (overlay / "help").is_dir():
        out.append(Layer(4, overlay, overlay / "help", overlay / "help.yaml"))
    box = root / "site"
    if (box / "help.yaml").exists() or (box / "help").is_dir():
        out.append(Layer(5, box, box / "help", box / "help.yaml"))
    return out


def base(pillar: str, root: pathlib.Path = ROOT) -> dict[str, dict]:
    """Layer 1: every apex/ page this pillar builds, with its file's hash."""
    out = {}
    apex = root / "apex"
    for f in sorted(apex.rglob("*.md")) if apex.exists() else []:
        text = f.read_text()
        fm, _ = _front(text)
        if pillar in _pillars.of(_rel(f, root), fm):
            out[f.relative_to(apex).as_posix()] = {"source": _rel(f, root), "sha": _sha(text)}
    return out


def _layer_pages(layer: Layer, m: dict, pillar: str, root: pathlib.Path, problems: list) -> dict[str, Page]:
    """One layer's own pages, unfilled.  Two sources for one path in one
    layer is an error, not a coin toss."""
    out: dict[str, Page] = {}
    where = _rel(layer.manifest_path, root)
    for f in sorted(layer.dir.rglob("*.md")) if layer.dir.exists() else []:
        rel = f.relative_to(layer.dir).as_posix()
        src = _rel(f, root)
        text = f.read_text()
        meta, body = _front(text)
        # An institution's page can keep to some pillars; the pillar's own
        # pages and a box's are this pillar's by where they sit.
        only = meta.get("pillars")
        if layer.n >= 3 and only:
            bad = [p for p in only if p not in _pillars.PILLARS] if isinstance(only, list) else [only]
            if bad:
                problems.append(f"{src}: `pillars:` names {', '.join(map(repr, bad))}, "
                                f"which is not one of {', '.join(_pillars.PILLARS)}")
                continue
            if pillar not in only:
                continue
        if not meta.get("title") or not meta.get("description"):
            problems.append(f"{src}: needs a title and a description in its front matter")
        meta["pillars"] = [pillar]
        if layer.n >= 3:
            meta.setdefault("status", "published")
        out[rel] = Page(rel, src, meta, body, layer.n, src, _sha(text))
    sections = m.get("sections") or {}
    # A section's own links point at other working pages; on the site they
    # are the pages cut from them.
    moved = {pathlib.PurePosixPath(s["page"]).name: path for path, s in sections.items()}
    for path, s in sections.items():
        if path in out:
            problems.append(f"{where}: {path} is both a file under {_rel(layer.dir, root)}/ and a section")
            continue
        try:
            sec = sa.section((layer.repo / s["page"]).read_text(), [s["section"]])
        except (OSError, sa.Refused) as e:
            problems.append(f"{where}: {path}: {getattr(e, 'problems', [e])[0]}")
            continue
        parts = re.split(r"^---\s*$", sec, flags=re.M)
        if len(parts) < 3:
            problems.append(f"{where}: {path}: {s['page']} \"{s['section']}\" has no text between two rules")
            continue
        cut = parts[1].strip()
        body = LINK.sub(lambda mm: f"]({moved.get(pathlib.PurePosixPath(mm.group(1)).name, mm.group(1))}{mm.group(2) or ''})", cut)
        meta = {"title": s["title"], "description": s.get("description", ""), "audience": s.get("audience", "faculty"),
                "pillars": [pillar], "status": s.get("status", "draft"), "owner": s.get("owner", "piper")}
        for key in ("overrides", "read_by"):
            if s.get(key):
                meta[key] = s[key]
        file = _rel(layer.repo / s["page"], root)
        out[path] = Page(path, f"{file} § {s['section']}", meta, f"# {s['title']}\n\n{body}\n", layer.n, file, _sha(cut))
    return out


def resolve(pillar: str, root: pathlib.Path = ROOT) -> Resolved:
    """Every layer above the base, in order, or SystemExit naming every
    problem at once.  Nothing is filled here."""
    r = Resolved()
    r.base = base(pillar, root)
    problems: list[str] = []
    for layer in layers(pillar, root):
        m = _yaml(layer.manifest_path) or {}
        where = _rel(layer.manifest_path, root)
        stray = sorted(set(m) - KEYS)
        if stray:
            problems.append(f"{where}: does not know {', '.join(stray)} (it reads {', '.join(sorted(KEYS))})")
        for path in m.get("hide") or []:
            under = r.pages.pop(path, None)
            if under is None and path not in r.base:
                r.warnings.append(f"{where}: hides {path}, and no page is at that path on the {pillar} pillar")
                continue
            r.hidden[path] = where
            r.gone |= {x for x in (under and under.file, (r.base.get(path) or {}).get("source")) if x}
        for path, page in sorted(_layer_pages(layer, m, pillar, root, problems).items()):
            r.hidden.pop(path, None)
            under = r.pages.get(path)
            below = under.sha if under else (r.base.get(path) or {}).get("sha")
            said = str(page.meta.get("overrides") or "")
            if below:
                src = under.source if under else r.base[path]["source"]
                want = f"{path}@{below[:8]}"
                if not said:
                    r.warnings.append(f"{page.source} replaces {src} and does not say so: "
                                      f"add `overrides: {want}` to its front matter")
                else:
                    name, _, digest = said.partition("@")
                    if name != path or len(digest) < 8 or not below.startswith(digest):
                        r.warnings.append(f"{page.source} replaces {src}, which has changed since it was "
                                          f"written (it says `{said}`; the page underneath is now `{want}`)")
                r.replaced[path] = r.replaced.get(path, []) + [src]
                r.gone.add(under.file if under else r.base[path]["source"])
            elif said:
                r.warnings.append(f"{page.source} says it overrides `{said}`, and no page is underneath it "
                                  f"on the {pillar} pillar")
            if layer.n >= 3 and path in LEGAL and not sa._word(page.meta.get("read_by")):
                problems.append(f"{page.source}: an institution's own {path.removesuffix('.md')} page names the "
                                "counsel who read it: add `read_by:` to its front matter")
            r.pages[path] = page
        if "nav" in m:
            r.nav, r.add_nav = m["nav"], []
        r.add_nav += m.get("add_nav") or []
    if problems:
        raise SystemExit("help layers refused:\n  " + "\n  ".join(problems))
    r.pages = dict(sorted(r.pages.items()))
    return r


def pages(pillar: str, root: pathlib.Path = ROOT) -> list[Page]:
    """The winning pages from layers 2 to 5, unfilled, in path order."""
    return list(resolve(pillar, root).pages.values())


def slots(root: pathlib.Path = ROOT) -> dict:
    """The box's agent slots and its own names.  Read only when a box builds
    pages from layers 2 to 5.  A box with no agents list fills from its .env
    alone."""
    out = {}
    spec_path = root / "site" / "agents.yaml"
    spec = (yaml.safe_load(spec_path.read_text()) or {}) if spec_path.exists() else {}
    if spec.get("slots"):
        p = pathlib.Path(sa.VAR.sub(lambda m: os.environ.get(m.group(1), ""), str(spec["slots"])))
        try:
            out = dict(yaml.safe_load((p if p.is_absolute() else root / p).read_text()) or {})
        except OSError as e:
            raise sa.Refused([f"site/agents.yaml names the slots file {spec['slots']}, "
                              f"which cannot be read: {e.strerror}"])
    for name, ref in (spec.get("page_slots") or {}).items():
        out.setdefault(name, sa.from_page(root, ref, f"page_slots {name}"))
    for name, var in ENV_SLOTS.items():
        if not sa._word(out.get(name)):
            out[name] = os.environ.get(var, "")
    return out


def filled(pillar: str, root: pathlib.Path = ROOT, min_layer: int = 2, resolved: Resolved | None = None) -> list[Page]:
    """The winning pages with every placeholder filled, or SystemExit naming
    every hole in every page.  `min_layer` leaves the lower layers out."""
    got = [p for p in (resolved or resolve(pillar, root)).pages.values() if p.layer >= min_layer]
    if not got:
        return []
    try:
        s = slots(root)
    except sa.Refused as e:
        raise SystemExit("help layers refused; nothing built:\n  " + "\n  ".join(e.problems))
    problems = []
    for p in got:
        try:
            p.body = sa.fill(p.body, s, p.source)
            p.meta = {k: sa.fill(v, s, f"{p.source} (front matter {k})") if isinstance(v, str) else v
                      for k, v in p.meta.items()}
        except sa.Refused as e:
            problems += e.problems
    if problems:
        if not (root / "site" / "agents.yaml").exists():
            problems.append("site/agents.yaml is missing, so only the box's .env filled these: "
                            "a pillar's own pages take the rest from the box's agent slots")
        raise SystemExit("help layers refused; nothing built:\n  " + "\n  ".join(problems))
    return got


def nav(pillar: str, root: pathlib.Path = ROOT) -> list | None:
    """The pillar's whole menu, or None to keep mkdocs.yml's."""
    return resolve(pillar, root).nav
