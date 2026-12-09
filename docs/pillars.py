"""Which help pages a pillar builds (docs/help-layers.md, step 1).

A box serves one pillar: the classroom, the staff portal, or research.  It
names it in PILLAR (pillars/README.md; DOCS_PILLAR is the older name and
still works), and a box that never sets it is a classroom, so it builds
exactly what it built before the setting existed.  Every page in
apex/ says which pillars it is true on in its front matter (`pillars:`).  A
page stating a fact about what a box does belongs to the pillar where that
fact holds; a page teaching an idea can name all three.

The site (docs/mkdocs_hooks.py) and the guides' corpora (docs/corpus.py)
both ask this module, so a box's guides read the pages its site serves.  A
name outside the three, here or in a page, is an error rather than a page
that silently builds nowhere.
"""
import os

PILLARS = ("classroom", "portal", "research")
DEFAULT = "classroom"


def current() -> str:
    """This box's pillar, from PILLAR or its older name DOCS_PILLAR.  Unset or
    empty is the classroom; the two set to different pillars is an error."""
    new = (os.environ.get("PILLAR") or "").strip()
    old = (os.environ.get("DOCS_PILLAR") or "").strip()
    if new and old and new != old:
        raise SystemExit(f"PILLAR is {new!r} but DOCS_PILLAR is {old!r}; keep PILLAR and drop DOCS_PILLAR")
    name = new or old or DEFAULT
    if name not in PILLARS:
        raise SystemExit(f"PILLAR is {name!r}; it must be one of {', '.join(PILLARS)}")
    return name


def of(rel, fm: dict) -> list[str]:
    """The pillars a page declares.  An apex/ page must declare them."""
    got = fm.get("pillars")
    if not isinstance(got, list) or not got:
        raise SystemExit(f"{rel}: no `pillars:` in its front matter "
                         f"(a list from {', '.join(PILLARS)}; docs/help-layers.md)")
    bad = [p for p in got if p not in PILLARS]
    if bad:
        raise SystemExit(f"{rel}: `pillars:` names {', '.join(map(repr, bad))}, "
                         f"which is not one of {', '.join(PILLARS)}")
    return got
