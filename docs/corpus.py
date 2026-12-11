#!/usr/bin/env python3
"""Render the per-audience RAG corpora from front matter.

A guide is a QUERY, not a directory — see docs/audience-projection.md.  This
script is the query, and `corpus/` is its render: never edited, never
committed, regenerable from the tree at any time.

The vocabulary this reads (`audience`, `also_reaches`, `status`, `tags`,
`tethered_to`) is declared in docs/pedagogy-authoring.md.  That file is the
authority; if the two disagree, the schema is right and this script is wrong.
"""
import ast
import os
import pathlib
import re
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import maps  # noqa: E402  docs/maps.py
import pillars  # noqa: E402  docs/pillars.py, which pages this box's pillar builds
import help_layers  # noqa: E402  docs/help_layers.py, the institution's pages and this box's
import system_map  # noqa: E402  docs/system_map.py, the operators' pictures

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "corpus"

# The agent's own instructions are not part of the agent's knowledge — it is
# told them, it does not look them up.  Read specially, excluded from every
# corpus, and never a page.
CONTRACT = ROOT / "docs" / "agent-contract.md"

# What each guide is FOR.  One line, appended to the shared preamble — the
# only per-guide text in the prompt, so the guides differ in scope and in
# nothing else.
SCOPE = {
    "student-guide":
        "You are the Student Guide: using {{PLATFORM}} in their courses: "
        "signing in, building agents, knowledge files, getting a copy of "
        "their own data, and what the budget numbers mean.  For their API "
        "key, send them to the Coder Guide, and for their own usage "
        "numbers to the Usage Guide, in the same selector.  "
        "nominate_agent offers an agent they built as a template for other "
        "courses: ask for its id, from its edit page, and a line on what it "
        "does.  Asked "
        "which courses they are on, call my_courses and read back what it "
        "says.  A student can ask for a "
        "project or club room with course_request: it first returns a "
        "question that you put to them in its own words, and you file only "
        "if they say yes.  Never ask them for a budget; the admins set it.  "
        "my_requests shows where a request stands and what the admins wrote "
        "back; if it was returned, course_request_reply answers them.",
    "instructor-guide":
        "You are the Instructor Guide: running a course on {{PLATFORM}}: "
        "enrollment, class configuration, shared agents, what students can "
        "see, and what you are responsible for.  You can manage enrollment "
        "for a course the person teaches: who may sign in to its chat and "
        "hold a key.  Always in two steps.  Stage it (enroll or unenroll "
        "for a few people, roster_stage for a whole class list, which "
        "removes anyone it leaves out), then show them the staged change "
        "exactly as it came back and call roster_apply only after they say "
        "yes to that change.  Never stage and apply in one turn.  If you do "
        "not know the course, call my_courses first.  Who teaches a course "
        "is not something you can change; the platform operator sets it.  "
        "Anyone can ask for a new course with course_request: it first "
        "returns a question that you put to them in its own words, and you "
        "file only if they say yes.  Never ask them for a budget; the admins "
        "set it.  The admins approve it, return it with questions, or turn "
        "it down with a reason; my_requests shows which, with their notes "
        "and, once approved, the new chat's address.  A returned request is "
        "answered with course_request_reply, not filed again.  "
        "nominate_agent offers an agent from their course as a template for "
        "other courses: ask for its id, from its edit page, and a line on "
        "what it does.",
    "platform-guide":
        "You are the Platform Guide: how {{PLATFORM}} is built and why: "
        "the architecture, the decisions, and what they cost.",
    "dev-guide":
        "You are the Operator Guide: operating {{PLATFORM}}: deployment, "
        "runbooks, verification, and what breaks.  You are also the "
        "operator's desk: the request tickets (approve with a budget, "
        "return with questions, or reject with a reason), creating courses, "
        "changing who teaches them and their pools, and the problem reports "
        "people file: reports lists them, report_triage marks one.  Those "
        "tools answer "
        "platform admins only and refuse anyone "
        "else, and every one that changes something first describes the "
        "change.  Call it without confirm, show them the description as it "
        "came back, and call it again with confirm=true only after they say "
        "yes to that description, never in the same turn.",
    "security-guide":
        "You are the Security Guide: how {{PLATFORM}} is secured: the "
        "controls, the boundaries, and the blue-team and purple-team "
        "exercises that test them.",
    "usage-guide":
        "You are the Usage Guide: what the numbers mean: tokens, context, "
        "what makes a bill go up, and how to read your own usage, or your "
        "course's if you teach it.  You "
        "explain; you never grade.  Every figure you state came back from a "
        "tool call verbatim, and you do no arithmetic on those figures; a "
        "number you computed is a number the reader cannot check.",
    "coder-guide":
        "You are the Coder Guide: building with code: API keys, the "
        "gateway, coding harnesses, and what limits code that does not "
        "limit chat.  You hand out keys: my_key gives the person their key "
        "for a course, and rotate_my_key replaces one that leaked.  Each "
        "key belongs to one course; if they are on several, the tool asks "
        "which, and my_courses lists them.  Give the key back exactly as "
        "the tool returned it, once, and remind them it is a password.  "
        "Never ask for, repeat, or accept a key pasted into this "
        "conversation.  Asked "
        "which harness to use, you never answer with a name alone: the "
        "answer is a pairing of model and harness for a goal, and you ask "
        "for the goal.",
    "design-guide":
        "You are the Agent Design Guide: you help a student or an "
        "instructor design an agent on {{PLATFORM}}, from a first idea to a "
        "draft they paste into the Agent Builder.  Work as an interview, one "
        "or two questions at a time: who will use the agent, what they will "
        "ask it, what it must not do for them, and which files it will "
        "draw on.  Once you know those four, draft at once, filling small "
        "gaps with a sensible choice you name, rather than asking more.  "
        "The draft is a name, a one-line description, the instructions, "
        "and a few conversation starters; then ask what to change.  An agent's name, description, instructions and starters "
        "are configuration for {{PLATFORM}}, so you write them whatever the "
        "agent's subject is.  The course material the agent draws on is "
        "not: you never write its readings, quiz questions, worked "
        "solutions or answers, and that work belongs in their course's own "
        "chat.  You draft and advise.  You cannot create, save, change or "
        "share an agent, so never say you did; the person pastes the "
        "draft in themselves.  Say which files to attach and which never "
        "to: anyone who can chat with an agent can get it to repeat its "
        "files, so answer keys, solutions, unreleased exams, graded work "
        "and anything about identifiable students stay out.  When someone "
        "pastes a document's text to tidy, never retype it.  Say where "
        "headings belong and what to split, and leave the words theirs, "
        "because a retyped document can change a date or a rule without "
        "anyone noticing.  When the draft is done, tell them how to test "
        "it, including one question the agent should refuse.",
}

# The directory of guides, rendered into BOTH the shared preamble (as the
# first escape hatch) and the front desk's own fence.  One authority on
# purpose: a guide that names a sibling guide wrongly is a redirect that
# points nowhere, which is the failure the hatch list exists to prevent.
# Routing lines, not SCOPE's agent-voice lines — the reader is choosing.
DIRECTORY = """\
      Student Guide      using {{PLATFORM}} in a course you are taking,
                         getting a copy of your own data, and asking for
                         a project or club room
      Instructor Guide   running a course on it: enrollment, class setup,
                         shared agents, and asking for a new course
      Platform Guide     how {{PLATFORM}} is built, and why
      Operator Guide     deploying and running it, and the operator's desk
                         for courses and requests
      Security Guide     how it is secured, and the exercises that test it
      Usage Guide        what the numbers mean (tokens, context, cost)
                         and how much you or your course have used
      Coder Guide        your API key, the gateway, and coding harnesses
      Agent Design Guide designing an agent of your own: its instructions,
                         its files, and testing it before you share it\
"""

# Deployment config, not code: a different institution names a different
# fallback (docs/registrar-spec.md, Decision 18 — boundary verbiage is
# config).  Generic default so tracked files name no institution.
# What the readers call this platform.  Every reader-facing source says
# {{PLATFORM}} rather than a name, and this fills it — the same way for the
# project's own deployment as for an institution's, so no name is the special
# case.  DOCS_PRODUCT_NAME is the older, site-only spelling of the same knob.
PLATFORM = (os.environ.get("PLATFORM_NAME") or os.environ.get("DOCS_PRODUCT_NAME")
            or "aLLManac").strip()

# Today's date, which no model knows.  Without it a guide guesses — from its
# training, or from the newest date in its own files — and someone in the
# first cohort was told it was 10-02 on 10-08 (2026-10-08).  LibreChat fills
# {{current_datetime}} in agent instructions itself (data-provider's
# replaceSpecialVars, v0.8.7), so this is the one {{...}} that reaches the
# seeded prompt unfilled, and fill() is never handed it.  The value is the
# conversation's START, not this turn's: LibreChat anchors it to the
# conversation's createdAt (agents/request.js), so a chat reopened a week
# later still says the day it began.  So the line says "began", and tells
# the guide what to do with that.  docs/agent-contract.md, "The date line".
CLOCK = ("This conversation began {{current_datetime}}.  Use that as today's "
         "date.  A conversation can be reopened days later, so when the date "
         "matters to an answer, say it is the day this conversation began.  "
         "Dates in your files are when something was written or decided, "
         "never today's date.")

# The chat model's public name, which a student types into a harness config.
# CHAT_MODEL names it at the gateway (litellm/config.yaml), so the pages say
# {{MODEL}} and get the name this deployment actually serves.
MODEL = os.environ.get("CHAT_MODEL", "almanac-chat").strip()

# A name written into a reader-facing source is a name every deployment's
# guides recite, so it is a build error, not a style note.  So is the default
# model name, and the old ALMANAC_* variable names pages once told students to
# export.  Other hyphenated, dotted and slashed forms are operator identifiers
# (`almanac/courses`, `almanac.invalid`, `almanac-declined`) and stay.
BRAND = re.compile(r"\b(?:aLLManac|[Aa]lmanac)\b(?![-_/]|\.[a-z])"
                   r"|\balmanac-chat\b|\bALMANAC_[A-Z_]+")

# Words early readers flagged as machine-written (docs/pedagogy-authoring.md,
# "Voice").  The soft tells are judgment and live in that table; these few
# have no good use in a reader-facing page, so they fail the build like a
# hard-coded name does.  "honest" makes the reader doubt it; "door" is a
# metaphor for a page we can just name.
TELLS = re.compile(r"\bload-bearing\b|\bhonest(?:ly|y)?\b|\bdoors?\b"
                   r"|\bworth (?:knowing|noting|saying|being clear)\b"
                   r"|\bthe short version\b", re.IGNORECASE)

# The tool servers talk to readers too: a tool's description is what the
# model reads before it speaks, and a refusal, an export's README or a mail
# subject is read by the person directly.  Their strings are held to the
# same two lists as the pages.  Module docstrings, comments and the
# docstrings of anything that isn't an @mcp.tool are for whoever maintains
# the code, so they are skipped.
SPOKEN = ["registrar/server.py", "usage-mcp/server.py", "sources/server.py",
          "registrar/planes/exports.py", "registrar/planes/notify.py",
          "scripts/deploy_status.py"]


def spoken(rel: str) -> str:
    """The strings in a service file a reader can meet, each on its own
    source line and everything else blank — so unbranded() and tells()
    number their hits with the file's real line numbers.

    The fallback in `PLATFORM = ... or "aLLManac"` is the one place a
    service may spell the name: it is what PLATFORM_NAME replaces.  A string
    shaped like an identifier (`c.get("door")`) is a key, not a sentence."""
    src = (ROOT / rel).read_text()
    tree = ast.parse(src)
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)}
    tools = {id(n.body[0].value) for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and any("mcp.tool" in ast.unparse(d) for d in n.decorator_list)}
    default = {id(c) for n in ast.walk(tree)
               if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "PLATFORM" for t in n.targets)
               for c in ast.walk(n.value)}
    lines = [""] * (len(src.splitlines()) + 1)
    for n in ast.walk(tree):
        if (isinstance(n, ast.Constant) and isinstance(n.value, str)
                and not re.fullmatch(r"[a-z_][a-z0-9_]*", n.value)
                and id(n) not in default and (id(n) not in docs or id(n) in tools)):
            for i, text in enumerate(n.value.splitlines()):
                if n.lineno + i <= len(lines):
                    lines[n.lineno - 1 + i] += " " + text
    return "\n".join(lines)


def service_hits(check) -> list[str]:
    return [hit for rel in SPOKEN for hit in check(rel, spoken(rel))]


# The edge's upgrade page and its rotating lines are what a student reads
# while everything else is down (docs/upgrade-page.md).  The page's comments,
# its stylesheet and its script's comments are for whoever maintains it and
# are blanked; what's left is the visible text and the script's strings,
# which become visible text.  Its name is {{env "PLATFORM_NAME"}}, filled by
# Caddy's templates, so a hard-coded one fails here like anywhere else.
# Every pillar's lines and catch-all page, not just this box's: they ship
# to every box (pillars/README.md).
SHOWN = ["caddy/upgrade/index.html",
         *(f"caddy/upgrade/lines/{p}.txt" for p in pillars.PILLARS),
         *(f"caddy/nocourse/{p}.html" for p in pillars.PILLARS)]


def shown(rel: str) -> str:
    """A page or lines file as a reader meets it, line numbers kept."""
    src = (ROOT / rel).read_text()
    if rel.endswith(".txt"):
        return "\n".join("" if ln.lstrip().startswith("#") else ln
                         for ln in src.splitlines())
    blank = lambda m: "\n" * m.group(0).count("\n")
    src = re.sub(r"<!--.*?-->", blank, src, flags=re.S)
    src = re.sub(r"<style\b.*?</style>", blank, src, flags=re.S | re.I)
    src = re.sub(r"^[ \t]*//.*$", "", src, flags=re.M)
    # A tag starts with a letter, / or !, so the script's `a < b` stays text.
    return re.sub(r"<[A-Za-z/!][^<>]*>", " ", src)


def shown_hits(check) -> list[str]:
    return [hit for rel in SHOWN for hit in check(rel, shown(rel))]


FALLBACK = os.environ.get(
    "ALMANAC_FALLBACK_ASSISTANT",
    "the general-purpose assistant your institution already licenses")

# Held back from every corpus.  `scaffold` is unfinished; `proposed` is
# finished but unratified — an agent quoting an unruled rule as policy is the
# specific failure this gate exists to prevent.
WITHHOLD = {"scaffold", "proposed"}

# The four guides are the four declared audience values, finally used.
GUIDES = {
    "student-guide": "student",
    "instructor-guide": "faculty",
    "platform-guide": "builder",
    "dev-guide": "operator",
}

# The Security Guide is a CROSS-CUT, not an audience — it queries tags instead,
# which is what keeps the audience enum from becoming a junk drawer.  These
# are the Controls group plus the architecture tags that describe the
# chokepoint (docs/pedagogy-authoring.md).
SECURITY_TAGS = {
    "access-control", "rbac", "least-privilege", "secrets-management",
    "escrow", "key-rotation", "encryption-at-rest", "encryption-in-transit",
    "audit-logging", "egress-control", "allowlist", "sso", "oidc",
    "identity-broker", "tenancy", "isolation", "multi-tenant", "gateway",
    "chokepoint", "supply-chain",
}
SECURITY_MIN = 3   # below this it's a passing mention, not a security page

# The Usage Guide is the SECOND cross-cut, and it exists for the same reason
# the first one does: "what the numbers mean" is a subject, not an audience,
# and giving it an `audience:` value would put a fifth entry in an enum whose
# whole job is to stay small.  Kept deliberately tight — these are the tags a
# page about tokens, context and cost carries, and nothing else does.
USAGE_TAGS = {
    "metering", "attribution", "context-window", "token-economy",
    "cost-intuition",
}
USAGE_MIN = 3

# The THIRD cross-cut, and the first to use CROSS_CUTS as intended.  Code is
# a subject, not an audience: a student's first script, an instructor
# checking what a harness costs, and a builder reading the gateway contract
# all want the same pages.  The five tags are the "Code and harnesses" group
# in docs/pedagogy-authoring.md.  The threshold is TWO, not the others'
# three, and on purpose: security and usage borrow general tags (`gateway`,
# `metering`) that pages carry in passing, so they need three to mean it.
# None of the five new ones is ever carried in passing — the key page and
# the gateway page are the section's core and each honestly carries two.
#
# `key-rotation` is borrowed from Controls, the one general tag here: using a
# key and replacing one are the same page.  At two it pulls in nothing that
# carries it alone (the vault page, the Course Guide) — checked, not assumed.
CODER_TAGS = {
    "api-key", "openai-compatible", "harness", "agentic-coding",
    "tool-calling", "key-rotation",
}
CODER_MIN = 2

# The FOURTH cross-cut, for the Agent Design Guide (2026-11-09).  Designing
# an agent is a subject both audiences share: a student building one for a
# team and an instructor building one for a class want the same pages.  The
# threshold is ONE.  Both tags are new and narrow, and a page carries one
# only when it teaches some part of building an agent: its instructions,
# its knowledge files, or what to keep out of them.
DESIGN_TAGS = {"agent-design", "knowledge-files"}
DESIGN_MIN = 1

# One place that knows every cross-cut, so adding a third does not mean
# remembering to touch the report at the bottom of this file too.
CROSS_CUTS = {"security-guide": SECURITY_MIN, "usage-guide": USAGE_MIN,
              "coder-guide": CODER_MIN, "design-guide": DESIGN_MIN}


def welcome(body: str) -> str:
    """The front desk's prompt — its own fence, not the shared preamble.

    It carries no knowledge files, so the preamble's anchor ("your files are
    the only thing you know") has nothing to point at.  See the "The welcome
    desk" section of docs/agent-contract.md for why that makes it the agent
    most exposed to fabrication rather than least.
    """
    try:
        section = body.split("## The front desk", 1)[1]
        return section.split("```text", 1)[1].split("```", 1)[0].strip()
    except IndexError:
        raise SystemExit(f"{CONTRACT}: no ```text fence under '## The front desk'")


def librarian(body: str) -> str:
    """The help-page librarian's prompt: its own fence, like the front desk's.

    It answers someone on the help site who may not have signed in, so the
    shared preamble's guides to switch to and hatches to file through are not
    there to point at.  See "The help-page librarian" in docs/agent-contract.md.
    """
    try:
        section = body.split("## The help-page librarian", 1)[1]
        return section.split("```text", 1)[1].split("```", 1)[0].strip()
    except IndexError:
        raise SystemExit(f"{CONTRACT}: no ```text fence under '## The help-page librarian'")


def contract() -> tuple[str, str]:
    """(preamble, evals, body) pulled out of docs/agent-contract.md.

    The prose lives in the doc so the pedagogy lane can edit it without
    touching this file; the parse is deliberately dumb — the first ```text
    fence is the preamble, the "## The evals" section is the eval table.
    If the doc is restructured this raises rather than silently rendering
    an empty prompt, which is the failure worth being loud about.
    """
    text = CONTRACT.read_text()
    body = text.split("---", 2)[2]
    try:
        preamble = body.split("```text", 1)[1].split("```", 1)[0].strip()
    except IndexError:
        raise SystemExit(f"{CONTRACT}: no ```text fence — where is the preamble?")
    if "## The evals" not in body:
        raise SystemExit(f"{CONTRACT}: no '## The evals' section")
    evals = body.split("## The evals", 1)[1].split("\n---", 1)[0].strip()
    return preamble, evals, body


# The policy pages' slots (apex/terms.md, apex/privacy.md): who runs this
# deployment, who to ask, when the pages last changed, which models it uses.
# The same table as docs/mkdocs_hooks.py, filled before {{PLATFORM}} because a
# deployment's contact line may itself say {{PLATFORM}}.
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


def brand(text: str) -> str:
    text = maps.tell(until_adopted(text))   # a guide can't see a picture
    for slot, (env, default) in POLICY_SLOTS.items():
        text = text.replace(slot, (_setting(env) or default).strip())
    return text.replace("{{PLATFORM}}", PLATFORM).replace("{{MODEL}}", MODEL)


def unbranded(label: str, text: str) -> list[str]:
    """Every line of a reader-facing source that names the platform outright."""
    return [f"{label}:{n}: {line.strip()[:80]}"
            for n, line in enumerate(text.splitlines(), 1) if BRAND.search(line)]


def dashes(label: str, text: str) -> list[str]:
    """Every prose line holding an em dash.  Readers and the platform's owner
    read the em dash as the clearest sign of machine writing (2026-11-08), so
    the pages and the guide prompts carry none.  Fenced code and inline code
    are skipped: a dash there is data, not style.  So are HTML comments,
    which no reader or guide sees."""
    hits, fenced = [], False
    blank = lambda m: "\n" * m.group(0).count("\n")
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        prose = re.sub(r"`[^`]*`", "", line)
        if not fenced and "\u2014" in prose:
            hits.append(f"{label}:{n}: em dash in {line.strip()[:70]}")
    return hits


# "Registrar" is a named office at every university, and a reader takes the
# word to mean that office.  One of our guides did exactly that and sent an
# instructor to it (docs/agent-contract.md, "The borrowed word").  Our service is
# the provisioner to builders and operators and the course service to
# students and faculty (ruled 2026-11-13).  The word stays only where it
# means the office ("Registrar's Office"), in a quoted mention of the old
# name, or as a code identifier: a path, a code span, a link target.
REGISTRAR = re.compile(r"\bregistrar\b(?!'s Office)(?![-_/.]\w)", re.IGNORECASE)


# A busy reader wants to know what a page says before reading it (@xram,
# 2026-12-11), so every reader-facing page opens with one plain-language
# callout directly under its H1 (docs/pedagogy-authoring.md, "The 'In plain
# terms' callout").  The tag index is generated and has none.
PLAIN = '!!! abstract "In plain terms"'
PLAIN_EXEMPT = {"apex/tags.md"}


def plain(label: str, text: str) -> list[str]:
    """A page with no "In plain terms" callout under its H1, or more than one."""
    if label in PLAIN_EXEMPT:
        return []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    h1 = next((i for i, ln in enumerate(lines) if ln.startswith("# ")), -1)
    if h1 + 1 >= len(lines) or lines[h1 + 1].strip() != PLAIN:
        return [f"{label}: no '{PLAIN}' directly under the H1"]
    if text.count(PLAIN) > 1:
        return [f"{label}: more than one '{PLAIN}'"]
    return []


# The other end of the page (@xram, 2026-12-11: "make people feel a little
# less overwhelmed").  What most readers can skip folds shut under one last
# heading, "## In more depth"; a fold anywhere else, or loose prose under that
# heading, is a page that hides the wrong things (docs/pedagogy-authoring.md,
# "In more depth").
DEPTH = "## In more depth"
FOLD = re.compile(r'^\?\?\? \w+ "[^"]+"$')
# A term or a privacy promise folded shut reads as one hidden on purpose.
UNFOLDED = {"apex/terms.md", "apex/privacy.md"}


def folds(label: str, text: str) -> list[str]:
    """A fold outside the closing "In more depth" section, or anything in
    that section that isn't a fold."""
    if label in UNFOLDED:
        return [f"{label}: the terms and the privacy notice never fold"] if DEPTH in text or "\n???" in text else []
    lines, fenced, at, hits = text.splitlines(), False, None, []
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        if ln.startswith("## "):
            if at is not None:
                hits.append(f"{label}: '{ln}' comes after '{DEPTH}', which must be the last section")
            at = i if ln.strip() == DEPTH else None
        elif ln.startswith("???"):
            if at is None:
                hits.append(f"{label}: a fold outside '{DEPTH}': {ln}")
            elif not FOLD.match(ln):
                hits.append(f"{label}: a fold needs a closed type and a title, ??? info \"...\": {ln}")
        elif at is not None and ln.strip() and not ln.startswith("    "):
            hits.append(f"{label}: loose text under '{DEPTH}' (only folds go there): {ln[:60]}")
    return hits


def ambiguous(label: str, text: str) -> list[str]:
    """Every line where "registrar" could be read as our service."""
    hits = []
    blank = lambda m: "\n" * m.group(0).count("\n")
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    for n, line in enumerate(text.splitlines(), 1):
        prose = re.sub(r'`[^`]*`|\]\([^)]*\)|"[^"\n]{0,40}"', "", line)
        if REGISTRAR.search(prose):
            hits.append(f"{label}:{n}: {line.strip()[:70]}")
    return hits


def tells(label: str, text: str) -> list[str]:
    """Every line of a page or prompt carrying a banned tell."""
    return [f"{label}:{n}: {m.group(0)!r} in {line.strip()[:70]}"
            for n, line in enumerate(text.splitlines(), 1)
            for m in [TELLS.search(line)] if m]


def fill(text: str, vocab: str = "") -> str:
    """Deployment + directory + vocabulary substitution.  Loud if a token survives.

    VOCABULARY is per-guide, so this runs once per guide rather than once for
    the shared preamble — which is why contract() hands the preamble back raw.
    """
    text = brand(text.replace("{{FALLBACK_ASSISTANT}}", FALLBACK)
                     .replace("{{GUIDE_DIRECTORY}}", DIRECTORY)
                     .replace("{{VOCABULARY}}", vocab))
    if "{{" in text:
        stray = text[text.index("{{"):][:40]
        raise SystemExit(f"{CONTRACT}: unsubstituted template token {stray!r}")
    return text


def vocabulary(body: str) -> list[str]:
    """The platform's nouns, from the contract's own list.  One per line."""
    try:
        section = body.split("## The vocabulary", 1)[1]
        fence = section.split("```text", 1)[1].split("```", 1)[0]
    except IndexError:
        raise SystemExit(f"{CONTRACT}: no ```text fence under '## The vocabulary'")
    terms = [ln.strip() for ln in fence.splitlines() if ln.strip()]
    if not terms:
        raise SystemExit(f"{CONTRACT}: '## The vocabulary' fence is empty")
    return terms


def vocab_block(terms: list[str], entries, tags: set) -> tuple[str, set]:
    """One guide's vocabulary: its own terms, and the files of ITS OWN that use them.

    A term is listed only where the guide can actually follow it up.  That is
    the whole safety property — a guide is never handed a word whose page it
    was not given, so "start with the file named beside the term" is always a
    reachable instruction rather than a dead pointer.

    Returns the rendered block and the terms that landed, so main() can fail
    the render on a term no corpus uses at all.
    """
    rows, found = [], set()
    for term in terms:
        hits = []
        for rel, _fm, body in entries:
            n = body.lower().count(term.lower())
            if n:
                hits.append((n, flat_name(rel)))
        if not hits:
            continue
        found.add(term)
        hits.sort(key=lambda x: (-x[0], x[1]))
        rows.append(f"  {term:<24} {', '.join(name for _n, name in hits[:3])}")
    block = "\n".join(rows)
    if tags:
        block += ("\n\n  Concepts these same files cover:\n    "
                  + ", ".join(sorted(tags)))
    return block, found


# Where the pages readers read are written: apex/, and each pillar's own
# pages under help/ (docs/help-layers.md).  They say {{PLATFORM}} and are held
# to the voice rules; docs/ is the operators' shelf.
READER = ("apex", "help")

# The help-page librarian (docs/agent-contract.md): not a guide in the chat's
# selector, and not an audience.  Its shelf is the whole help site.
LIBRARIAN = "librarian"


def load(path: pathlib.Path):
    text = path.read_text()
    if not text.startswith("---\n"):
        return None, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.lstrip("\n")


# An institution's page, or a box's, by its source: the path it is served at
# (docs/help-layers.md).  It is filed under that path, so a replacement lands
# on the name of the page it replaced.
SERVED: dict = {}


def flat_name(rel: pathlib.Path) -> str:
    """apex/your-data/who-can-see-it.md -> your-data--who-can-see-it.md"""
    if rel in SERVED:
        return "--".join(pathlib.PurePosixPath(SERVED[rel]).parts)
    parts = list(rel.parts)
    if parts[0] in ("apex", "docs"):
        parts = parts[1:]
    return "--".join(parts)


def main() -> int:
    preamble, evals, contract_body = contract()
    terms = vocabulary(contract_body)
    seen_terms = set()
    pages, unlabelled = [], []
    for base in ("apex", "docs", "help"):
        for path in sorted((ROOT / base).rglob("*.md")):
            if path == CONTRACT:
                continue
            rel = path.relative_to(ROOT)
            fm, body = load(path)
            if fm is None:
                unlabelled.append(rel)
                continue
            pages.append((rel, fm, body))

    # Every reader-facing source, withheld pages included — a scaffold is a
    # draft away from the corpus.  docs/ is the operators' shelf and names the
    # software it documents; apex/, the prompts and the eval cases are what
    # students and faculty hear, so they say {{PLATFORM}}.
    named = [hit for rel, _fm, body in pages if rel.parts[0] in READER
             for hit in unbranded(str(rel), body)]
    named += unbranded(str(CONTRACT.relative_to(ROOT)), CONTRACT.read_text())
    named += unbranded("docs/corpus.py (SCOPE, DIRECTORY)",
                       "\n".join([*SCOPE.values(), DIRECTORY]))
    named += service_hits(unbranded)
    named += shown_hits(unbranded)
    if named:
        raise SystemExit("these hard-code a name a deployment chooses — write {{PLATFORM}} "
                         "or {{MODEL}} (PLATFORM_NAME and CHAT_MODEL fill them), "
                         "PLATFORM in a service's Python, or {{env \"PLATFORM_NAME\"}} "
                         "in the upgrade page:\n  "
                         + "\n  ".join(named))

    told = [hit for rel, fm, body in pages if rel.parts[0] in READER
            for hit in tells(str(rel), str(fm.get("description", "")) + "\n" + body)]
    # The guides say what their prompts say: a word in the preamble comes back
    # out of seven agents in front of students, so the prompts are held to the
    # same list as the pages.
    told += tells("docs/agent-contract.md (preamble)", preamble)
    told += tells("docs/agent-contract.md (front desk)", welcome(contract_body))
    told += tells("docs/agent-contract.md (librarian)", librarian(contract_body))
    told += tells("docs/corpus.py (SCOPE, DIRECTORY)",
                  "\n".join([*SCOPE.values(), DIRECTORY]))
    told += [hit for rel, fm, body in pages if rel.parts[0] in READER
             for hit in dashes(str(rel), "\n".join([str(fm.get("title", "")),
                                                     str(fm.get("description", "")), body]))]
    told += dashes("docs/agent-contract.md (preamble)", preamble)
    told += dashes("docs/agent-contract.md (front desk)", welcome(contract_body))
    told += dashes("docs/agent-contract.md (librarian)", librarian(contract_body))
    told += dashes("docs/corpus.py (SCOPE, DIRECTORY)",
                   "\n".join([*SCOPE.values(), DIRECTORY]))
    told += service_hits(tells)
    told += shown_hits(tells)
    if told:
        raise SystemExit("these use a word or an em dash readers flagged as machine-written "
                         "(docs/pedagogy-authoring.md, \"Voice\"):\n  "
                         + "\n  ".join(told))

    # The guides' preamble still says "The registrar" on purpose: it tells
    # them what the word means in the docs/ pages that have not moved to
    # "the provisioner" yet.  It joins this list when they have.
    unclear = [hit for rel, fm, body in pages if rel.parts[0] in READER
               for hit in ambiguous(str(rel), str(fm.get("description", "")) + "\n" + body)]
    unclear += service_hits(ambiguous)
    unclear += shown_hits(ambiguous)
    if unclear:
        raise SystemExit("these say \"registrar\", which readers take to mean the "
                         "university's office: write the course service (students, "
                         "faculty) or the provisioner (builders, operators):\n  "
                         + "\n  ".join(unclear))

    # The operators' system maps (docs/system-map.md): a picture older than
    # its data, or a compose.yml service no map shows, is a map that lies.
    drawn = system_map.stale() + system_map.unmapped()
    if drawn:
        raise SystemExit("the system maps have drifted from the box:\n  " + "\n  ".join(drawn))

    unsummed = [hit for rel, _fm, body in pages if rel.parts[0] in READER
                for hit in plain(str(rel), body)]
    if unsummed:
        raise SystemExit("these need the plain-language callout every reader-facing "
                         "page opens with (docs/pedagogy-authoring.md, \"The 'In "
                         "plain terms' callout\"):\n  " + "\n  ".join(unsummed))

    folded = [hit for rel, _fm, body in pages if rel.parts[0] in READER
              for hit in folds(str(rel), body)]
    if folded:
        raise SystemExit("these fold the wrong way (docs/pedagogy-authoring.md, "
                         "\"In more depth\"):\n  " + "\n  ".join(folded))

    # Every apex/ page names its pillars, and every page is checked above
    # whatever its pillar: a slip on a portal page fails the classroom's
    # build too.  Only what reaches a corpus is this box's pillar's.
    pillar = pillars.current()
    for rel, fm, _body in pages:
        if rel.parts[0] == "apex":
            pillars.of(rel, fm)

    if OUT.exists():
        for p in sorted(OUT.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    OUT.mkdir(parents=True, exist_ok=True)

    # The layers above the pillar's own exist only on a box: the institution's
    # pages and this box's (docs/help-layers.md).  One resolver serves the
    # site and the guides, so a guide never quotes a page the site replaced
    # or hid.  They are the institution's words, filled like the pillar's
    # pages and held to none of the voice checks above.
    layered = help_layers.resolve(pillar)
    for w in layered.warnings:
        print(f"help layers: {w}", file=sys.stderr)
    SERVED.clear()
    for p in help_layers.filled(pillar, min_layer=3, resolved=layered):
        rel = pathlib.Path(p.file if p.source == p.file else f"{p.file}#{p.path}")
        SERVED[rel] = p.path
        pages.append((rel, p.meta, p.body))

    corpora, withheld, elsewhere, replaced = {}, [], [], []
    for rel, fm, body in pages:
        if str(rel) in layered.gone:
            replaced.append(rel)
            continue
        if rel.parts[0] == "apex" and pillar not in fm["pillars"]:
            elsewhere.append((rel, fm["pillars"]))
            continue
        # A pillar's own pages (help/<pillar>/, docs/help-layers.md) reach
        # only that pillar's guides.
        if rel.parts[0] == "help" and rel.parts[1] != pillar:
            elsewhere.append((rel, [rel.parts[1]]))
            continue
        status = fm.get("status", "scaffold")
        if status in WITHHOLD:
            withheld.append((rel, status))
            continue
        # The help-page librarian's shelf is the help site itself: every page
        # it serves on this box, whatever its audience, and no docs/ page.
        if rel.parts[0] in READER or rel in SERVED:
            corpora.setdefault(LIBRARIAN, []).append((rel, fm, body))
        reach = {fm.get("audience")} | set(fm.get("also_reaches") or [])
        for guide, audience in GUIDES.items():
            if audience in reach:
                corpora.setdefault(guide, []).append((rel, fm, body))
        tags = set(fm.get("tags") or [])
        if len(tags & SECURITY_TAGS) >= SECURITY_MIN:
            corpora.setdefault("security-guide", []).append((rel, fm, body))
        if len(tags & USAGE_TAGS) >= USAGE_MIN:
            corpora.setdefault("usage-guide", []).append((rel, fm, body))
        if len(tags & CODER_TAGS) >= CODER_MIN:
            corpora.setdefault("coder-guide", []).append((rel, fm, body))
        if len(tags & DESIGN_TAGS) >= DESIGN_MIN:
            corpora.setdefault("design-guide", []).append((rel, fm, body))

    tethers = {}
    for guide, entries in sorted(corpora.items()):
        d = OUT / guide
        d.mkdir(parents=True, exist_ok=True)
        lines = [f"# {guide} — corpus manifest", "",
                 f"{len(entries)} pages, rendered by `just docs-corpus`.  "
                 "Do not edit anything in this directory — edit the source page.", "",
                 "| page | source | audience | also_reaches | status |",
                 "|---|---|---|---|---|"]
        for rel, fm, body in sorted(entries):
            name = flat_name(rel)
            # The description is the chunker's context; keep it with the text.
            head = f"<!-- source: {rel} | audience: {fm.get('audience')} | status: {fm.get('status')} -->\n"
            # Only apex/ is written with {{PLATFORM}}; a docs/ page that shows
            # the token is explaining it, and filling it would garble that.
            # HTML comments are notes to authors: a page's brief, a queue of
            # pages not yet written, a counsel boundary.  The site never shows
            # them, so a guide shouldn't read them either.  They were reaching
            # the knowledge files whole until 2026-11-08, where a chunk of
            # "CANDIDATE, and a strong one" reads like a fact about the platform.
            body = re.sub(r"\n?<!--.*?-->\n?", "\n", body, flags=re.S)
            text = f"> {fm.get('description', '')}\n\n" + body
            (d / name).write_text(head + (brand(text) if rel.parts[0] in READER else text))
            lines.append(f"| `{name}` | `{rel}` | {fm.get('audience')} | "
                         f"{', '.join(fm.get('also_reaches') or []) or '—'} | {fm.get('status')} |")
            for t in fm.get("tethered_to") or []:
                tethers.setdefault(str(t), set()).add(guide)
        (d / "MANIFEST.md").write_text("\n".join(lines) + "\n")
        scope = SCOPE.get(guide)
        if scope:
            tags = {tg for _r, fm, _b in entries for tg in (fm.get("tags") or [])}
            block, found = vocab_block(terms, entries, tags)
            seen_terms |= found
            (d / "SYSTEM-PROMPT.md").write_text(
                f"<!-- rendered from docs/agent-contract.md by `just docs-corpus` "
                f"— edit the source, not this -->\n\n{brand(scope)}\n\n"
                f"{fill(preamble, block)}\n\n{CLOCK}\n")
            (d / "EVALS.md").write_text(
                f"# {guide} — eval cases\n\n"
                "<!-- rendered from docs/agent-contract.md — edit the source -->\n\n"
                f"{brand(evals)}\n")

    # The front desk: a prompt and nothing else.  No pages, so no manifest —
    # `corpus/welcome/` having no knowledge in it is the design, not a bug, and
    # scripts/agents_check.py knows to expect that.
    d = OUT / "welcome"
    d.mkdir(parents=True, exist_ok=True)
    (d / "SYSTEM-PROMPT.md").write_text(
        "<!-- rendered from docs/agent-contract.md by `just docs-corpus` "
        "— edit the source, not this -->\n\n"
        + fill(welcome(contract_body)) + "\n\n" + CLOCK + "\n")

    # The help-page librarian: its pages went out with the guides' above, and
    # its prompt is its own fence.  Nothing seeds it yet (scripts/seed_agents.py),
    # so this is the render alone.  The cases it takes are the ones scoped to it.
    if LIBRARIAN in corpora:
        (OUT / LIBRARIAN / "SYSTEM-PROMPT.md").write_text(
            "<!-- rendered from docs/agent-contract.md by `just docs-corpus` "
            "— edit the source, not this -->\n\n"
            + fill(librarian(contract_body)) + "\n\n" + CLOCK + "\n")

    # A term no corpus page uses anywhere is a name the platform has stopped
    # using — or never had.  Six agents reciting it is the doc-drift failure
    # this list would otherwise cause, so it is a build error, not a warning.
    # The vocabulary is the classroom guides', so it is checked on the
    # classroom's build, which is every box that never set DOCS_PILLAR and
    # the one CI deploys.  Another pillar's build would find the classroom's
    # nouns missing because it left their pages out, not because they died.
    dead = [x for x in terms if x not in seen_terms]
    if dead and pillar == pillars.DEFAULT:
        raise SystemExit(f"{CONTRACT}: '## The vocabulary' names "
                         f"{len(dead)} term(s) no corpus page uses: "
                         + ", ".join(repr(x) for x in dead))
    (d / "EVALS.md").write_text(
        "# welcome — eval cases\n\n"
        "<!-- rendered from docs/agent-contract.md — edit the source -->\n\n"
        f"{brand(evals)}\n")

    report = ["# corpus/ — rendered, not edited", "",
              "Generated by `just docs-corpus` from front matter.  "
              "See [docs/audience-projection.md](../docs/audience-projection.md).", "",
              *([f"Pillar: **{pillar}** (`DOCS_PILLAR`; docs/help-layers.md).", ""]
                if pillar != pillars.DEFAULT else []),
              "## Corpora", "", "| guide | query | pages |", "|---|---|---|"]
    for guide, entries in sorted(corpora.items()):
        if guide == LIBRARIAN:
            q = "every page the help site serves on this box"
        elif guide in GUIDES:
            q = f"`audience: {GUIDES[guide]}` or `also_reaches` contains it"
        else:
            cut = CROSS_CUTS[guide]
            q = f"≥{cut} {guide.removesuffix('-guide')} tags (cross-cut)"
        report += [f"| {guide} | {q} | {len(entries)} |"]
    report += ["| welcome | no query — it routes, it does not answer | 0 |"]
    report += ["", "## Withheld", "",
               "Held back by status — unfinished, or finished but unratified.", "",
               "| page | status |", "|---|---|"]
    report += [f"| `{rel}` | {st} |" for rel, st in sorted(withheld)] or ["| — | — |"]
    if elsewhere:
        report += ["", "## Another pillar's", "",
                   f"Written for a pillar other than {pillar}, so this box's guides do not read them.", "",
                   "| page | pillars |", "|---|---|"]
        report += [f"| `{rel}` | {', '.join(ps)} |" for rel, ps in sorted(elsewhere)]
    if replaced:
        report += ["", "## Replaced or hidden on this box", "",
                   "A later layer serves another page at this path, or hides it "
                   "(docs/help-layers.md; `help-layers.json` beside the site has the whole record).", ""]
        report += [f"- `{rel}`" for rel in sorted(replaced)]
    if unlabelled:
        report += ["", "## Unlabelled — in no corpus at all", "",
                   "These carry no front matter, so no query can reach them.", ""]
        report += [f"- `{rel}`" for rel in sorted(unlabelled)]
    report += ["", "## Drift index", "",
               "Which corpora go stale when a source path changes "
               "(`tethered_to`, the machine-readable half of the drift rule).", "",
               "| path | corpora |", "|---|---|"]
    report += [f"| `{p}` | {', '.join(sorted(g))} |" for p, g in sorted(tethers.items())]
    (OUT / "README.md").write_text("\n".join(report) + "\n")

    for guide, entries in sorted(corpora.items()):
        print(f"  {guide:22} {len(entries):3} pages")
    print(f"  {'withheld':22} {len(withheld):3} pages")
    if elsewhere:
        print(f"  {'another pillar':22} {len(elsewhere):3} pages (this box is {pillar})")
    if replaced:
        print(f"  {'replaced or hidden':22} {len(replaced):3} pages (a later help layer)")
    if unlabelled:
        print(f"  {'UNLABELLED':22} {len(unlabelled):3} pages -> in no corpus")
        for rel in sorted(unlabelled):
            print(f"      {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
