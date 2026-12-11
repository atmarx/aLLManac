"""The aLLManac registrar — the render plane.

Everything the fleet runs FROM is written here, by code, idempotently:
fleet/fleet.yml (the compose include with one chat+meili+rag+panel set per
course), fleet/<slug>.env (instance secrets — generated once, PRESERVED
forever: regenerating CREDS_KEY orphans every stored credential, ask the
.env.example comment how we know), fleet/conf/<slug>/librechat.yaml (the
instance config with the X-Course literal), fleet/caddy/<slug>.caddy (the
vhosts), fleet/caddy/_panels.caddy (the panels' internal way in), and
usage-mcp/roster.yaml (the render usage-mcp reads — humans edit
courses.yaml, never this file).

No credentials are HELD here — the two that pass through (OIDC client
secret, course service key) arrive as arguments from the reconcile plane
and land only in gitignored files on the fleet volume.  One root secret is
READ here, COURSE_MCP_SECRET, and only to derive each course's two MCP
service tokens (course_mcp_token); the derived tokens are what a course
env holds, never the secret and never the front door's tokens.
"""

import hashlib
import hmac
import json
import os
import re
import secrets as pysecrets
import tempfile

# The one thing render shares with the reconcile planes.  planes.config
# holds no credential and calls nothing — importing it here is a constant
# lookup, not a plane reaching across the seam.
from planes.config import (CHAT_HOST, COURSE_ERRANDS, DEFAULT_CAPABILITIES, DEFAULT_CONTEXT_TOKENS,
                           DEFAULT_ERRANDS, ERRANDS_PROMPTS, INSTITUTION_NAME, PLATFORM,
                           WITHHELD_CAPABILITIES, errands_on_box)

OUT_FLEET = os.environ.get("OUT_FLEET", "/out/fleet")
OUT_USAGE = os.environ.get("OUT_USAGE", "/out/usage-mcp")
OUT_SOURCES = os.environ.get("OUT_SOURCES", "/out/sources")

ALMANAC_DOMAIN = os.environ.get("ALMANAC_DOMAIN", "localhost")
AUTH_HOST = os.environ.get("AUTH_HOST", "auth.localhost")
KC_REALM = os.environ.get("KC_REALM", "classroom")
EDGE_TLS = os.environ.get("EDGE_TLS", "internal")
OPENID_BUTTON_LABEL = os.environ.get("OPENID_BUTTON_LABEL", "Sign in with Campus SSO")
# The root of every course's MCP service tokens (decision 32).  The front
# door's own tokens (REGISTRAR_MCP_TOKEN / USAGE_MCP_TOKEN) are deliberately
# NOT read here any more: they used to be copied into every course env, which
# made one leaked course every course.
COURSE_MCP_SECRET = os.environ.get("COURSE_MCP_SECRET", "")
MODEL_PROVIDER_NAME = os.environ.get("MODEL_PROVIDER_NAME", "Almanac")
MCP_SERVER_PREFIX = os.environ.get("MCP_SERVER_PREFIX", "almanac")


# ---- dry run -------------------------------------------------------------------
# Every write in this plane goes through _atomic_write, so one flag at the
# choke point makes the whole module read-only.  That is what lets
# `course_admin.py render --check` run in the middle of a deploy: a guard that
# can never be the thing that changed the box.
_DRY_RUN = False
_DRIFT: list[tuple[str, str]] = []


def begin_dry_run() -> None:
    """Render into memory and record what would have changed."""
    global _DRY_RUN
    _DRY_RUN = True
    _DRIFT.clear()


def end_dry_run() -> list[tuple[str, str]]:
    """Stop rendering into memory.  Returns [(path, "missing"|"differs")]."""
    global _DRY_RUN
    _DRY_RUN = False
    return list(_DRIFT)


def rendered_credentials(slug: str) -> tuple[str, str]:
    """The OIDC client secret and service key as the LAST render left them.

    A drift check must not call Keycloak or read escrow — both mutate or
    audit — so it sources the two pass-through credentials from the render
    it is checking.  ("", "") means the course has no render yet.
    """
    env = _read_env(f"{OUT_FLEET}/{slug}.env")
    return env.get("OPENID_CLIENT_SECRET", ""), env.get("COURSE_SERVICE_KEY", "")


def _atomic_write(path: str, content: str) -> None:
    if _DRY_RUN:
        try:
            with open(path) as f:
                current = f.read()
        except OSError:
            _DRIFT.append((path, "missing"))
        else:
            if current != content:
                _DRIFT.append((path, "differs"))
        return
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".render.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(content)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_env(path: str) -> dict:
    out: dict = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    out[k.strip()] = v
    except OSError:
        pass
    return out


# ---- per-course MCP service tokens (decision 32) --------------------------------

def course_mcp_token(service: str, slug: str) -> str:
    """The bearer token a course presents to one tool server: hex HMAC-SHA256
    of "<service>|<slug>" under COURSE_MCP_SECRET, service "courses" (the
    registrar), "usage" (usage-mcp) or "sources" (the sources service).  "" when the secret is unset — every
    caller treats that as refusal, never as a fallback to the shared token.

    usage-mcp/server.py and sources/server.py carry their own copies of this
    function (separate images, no shared module).  Change one and you must
    change the others, or every course's tools on that service refuse
    (sources/tests checks its copy against this one).  See
    docs/registrar-spec.md, "Service tokens — one per course"."""
    if not COURSE_MCP_SECRET or service not in ("courses", "usage", "sources") or not slug:
        return ""
    return hmac.new(COURSE_MCP_SECRET.encode(), f"{service}|{slug}".encode(),
                    hashlib.sha256).hexdigest()


# ---- fleet/<slug>.env ----------------------------------------------------------

def render_course_env(slug: str, course: dict, models: list[str],
                      oidc_secret: str, service_key: str) -> None:
    """The instance's whole environment — and NOTHING from the root .env:
    no master key, no front-door service token, no other course's anything.
    Fill-preserving: values that exist are never touched (CREDS_KEY/IV above
    all) — except the two MCP service tokens, which are derived and so
    recomputed on every render.

    Refuses (ValueError) when COURSE_MCP_SECRET is unset: writing an empty
    token would just break the course's tools, and writing the shared one is
    the bug decision 32 exists to remove."""
    if not COURSE_MCP_SECRET:
        raise ValueError(
            f"COURSE_MCP_SECRET is unset, so {slug}'s MCP service tokens can't be "
            "derived and its env was not written.  Run `just secrets` (it "
            "appends the secret to .env), then `just up` so the registrar and "
            "usage-mcp pick it up, then render again.")
    path = f"{OUT_FLEET}/{slug}.env"
    have = _read_env(path)

    def keep(k: str, gen) -> str:
        return have[k] if have.get(k) else gen()

    host = f"{slug}.{ALMANAC_DOMAIN}"
    vals: dict[str, str] = {
        # -- pinned-once secrets (regenerating = orphaned data; never touch) --
        "JWT_SECRET": keep("JWT_SECRET", lambda: pysecrets.token_hex(32)),
        "JWT_REFRESH_SECRET": keep("JWT_REFRESH_SECRET", lambda: pysecrets.token_hex(32)),
        "CREDS_KEY": keep("CREDS_KEY", lambda: pysecrets.token_hex(32)),
        "CREDS_IV": keep("CREDS_IV", lambda: pysecrets.token_hex(16)),
        "MEILI_MASTER_KEY": keep("MEILI_MASTER_KEY", lambda: pysecrets.token_hex(16)),
        # The course's OWN vector store (rag-<slug> + vectordb-<slug>, below in
        # fleet.yml) — POSTGRES_* is what both images read.  Pinned-once like
        # the rest: a regenerated password strands the course's knowledge.
        "POSTGRES_DB": "vectordb",
        "POSTGRES_USER": "rag",
        "POSTGRES_PASSWORD": keep("POSTGRES_PASSWORD", lambda: pysecrets.token_hex(16)),
        "OPENID_SESSION_SECRET": keep("OPENID_SESSION_SECRET", lambda: pysecrets.token_hex(32)),
        "SESSION_SECRET": keep("SESSION_SECRET", lambda: pysecrets.token_hex(32)),
        # -- authoritative from the reconcile plane (rewritten each render) --
        "OPENID_CLIENT_SECRET": oidc_secret,
        "COURSE_SERVICE_KEY": service_key,
        # -- identity: this course's own client, this course's own door --
        "OPENID_ISSUER": f"https://{AUTH_HOST}/realms/{KC_REALM}",
        "OPENID_CLIENT_ID": slug,
        "OPENID_SCOPE": "openid profile email",
        "OPENID_CALLBACK_URL": "/oauth/openid/callback",
        "OPENID_BUTTON_LABEL": OPENID_BUTTON_LABEL,
        "OPENID_ADMIN_ROLE": "admin",
        "OPENID_ADMIN_ROLE_PARAMETER_PATH": f"resource_access.{slug}.roles",
        "OPENID_ADMIN_ROLE_TOKEN_KIND": "access",
        # The door: no `member` client role, no login (see the spec — the
        # roster grants it, un-enrollment revokes it):
        "OPENID_REQUIRED_ROLE": "member",
        "OPENID_REQUIRED_ROLE_PARAMETER_PATH": f"resource_access.{slug}.roles",
        "OPENID_REQUIRED_ROLE_TOKEN_KIND": "access",
        # -- login posture: SSO only, same as the flagship instance --
        "ALLOW_EMAIL_LOGIN": "false",
        "ALLOW_REGISTRATION": "false",
        "ALLOW_SOCIAL_LOGIN": "true",
        # -- no tracing.  0.8.8 traces to Langfuse by default and, with no
        # LANGFUSE_* keys here, to the connection a course ADMIN stores via
        # /api/admin/langfuse: the course's chats, to the instructor's own
        # account (design-walls.md).  The edge refuses that route too. --
        "LANGFUSE_TRACING_ENABLED": "false",
        # -- what the tab and the login page call this place.  Found on the
        # first real end-to-end provision (2026-09-15): without it every
        # course is "LibreChat", and a student with three courses open has
        # three identical tabs. --
        "APP_TITLE": course["name"],
        # -- where this instance lives --
        "DOMAIN_CLIENT": f"https://{host}",
        "DOMAIN_SERVER": f"https://{host}",
        "VITE_API_BASE_URL": f"https://{host}",
        # -- service tokens the instance's librechat.yaml substitutes.
        # THIS course's own, derived per service (decision 32): good at that
        # one service, only with X-Course: <slug>.  Same names the flagship
        # uses, so the template's ${...} lines are the same as its. --
        "USAGE_MCP_TOKEN": course_mcp_token("usage", slug),
        "REGISTRAR_MCP_TOKEN": course_mcp_token("courses", slug),
        # -- the course itself, for anything that wants to say its name --
        "COURSE_SLUG": slug,
        "COURSE_NAME": course["name"],
    }
    if course.get("sources"):
        # Only a course with shelves declares the sources server, so only its
        # env carries the token; every other course renders as it did.
        vals["SOURCES_MCP_TOKEN"] = course_mcp_token("sources", slug)
    if EDGE_TLS == "internal":
        # Node must trust the edge's internal CA for its one-shot OIDC
        # discovery (same mount the flagship instance uses):
        vals["NODE_EXTRA_CA_CERTS"] = "/caddy-data/caddy/pki/authorities/local/root.crt"

    lines = [f"# GENERATED by the registrar for course {slug} — fill-preserving:",
             "# secrets persist across renders; edit courses.yaml, not this file."]
    lines += [f"{k}={v}" for k, v in vals.items()]
    _atomic_write(path, "\n".join(lines) + "\n")


# ---- fleet/<slug>.librechat.yaml ----------------------------------------------

# The sources service, declared only for a course whose record lists shelves
# (`sources:`).  Same proof as the other two (decision 32): this course's own
# token, good only with its own X-Course.  The person rides X-User-Email, for
# whose key a source uses (sources/server.py key_for), never as an argument.
# No customUserVars: a person's own key per course would sit in each course's
# Mongo (2026-11-28, not decided where a person's keys live).
SOURCES_SERVER = """  {prefix}-sources:
    type: streamable-http
    url: http://sources:8080/mcp
    headers:
      Authorization: "Bearer ${{SOURCES_MCP_TOKEN}}"
      X-User-Email: "{{{{LIBRECHAT_USER_EMAIL}}}}"
      X-Course: "{slug}"
"""


def course_errands(course: dict) -> list[str]:
    """The errands this course's chat carries on this box (planes.config)."""
    return errands_on_box(course.get("errands", DEFAULT_ERRANDS))[0]


def errands_prompt(mounted: list[str]) -> str:
    """The course chat's prompt: each mounted errand's sections from the
    errands' own prompts/, filled the way the testbench's render.js fills
    them, with the date last so everything before it caches.  "" with none."""
    if not mounted:
        return ""
    def read(name):
        with open(os.path.join(ERRANDS_PROMPTS, name), encoding="utf-8") as f:
            return f.read().rstrip()
    parts = [read(f) for x in mounted for f in COURSE_ERRANDS[x]["prompts"]]
    text = "\n\n".join(parts)
    fills = {"[RUN_PYTHON]": read("run-python.txt") if "compute" in mounted else "",
             "[INSTITUTION_NAME]": INSTITUTION_NAME,
             # "Image generated with ..." names the platform.
             "[ASSISTANT_NAME]": PLATFORM,
             # A course has no hub of its own to open a program in.
             "[WHERE_THE_PROGRAM_RUNS]": "anywhere Python has matplotlib, numpy, scipy and sympy"}
    for k, v in fills.items():
        text = text.replace(k, v)
    left = sorted(set(re.findall(r"\[[A-Z_]+\]", text)))
    if left:
        raise ValueError(f"the errands' prompt sections still have {', '.join(left)} after "
                         "filling; the errands checkout is newer than this render")
    return text + "\n\nToday's date is {{current_date}}."


# One errand in a course's mcpServers.  No door token, and no X-User-Email
# except where the course pays (the errands README, "In a course"), so a
# hand-added server that types an email gets no further than this one does.
# X-Course proves nothing; it lets compute share its workers among courses.
# chatMenu false: it rides the course spec, and staff can still put it on an
# agent.
ERRAND_SERVER = """  {prefix}-{server}:
    type: streamable-http
    url: http://{host}:8080/mcp
    title: "{title}"
    timeout: {timeout}
    chatMenu: false
    headers:
      X-Course: "{slug}"
{pays}"""

# Where the course pays (images): its own gateway key, so the picture bills
# the course's pool and stops at its budget, with the person as the row's
# `user`, the way its chat is billed.  LibreChat fills ${...} only in the
# servers this file declares, so a hand-added server can't send the key, and
# without it the errand won't draw.
ERRAND_PAYS = """      X-User-Email: "{{{{LIBRECHAT_USER_EMAIL}}}}"
      X-Gateway-Key: "${{COURSE_SERVICE_KEY}}"
"""


def render_course_librechat(slug: str, course: dict, models: list[str]) -> None:
    name = course["name"]
    model_list = ", ".join(f'"{m}"' for m in models)
    # .get, so a record loaded by an older registrar still renders.
    context_tokens = int(course.get("context_tokens") or DEFAULT_CONTEXT_TOKENS)
    # .get with a default (not `or`) — a course record's explicit empty list
    # means "none," and must survive to the render.  The default comes from
    # planes.config, which is the source of truth; this used to be a
    # hand-built copy with a "change both together" comment on it, and the
    # split gave the constant a home neutral enough to just import.
    # Withheld names are dropped here, not only at validate: a course record
    # written before 2026-12-10 carries `artifacts` from the old default, and
    # the record is the operator's to edit, so the render is the floor.
    caps = ", ".join(f'"{c}"' for c in course.get(
        "capabilities", DEFAULT_CAPABILITIES) if c not in WITHHELD_CAPABILITIES)
    # `actions:` is TOP-LEVEL in librechat.yaml, NOT under endpoints.agents —
    # verified against the v0.8.7 pin's own schema, where ToolService reads
    # appConfig.actions.allowedDomains.  Rendered whenever the course declares
    # domains, even if `actions` is currently off: the allowlist is then
    # already in place the moment someone turns the capability on, rather
    # than one forgotten edit behind it.
    domains = course.get("allowed_domains") or []
    # MCP servers staff add in the chat UI may connect only to these.  The
    # platform's own two hosts come first because the list gates the servers
    # declared below too — leave them out and both get 0 tools, silently
    # (measured on 0.8.7, 2026-10-02).  With nothing after them the list is
    # closed: a server at any other host is refused at create (403
    # MCP_DOMAIN_NOT_ALLOWED) and at connect.  The hostnames must match the
    # URLs in mcpServers below.
    # The sources service is declared only for a course with shelves, so its
    # host joins the lists only then.
    shelves = list(course.get("sources") or [])
    # The errands the course chat carries ride the course spec itself, so the
    # tool is there when the question needs it (xram, 2026-12-11).  Their
    # hosts join both lists the way the sources host does.
    errands = course_errands(course)
    errand_hosts = [COURSE_ERRANDS[x]["host"] for x in errands]
    platform_hosts = (["usage-mcp", "registrar"] + (["sources"] if shelves else [])
                      + errand_hosts)
    mcp_domains = "".join(f'    - "{d}"\n' for d in
                          [*platform_hosts, *(course.get("mcp_domains") or [])])
    sources_address = ('    - "sources:8080"\n' if shelves else "") + "".join(
        f'    - "{h}:8080"\n' for h in errand_hosts)
    sources_server = (SOURCES_SERVER.format(prefix=MCP_SERVER_PREFIX, slug=slug) if shelves else "") + "".join(
        ERRAND_SERVER.format(prefix=MCP_SERVER_PREFIX, slug=slug,
                             **{**COURSE_ERRANDS[x], "pays": ERRAND_PAYS.format()
                                if COURSE_ERRANDS[x].get("pays") else ""}) for x in errands)
    spec_tools = ""
    if errands:
        names = ", ".join(f'"{MCP_SERVER_PREFIX}-{COURSE_ERRANDS[x]["server"]}"' for x in errands)
        spec_tools = (f"\n      mcpServers: [{names}]"
                      f"\n      # The errands' own sections (errands/prompts), filled here.")
        spec_prompt = f"\n        promptPrefix: {json.dumps(errands_prompt(errands), ensure_ascii=False)}"
    else:
        spec_prompt = ""
    # A spec's servers reach the turn only if the person holds MCP use and the
    # course has the `tools` capability; without either, LibreChat drops their
    # tools in silence (design-walls.md, "A server a model spec pins").  Only
    # `use` is set: what staff may add stays LibreChat's default, as before.
    mcp_interface = ("  # The course spec's errands need it (render.py, course_errands).\n"
                     "  mcpServers:\n    use: true\n") if errands else ""
    actions_block = ""
    if domains:
        actions_block = ("\n# Where this course's agent Actions may reach — the wall around\n"
                         "# the one path that leaves the gateway (spec: \"The floor\").\n"
                         "actions:\n  allowedDomains:\n"
                         + "".join(f'    - "{d}"\n' for d in domains))
    # `interface.sharedLinks` is deliberately NOT rendered (ruled 2026-10-02):
    # conversation share links stay on by default, and an instructor turns
    # them off in their own course panel (Access → User → Shared links).
    # That choice survives a restart ONLY because nothing here sets the key —
    # updateInterfacePermissions leaves an existing role permission alone
    # unless librechat.yaml names it, and when it does it rewrites both roles
    # on every boot.  Render it and every instructor's choice silently resets.
    content = f"""# GENERATED by the registrar for {slug} — edits will be overwritten.
# This is the per-course variant of librechat/librechat.yaml: same classroom
# posture, plus the X-Course literal that makes the registrar's tools
# zero-argument in this instance.
version: 1.2.8
cache: true

# LibreChat's built-in tools, the Tool Library in the agent builder.  Without
# this list every course gets all of them, and most (Google, Tavily, Wolfram,
# OpenAI and Gemini images, Flux, OpenWeather, Traversaal, Azure AI Search,
# GitHub) call an outside service straight from the chat, on a key the person
# types in or on none: around the gateway's metering and guardrails, the path
# `actions` is kept off for (the spec's "The floor").  An empty list means
# ALL, so the list names one tool that never leaves the box.  The image
# description tool stays regardless; it runs on the course's own model.
# Course MCP servers are a separate list, untouched by this.
includedTools: ["calculator"]

registration:
  socialLogins: ["openid"]

interface:
  agents:
    use: true
    create: true
    share: true
    public: false
  peoplePicker:
    users: true
    groups: true
    roles: false
  marketplace:
    use: true
{mcp_interface}  # EXPLICIT on purpose.  The moment modelSpecs (below) has a list, 0.8.7
  # and rc4 both default these three to FALSE (loadDefaultInterface's
  # hasModelSpecs branch) — and modelSelect false takes the picker away,
  # agents included.  Set, they stay what they were before the spec existed.
  modelSelect: true
  parameters: true
  presets: true
  # A link with ?prompt=...&submit=true sends that message as whoever is
  # signed in, the moment it opens: a link in a mail could run a course's
  # agents and tools on words nobody read.  Off, a link only fills the message
  # box (docs/design-walls.md, "A link that sends a message").
  autoSubmitFromUrl: false
  # Without it, the landing page picks a greeting by the hour and adds the
  # person's full name: "Winding down, Firstname Lastname?" to a student
  # starting the evening's homework.  One plain line, the same at any hour.
  customWelcome: "What are you working on?"
  # The footer's two links, as on the front door: the help site's pages on
  # the chat host (a course host serves no /help/), so absolute.  No
  # modalAcceptance: a click-through is a policy act, the operator's to choose.
  privacyPolicy:
    externalUrl: https://{CHAT_HOST}/help/privacy/
    openNewTab: true
  termsOfService:
    externalUrl: https://{CHAT_HOST}/help/terms/
    openNewTab: true

# A course chat opens on the course model — before this spec it opened on
# "Please select an Agent".  softDefault, not default: a new chat starts here
# unless the person's last one was somewhere else, and then that wins.
#
# The usage and courses servers are NOT on it, deliberately (decision 31,
# 2026-10-02).  A spec's mcpServers ride every turn server-side, and those
# two servers carry 35 tool schemas, ~4k tokens on every coursework request — bookkeeping billed to the
# course, and on a 16-32k local model a real bite of the window.  Keys, usage
# and exports live in the front office, on its budget.  The servers stay
# declared below, so staff can still attach them to an agent on purpose.
# The errands are the exception (2026-12-11): a tool the question needs, not
# bookkeeping, so the ones the course carries ride this spec, with their
# prompt sections as its promptPrefix (course_errands, errands_prompt).
modelSpecs:
  enforce: false
  list:
    - name: "course-chat"
      label: "Course chat"
      description: "The course model.  Your API key, your usage and your exports are at the front office: https://{CHAT_HOST}"
      softDefault: true{spec_tools}
      preset:
        endpoint: "{MODEL_PROVIDER_NAME}"
        model: "{models[0]}"{spec_prompt}

fileConfig:
  # 0.8.9 refuses to delete an embedded (searchable) file without this: the
  # guide refresh can't drop old knowledge, and a person's own delete of an
  # upload fails, which breaks "your delete takes the text at once".  Upstream
  # says to enable it once every replica and rollback target reads retained
  # files; we run one replica, and a box that turns 0.8.9 on doesn't roll back
  # to 0.8.8 (design-walls.md, "A file 0.8.9 won't delete").  0.8.8 ignores it.
  retainedFileCleanup: true
  endpoints:
    default:
      fileLimit: 10
      fileSizeLimit: 25
      totalSizeLimit: 100

mcpSettings:
  allowedAddresses:
    - "usage-mcp:8080"
    - "registrar:8080"
{sources_address}  allowedDomains:
{mcp_domains}{actions_block}
# Identity rides trusted headers; the course rides a rendered literal.
# Neither is ever a tool argument — see docs/registrar-spec.md.
mcpServers:
  {MCP_SERVER_PREFIX}-usage:
    type: streamable-http
    url: http://usage-mcp:8080/mcp
    headers:
      Authorization: "Bearer ${{USAGE_MCP_TOKEN}}"
      X-User-Email: "{{{{LIBRECHAT_USER_EMAIL}}}}"
      X-User-Role: "{{{{LIBRECHAT_USER_ROLE}}}}"
      # Not context here, as it is for -courses: usage-mcp needs it to know
      # which course's token to expect (decision 32).  Without it this
      # course's token is refused.
      X-Course: "{slug}"
  # "-courses", not "-registrar": readers took the old name for the campus
  # Registrar's office (renamed 2026-10-02).  The service is still the
  # registrar container — only the name people see changed.
  {MCP_SERVER_PREFIX}-courses:
    type: streamable-http
    url: http://registrar:8080/mcp
    headers:
      Authorization: "Bearer ${{REGISTRAR_MCP_TOKEN}}"
      X-User-Email: "{{{{LIBRECHAT_USER_EMAIL}}}}"
      X-User-Role: "{{{{LIBRECHAT_USER_ROLE}}}}"
      X-Course: "{slug}"
{sources_server}
endpoints:
  custom:
    - name: "{MODEL_PROVIDER_NAME}"
      # THIS course's team-scoped service key — chat spend drains the same
      # pool as the students' vAPI keys; the master key never enters here:
      apiKey: "${{COURSE_SERVICE_KEY}}"
      baseURL: "http://litellm:4000/v1"
      headers:
        x-litellm-end-user-id: "{{{{LIBRECHAT_USER_EMAIL}}}}"
      models:
        default: [{model_list}]
        fetch: false
      titleConvo: true
      titleModel: "{models[0]}"
      modelDisplayLabel: {json.dumps(name, ensure_ascii=False)}
      # EXPLICIT on purpose.  Omitted, LibreChat falls back to its own
      # default for a model it doesn't recognise — an undocumented number
      # that moves on a version bump.  Per course because the right answer
      # is per model, and `models:` is in the course record.
      maxContextTokens: {context_tokens}

  # `actions` is absent unless the course record opts in (capabilities:) —
  # arbitrary-URL tool calls are the one path around the gateway; see the
  # spec's "The floor" section before enabling:
  agents:
    capabilities: [{caps}]
    # No API key runs this course's agents.  On 0.8.8 and 0.8.9 every ADMIN
    # (each instructor and TA) can mint a key at /api/api-keys that runs
    # their agents, course tools included, as them, from anything that can
    # reach this host, with no sign-in, until they delete it; disabling them
    # in Keycloak doesn't stop it.  Off here, /api/agents/v1/* answers 401
    # whatever a role grants (design-walls.md, "An API key into a course").
    remoteApi:
      auth:
        apiKey:
          enabled: false
"""
    _atomic_write(f"{OUT_FLEET}/conf/{slug}/librechat.yaml", content)


# ---- fleet/caddy/<slug>.caddy --------------------------------------------------

# A course's ADMINs are its instructors and TAs, and on 0.8.7 an ADMIN can
# write config overrides through /api/admin/config — including a base-scope
# `mcpServers` entry, which gets ${ENV} substitution, beside an
# `mcpSettings.allowedDomains` that lets it out.  That mails the course's
# container env to a host of the instructor's choosing (design-walls.md, "A
# server staff add in the chat UI never sees the container's environment").
# Overrides live in the instance's Mongo, so the render can't undo one; the
# edge refuses to let one be written.  Every method but GET/HEAD on that one
# route family, on both ways in: the browser's (the course vhost) and the
# panel's (the internal listener below).  Groups (/api/admin/groups) and role
# permissions (/api/admin/roles) — the two things faculty use the panel for —
# are other routes and pass untouched.
#
# /api/admin/langfuse is the second route family that writes the `configs`
# collection (found reading 0.8.9, present in 0.8.8): PUT /connection stores a
# Langfuse project, and with no LANGFUSE_* keys in the env every trace (each
# prompt and answer in the course) goes to it.  The course env turns tracing
# off; the edge refuses the write as well.
#
# The 403 carries X-Almanac-Wall so `just egress-check` can tell the edge's
# refusal from anything LibreChat would say: a probe that reaches LibreChat
# at all is a failure, whatever LibreChat answers.
ADMIN_CONFIG_WALL = """\
@admin_config_write {
    path /api/admin/config* /api/admin/langfuse*
    not method GET HEAD
}
header @admin_config_write {
    X-Almanac-Wall admin-config
    Content-Type application/json
}
respond @admin_config_write `{"error": "Configuration overrides and tracing connections are turned off for course instances on this platform. Groups and role permissions still work; ask a platform admin for anything else."}` 403"""

# Where each course's panel reaches its own chat API.  The panel calls the
# API server-side (API_SERVER_URL), so pointing it at chat-<slug>:3080
# directly would walk around the wall above.  A plain-HTTP listener on the
# edge that nothing publishes: only containers on the compose network reach
# it, and it answers /<slug>/... for a rendered course and 404 for anything
# else.  No TLS on this hop, so the panel needs no CA — it had none before
# either, on the hop it replaces.
PANEL_API_PORT = 8079


def panel_api_url(slug: str) -> str:
    """The API_SERVER_URL a course's panel is rendered with.  The panel
    builds every call as `${API_SERVER_URL}${path}` (string concatenation,
    src/server/utils/api.ts in the pinned image), so a path prefix
    survives; `edge` is the edge's compose service name."""
    return f"http://edge:{PANEL_API_PORT}/{slug}"


def _indent(block: str, n: int) -> str:
    return "\n".join((" " * n + ln) if ln else ln for ln in block.splitlines())


def render_course_vhost(slug: str) -> None:
    # X-Tenant-Id: stripped for the same reason as the flagship — see the
    # chat block in caddy/Caddyfile.  The admin-config wall: see above.
    # upgrade_page / upgrade_flag are snippets the tracked Caddyfile defines
    # before it imports this file (docs/upgrade-page.md): the passive page on
    # both hosts, the deploy's flag on the chat host only — same split as the
    # flagship.  The flag answers GET/HEAD alone, so it never stands between
    # an admin-config write and the wall's 403.  no_remote_images is the
    # img-src CSP, another snippet there: on the chat host only, since the
    # panel shows no model's text.
    content = f"""# GENERATED by the registrar — {slug}'s rooms behind the one door.
{slug}.{{$ALMANAC_DOMAIN:{ALMANAC_DOMAIN}}} {{
    tls {{$EDGE_TLS:internal}}
    import upgrade_page
    import upgrade_flag
    import no_remote_images
{_indent(ADMIN_CONFIG_WALL, 4)}
    reverse_proxy chat-{slug}:3080 {{
        header_up -X-Tenant-Id
    }}
}}
{slug}-admin.{{$ALMANAC_DOMAIN:{ALMANAC_DOMAIN}}} {{
    tls {{$EDGE_TLS:internal}}
    import upgrade_page
    reverse_proxy panel-{slug}:3000
}}
"""
    _atomic_write(f"{OUT_FLEET}/caddy/{slug}.caddy", content)


def render_panel_api(slugs: list[str]) -> None:
    """fleet/caddy/_panels.caddy — the internal listener every course panel
    reaches its chat through (panel_api_url).  One file for the fleet, like
    _addresses.caddy, because a Caddyfile can't declare the same site
    address twice: each course is a handle_path inside the one block.
    Rendered from the same list fleet.yml is, so a course has a route here
    exactly when it has a panel."""
    parts = ["# GENERATED by the registrar — each course panel's way to its own chat.",
             f"# Plain HTTP on :{PANEL_API_PORT}, which the edge publishes nowhere: only the",
             "# compose network reaches it.  Same admin-config wall as the course",
             "# vhosts (render.py, ADMIN_CONFIG_WALL).  Edit courses.yaml, never this file."]
    if slugs:
        parts.append(f"http://:{PANEL_API_PORT} {{")
        for slug in slugs:
            parts += [f"    handle_path /{slug}/* {{",
                      _indent(ADMIN_CONFIG_WALL, 8),
                      f"        reverse_proxy chat-{slug}:3080 {{",
                      "            header_up -X-Tenant-Id",
                      "        }",
                      "    }"]
        parts += ["    handle {", "        respond 404", "    }", "}"]
    _atomic_write(f"{OUT_FLEET}/caddy/_panels.caddy", "\n".join(parts) + "\n")


# ---- fleet/fleet.yml -----------------------------------------------------------

def live_slugs(courses: dict) -> list[str]:
    """Every course that still renders — all but the archived.  A closed
    course is frozen, not gone: its students are inside their export
    window, so it keeps its instance and its vhost until course-archive.
    Every loop that renders courses goes through here, or `just render`
    quietly brings an archived course back online."""
    return sorted(s for s, c in courses["courses"].items() if not c.get("archived"))


def remove_course_vhost(slug: str) -> None:
    """course-archive's half of the edge: the course's vhost file goes, and
    its hostname falls through to the no-course page at the next reload.
    Only the vhost — fleet/<slug>.env holds the CREDS pair that decrypts the
    course's database, and archiving is not deleting."""
    try:
        os.remove(f"{OUT_FLEET}/caddy/{slug}.caddy")
    except FileNotFoundError:
        pass


def render_addresses(courses: dict) -> None:
    """fleet/caddy/_addresses.caddy — each stable `address:` as a redirect
    to the term that claims it today (planes.courses.address_map decides).

    302, never 301: a browser caches a 301 indefinitely, and this target
    moves every term — a student who visited last fall would be sent to
    last fall's course by their own browser, with nothing on our side to
    correct it.  The panel address rides along, so `engr301-admin.` is the
    instructor's stable bookmark the way `engr301.` is the class's."""
    from planes.courses import address_map  # data helper, no credentials
    dom = f"{{$ALMANAC_DOMAIN:{ALMANAC_DOMAIN}}}"
    parts = ["# GENERATED by the registrar — stable course addresses.",
             "# Each `address:` in courses.yaml redirects (302) to the term that",
             "# claims it.  Edit courses.yaml, never this file."]
    for addr, slug in address_map(courses).items():
        for suffix in ("", "-admin"):
            parts.append(f"""
{addr}{suffix}.{dom} {{
    tls {{$EDGE_TLS:internal}}
    redir https://{slug}{suffix}.{dom}{{uri}} 302
}}""")
    _atomic_write(f"{OUT_FLEET}/caddy/_addresses.caddy", "\n".join(parts) + "\n")


def render_fleet(courses: dict) -> None:
    """One chat+meili+rag+vectordb+panel set per course that has a rendered env (a
    course record alone isn't enough — `just course` renders the env when
    the client secret and service key exist).  Paths are relative to
    fleet/ (compose include resolves them there)."""
    ready = [s for s in live_slugs(courses)
             if os.path.exists(f"{OUT_FLEET}/{s}.env")]
    # Before fleet.yml, which is what the fleet watcher fires on: a reload
    # triggered by this render must already see the addresses it carries.
    render_addresses(courses)
    render_shelves(courses)
    render_panel_api(ready)
    parts = ["# GENERATED by the registrar — the course fleet.",
             "# One LibreChat+Meili+RAG+pgvector+panel set per course; the shared",
             "# control plane (mongo, litellm, keycloak) lives in the root compose.",
             "# RAG is per course ON PURPOSE: LibreChat signs its RAG calls with",
             "# the same JWT_SECRET it signs sessions with, so a shared rag_api",
             "# means shared sessions — see design-walls.md, 2026-09-18.",
             "# Edit courses.yaml and run `just course` — never this file.",
             "services:"]
    if not ready:
        parts[-1] = "services: {}"
    errand_networks: set[str] = set()
    for slug in ready:
        # A course with shelves reaches the sources service on its internal
        # network (compose.yml).  Naming networks drops the implicit default,
        # so it is listed too.  Without shelves, nothing changes.
        # The same for each errand the course carries (course_errands): it
        # joins that errand's network, and only that one, so a course that
        # doesn't carry an errand can't reach it at all.
        course = courses["courses"][slug]
        joined = (["sources"] if course.get("sources") else []) + [
            COURSE_ERRANDS[x]["host"] for x in course_errands(course)]
        errand_networks.update(n for n in joined if n != "sources")
        networks = (f"    networks: [default, {', '.join(joined)}]\n" if joined else "")
        parts.append(f"""
  chat-{slug}:
    image: ${{LIBRECHAT_IMAGE:-ghcr.io/librechat-ai/librechat:v0.8.8@sha256:5b706bcee1ca154a1e2987303aaeca0eb27f97919cccee4bb604226c2f8abf61}}
    container_name: alm-chat-{slug}
    # Caps as in compose.yml (2026-11-22): about twice what a course peaked at.
    mem_limit: ${{MEM_COURSE_CHAT:-1536m}}
    env_file:
      - {slug}.env
    environment:
      HOST: 0.0.0.0
      MONGO_URI: "mongodb://mongodb:27017/LibreChat_{slug}"
      MEILI_HOST: "http://meili-{slug}:7700"
      SCHEDULES_SINGLE_PROCESS: "true"   # see compose.yml
      # See compose.yml: unset SEARCH means the per-course Meili indexes
      # nothing and search never appears.  Not a knob yet — making it one is a
      # course-record field, which is registrar design and @marco's call.
      SEARCH: "true"
      RAG_API_URL: "http://rag-{slug}:8000"
      CONFIG_PATH: "/app/conf/librechat.yaml"
    volumes:
      # A per-course DIRECTORY, not the single file: this render is an
      # atomic tmp+rename, so a single-file bind would pin the old inode
      # and a re-rendered allowlist would never reach the running
      # instance.  Per-COURSE because fleet/ holds every course's .env —
      # mounting the fleet root here would hand one course the rest of
      # the fleet's secrets.
      - ./conf/{slug}:/app/conf:ro
      - chat-{slug}-images:/app/client/public/images
      # Every non-image upload — agent knowledge files, attachments — lands
      # here, and until 2026-09-25 it was the container's writable layer:
      # gone at every recreate, which every image bump and `just render`
      # is.  The embeddings survived in vectordb-{slug}; the originals did
      # not.  The image ships /app/uploads owned by node, so a fresh named
      # volume inherits the right owner.
      - chat-{slug}-uploads:/app/uploads
      - chat-{slug}-logs:/app/api/logs
      - caddy-data:/caddy-data:ro
{networks}    depends_on:
      mongodb:
        condition: service_healthy
      meili-{slug}:
        condition: service_started
      rag-{slug}:
        condition: service_started
      litellm:
        condition: service_started
      keycloak:
        condition: service_healthy
    restart: unless-stopped

  meili-{slug}:
    image: ${{MEILI_IMAGE:-getmeili/meilisearch:v1.12@sha256:c9fac23131cca4db95173d41cc50fd5639121ee381795528fdd7522d7978a7b8}}
    container_name: alm-meili-{slug}
    mem_limit: ${{MEM_COURSE_MEILI:-2560m}}
    env_file:
      - {slug}.env
    environment:
      MEILI_NO_ANALYTICS: "true"
      # See compose.yml: Meili plans its indexing from the RAM it detects.
      MEILI_MAX_INDEXING_MEMORY: ${{MEILI_COURSE_MAX_INDEXING_MEMORY:-1Gb}}
    volumes:
      - meili-{slug}-data:/meili_data
    restart: unless-stopped

  # The course's own knowledge store.  env_file hands both containers the
  # course's env — the course's secrets, which is the same grant meili-{slug}
  # already has, and nothing of any other course's.  JWT_SECRET is the one
  # that matters: it is this instance's session secret, and rag_api verifies
  # every call against it.
  vectordb-{slug}:
    image: ${{PGVECTOR_IMAGE:-pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f}}
    container_name: alm-vectordb-{slug}
    mem_limit: ${{MEM_COURSE_VECTORDB:-512m}}
    env_file:
      - {slug}.env
    volumes:
      - vector-{slug}-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U rag -d vectordb"]
      interval: 10s
      timeout: 5s
      retries: 10
    restart: unless-stopped

  rag-{slug}:
    image: ${{RAG_API_IMAGE:-ghcr.io/danny-avila/librechat-rag-api-dev:latest@sha256:13898be3c4ce9ce60d40606c426929d504fef4d89dfddeac966e12fb740cae5c}}
    container_name: alm-rag-{slug}
    mem_limit: ${{MEM_COURSE_RAG:-2g}}
    env_file:
      - {slug}.env
    environment:
      DB_HOST: vectordb-{slug}
      DB_PORT: "5432"
      RAG_PORT: "8000"
      # Same local embeddings as the flagship's rag_api in compose.yml; the
      # model files come from the shared hf-cache volume (`just embed-stage`).
      EMBEDDINGS_PROVIDER: huggingface
      EMBEDDINGS_MODEL: "BAAI/bge-small-en-v1.5"
      # rag_api after 2026-06 stopped building its indexes on boot unless asked.
      # Every course is a fresh vectordb, so without these a new course never
      # gets the file_id index its queries filter on.  IF NOT EXISTS: a no-op
      # on a database that has them, and ignored by older images.
      PGVECTOR_CREATE_LEGACY_INDEXES: "true"
      PGVECTOR_CREATE_CMETADATA_GIN_INDEX: "true"
    volumes:
      - hf-cache:/root/.cache/huggingface
    depends_on:
      vectordb-{slug}:
        condition: service_healthy
    restart: unless-stopped

  panel-{slug}:
    image: ${{ADMIN_PANEL_IMAGE:-registry.librechat.ai/clickhouse/librechat-admin-panel:latest@sha256:9a78851f84f448eab780ac658c4d17db51974c240492affc789a72d61e35f678}}
    container_name: alm-panel-{slug}
    mem_limit: ${{MEM_COURSE_PANEL:-512m}}
    env_file:
      - {slug}.env
    environment:
      PORT: "3000"
      # Through the edge, never straight to chat-{slug}: the edge is where
      # config-override writes are refused (render.py, ADMIN_CONFIG_WALL).
      API_SERVER_URL: "{panel_api_url(slug)}"
      SESSION_COOKIE_SECURE: "${{ADMIN_PANEL_SESSION_COOKIE_SECURE:-true}}"
    depends_on:
      chat-{slug}:
        condition: service_started
    restart: unless-stopped""")
    if ready:
        parts.append("\nvolumes:")
        for slug in ready:
            parts += [f"  chat-{slug}-images:", f"  chat-{slug}-uploads:",
                      f"  chat-{slug}-logs:",
                      f"  meili-{slug}-data:", f"  vector-{slug}-data:"]
    if errand_networks:
        # Declared here as the errands' compose declares them (same name,
        # internal), which is how compose merges one network across files.
        parts.append("\nnetworks:")
        for n in sorted(errand_networks):
            parts += [f"  {n}:", "    internal: true"]
    _atomic_write(f"{OUT_FLEET}/fleet.yml", "\n".join(parts) + "\n")


# ---- sources/shelves.yaml (the render) ----------------------------------------

def render_shelves(courses: dict) -> None:
    """Which sources each course may search.  The sources service reads only
    this, so a shelf can't be granted from the chat or by the model; a course
    missing here, or archived, is refused.  Written on every fleet render,
    with every course, so archiving one reaches the service at once."""
    lines = ["# GENERATED by the registrar from registrar/courses.yaml — edits are overwritten.",
             "# Which sources each course may search.  The sources service re-reads this",
             "# when it changes; a course that isn't here, or is archived, is refused.",
             "courses:"]
    with_shelves = {s: c for s, c in courses["courses"].items() if c.get("sources")}
    if not with_shelves:
        lines[-1] = "courses: {}"
    for slug in sorted(with_shelves):
        c = with_shelves[slug]
        lines.append(f"  {slug}:")
        lines.append(f"    shelves: [{', '.join(c['sources'])}]")
        lines.append(f"    archived: {'true' if c.get('archived') else 'false'}")
    path = f"{OUT_SOURCES}/shelves.yaml"
    # No course has shelves and there's no file yet: nothing to say, so write
    # nothing.  Every box before the first shelf renders exactly as it did,
    # and render-check stays green across the deploy that brings this.
    if not os.path.isdir(OUT_SOURCES) or (not with_shelves and not os.path.exists(path)):
        return
    _atomic_write(path, "\n".join(lines) + "\n")


# ---- usage-mcp/roster.yaml (the render) ---------------------------------------

def render_roster(courses: dict) -> None:
    lines = ["# GENERATED by the registrar — edit registrar/courses.yaml (or the",
             "# course's managed group), never this file.  usage-mcp re-reads it",
             "# live; the registrar rewrites it on every roster change.",
             "courses:"]
    if not courses["courses"]:
        lines[-1] = "courses: {}"
    for slug in sorted(courses["courses"]):
        c = courses["courses"][slug]
        lines.append(f"  {slug}:")
        # json.dumps, NOT repr(): Python and YAML disagree about escaping a
        # single quote.  A name holding both quote kinds reprs to
        # 'Prof\'s "lab"', which PyYAML REFUSES to parse -- and usage-mcp
        # degrades its whole roster to empty on a parse error, so one course
        # name silently takes course-level usage down for every course.  A
        # JSON string is always valid YAML.
        lines.append(f"    name: {json.dumps(c['name'], ensure_ascii=False)}")
        staff = c["instructors"] + c["tas"]
        lines.append("    faculty:" if staff else "    faculty: []")
        lines += [f"      - {e}" for e in staff]
        lines.append("    students:" if c["students"] else "    students: []")
        lines += [f"      - {e}" for e in c["students"]]
        if c["aliases"]:
            lines.append("    aliases:")
            for k, v in c["aliases"].items():
                lines.append(f"      {k}: [{', '.join(v)}]")
        if c.get("archived"):
            # usage-mcp refuses an archived course's service token on this
            # (decision 32): the container is gone, so its token goes too.
            # The course's history stays readable to its staff.
            lines.append(f"    archived: {json.dumps(str(c['archived']))}")
    lines.append("admins:" if courses["admins"] else "admins: []")
    lines += [f"  - {e}" for e in courses["admins"]]
    _atomic_write(f"{OUT_USAGE}/roster.yaml", "\n".join(lines) + "\n")


# ---- fleet/inventory.md + .json — the census, rendered -------------------------
# Two outputs from one report: the page is for a person (it lands in mkdocs
# and the index like everything else); the JSON is for whatever the
# security team already stares at.  Envelope only, same as the source.

def _mb(n: int) -> str:
    return f"{n / 1_048_576:.1f} MB" if n >= 1_048_576 else f"{n / 1024:.0f} KB"


def _overrides_line(ov: list[dict]) -> str:
    """One bullet for a course's saved config overrides — section names and
    principals, never values (chatdb never reads them)."""
    if not ov:
        return "- config overrides: none"
    each = "; ".join(f"`{o['principal']}`{'' if o['active'] else ' (inactive)'}: "
                     + ", ".join(o["sections"] + [f"-{r}" for r in o["removes"]])
                     for o in ov)
    return (f"- **config overrides: {len(ov)}**, still applied — {each}.  The edge refuses "
            "new ones; these predate it (docs/design-walls.md).")


def render_inventory(report: dict) -> None:
    _atomic_write(f"{OUT_FLEET}/inventory.json", json.dumps(report, indent=2) + "\n")
    L = ["# GENERATED by the registrar — the fleet from above.",
         "",
         f"Census taken {report['generated']} for `{report['domain']}`.  Metadata only: "
         "counts, names, sizes, owners, and timestamps.  No message, title, or "
         "instruction is read to make this page — see docs/design-walls.md, "
         "\"The census stops at the envelope\".",
         ""]
    fl = report.get("flagship") or {}
    ft = (fl.get("census") or {}).get("totals") or {}
    L += ["## Instances", "",
          "| instance | answers | users | conversations | agents (shared) | files | data | pool spent / cap | roster |",
          "|---|---|---:|---:|---:|---:|---:|---|---|",
          f"| `{fl.get('host', 'chat')}` (flagship) | {'yes' if fl.get('reachable') else 'NO'} | "
          f"{ft.get('users', 0)} | {ft.get('conversations', 0)} | "
          f"{ft.get('agents', 0)} ({ft.get('agents_shared', 0)}) | "
          f"{ft.get('files', 0)} · {_mb(ft.get('file_bytes', 0))} | {_mb(ft.get('storage_bytes', 0))} | — | — |"]
    for c in report.get("courses", []):
        t = (c.get("census") or {}).get("totals") or {}
        pool = c.get("pool") or {}
        cap = pool.get("max_budget")
        spent = f"${pool.get('spend', 0):.2f} / {'$' + format(cap, '.0f') if cap is not None else 'no cap'}" if pool else "no team"
        r = c["roster"]
        state = "yes" if c.get("reachable") else ("NO" if c.get("rendered") else "not rendered")
        L.append(f"| `{c['host']}` | {state} | {t.get('users', 0)} | {t.get('conversations', 0)} | "
                 f"{t.get('agents', 0)} ({t.get('agents_shared', 0)}) | "
                 f"{t.get('files', 0)} · {_mb(t.get('file_bytes', 0))} | {_mb(t.get('storage_bytes', 0))} | "
                 f"{spent} | {r['students']} students, {r['instructors'] + r['tas']} staff |")
    L.append("")
    if report.get("orphan_databases"):
        L += ["**Databases with no course record:** " +
              ", ".join(f"`{n}`" for n in report["orphan_databases"]) +
              " — a deleted course leaves its data behind; drop it on purpose or restore the record.", ""]
    L += ["## Per course", ""]
    for c in report.get("courses", []):
        door = c.get("door") or {}
        L += [f"### {c['name']} (`{c['slug']}`)", "",
              f"- models: {', '.join(c['models'])}",
              f"- capabilities: {', '.join(c['capabilities']) or 'none'}"
              + (f"; Actions may reach: {', '.join(c['allowed_domains'])}" if c['allowed_domains']
                 else ("; **Actions enabled with no allowlist**" if "actions" in c["capabilities"] else ""))
              + (f"; MCP servers may reach: {', '.join(c['mcp_domains'])}" if c.get("mcp_domains") else ""),
              f"- door (Keycloak): {len(door.get('member', []))} may sign in, "
              f"{len(door.get('admin', []))} admins, {len(door.get('sessions', []))} signed in now"
              if door else ("- door (Keycloak): unreadable" if (c.get("errors") or {}).get("door")
                            else "- door (Keycloak): client not provisioned"),
              f"- pool: {c['pool']['keys']} keys" if c.get("pool") else "- pool: no team",
              _overrides_line((c.get("census") or {}).get("config_overrides") or []),
              ""]
        if c.get("errors"):
            L += ["- **could not read:** " + "; ".join(f"{k} ({v})" for k, v in c["errors"].items()), ""]
        agents = (c.get("census") or {}).get("agents") or []
        shared = [a for a in agents if a["share"] != "private"]
        if shared:
            L += ["| shared agent | owner | scope | tools | files | updated |", "|---|---|---|---|---:|---|"]
            L += [f"| {a['name']} | {a['owner']} | {a['share']} | {', '.join(a['tools']) or '—'} | "
                  f"{a['files']} | {a['updated'] or '—'} |" for a in shared]
            L.append("")
    _atomic_write(f"{OUT_FLEET}/inventory.md", "\n".join(L) + "\n")


# ---- fleet/templates/<id>-<slug>.yaml — a nominated agent, as a file ------------

def template_doc(tpl: dict, provenance: dict) -> dict:
    """An agent's portable shape — one layout for a nomination's template
    and an owner's export, so a file from either reads the same."""
    return {
        "template": {
            "name": tpl["name"], "description": tpl["description"],
            "provider": tpl["provider"], "model": tpl["model"],
            "model_parameters": tpl["model_parameters"],
            "tools": tpl["tools"],
            "knowledge": [{"tool": k["tool"], "filename": k["filename"], "bytes": k["bytes"]}
                          for k in tpl["knowledge"]],
            "instructions": tpl["instructions"],
        },
        "provenance": provenance,
    }


def render_template(rec: dict, tpl: dict) -> str:
    """The portable shape of an agent.  YAML rather than LibreChat's export
    JSON because a person is meant to read and fork it; the knowledge list
    names files without carrying them — the files stay in the course that
    made them, and re-attaching is a deliberate act."""
    import yaml
    slug = "".join(ch if ch.isalnum() else "-" for ch in (tpl.get("name") or "agent").lower()).strip("-")
    path = f"{OUT_FLEET}/templates/{rec['id']}-{slug}.yaml"
    body = template_doc(tpl, {
        "course": rec["course"], "agent_id": rec["agent_id"], "author": tpl["owner"],
        "nominated_by": rec["by"], "nominated_at": rec["at"], "note": rec["note"],
        "actions_on_source": tpl["actions"]})
    head = ("# EXPORTED by the registrar from a nomination — a student's or\n"
            "# instructor's agent, as a file anyone can read, fork, and seed.\n"
            "# Knowledge is listed by name only; attach the files on purpose.\n")
    _atomic_write(path, head + yaml.safe_dump(body, sort_keys=False, allow_unicode=True,
                                              width=1000))
    return path


# ---- the per-course umbrella ---------------------------------------------------

def render_course(courses: dict, slug: str, oidc_secret: str,
                  service_key: str) -> None:
    from planes.courses import course_models  # data helper, no credentials
    course = courses["courses"][slug]
    models = course_models(course, courses)
    render_course_env(slug, course, models, oidc_secret, service_key)
    render_course_librechat(slug, course, models)
    render_course_vhost(slug)
