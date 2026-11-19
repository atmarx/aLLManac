"""A pillar's own help pages, resolved and filled (docs/help-layers.md, step 2).

Layer 1 is apex/, filtered by each page's `pillars:` (docs/pillars.py).
Layer 2 is help/<pillar>.yaml and help/<pillar>/: the pillar's own pages, a
page is a path, and a layer-2 page replaces a base page at the same path.

The site (docs/mkdocs_hooks.py) and the guides' corpora (docs/corpus.py) both
ask this module, so a box's guides read the pages its site serves.

Filling happens only when a box builds its pillar.  Every placeholder in a
layer-2 page is filled from the box's agent slots (site/agents.yaml, the same
sources as its agents) and its .env, and the build refuses, naming every hole
at once, while any is missing or empty.  A legal page with a hole in it is
not served.  That was the rule of the portal's old policy render, which this
replaced; it now holds for every page the pillar owns.
"""
import os
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
HELP = ROOT / "help"
sys.path.insert(0, str(ROOT / "scripts"))
import site_agents as sa  # noqa: E402  section(), fill() and Refused

# The box's own names, beside the agent slots: the operator, the contact
# and the policy date, plus the platform's and the model's names.
ENV_SLOTS = {"OPERATOR": "OPERATOR_NAME", "CONTACT": "OPERATOR_CONTACT",
             "POLICY_DATE": "POLICY_DATE", "PLATFORM": "PLATFORM_NAME", "MODEL": "CHAT_MODEL"}
LINK = re.compile(r"\]\(([^)#\s]+\.md)(#[^)]*)?\)")


class Page:
    """One layer-2 page: its path on the site, where its text came from, its
    front matter and its markdown body."""

    def __init__(self, path: str, source: str, meta: dict, body: str):
        self.path, self.source, self.meta, self.body = path, source, meta, body

    def text(self) -> str:
        return "---\n" + yaml.safe_dump(self.meta, sort_keys=False, allow_unicode=True) + "---\n\n" + self.body


def manifest(pillar: str) -> dict | None:
    p = HELP / f"{pillar}.yaml"
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else None


def _front(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.lstrip("\n")


def pages(pillar: str) -> list[Page]:
    """The pillar's own pages, unfilled, in path order; none for a pillar
    with no manifest.  Two sources for one path is an error, not a coin toss."""
    m = manifest(pillar)
    if m is None:
        return []
    out: dict[str, Page] = {}
    problems = []
    d = HELP / pillar
    for f in sorted(d.rglob("*.md")) if d.exists() else []:
        rel = f.relative_to(d).as_posix()
        meta, body = _front(f.read_text())
        if not meta.get("title") or not meta.get("description"):
            problems.append(f"help/{pillar}/{rel}: needs a title and a description in its front matter")
        meta["pillars"] = [pillar]
        out[rel] = Page(rel, f"help/{pillar}/{rel}", meta, body)
    sections = m.get("sections") or {}
    # A section's own links point at other working pages; on the site they
    # are the pages cut from them.
    moved = {pathlib.PurePosixPath(s["page"]).name: path for path, s in sections.items()}
    for path, s in sections.items():
        if path in out:
            problems.append(f"help/{pillar}.yaml: {path} is both a file under help/{pillar}/ and a section")
            continue
        try:
            sec = sa.section((ROOT / s["page"]).read_text(), [s["section"]])
        except (OSError, sa.Refused) as e:
            problems.append(f"help/{pillar}.yaml: {path}: {getattr(e, 'problems', [e])[0]}")
            continue
        parts = re.split(r"^---\s*$", sec, flags=re.M)
        if len(parts) < 3:
            problems.append(f"help/{pillar}.yaml: {path}: {s['page']} \"{s['section']}\" has no text between two rules")
            continue
        body = LINK.sub(lambda mm: f"]({moved.get(pathlib.PurePosixPath(mm.group(1)).name, mm.group(1))}{mm.group(2) or ''})",
                        parts[1].strip())
        meta = {"title": s["title"], "description": s.get("description", ""), "audience": s.get("audience", "faculty"),
                "pillars": [pillar], "status": s.get("status", "draft"), "owner": s.get("owner", "piper")}
        out[path] = Page(path, f"{s['page']} § {s['section']}", meta, f"# {s['title']}\n\n{body}\n")
    if problems:
        raise SystemExit("help layers refused:\n  " + "\n  ".join(problems))
    return [out[k] for k in sorted(out)]


def slots() -> dict:
    """The box's agent slots and its own names.  Read only when a box builds
    its pillar; a portal box has site/agents.yaml, CI and a classroom don't."""
    spec_path = ROOT / "site" / "agents.yaml"
    if not spec_path.exists():
        raise sa.Refused(["site/agents.yaml is missing: a pillar with pages of its own "
                          "fills them from the box's agent slots"])
    spec = yaml.safe_load(spec_path.read_text()) or {}
    out = {}
    if spec.get("slots"):
        p = pathlib.Path(sa.VAR.sub(lambda m: os.environ.get(m.group(1), ""), str(spec["slots"])))
        try:
            out = dict(yaml.safe_load((p if p.is_absolute() else ROOT / p).read_text()) or {})
        except OSError as e:
            raise sa.Refused([f"site/agents.yaml names the slots file {spec['slots']}, "
                              f"which cannot be read: {e.strerror}"])
    for name, ref in (spec.get("page_slots") or {}).items():
        out.setdefault(name, sa.from_page(ROOT, ref, f"page_slots {name}"))
    for name, var in ENV_SLOTS.items():
        if not sa._word(out.get(name)):
            out[name] = os.environ.get(var, "")
    return out


def filled(pillar: str) -> list[Page]:
    """The pillar's own pages with every placeholder filled, or SystemExit
    naming every hole in every page."""
    got = pages(pillar)
    if not got:
        return []
    try:
        s = slots()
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
        raise SystemExit("help layers refused; nothing built:\n  " + "\n  ".join(problems))
    return got


def nav(pillar: str) -> list | None:
    """The pillar's whole menu, or None to keep mkdocs.yml's."""
    m = manifest(pillar)
    return None if m is None else m.get("nav")
