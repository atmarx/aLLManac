"""A box's own agents, for a deployment that carries none of the classroom's guides.

The seeder knows the classroom's guides by heart (GUIDES in seed_agents.py).
A box whose `site/agents.yaml` exists gets exactly the agents that file lists
instead, and no guide.  A box without one is untouched by anything here.

What the file names, and where each part comes from:

  instructions  a `text` fence on a tracked page (or a list of them, joined
                in order), found by its headings, so
                the words the model is told are the ones the page's authors
                ran and reviewed, with no copy to drift from them
  slots         `{{LIKE_THIS}}` words the deployment fills in, from a slots
                file the office that owns them writes (YAML, one key each)
  page_slots    a slot whose words are the platform's rather than the office's,
                taken from fences on a tracked page, in the order named; an
                agent may carry its own, over the list's
  knowledge     files from one directory on the box, named one by one
  opening       another fence, the opening message: it becomes the agent's
                description, which is what the landing view shows, and the
                one-line `description` moves to the picker (landing_html)
  tools         MCP tools on a server the box's librechat.yaml declares; a
                tool slot names one of them, and is filled with the name the
                model is actually shown, so the two cannot disagree

Every slot an agent's instructions use must be filled.  A slot that is
missing, or present and empty, refuses the whole run and names each one: an
agent whose routing answers are blanks does not ship (docs/staff-portal-agents.md,
"What a deployment fills in"), and the seeder is where that rule is kept,
because nothing downstream would notice.  A slot nobody uses may stay empty.

Pure functions only.  The YAML parser is passed in: on a box it is js-yaml in
the chat container, because a deploy box has no PyYAML (scripts/run_evals.py,
parse_yaml), and in the tests it is PyYAML.
"""
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIST = ROOT / "site" / "agents.yaml"

SLOT = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
VAR = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?")


class Refused(Exception):
    """The box's agent list cannot be seeded as it stands.  Carries every reason."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


def _lines(md: str):
    """(line, inside_a_fence) for each line, so a `#` in a fence is no heading."""
    fenced = False
    for line in md.splitlines():
        if line.lstrip().startswith("```"):
            yield line, True
            fenced = not fenced
            continue
        yield line, fenced


def section(md: str, path) -> str:
    """The text under a heading path, e.g. ["An agent", "Instructions"].

    Each step is a heading's exact text, matched below the previous one; a
    section runs to the next heading at its own level or above.
    """
    path = [path] if isinstance(path, str) else list(path)
    lines = list(_lines(md))
    lo, hi, floor = 0, len(lines), 0
    for want in path:
        found = None
        for i in range(lo, hi):
            line, fenced = lines[i]
            m = None if fenced else HEADING.match(line)
            if m and len(m.group(1)) > floor and m.group(2).strip() == want:
                found = (i, len(m.group(1)))
                break
        if not found:
            raise Refused([f"no heading {want!r} under {' / '.join(path[:path.index(want)]) or 'the page'}"])
        start, level = found
        end = hi
        for j in range(start + 1, hi):
            line, fenced = lines[j]
            m = None if fenced else HEADING.match(line)
            if m and len(m.group(1)) <= level:
                end = j
                break
        lo, hi, floor = start + 1, end, level
    return "\n".join(l for l, _ in lines[lo:hi])


def fences(text: str) -> list[str]:
    """The bodies of the ```text fences in a piece of markdown, in order."""
    out, body, keep = [], None, False
    for line in text.splitlines():
        s = line.strip()
        if body is None:
            if s.startswith("```"):
                body, keep = [], s[3:].strip() == "text"
        elif s == "```":
            if keep:
                out.append("\n".join(body).strip("\n"))
            body = None
        else:
            body.append(line)
    return out


def from_page(root: pathlib.Path, ref: dict, what: str) -> str:
    """One `{page, section[, fences]}` reference, read into text.

    Without `fences` the section must hold exactly one text fence: a page that
    grows a second one under an agent's instructions should stop the seeder,
    not have it guess.  With `fences` (1-based) they are joined in that order.
    """
    page = root / ref["page"]
    try:
        md = page.read_text()
    except OSError as e:
        raise Refused([f"{what}: cannot read {ref['page']}: {e.strerror}"])
    try:
        found = fences(section(md, ref["section"]))
    except Refused as e:
        raise Refused([f"{what}: {ref['page']}: {p}" for p in e.problems])
    which = ref.get("fences")
    if which is None:
        if len(found) != 1:
            raise Refused([f"{what}: {ref['page']} § {_path(ref['section'])} holds "
                           f"{len(found)} text fences, not one — name them with `fences:`"])
        return found[0]
    bad = [n for n in which if not (isinstance(n, int) and 1 <= n <= len(found))]
    if bad:
        raise Refused([f"{what}: {ref['page']} § {_path(ref['section'])} has "
                       f"{len(found)} text fences; asked for {bad}"])
    return "\n\n".join(found[n - 1] for n in which)


def _path(p) -> str:
    return p if isinstance(p, str) else " / ".join(p)


def _word(v) -> str:
    """A slot value as text.  YAML hands back numbers for "8" written bare."""
    if v is None or isinstance(v, (dict, list)):
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v).strip()


def fill(text: str, slots: dict, what: str) -> str:
    """Every `{{SLOT}}` in text, filled.  A value may hold slots of its own.

    Refuses on any slot missing or empty, naming them all at once, so the
    person fixing the slots file sees the whole list on the first run.
    """
    problems = []
    for _ in range(4):
        names = sorted(set(SLOT.findall(text)))
        if not names:
            return text
        missing = [n for n in names if n not in slots]
        empty = [n for n in names if n in slots and not _word(slots[n])]
        if missing or empty:
            problems += [f"{what}: {{{{{n}}}}} is not in the slots" for n in missing]
            problems += [f"{what}: {{{{{n}}}}} is empty" for n in empty]
            raise Refused(problems)
        text = SLOT.sub(lambda m: _word(slots[m.group(1)]), text)
    raise Refused([f"{what}: slots still unfilled after four passes — a slot's value names itself?"])


# Breaks after the last paragraph.  The message box sits over the bottom of
# the landing card at every size measured (1280, 1920 and 2560 wide), so the
# last paragraph is under it unless the card is lifted; six cleared it at
# 1280x720 and 1920x1080 (@geordi on the portal's first box, 2026-11-12).
# A box's list can say otherwise with `landing_padding:`.
PADDING = 6


def landing_html(text: str, padding: int = PADDING) -> str:
    """An opening message as the landing view will show it.

    LibreChat 0.8.8's landing view shows the AGENT's description before
    anything on the model spec (`entity?.description || spec description ||
    greeting`, client/src/components/Chat/Landing.tsx), so that is where an
    opening message has to go.  Plain text there collapses every newline, so
    paragraphs would run together; it renders a description as sanitized
    HTML when the first tag is one it allows, and on the landing view that
    is inline tags only (`a strong b em i br code span img`, no `p`).  So:
    one <span>, a fence's wrapped lines joined, paragraphs split by a blank
    line, the words escaped, since nothing in them is meant as markup, and
    PADDING breaks at the end to lift the card clear of the message box.
    """
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    esc = [p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") for p in paras]
    return "<span>" + "<br><br>".join(esc) + "<br>" * padding + "</span>"


def load(spec: dict, read_slots, root: pathlib.Path = ROOT, env=None) -> list[dict]:
    """The box's agents, each as the seeder pushes it.

    `spec` is site/agents.yaml, parsed.  `read_slots(path)` returns the parsed
    slots file.  Returns [{slug, name, description, instructions, knowledge,
    mcp, servers}] or raises Refused with every problem found.
    """
    env = os.environ if env is None else env
    problems = []

    def expand(p: str):
        unset = []

        def one(m):
            v = env.get(m.group(1), "")
            if not v:
                unset.append(m.group(1))
            return v
        q = VAR.sub(one, str(p))
        if unset:
            problems.append(f"{p}: {', '.join(unset)} is not set in this box's environment")
            return None
        q = pathlib.Path(q)
        return q if q.is_absolute() else root / q

    slots = {}
    if spec.get("slots"):
        path = expand(spec["slots"])
        try:
            slots = (read_slots(path) or {}) if path else {}
        except OSError as e:
            problems.append(f"slots: cannot read {path}: {e.strerror}")
        if not isinstance(slots, dict):
            problems.append(f"slots: {path} is not a list of NAME: words")
            slots = {}
    slots = dict(slots)
    office = {k for k, v in slots.items() if _word(v)}
    for name, ref in (spec.get("page_slots") or {}).items():
        if name in slots and _word(slots[name]):
            problems.append(f"page_slots: {name} is also in the slots file; one source per slot")
            continue
        try:
            slots[name] = from_page(root, ref, f"page_slots {name}")
        except Refused as e:
            problems += e.problems
        except (KeyError, TypeError):
            problems.append(f"page_slots {name}: needs page: and section:")

    kdir = expand(spec["knowledge_dir"]) if spec.get("knowledge_dir") else None
    padding = spec.get("landing_padding", PADDING)
    if not (isinstance(padding, int) and not isinstance(padding, bool) and 0 <= padding <= 20):
        problems.append("landing_padding: a whole number of line breaks, 0 to 20")
        padding = PADDING

    out, seen = [], set()
    agents = spec.get("agents") or []
    if not agents:
        problems.append("agents: the list is empty — a box with this file and no agents gets none at all")
    for i, a in enumerate(agents):
        slug = str(a.get("slug") or "")
        what = slug or f"agents[{i}]"
        if not SLUG.match(slug):
            problems.append(f"{what}: slug must be lower-case letters, digits and hyphens")
        elif slug in seen:
            problems.append(f"{what}: slug appears twice")
        seen.add(slug)
        for k in ("name", "description", "instructions"):
            if not a.get(k):
                problems.append(f"{what}: no {k}")

        tools = [str(t) for t in (a.get("tools") or [])]
        server = str(a.get("server") or "")
        if tools and not server:
            problems.append(f"{what}: tools without a server — name the key under mcpServers")
        full = {t: f"{t}_mcp_{server}" for t in tools}
        mine = dict(slots)
        # An agent's own page slots, over the list's: Et Al's rooms take the
        # rules that go with the sentence from Et Al's page, the portal's
        # explainer from the platform's.  The office's words still have one source.
        for name, ref in (a.get("page_slots") or {}).items():
            if name in office:
                problems.append(f"{what}: page_slots {name} is also in the slots file; one source per slot")
                continue
            try:
                mine[name] = from_page(root, ref, f"{what} page_slots {name}")
            except Refused as e:
                problems += e.problems
            except (KeyError, TypeError):
                problems.append(f"{what}: page_slots {name} needs page: and section:")
        for name, tool in (a.get("tool_slots") or {}).items():
            if tool not in full:
                problems.append(f"{what}: tool_slots {name} names {tool!r}, which this agent does not carry")
            else:
                mine[name] = full[tool]

        text = ""
        if a.get("instructions"):
            try:
                # One reference, or a list of them joined in order: Et Al's
                # rooms open with the rules all three carry, then their own.
                refs = a["instructions"] if isinstance(a["instructions"], list) else [a["instructions"]]
                text = fill("\n\n".join(from_page(root, r, f"{what} instructions") for r in refs), mine, what)
            except Refused as e:
                problems += e.problems
            except (KeyError, TypeError):
                problems.append(f"{what}: instructions needs page: and section:")

        landing = ""
        if a.get("opening"):
            try:
                landing = landing_html(fill(from_page(root, a["opening"], f"{what} opening"), mine,
                                            f"{what} opening"), padding)
            except Refused as e:
                problems += e.problems
            except (KeyError, TypeError):
                problems.append(f"{what}: opening needs page: and section:")

        files = []
        for f in a.get("knowledge") or []:
            if kdir is None:
                if not spec.get("knowledge_dir"):
                    problems.append(f"{what}: knowledge {f} but no knowledge_dir")
                break
            if "/" in str(f) or not str(f).endswith(".md"):
                problems.append(f"{what}: knowledge {f}: a markdown file's name in knowledge_dir, no path")
                continue
            p = kdir / str(f)
            if not p.is_file():
                problems.append(f"{what}: knowledge {f} is not in {kdir}")
            files.append(p)

        summary = " ".join(str(a.get("description") or "").split())
        row = {"slug": slug, "name": str(a.get("name") or ""), "description": landing or summary,
               "instructions": text, "knowledge": files,
               "mcp": list(full.values()), "servers": {server} if server else set()}
        if landing:
            # The landing view shows the agent's description; the picker
            # shows the spec's, which the paste-me block carries.
            row["summary"] = summary
        out.append(row)
    if problems:
        raise Refused(problems)
    return out
