"""Environment and constants — the settings every other plane reads.

Read once at import, exactly as they were when this lived at the top of
reconcile.py.  Nothing here *uses* a credential; it only names where one
comes from, which is why this is the one plane that everything else may
import.
"""

import os
import re

COURSES_PATH = os.environ.get("REGISTRAR_COURSES", "/app/courses.yaml")
# Nominations live beside the course records: the same state volume, the
# same "gitignored because it names people" reason.
NOMINATIONS_PATH = os.environ.get(
    "REGISTRAR_NOMINATIONS",
    os.path.join(os.path.dirname(COURSES_PATH), "nominations.yaml"))
# Problem reports, same volume and the same reason — the record quotes a
# person and names their course.
REPORTS_PATH = os.environ.get(
    "REGISTRAR_REPORTS",
    os.path.join(os.path.dirname(COURSES_PATH), "reports.yaml"))
# Environment requests from the front office's open door — same volume,
# same reason (they name the person asking).
REQUESTS_PATH = os.environ.get(
    "REGISTRAR_REQUESTS",
    os.path.join(os.path.dirname(COURSES_PATH), "requests.yaml"))
# The boundary question the request desk asks before filing.  Deployment
# config: front-door.md if the operator wrote one, else the shipped example
# (both sit on the state volume, which is ./registrar on the host).
FRONT_DOOR_PATHS = [
    os.path.join(os.path.dirname(COURSES_PATH), "front-door.md"),
    os.path.join(os.path.dirname(COURSES_PATH), "front-door.example.md"),
]

# Notifications (planes/notify.py).  All optional: with nothing set, mail is
# appended to the outbox file on the state volume and the desk is "emailed"
# there too — nothing is lost, and nothing leaves the box.
#   SMTP_TLS: none (plain, e.g. a campus relay that trusts the box's IP),
#   starttls, or ssl (implicit TLS, usually port 465).  Defaults to starttls
#   when a user is set, none otherwise.
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "") or 25)
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_TLS = (os.environ.get("SMTP_TLS", "").strip().lower()
            or ("starttls" if SMTP_USER else "none"))
# Owner exports (registrar-spec.md, "Your own data"): zips of one person's
# conversations and agents, on the state volume, gone after EXPORT_TTL_HOURS.
# Gitignored and 0600 — each file is somebody's whole semester of chat.
EXPORTS_PATH = os.environ.get(
    "REGISTRAR_EXPORTS",
    os.path.join(os.path.dirname(COURSES_PATH), "exports"))
EXPORT_TTL_HOURS = 24
OUTBOX_PATH = os.environ.get(
    "REGISTRAR_OUTBOX",
    os.path.join(os.path.dirname(COURSES_PATH), "outbox.log"))
# teams (a Workflows "when a webhook request is received" URL) or text
# (anything that takes {"text": ...} — Slack, Mattermost).  The URL is a
# credential: anyone holding it can post to the channel.
NOTIFY_WEBHOOK_URL = os.environ.get("NOTIFY_WEBHOOK_URL", "").strip()
NOTIFY_WEBHOOK_FORMAT = (os.environ.get("NOTIFY_WEBHOOK_FORMAT", "").strip().lower()
                         or "teams")

KC_URL = os.environ.get("KC_URL", "http://keycloak:8080")
KC_REALM = os.environ.get("KC_REALM", "classroom")
KC_ADMIN = os.environ.get("KC_ADMIN", "admin")
KC_ADMIN_PASSWORD = os.environ.get("KC_ADMIN_PASSWORD", "")

LITELLM_URL = os.environ.get("LITELLM_URL", "http://litellm:4000")
LITELLM_MASTER_KEY = os.environ.get("LITELLM_MASTER_KEY", "")

# The chat databases — one Mongo, one database per instance.  No credential
# (unauthenticated on the compose network, reachable by nothing else); the
# census plane reads it and reads only the envelope.  See planes/chatdb.py.
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongodb:27017")

BAO_ADDR = os.environ.get("BAO_ADDR", "http://openbao:8200")
BAO_ROLE_ID = os.environ.get("BAO_REGISTRAR_ROLE_ID", "")
BAO_SECRET_ID = os.environ.get("BAO_REGISTRAR_SECRET_ID", "")
BAO_MOUNT = os.environ.get("BAO_MOUNT", "almanac")

ALMANAC_DOMAIN = os.environ.get("ALMANAC_DOMAIN", "localhost")
# The platform's name as its readers know it (docs/customizing.md).  Tool
# replies, mail and export files say this, never the project's own name —
# docs-corpus fails on a hard-coded one in any string a reader can see.
PLATFORM = (os.environ.get("PLATFORM_NAME") or os.environ.get("DOCS_PRODUCT_NAME")
            or "aLLManac").strip()
# Who notification mail is from.  A campus relay that trusts the box's IP
# usually still wants a From in a domain it recognises — set it if so.
SMTP_FROM = (os.environ.get("SMTP_FROM", "").strip()
             or f"{PLATFORM} <noreply@{ALMANAC_DOMAIN}>")
# The flagship's hostname — the front door every notification links to,
# and what validate_courses checks to refuse minting courses at
# <slug>.localhost on a box that clearly isn't one.
CHAT_HOST = os.environ.get("CHAT_HOST", "chat.localhost")
# The gateway's public name — what a student points a harness at.  my_key
# says it, so nobody has to find it on a page.
GATEWAY_HOST = os.environ.get("GATEWAY_HOST", "").strip()
# Evaluation identities (scripts/run_evals.py) live on the reserved .invalid
# TLD, which no IdP can assert.  The tool plane rehearses their writes, the
# fixture resets their tickets, and notifications never go to them.
REHEARSAL_DOMAIN = "@almanac.invalid"

DEFAULT_FUSE = float(os.environ.get("REGISTRAR_DEFAULT_FUSE", "20"))
MAX_FUSE = float(os.environ.get("REGISTRAR_MAX_FUSE", "25"))
# Below this a key can't fund a short working session, so minting one just
# produces a credential that looks broken.  PLACEHOLDER — nobody has measured
# what a real half-hour opencode session costs against our packs; measure it
# and set this from the ledger rather than from taste.
MIN_FUSE = float(os.environ.get("REGISTRAR_MIN_FUSE", "1"))
DEFAULT_COURSE_BUDGET = float(os.environ.get("REGISTRAR_DEFAULT_COURSE_BUDGET", "1000"))

# Days between course-close (team blocked, instance still up) and the first
# day course-archive runs without --force: the students' window to export
# their own conversations.  Ruled 2026-09-24 (registrar-spec.md, "The term").
EXPORT_WINDOW_DAYS = int(os.environ.get("REGISTRAR_EXPORT_DAYS", "14"))

# The context window rendered into every course instance.  Without it
# LibreChat falls back to its own default for a model it does not recognise
# — measured at ~28k against a model that actually serves 922k
# (docs/admin-guide.md) — an undocumented number, nobody's choice, free to
# move on a version bump.  Same shape as a floating image tag.
#
# 128k is the operator's number (@xram, 2026-09-21), and it is a CAP rather
# than a capability claim: it bounds what a single conversation can spend on
# a metered model, well under what the large hosted models serve.
#
# Deliberately NOT a model -> window table.  `almanac-chat` is an ALIAS
# resolved per deployment (`litellm/config.yaml` maps it to
# os.environ/INFERENCE_MODEL), so the registrar cannot know the real window
# from the name, and a table keyed on it would be this service claiming
# knowledge about a model chosen on the far side of INFERENCE_BASE_URL.
# That is the seam the platform is not allowed to cross (design-walls.md,
# "The Almanac consumes inference; it does not manage it").  The operator
# knows what their endpoint serves; a course record can say so.
#
# NOTE THE DIRECTION, because this default is deliberately NOT the cautious
# one.  Too small truncates a conversation sooner — degraded, still working.
#
# Too large is worse than it first looks, and NOT reliably an error.  Some
# backends reject an over-long prompt, which is loud and fine.  **Ollama —
# what INFERENCE_BASE_URL points at by default — silently drops the oldest
# messages and answers anyway** (it keeps the system messages, so the agent
# keeps its instructions and loses the start of the conversation).  When the
# instructions plus one oversized message alone overflow, its default context
# shift cuts tokens from the FRONT, and then the instructions do go — the
# guardrails leaving for that turn, with nothing in any log an operator reads.
# (Corrected 2026-10-03 from Ollama's source — design-walls.md.)  Measured
# on the docker host 2026-09-21: the endpoint serves 32768 while the model itself
# allows 262144, so the ceiling is the SERVER's, not the model's.
# At 128k this default is larger than many self-hosted models serve, so **a
# course whose models resolve to a small local endpoint must set
# `context_tokens:` in its own record** — the err-low rule now lives per
# course rather than in this constant, which is the trade the operator made
# knowingly.  The registrar cannot make it for them: `almanac-chat` is an
# alias and what it resolves to is on the far side of INFERENCE_BASE_URL.
#
# This was 28000 until 2026-09-21, chosen to match LibreChat's own fallback
# so the change was a no-op.  It is no longer a no-op: raising it makes every
# rendered course stale until `just render`, and render-check says so.
DEFAULT_CONTEXT_TOKENS = int(
    os.environ.get("REGISTRAR_DEFAULT_CONTEXT_TOKENS", "128000"))
BASE_MODELS = [
    model.strip()
    for model in (os.environ.get("REGISTRAR_BASE_MODELS")
                  or os.environ.get("CHAT_MODEL", "almanac-chat")).split(",")
    if model.strip()
]

# Agent-builder powers a course's instance gets.  `actions` (arbitrary-URL
# tool calls) is EXCLUDED — it's the one path around the gateway's
# guardrails and metering (docs/registrar-spec.md, "The floor").  This is
# the single source of truth: the render plane imports it from here rather
# than keeping the hand-built copy it used to carry.
DEFAULT_CAPABILITIES = ["file_search", "tools"]

# Errands a course's chat carries (the errands repository, checked out at
# errands/ beside the platform).  xram, 2026-12-11: people get into their
# course, ask a question that needs a tool, and are underwhelmed.  So a course
# gets these three unless its record says otherwise: nothing leaves the
# building for any of them, and each costs only tokens.  A course gets an
# errand only if the box runs it (its errands-<name> profile in
# COMPOSE_PROFILES) and the render can read its prompt sections.
DEFAULT_ERRANDS = ["clock", "compute", "show"]

# What the render knows how to mount in a course: the server's name in the
# chat (after MCP_SERVER_PREFIX), its host, its timeout, and the prompt
# sections it brings.  The errands' own README, "In a course", is the
# contract this follows: no person in a course call (no X-User-Email, no
# door token), network membership per errand.
COURSE_ERRANDS = {
    "clock": {"server": "clock", "host": "errands-clock", "timeout": 15000,
              "title": "Clock", "prompts": ["clock.txt"]},
    "compute": {"server": "python", "host": "errands-compute", "timeout": 90000,
                "title": "Python", "prompts": ["with-python.txt"]},
    "show": {"server": "show", "host": "errands-show", "timeout": 15000,
             "title": "Show", "prompts": ["show.txt"]},
    # Not a default: each picture costs the course money.  `pays`: the mount
    # sends the course's own gateway key and the person, so the picture bills
    # the course's pool and the person, as its chat does (xram, 2026-12-11),
    # and the course's team and service key are allowed IMAGES_MODEL.
    "images": {"server": "images", "host": "errands-images", "timeout": 150000,
               "title": "Images", "prompts": ["draw.txt"], "pays": True},
}

# Errands that exist and aren't offered to a course yet, and why.
NOT_YET_ERRANDS = {
    "web": "the open web needs a per-course token and the image wall proven "
           "on the course's host first, and classes get scholarly sources "
           "(sources:) rather than the open web",
    "handoff": "a course has one mode, so there is nothing to hand to",
}

# Where the registrar reads the errands' prompt sections, and which profiles
# the box runs.  The box's site/compose.yml mounts ./errands/prompts here when
# it includes the errands; COMPOSE_PROFILES reaches the registrar unchanged.
ERRANDS_PROMPTS = os.environ.get("ERRANDS_PROMPTS", "/errands-prompts")
BOX_PROFILES = {p.strip() for p in os.environ.get("BOX_PROFILES", "").split(",") if p.strip()}
# The image model the images errand draws with (the errands' own
# ERRANDS_IMAGES_MODEL), which a course carrying `images` is allowed at the
# gateway: on its team and its service key, never on a student's own key.
IMAGES_MODEL = os.environ.get("ERRANDS_IMAGES_MODEL", "").strip() or "MAI-Image-2.7-Flash"
# The clock's "where the institution is", filled into its prompt section.
INSTITUTION_NAME = os.environ.get("INSTITUTION_NAME", "").strip() or "the institution"

def errands_on_box(listed) -> tuple[list[str], dict[str, str]]:
    """(the errands a course with this list actually gets, {name: why not}
    for each one it listed and doesn't get).  Order follows COURSE_ERRANDS,
    so a record's order never changes the render."""
    want = [str(x).strip().lower() for x in (listed or []) if str(x).strip()]
    skipped = {}
    for x in want:
        if x in NOT_YET_ERRANDS:
            skipped[x] = f"isn't offered to courses yet: {NOT_YET_ERRANDS[x]}"
        elif x not in COURSE_ERRANDS:
            skipped[x] = f"isn't an errand.  Known: {', '.join(COURSE_ERRANDS)}"
        elif f"errands-{x}" not in BOX_PROFILES:
            skipped[x] = f"isn't run on this box (errands-{x} isn't in COMPOSE_PROFILES)"
        elif not all(os.path.isfile(os.path.join(ERRANDS_PROMPTS, f))
                     for f in COURSE_ERRANDS[x]["prompts"] + _ALSO_READS.get(x, [])):
            skipped[x] = (f"can't be mounted: the registrar can't read its prompt sections at {ERRANDS_PROMPTS} "
                          "(the box's site/compose.yml mounts ./errands/prompts there)")
    return [x for x in COURSE_ERRANDS if x in want and x not in skipped], skipped


# A section that pulls another in by placeholder: with-python.txt says
# [RUN_PYTHON] where run-python.txt goes.
_ALSO_READS = {"compute": ["run-python.txt"]}


# Names the pin accepts that the render withholds from every course, whatever
# the course record says.  `artifacts` draws in a frame from LibreChat's
# Sandpack bundler, which defaults to codesandbox.io: an artifact can load
# anything from anywhere past the edge's image wall, and every one opened
# tells codesandbox.io.  Ruled 2026-12-10: our own bundler or no artifacts.
# It comes back when one is hosted and the render points the chats at it
# (design-walls.md, "Artifacts draw from codesandbox.io").
WITHHELD_CAPABILITIES = {
    "artifacts": "an artifact draws in a frame from codesandbox.io, and we "
                 "use no outside host for it; it comes back with our own bundler",
}

# What LibreChat accepts in `endpoints.agents.capabilities` on our pin.  This
# is NOT a whitelist we enforce — the legal set is LibreChat's and moves per
# version, so a registrar that blocked unknown names would be the thing
# stopping an operator from using a capability their image already supports.
# It exists so `course_admin validate` can SAY "file_serach isn't a thing."
# A typo fails closed (the capability simply doesn't appear), which is safe
# and completely silent — silence is the bug this list fixes, not
# permissiveness.  Bump it when the LIBRECHAT_IMAGE pin moves: the names are
# the `AgentCapabilities` enum in the image's
# packages/data-provider/dist/types/config.d.ts.  Read 2026-11-28, the same
# twenty in 0.8.8 and 0.8.9 (the list here had stopped at ten before 0.8.8).
KNOWN_CAPABILITIES = [
    "file_search", "tools", "artifacts", "actions", "ocr",
    "execute_code", "web_search", "memory", "context", "chain",
    "hide_sequential_outputs", "programmatic_tools", "end_after_tools",
    "deferred_tools", "stateful_code_sessions", "subagents", "skills",
    "ask_user_question", "run_in_background", "tool_intents",
]

# Names the pin still accepts and has retired.  Validate says so, as a
# warning: the name isn't a typo, but granting it grants nothing new.
RETIRED_CAPABILITIES = {
    "chain": "0.8.9 keeps it only for old configs (\"Chain authoring is "
             "retired\"), so no one can build a new agent chain with it",
}

# The sources service's connectors (sources/connectors.py build()), the only
# names a course's `sources:` may list.  A shelf name the service doesn't have
# is an error at validate, not a silent nothing in the chat.  Change it with
# the connectors.
KNOWN_SOURCES = ("openalex", "crossref", "europepmc", "eric", "wikipedia", "arxiv")

# Course slugs become hostnames (`<slug>.<domain>`), container names, and the
# Keycloak clientId.  The hostname is the strictest of the three, so it sets
# the rule — catching this at validate time beats catching it halfway through
# a provisioning run that already minted a key.
SLUG_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
# Who a course's spend is billed to — OpenChargeback's tag vocabulary
# (TAG-SPECIFICATION.md in that repo; pi_email and fund_org are its required
# pair).  A course record may carry any of these under `billing:`; the FOCUS
# export (planes/billing) writes them into every row's Tags.
BILLING_KEYS = ("pi_email", "fund_org", "project_id", "cost_center",
                "account_code", "end_date", "reconciliation_end")
EMAILISH_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
