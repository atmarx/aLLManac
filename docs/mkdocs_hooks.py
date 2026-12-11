"""Small build-time customizations for the public documentation site."""

import json
import os
import pathlib
import re
import sys

from mkdocs.plugins import event_priority

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import maps  # noqa: E402  the pictures; docs/maps.py
import pillars  # noqa: E402  which pages this box's pillar builds; docs/pillars.py
import help_layers  # noqa: E402  the pillar's own pages; docs/help_layers.py
import yaml  # noqa: E402  the mkdocs image carries PyYAML
from mkdocs.structure.files import File  # noqa: E402


# Pages this box's pillar leaves out, by path under docs_dir.  on_config
# finds them (and takes them out of the nav), on_files drops them.
_LEFT_OUT: set[str] = set()


def _front_matter(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.startswith("---\n"):
        return {}
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def _prune(nav, gone):
    """The nav without the pages in `gone`, and without a section left empty."""
    kept = []
    for item in nav:
        if isinstance(item, str):
            if item not in gone:
                kept.append(item)
        elif isinstance(item, dict):
            (title, value), = item.items()
            if isinstance(value, list):
                value = _prune(value, gone)
                if value:
                    kept.append({title: value})
            elif value not in gone:
                kept.append(item)
    return kept


def on_config(config, **_kwargs):
    """Leave out every page not written for this box's pillar
    (docs/help-layers.md).  A classroom box, which is any box that never set
    DOCS_PILLAR, leaves out nothing it built before."""
    pillar = pillars.current()
    docs = config["docs_dir"]
    _LEFT_OUT.clear()
    for root, _dirs, names in os.walk(docs):
        for name in sorted(names):
            if not name.endswith(".md"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, docs).replace(os.sep, "/")
            if pillar not in pillars.of(f"apex/{rel}", _front_matter(path)):
                _LEFT_OUT.add(rel)
    # The layers above the base (the pillar's own pages, the institution's,
    # this box's), filled now so a hole stops the build before anything is
    # written.  The last layer to set a menu wins, a hidden page leaves it,
    # and what a layer adds goes on the end.
    res = help_layers.resolve(pillar)
    _LEFT_OUT.update(res.hidden)
    _OWN.clear()
    _OWN.update({p.path: p for p in help_layers.filled(pillar, resolved=res)})
    # A stale or unrecorded replacement is the institution's to read, and an
    # unrelated deploy should not go red over it: said aloud, never raised
    # (mkdocs --strict would fail the build on a logged warning).
    for w in res.warnings:
        print(f"help layers: {w}", file=sys.stderr)
    _RECORD.clear()
    _RECORD.update(res.record(pillar))
    menu = res.nav if res.nav is not None else config.get("nav")
    if menu or res.add_nav:
        config["nav"] = _prune(menu or [], _LEFT_OUT - set(_OWN)) + list(res.add_nav)
    if librarian_agent() and _LIBRARIAN_JS not in config["extra_javascript"]:
        config["extra_css"].append(_LIBRARIAN_CSS)
        config["extra_javascript"].append(_LIBRARIAN_JS)
    return config


# The help-page librarian's box (docs/agent-contract.md).  It goes on every
# page only when the box names the librarian's agent, which is when its edge
# has a /help/ask route to send to.  Unset, the site has no box and no script.
_LIBRARIAN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "librarian")
_LIBRARIAN_JS = "javascripts/librarian.js"
_LIBRARIAN_CSS = "stylesheets/librarian.css"
_AGENT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def librarian_agent() -> str:
    """The librarian's agent id in the front office, from DOCS_LIBRARIAN_AGENT,
    or empty.  Anything but an id stops the build: it is written into a
    script."""
    agent = os.environ.get("DOCS_LIBRARIAN_AGENT", "").strip()
    if agent and not _AGENT_ID.fullmatch(agent):
        raise SystemExit(f"DOCS_LIBRARIAN_AGENT is {agent!r}; it must be an agent id like agent_abc123")
    return agent


def _librarian_files(config) -> list:
    agent = librarian_agent()
    if not agent:
        return []
    with open(os.path.join(_LIBRARIAN_DIR, "librarian.js"), encoding="utf-8") as f:
        js = f.read()
    if js.count("__AGENT__") != 1:
        raise SystemExit("docs/librarian/librarian.js must say __AGENT__ exactly once")
    js = js.replace("__AGENT__", json.dumps(agent))
    with open(os.path.join(_LIBRARIAN_DIR, "librarian.css"), encoding="utf-8") as f:
        css = f.read()
    return [File.generated(config, _LIBRARIAN_JS, content=js),
            File.generated(config, _LIBRARIAN_CSS, content=css)]


# What this build served and where each page came from, written beside the
# site (not in it) once the build is done.
_RECORD: dict = {}


def on_post_build(config, **_kwargs):
    path = os.path.join(str(help_layers.ROOT), "help-layers.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(_RECORD, indent=2, ensure_ascii=False) + "\n")


# The pages from the layers above the base, by path (docs/help_layers.py).  A
# page here replaces any base page at the same path.
_OWN: dict = {}


def on_files(files, config, **_kwargs):
    for f in list(files):
        if f.src_uri in _LEFT_OUT or f.src_uri in _OWN:
            files.remove(f)
    for path, page in sorted(_OWN.items()):
        files.append(File.generated(config, path, content=page.text()))
    for f in _librarian_files(config):
        files.append(f)
    return files


# Who runs this deployment, who to ask, when its terms and privacy notice last
# changed, and which models it uses.  The tracked pages name no institution,
# so these four are the deployment's to set (docs/customizing.md).  The
# defaults read as sentences, so an unset one never breaks a page; it only
# says less than a real notice should.  docs/corpus.py carries the same table.
POLICY_SLOTS = {
    "{{OPERATOR}}": ("OPERATOR_NAME", "your institution"),
    "{{CONTACT}}": ("OPERATOR_CONTACT",
                    "Ask your instructor, or ask any guide in the {{PLATFORM}} chat to file a report.  "
                    "It reaches the people who run the platform."),
    "{{POLICY_DATE}}": ("POLICY_DATE", "a date this deployment has not set"),
    "{{MODEL_NOTICE}}": ("MODEL_NOTICE",
                         "This deployment has not published which models it uses or where they run, "
                         "so ask your instructor."),
    # The periods a deployment chooses (@xram, 2026-12-11: "they're all up to
    # the institution/deployer to set").  Each is the setting the system itself
    # reads, so a page states the box's number; unset, the system's default.
    "{{BACKUP_DAYS}}": ("BACKUP_KEEP_DAYS", "14"),       # just backup, site/backup.env
    "{{EXPORT_DAYS}}": ("REGISTRAR_EXPORT_DAYS", "14"),  # registrar/planes/config.py
}


def _setting(env: str) -> str:
    """A box's setting: the environment first, then site/backup.env, which
    `just backup` reads and the docs recipes don't load."""
    if os.environ.get(env, "").strip():
        return os.environ[env]
    backup = pathlib.Path(__file__).resolve().parent.parent / "site" / "backup.env"
    if backup.is_file():
        for line in backup.read_text().splitlines():
            key, eq, value = line.strip().partition("=")
            if eq and key == env:
                return value.strip().strip("'\"")
    return ""


# A policy page can carry a box for the institution adopting it: what the
# generic draft already does, and what is theirs to do before publishing.  It
# sits between these two markers and is shown until the deployment dates its
# policy (POLICY_DATE).  Dating it is the act of adopting it, and the box goes.
_UNTIL_ADOPTED = re.compile(r"<!-- until-adopted -->.*?<!-- /until-adopted -->\n*", re.S)


def until_adopted(text: str) -> str:
    return _UNTIL_ADOPTED.sub("", text) if os.environ.get("POLICY_DATE", "").strip() else text


def _public_brand(value: str) -> str:
    """Fill {{PLATFORM}} with the deployment's name for the platform.

    Reader-facing pages never name the platform outright (docs/corpus.py
    refuses them if they do), so one variable names it on the site and in the
    guides alike.  DOCS_PRODUCT_NAME is the older, site-only spelling.
    """
    product = (os.environ.get("PLATFORM_NAME") or os.environ.get("DOCS_PRODUCT_NAME")
               or "aLLManac").strip()
    model = os.environ.get("CHAT_MODEL", "almanac-chat").strip()
    # The policy pages' slots (apex/terms.md, apex/privacy.md) are filled
    # first: a deployment's contact line may itself say {{PLATFORM}}.
    value = until_adopted(value)
    for slot, (env, default) in POLICY_SLOTS.items():
        value = value.replace(slot, (_setting(env) or default).strip())
    return value.replace("{{PLATFORM}}", product).replace("{{MODEL}}", model)


def _brand_page(page) -> None:
    page.title = _public_brand(page.title)
    for key in ("title", "description"):
        if isinstance(page.meta.get(key), str):
            page.meta[key] = _public_brand(page.meta[key])


@event_priority(100)
def on_page_markdown(markdown, page, **_kwargs):
    # Run before the tags/search plugins snapshot page metadata. Rebranding
    # only the rendered Markdown would leave the repository name in indexes.
    _brand_page(page)
    # A page's maps are drawn first, so the names in them are filled in too.
    return _public_brand(maps.place(markdown))


def on_page_context(context, page, **_kwargs):
    _brand_page(page)
    return context
