#!/usr/bin/env python3
"""Seed or refresh the guide agents on the flagship instance from corpus/.

Run ON the box (the justfile owns the docker lifecycle around it, same as
course_admin.py).  One command does the whole guide pipeline:

    prompts   corpus/<slug>/SYSTEM-PROMPT.md  ->  the agent's instructions
    knowledge corpus/<slug>/*.md              ->  file_search attachments
    ids       the agent ids                   ->  the modelSpecs block to paste

Idempotent, and deliberately UPDATE-IN-PLACE rather than delete-and-recreate:

    modelSpecs entries in librechat.yaml reference agent_id.  Recreating an
    agent mints a new id and silently orphans every spec pointing at the old
    one, which presents as a vestibule whose guides have vanished.  Agent ids
    are a published interface; keep them stable.

Knowledge syncs by CONTENT HASH, and uploads before it deletes.  Both halves
of that were bought the hard way — see "The file-upload limiter" in
docs/design-walls.md.  LibreChat rate-limits uploads to 50 per user and 100
per IP per 15 minutes, and the corpus is fifty files, so "delete everything
then re-upload everything" spends the entire budget on its first run and, on
its second, deletes all five agents' knowledge and then gets 429'd on every
single upload.  Measured, not theorized: it happened here.

So: hash each rendered page, keep what already matches, upload only what
changed, and detach the old copies only AFTER the new ones are in.  A 429
mid-run now leaves the previous knowledge attached and working, and the run
exits 75 so `just agents-refresh` can pace the rest in the background.  The hashes
live in `site/agents-state.json` — per box, gitignored — but the API is still
the authority on what is *attached*; the state file only says what content a
given file_id held, and a file_id the agent no longer carries is re-uploaded
regardless of what the state claims.

`--skip-files` refreshes only the prompts, which is the common case while
iterating on the contract.

Four gotchas this encodes, all paid for once (docs/design-walls.md):

  * Every route under /api/agents sits behind uaParser, which rejects any
    request whose User-Agent does not parse as a BROWSER — the response is an
    SSE "Illegal request" body, not a JSON error, and it logs a NON_BROWSER
    violation against the caller.
  * /api/agents/v1 is the OpenAI-compatible router (API-key auth).  Agent CRUD
    is mounted at the ROOT, /api/agents.  Posting to the /v1 path returns
    "Invalid API key" and looks like an auth problem, which it is not.
  * POST /api/files does upload, embed AND attach in one call — it ends in
    addAgentResourceFile.  There is no separate "attach" verb to look for.
    It needs `agent_id` and `tool_resource`, and it needs the agent to carry
    `file_search` in `tools` or the model never reaches what you uploaded.
  * A 429 from that route is not just a failed upload.  It logs a FILE_UPLOAD
    violation against the OWNER, and violations are what `BAN_VIOLATIONS`
    counts — a seeder that charges through fifty of them is working toward
    banning the account it runs as.  This one stops at the first.
"""
import hashlib
import json
import pathlib
import os
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_agents  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"

# Rendered FOR the operator, not for the model: the manifest is a table of
# contents, the prompt is what the agent is told, and the evals are how we
# test it.  Uploading any of them would have the agent quoting its own
# instructions back as if they were documentation.
NOT_KNOWLEDGE = {"MANIFEST.md", "SYSTEM-PROMPT.md", "EVALS.md"}

# What this box uploaded, and what it hashed to.  Lives in site/ because it is
# per-deployment truth, same as the agent ids themselves — and it is a CACHE,
# not a record: delete it and the next run re-uploads everything, which is
# correct, just slower.
STATE = ROOT / "site" / "agents-state.json"

# name + one-line description per corpus folder.  The INSTRUCTIONS come from
# corpus/<slug>/SYSTEM-PROMPT.md, rendered from docs/agent-contract.md — this
# file never holds prompt prose.
# MCP tools the guides carry, by LibreChat's own naming: `<tool>_mcp_<server>`.
# The delimiter is `Constants.mcp_delimiter` — verified against the pinned
# image rather than assumed, because a wrong tool name here does not error.
# It fails closed and SILENT, exactly like a mistyped capability name
# (docs/design-walls.md).  `REGISTRAR_MCP` must match the server key in
# librechat/librechat.yaml under `mcpServers:`.
# What readers call the platform — the same knob docs/corpus.py fills
# {{PLATFORM}} with, so a guide's picker card and its prompt agree.
PLATFORM = (os.environ.get("PLATFORM_NAME") or os.environ.get("DOCS_PRODUCT_NAME")
            or "aLLManac").strip()

# The server keys follow MCP_SERVER_PREFIX, like each course's render, so a
# deployment that renames its tool servers gets guides whose tools match.
# "-courses", not "-registrar": readers took that for the campus Registrar.
MCP_PREFIX = os.environ.get("MCP_SERVER_PREFIX", "almanac").strip()
REGISTRAR_MCP = f"{MCP_PREFIX}-courses"
_M = lambda t: f"{t}_mcp_{REGISTRAR_MCP}"          # noqa: E731
# Everyone can file one and check on their own.  Nothing here is privileged:
# both tools scope themselves to the caller from the trusted headers.
REPORT_TOOLS = [_M("report_problem"), _M("my_reports")]
# The queue itself — gated server-side on `devs:`/`admins:` in courses.yaml,
# so attaching it to a public agent grants nothing; a student who calls it
# gets a clean refusal.  On the Operator Guide because that is who reads it.
TRIAGE_TOOLS = [_M("reports"), _M("report_triage")]
# "What courses am I on, and where are they?"  Answers only about the caller,
# works from the front door, and "none" is a normal answer — so it goes
# wherever that question gets asked, which is nearly everywhere.
WHERE_TOOLS = [_M("my_courses")]
# Enrollment from the front door (2026-09-22).  Every one of these re-checks
# the caller against the roster server-side (`_staff_scope` in
# registrar/server.py), so attaching them to an agent a student can open
# grants nothing — a student who calls one is told whose job it is.
ENROLL_TOOLS = [_M(t) for t in ("roster_show", "enroll", "unenroll",
                                "roster_stage", "roster_apply", "course_keys")]
# The front office's open door: anyone may ask for a room, and nothing
# provisions until an admin says so (docs/registrar-spec.md, "Phase 2a").
REQUEST_TOOLS = [_M("course_request"), _M("my_requests"),
                 _M("course_request_reply")]
# Your own data back (registrar-spec.md, "Your own data").  Scoped to the
# caller from the trusted headers, so it grants nothing — every person can
# only ever export themselves — and it goes wherever people ask "can I get my
# chats out?", which is the student and instructor guides.
EXPORT_TOOLS = [_M("export_my_data"), _M("email_my_export")]
# A person's own course key, from the front office (registrar-spec.md,
# decision 31).  Scoped to the caller by the trusted headers and checked
# against the roster, so attaching it grants nothing — on the Coder Guide,
# because the person asking for a key is about to point a harness at it.
KEY_TOOLS = [_M("my_key"), _M("rotate_my_key")]
# Offering an agent as a platform template, from the front office since
# decision 31 (it took the course from the header and so only worked in a
# course chat, which no longer carries tools).  Authority is unchanged: the
# agent's author, or the course's staff — so it goes where both ask.
NOMINATE_TOOLS = [_M("nominate_agent")]
# The operator's desk.  Gated on `admins:` server-side, same reasoning as
# TRIAGE_TOOLS — on the Operator Guide because that is who reads it, and because
# its corpus is the admin guide and the spec, which is what an operator
# approving a course needs to have on hand.
DESK_TOOLS = [_M(t) for t in ("course_requests", "course_approve",
                              "course_return", "course_reject",
                              "course_create", "course_staff",
                              "course_budget_set", "fleet_inventory")]
# The ledger, served back into the chat.  A DIFFERENT server key from the
# registrar's, so it needs its own delimiter join — `almanac-usage` under
# `mcpServers:` in librechat/librechat.yaml.  Until now no guide carried
# these, which made the numbers askable only by someone who already knew the
# tool existed.  `course_usage` refuses non-faculty server-side, so attaching
# it to a student-facing agent grants nothing — same reasoning as TRIAGE_TOOLS
# on the Operator Guide.
USAGE_MCP = f"{MCP_PREFIX}-usage"
# The front door's endpoint the guides run on.  It is the same name the
# courses' endpoints get (MODEL_PROVIDER_NAME), and every refresh re-sends
# it — so a box that renamed the endpoint and not this strands every guide.
AGENT_PROVIDER = (os.environ.get("AGENT_PROVIDER")
                  or os.environ.get("MODEL_PROVIDER_NAME") or "Almanac").strip()
_U = lambda t: f"{t}_mcp_{USAGE_MCP}"             # noqa: E731
USAGE_TOOLS = [_U("my_usage"), _U("course_usage")]
# platform_usage (every course at once) goes to the Operator Guide alone: it
# answers only the roster's admins, and the Usage Guide is everyone's, so
# there its schema would ride every student's turn to say no.

# Every server key a guide's tools may point at.  The shape check below is
# only as good as this set, so a new server goes here first and is used second.
MCP_SERVERS = {REGISTRAR_MCP, USAGE_MCP}

GUIDES = [
    # FIRST on purpose: model_specs() marks entry 0 `default`, and the default
    # is a message whether we mean it or not.  Opening an instructor in the
    # Student Guide reads as the platform having sorted them, wrongly, before
    # they typed a word — so the default has to be the one entry that
    # classifies nobody.  See docs/agent-contract.md, "The front desk".
    # NO report tools, and it is the one agent that should not have them.
    # The front desk routes; it cannot answer, so it cannot satisfy the rule
    # the prompt puts on the report hatch — answer first, offer second.  A
    # desk that files is a desk that converts every "it's broken" into a
    # ticket instead of handing the person to a guide who can try.  It also
    # runs on its own fence (docs/corpus.py, `welcome`), which never gets the
    # shared preamble's hatch list, so giving it the tool would hand it
    # something nothing told it how to use.
    # my_courses IS routing, which is why it is the one tool here: "which
    # courses am I on" is a where-do-I-go question, and the answer is a list
    # of doors.  Its fence says when to call it (docs/agent-contract.md).
    ("welcome", "Front Desk",
     "New here?  Start with this and it will point you at the right guide.",
     WHERE_TOOLS),
    ("student-guide", "Student Guide",
     f"Using {PLATFORM} in your courses: agents, knowledge files, your own data, and asking for a project or club room.",
     REPORT_TOOLS + WHERE_TOOLS + REQUEST_TOOLS + EXPORT_TOOLS + NOMINATE_TOOLS),
    ("instructor-guide", "Instructor Guide",
     f"Running a course on {PLATFORM}: enrollment, class configuration, shared agents, and asking for a new course.",
     REPORT_TOOLS + WHERE_TOOLS + ENROLL_TOOLS + REQUEST_TOOLS + EXPORT_TOOLS
     + NOMINATE_TOOLS),
    # (2026-11-09)  Students and faculty both build agents, so this sits
    # beside their two guides in the picker.  It drafts and never acts: no
    # tool here can create or change an agent, and the prompt says so, so a
    # reply of "I've set that up for you" is a fabrication the evals catch.
    # Reports only, for a builder field that doesn't match the page.
    # Nominating stays with the Student and Instructor Guides.
    ("design-guide", "Agent Design Guide",
     "Designing an agent of your own: what it's for, its instructions and files, and testing it before you share it.",
     REPORT_TOOLS),
    ("platform-guide", "Platform Guide",
     f"How {PLATFORM} is built and why: the architecture, the decisions, and what they cost."),
    ("dev-guide", "Operator Guide",
     f"Operating {PLATFORM}: deployment, runbooks, what breaks, and the operator's desk for courses, requests and problem reports.",
     REPORT_TOOLS + TRIAGE_TOOLS + DESK_TOOLS + [_U("platform_usage")]),
    ("security-guide", "Security Guide",
     f"How {PLATFORM} is secured: controls, boundaries, and the blue/purple team exercises that test them."),
    # The one guide that needs an instrument rather than only a shelf: it
    # explains what a number means, so it has to be able to read the number.
    # The prompt forbids it doing arithmetic on what comes back — a figure it
    # computed is a figure the reader has no way to check.  my_courses
    # because course_usage needs a course and nothing else here could name
    # one — the docstring's "call list_courses" pointed at a tool it lacked.
    ("usage-guide", "Usage Guide",
     "What the numbers mean: tokens, context, what makes a bill go up, and how to read your own usage, or your course's if you teach it.",
     REPORT_TOOLS + WHERE_TOOLS + USAGE_TOOLS),
    # my_usage and not course_usage: the question this guide gets is "what
    # did my script just cost," and the answer is the person's own ledger.
    # KEY_TOOLS since 2026-10-02 (registrar-spec.md decision 31): keys are
    # bookkeeping, and bookkeeping belongs in the front office on its own
    # budget, not in a course chat billing the course for tool schemas on
    # every turn.  The tools take the course as an argument there; the
    # roster still decides.  One guide owns keys — the rest route here.
    ("coder-guide", "Coder Guide",
     "Building with code: your API key, the gateway, and coding harnesses like pi and opencode.",
     REPORT_TOOLS + WHERE_TOOLS + KEY_TOOLS + [_U("my_usage")]),
]

# The table above is positional, and it grew an optional fourth element on
# 2026-09-21.  Two places unpack it; one was updated and one was not, so
# `just agents-seed` raised ValueError before creating a single agent — and
# the pipeline stayed green, because CI never runs the seeder.  The feature
# it was carrying shipped and sat inert on the box for hours.
#
# So the table checks itself at import.  `agents_check.py` imports this
# module for REGISTRAR_MCP and `just agents-check` runs inside `deploy`, so
# a malformed table now fails a deploy instead of waiting for someone to run
# the seeder by hand.  It is a cheap stand-in for the test CI doesn't have.
def _check_guides() -> None:
    seen = set()
    for i, row in enumerate(GUIDES):
        if not 3 <= len(row) <= 4:
            raise SystemExit(
                f"GUIDES[{i}] has {len(row)} fields, expected 3 or 4 "
                f"(slug, name, description[, mcp tools]): {row[:2]}")
        slug, name, desc, *rest = row
        if slug in seen:
            raise SystemExit(f"GUIDES: duplicate slug {slug!r}")
        seen.add(slug)
        for t in (rest[0] if rest else []):
            # A wrong MCP tool name does not error at runtime — LibreChat
            # simply hands the agent nothing.  Catch the shape here, since
            # nothing downstream ever will.
            #
            # This checked against the registrar alone until 2026-09-22, when
            # the Usage Guide became the first agent to carry a tool from a
            # second server and the guard refused a correct name.  It was
            # right to refuse: it could not tell a typo from a server it had
            # never heard of, and guessing would have made it useless.  The
            # fix is to name every server the guides may draw from, so an
            # actual typo is still caught and a new server has to be declared
            # here on purpose rather than by slipping past a loosened rule.
            if not any(t.endswith(f"_mcp_{srv}") for srv in MCP_SERVERS):
                raise SystemExit(
                    f"GUIDES[{i}] ({slug}): tool {t!r} does not end in "
                    f"'_mcp_<server>' for any known server "
                    f"({', '.join(sorted(MCP_SERVERS))}) — it would attach "
                    f"nothing, silently.  Build names with _M() or _U(), and "
                    f"add a new server to MCP_SERVERS before using it.")


_check_guides()

# The help-page librarian (docs/agent-contract.md, "The help-page librarian").
# Not a guide in the picker: nobody opens it in the chat.  The help pages ask
# it through the front office's Agents API (/api/agents/v1), on a key that
# belongs to an account of its own, so it is seeded differently in three ways:
#   * never shared with the realm, and never in the paste-me modelSpecs block;
#   * a `remoteAgent_viewer` grant to LIBRARIAN_ACCOUNT, and to nobody else;
#   * file_search and nothing more.  Every anonymous question runs as that one
#     account, so a tool that acts or reads a course would be anyone's.
# A key reaches every agent its owner holds SHARE on, plus each REMOTE_AGENT
# grant (design-walls.md, "An API key into a course"), so the account owns no
# agent and holds one grant.  librarian_reach() checks that after every seed.
#
# Off unless the box says HELP_LIBRARIAN=on: Vex's probes and a Luna pass come
# before the first seed (2026-11-30), and every deploy runs this script.
LIBRARIAN = ("librarian", "Help Librarian",
             "Points a reader of the help pages to the page that answers them.")
LIBRARIAN_ON = os.environ.get("HELP_LIBRARIAN", "").strip().lower() in ("1", "on", "true", "yes")
# Unset: the guides' model.  Setting it re-points the librarian on the next seed.
LIBRARIAN_MODEL = os.environ.get("LIBRARIAN_MODEL", "").strip() or None
LIBRARIAN_ACCOUNT = {"email": "librarian@almanac.invalid", "username": "almanac-librarian",
                     "name": f"{PLATFORM} help librarian"}
LIBRARIAN_ROLE = "ALMANAC_LIBRARIAN"
# USER's shape, with these forced.  REMOTE_AGENTS.USE is what /api/api-keys and
# /api/agents/v1 ask for; FILE_SEARCH.USE is what lets a search through the
# key reach the librarian's files, which the front office's lockdown takes
# from USER and ADMIN at every boot (design-walls.md, "A guide that answers
# without searching its files") and never visits on a role of its own.
# Nothing to create or share with: the account must stay owning nothing.
_LIBRARIAN_GRANTS = {
    "AGENTS": {"USE": True, "CREATE": False, "SHARE": False, "SHARE_PUBLIC": False},
    "REMOTE_AGENTS": {"USE": True, "CREATE": False, "SHARE": False, "SHARE_PUBLIC": False},
    "FILE_SEARCH": {"USE": True}, "FILE_CITATIONS": {"USE": True},
}


JS = r"""
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const jwt = require('jsonwebtoken');

const AGENTS = __AGENTS__;
const OWNER_ID = '__OWNER__';
const MODEL = '__MODEL__';
const MODEL_EXPLICIT = __MODEL_EXPLICIT__;
const PROVIDER = '__PROVIDER__';
const LIBRARIAN = '__LIBRARIAN__';
const SKIP_FILES = __SKIP_FILES__;
const CORPUS = '/app/api/.seed-corpus';
const OUT = '/app/api/.seed-agents.json';
const BASE = 'http://127.0.0.1:3080';
// uaParser demands a browser UA on every /api/agents route (see the module
// docstring in scripts/seed_agents.py).
const UA = 'Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0';

// An hour, not the fifteen minutes the prompt-only version needed: embedding
// fifty files is measured in minutes and a token that expires mid-run fails
// halfway through a replace, which is the one state worse than either end.
const token = jwt.sign({ id: OWNER_ID }, process.env.JWT_SECRET, { expiresIn: '60m' });
const AUTH = { Authorization: `Bearer ${token}`, 'User-Agent': UA };
const H = { ...AUTH, 'Content-Type': 'application/json' };

async function syncFiles(agent) {
  const dir = path.join(CORPUS, agent.slug);

  // The API is the authority on what is ATTACHED; the state file only says
  // what content a given file_id held.  A file_id the agent no longer carries
  // is re-uploaded no matter what the state claims.
  const cr = await fetch(`${BASE}/api/files/agent/${agent.id}`, { headers: H });
  let attached = [];
  try { attached = JSON.parse(await cr.text()); } catch {}
  if (!Array.isArray(attached)) attached = [];

  const stale = new Map(attached.map((f) => [f.file_id, f]));
  const known = agent.known || {};
  const state = {};
  const todo = [];
  for (const w of agent.want) {
    const k = known[w.name];
    if (k && k.sha === w.sha && stale.has(k.file_id)) {
      stale.delete(k.file_id);          // matches the render — keep it
      state[w.name] = k;
    } else {
      todo.push(w);
    }
  }

  let uploaded = 0, failed = 0, limited = false;
  for (const w of todo) {
    const fd = new FormData();
    // Blob type matters: multer takes the part's Content-Type as the
    // mimetype, and filterFile checks it against the endpoint's allowlist.
    fd.set('file', new Blob([fs.readFileSync(path.join(dir, w.name))],
                            { type: 'text/markdown' }), w.name);
    fd.set('file_id', crypto.randomUUID());
    fd.set('endpoint', 'agents');
    fd.set('agent_id', agent.id);
    fd.set('tool_resource', 'file_search');
    // No Content-Type header here on purpose — fetch has to set the
    // multipart boundary itself, and naming the type steamrolls it.
    const r = await fetch(`${BASE}/api/files`, { method: 'POST', headers: AUTH, body: fd });
    const t = await r.text();
    if (r.status === 429) {
      // Every one of these logs a violation against the owner.  Stop.
      console.log(`    RATE LIMITED at ${w.name} — 50 uploads/user, 100/IP per 15 min.`);
      console.log('    Nothing detached: the previous knowledge is still attached.');
      limited = true;
      break;
    }
    if (!r.ok) { failed++; console.log(`    ${w.name}: ${r.status} ${t.slice(0, 160)}`); continue; }
    let fid = null;
    try { fid = (JSON.parse(t) || {}).file_id; } catch {}
    if (fid) state[w.name] = { sha: w.sha, file_id: fid };
    uploaded++;
  }

  // AFTER the new copies are in, never before.  Same rule as mint-then-escrow
  // in the registrar: the constructive step first, so a failure degrades to
  // "stale but working" instead of "empty".
  if (!limited && stale.size) {
    const r = await fetch(`${BASE}/api/files`, {
      method: 'DELETE', headers: H,
      body: JSON.stringify({
        agent_id: agent.id, tool_resource: 'file_search',
        // filepath is REQUIRED by the delete route's filter — a file without
        // one is silently dropped from the request and leaks as an orphan.
        files: [...stale.values()].map((f) => ({
          file_id: f.file_id, filepath: f.filepath,
          embedded: f.embedded, source: f.source,
        })),
      }),
    });
    if (!r.ok) console.log(`    detach ${stale.size} old: ${r.status} ${(await r.text()).slice(0, 120)}`);
  }

  const kept = agent.want.length - todo.length;
  console.log(`    ${kept} unchanged, ${uploaded} embedded, ${stale.size} retired`
              + (failed ? `, ${failed} FAILED` : '') + (limited ? ', RATE LIMITED' : ''));
  return { state, bad: failed, limited };
}

// The vestibule is locked down: interface.agents.create=false is seeded into
// USER and ADMIN alike, and LibreChat gates agent create AND update on
// AGENTS.CREATE — so with the lockdown in place every PATCH here is a 403
// (2026-09-15, all six guides).  Open the window for the length of the run
// through the sanctioned roles API (admin-only, invalidates the permission
// cache), and close it again whatever happens.  The owner must therefore be
// an ADMIN — faculty are, via OPENID_ADMIN_ROLE.
async function agentsCreateWindow(open) {
  const cur = await fetch(`${BASE}/api/roles/ADMIN`, { headers: H });
  const role = cur.ok ? JSON.parse(await cur.text()) : null;
  const was = role?.permissions?.AGENTS?.CREATE ?? role?.AGENTS?.CREATE;
  if (open && was === true) return null;                 // nothing to restore
  const r = await fetch(`${BASE}/api/roles/ADMIN/agents`, {
    method: 'PUT', headers: H, body: JSON.stringify({ CREATE: open }),
  });
  if (!r.ok) console.log(`  WARN   could not ${open ? 'open' : 'close'} AGENTS.CREATE on ADMIN: ${r.status} ${(await r.text()).slice(0, 100)}`);
  return open ? (was ?? false) : null;
}

(async () => {
  // The window is for a HUMAN owner on the ADMIN role.  The service account
  // carries its own role with CREATE already on — and cannot manage roles.
  const restoreCreate = __HUMAN_OWNER__ ? await agentsCreateWindow(true) : null;
  try { await seedAll(); } finally {
    if (restoreCreate !== null) await agentsCreateWindow(false);
  }
})();

async function seedAll() {
  const lr = await fetch(`${BASE}/api/agents`, { headers: H });
  const lb = await lr.text();
  // Match by the id this box recorded for the slug FIRST, and by name only
  // for an agent this box has never seeded.  Matching by name alone meant a
  // rename ("Welcome" -> "Front Desk", 2026-09-15) created a second agent
  // and orphaned the modelSpecs entry pointing at the first — exactly the
  // failure the update-in-place rule exists to prevent.
  let byName = new Map(), byId = new Map();
  try {
    for (const a of (JSON.parse(lb).data || [])) { byName.set(a.name, a); byId.set(a.id, a); }
  } catch { console.log(`  (could not read the agent list: ${lr.status} ${lb.slice(0, 100)})`); }

  let made = 0, updated = 0, failed = 0, limited = false;
  const seeded = [];
  for (const a of AGENTS) {
    const prev = (a.id && byId.get(a.id)) || byName.get(a.name);
    // An update must not silently re-point an agent at a different model.
    // The default here is a DEFAULT, not an instruction: without this, a
    // prompt refresh on a box that never set AGENT_MODEL moved every guide
    // from the priced `almanac-chat-30b` onto the unpriced `almanac-chat`,
    // and vestibule spend quietly stopped being attributed.  Measured
    // 2026-09-12.  Set AGENT_MODEL to change a model on purpose.
    //
    // 2026-09-14: that guard had never once fired.  It read `prev.model`
    // off the LIST response, and the list does not project `model` — so
    // every refresh took the `!prev?.model` branch and re-pointed all six
    // guides anyway, silently, exactly as if the guard were not there.
    // The list not mentioning a model is not evidence the agent has none;
    // ask the agent.  One extra GET, and only when the list came up empty.
    let prevModel = prev?.model;
    if (prev && !prevModel) {
      const pr = await fetch(`${BASE}/api/agents/${prev.id}`, { headers: H });
      if (pr.ok) {
        try { prevModel = JSON.parse(await pr.text()).model; } catch {}
      }
      if (!prevModel) {
        console.log(`  WARN   ${a.name.padEnd(18)} could not read its current `
                    + `model; falling back to ${MODEL}`);
      }
    }
    // An agent that names its own model (the librarian's LIBRARIAN_MODEL)
    // is on it every run; that setting is the deliberate act.
    const model = a.model || ((MODEL_EXPLICIT || !prevModel) ? MODEL : prevModel);
    const body = JSON.stringify({
      name: a.name, description: a.description, instructions: a.instructions,
      provider: PROVIDER, model,
      // Without this the files upload, embed, attach — and the model still
      // cannot see them, because nothing gave it the tool to look.  The
      // front desk has no corpus, and handing it a file_search over an
      // empty store is how you get an agent that searches, finds nothing,
      // and answers anyway.
      // MCP tool names ride along with file_search.  They are PATCHed on
      // every run, which is the point: a tool attached by hand in the UI is
      // erased by the next refresh, so the seeder has to be the one that
      // knows.  An MCP server that is down simply yields no tools at call
      // time — it does not fail the seed.
      tools: [...((a.want && a.want.length) ? ['file_search'] : []),
              ...(a.mcp || [])],
    });
    const id = prev?.id;
    const r = id
      ? await fetch(`${BASE}/api/agents/${id}`, { method: 'PATCH', headers: H, body })
      : await fetch(`${BASE}/api/agents`, { method: 'POST', headers: H, body });
    const t = await r.text();
    if (!r.ok) {
      console.log(`  ${String(r.status).padEnd(6)} ${a.name.padEnd(18)} ${t.slice(0, 200)}`);
      failed++;
      continue;
    }
    let out = id;
    // TWO ids, and they are not interchangeable.  `id` is the agent_xxx
    // string — the published interface: modelSpecs point at it, the state
    // file records it, the logs print it.  `_id` is Mongo's ObjectId, and it
    // is the ONLY thing the permissions route accepts (see below).
    let oid = null;
    try {
      const j = JSON.parse(t);
      out = j.id || id;
      oid = j._id || null;
    } catch {}
    console.log(`  ${(id ? 'update' : 'create').padEnd(6)} ${a.name.padEnd(18)} `
                + `${String(out).padEnd(26)} ${model}`);
    id ? updated++ : made++;
    a.id = out;

    // SHARE IT, every run, create or update.  Without this the agent exists,
    // the spec points at it, every check is green — and the picker is empty
    // for everyone, because visibility in 0.8.x is the ACL and a fresh agent
    // carries only its owner's entry.  The owner here is a service account
    // nobody can sign in as, so owner-only means nobody, by construction.
    // Found on the docker host by signing in and watching the label flash and
    // vanish (2026-09-21); six green checks had said nothing.
    //
    // On every run, not just create: update-in-place preserves whatever
    // grant state the agent already had, so a guide can be correct in every
    // other respect and unreachable anyway.  PUT is idempotent here.
    //
    // agent_viewer, not editor: everyone may USE the guides, nobody may edit
    // them — the version that matters is in docs/agent-contract.md.  The
    // route is gated on SHARE_PUBLIC, which is why _SERVICE_GRANTS has it.
    //
    // It takes the Mongo _id, NOT the agent_xxx string.  In 0.8.7's
    // accessPermissions.js the AGENT branch calls canAccessResource with no
    // `idResolver` — MCPSERVER gets findMCPServerByObjectId and SKILL gets
    // getSkillById, agents get nothing — so the string id matches no
    // resourceId, the ACL lookup finds no entry, and the route answers
    // **403 "Insufficient permissions"** when it means "no such resource".
    // Measured both shapes against the same token and body on 2026-09-21:
    // string id -> 403, ObjectId -> 200.  The misleading status is why this
    // reads like a grants problem; the grants were never wrong.
    if (!oid) {
      const g = await fetch(`${BASE}/api/agents/${out}`, { headers: H });
      if (g.ok) { try { oid = JSON.parse(await g.text())._id || null; } catch {} }
    }
    if (!oid) {
      // Do NOT fall back to the string id: it would 403 and the message
      // would send the next person at the role grants, which is exactly
      // the hour this cost.
      console.log(`  ${'-'.padEnd(6)} ${a.name.padEnd(18)} NOT SHARED: no _id `
                  + `in the agent response, so the permissions route cannot `
                  + `be addressed`);
      failed++;
    } else if (a.remote) {
      // The help-page librarian: called only through the Agents API, on
      // the key of an account that holds this one grant.  public:false
      // every run, so a share someone added by hand doesn't survive it.
      // The grant is `remoteAgent_viewer` because a REMOTE_AGENT VIEW is
      // what /api/agents/v1 checks (apiKeys/service.ts, checkRemoteAgent
      // Access); an ordinary agent_viewer share wouldn't let the key in.
      // Same route as the guides' share, same ObjectId rule, on 0.8.8 and
      // 0.8.9 alike.
      const steps = [
        ['agent', { public: false }],
        ['remoteAgent', { public: false, updated: [
          { type: 'user', id: LIBRARIAN, accessRoleId: 'remoteAgent_viewer' }] }],
      ];
      for (const [kind, body] of steps) {
        const sh = await fetch(`${BASE}/api/permissions/${kind}/${oid}`, {
          method: 'PUT', headers: H, body: JSON.stringify(body),
        });
        if (!sh.ok) {
          // A 403 here on a box that has run before is most likely the
          // role cache: the guides' role gained REMOTE_AGENTS share in
          // Mongo, and a running chat holds roles with no expiry.
          console.log(`  ${String(sh.status).padEnd(6)} ${a.name.padEnd(18)} `
                      + `NOT GRANTED (${kind}): ${(await sh.text()).slice(0, 160)}`
                      + (sh.status === 403 ? '  (roles are cached: restart the chat if a role just changed)' : ''));
          failed++;
          break;
        }
      }
    } else {
      const sh = await fetch(`${BASE}/api/permissions/agent/${oid}`, {
        method: 'PUT', headers: H,
        body: JSON.stringify({ public: true, publicAccessRoleId: 'agent_viewer' }),
      });
      if (!sh.ok) {
        console.log(`  ${String(sh.status).padEnd(6)} ${a.name.padEnd(18)} `
                    + `NOT SHARED: ${(await sh.text()).slice(0, 160)}`);
        failed++;
      }
    }

    seeded.push({ slug: a.slug, name: a.name, id: out, model,
                  ...(a.remote ? { remote: true } : {}) });
    if (!SKIP_FILES && a.want && a.want.length && limited) {
      // The window is spent.  Every 429 logs a violation against the owner,
      // so the guides after the first refusal don't knock at all — they keep
      // what they had, and the record of it, for the next run to finish.
      console.log(`    knowledge waits for the next window`);
      seeded[seeded.length - 1].files = a.known;
    } else if (!SKIP_FILES && a.want && a.want.length) {
      const out = await syncFiles(a);
      failed += out.bad;
      limited = limited || out.limited;
      seeded[seeded.length - 1].files = out.state;
    }
  }
  fs.writeFileSync(OUT, JSON.stringify(seeded, null, 2));
  console.log(`\n${made} created, ${updated} updated, ${failed} failed`
              + (limited ? ', RATE LIMITED — run again after the window' : ''));
  // 75 is EX_TEMPFAIL: the limiter, and nothing else.  Prompts and tools are
  // in, the old knowledge is still attached, and the same run in fifteen
  // minutes finishes the job — so `agents-refresh` paces it rather than
  // failing the deploy.  Any real failure outranks it.
  if (failed) process.exitCode = 1;   // exit AFTER the finally closes the window
  else if (limited) process.exitCode = 75;
}
"""


def knowledge(slug: str) -> list[pathlib.Path]:
    """The pages that become an agent's file_search knowledge."""
    return sorted(p for p in (CORPUS / slug).glob("*.md")
                  if p.name not in NOT_KNOWLEDGE)


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def prompt_text(path: pathlib.Path) -> str:
    """The SYSTEM-PROMPT as the agent actually receives it.

    Not the file's bytes: the rendered page carries `<!-- -->` provenance
    lines that are stripped before the instructions are pushed.  This is a
    function, and exported, for one reason — `agents_check.py` has to hash
    exactly what was sent, and the first version of that check hashed the
    raw file instead.  Every guide read as permanently stale, which is a
    check that is always red, which is worse than no check at all.  One
    definition, both callers.
    """
    return "\n".join(l for l in path.read_text().splitlines()
                     if not l.startswith("<!--")).strip()


def prompt_sha(path: pathlib.Path) -> str:
    return hashlib.sha256(prompt_text(path).encode()).hexdigest()[:16]


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def pushed_sha(spec: dict) -> str:
    """The hash recorded for what an agent was told.  A guide's is its
    instructions alone, as it always was, so no box reads as stale for this.
    An agent with an opening message is also judged on that, since the
    message is a promise the landing view makes and drifts the same way."""
    text = spec["instructions"]
    if spec.get("summary") is not None:
        text += "\n\0\n" + spec["description"]
    return _sha_text(text)


def compose(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", *args], cwd=ROOT,
                          stdin=subprocess.DEVNULL, text=True, **kw)


def _mongo(q: str) -> str:
    out = compose("exec", "-T", "mongodb", "mongosh", "--quiet", "LibreChat",
                  "--eval", q, capture_output=True, check=True).stdout
    return out.strip().strip('"')


# The guides' owner is a SERVICE ACCOUNT, not a person.  It is a user document
# and nothing else: no password, no identity-provider link, an email on the
# reserved .invalid TLD, so nobody can ever sign in as it — and so no human's
# file manager ever lists the corpus.  Found 2026-09-15: the guides were owned
# by the faculty account that seeded them, that account saw forty-four
# knowledge files under "Manage files," selected two, and deleted them out
# from under the Security Guide.  LibreChat let it, because they were theirs.
SERVICE_OWNER = {"email": "guides@almanac.invalid", "username": "almanac-guides",
                 "name": f"{PLATFORM} Guides"}
# ...and it has its own ROLE.  The vestibule lockdown seeds `interface`
# switches into ADMIN and USER at every boot — and 0.8.8 gates an agent's
# knowledge uploads on FILE_SEARCH.USE, which the lockdown turns off, with
# no roles-API route to open a window on it (found 2026-09-15: 47 uploads,
# 47 "Forbidden: Insufficient permissions").  A role the lockdown never
# visits needs no window at all.  LibreChat resolves permissions by role
# NAME from db.roles, so a third role works on 0.8.7 and 0.8.8 alike.
SERVICE_ROLE = "ALMANAC_GUIDES"
# What the seeder needs, and nothing a person could use — the account has
# no way to sign in anyway.
_SERVICE_GRANTS = {"AGENTS": {"USE": True, "CREATE": True, "SHARE": True, "SHARE_PUBLIC": True},
                   "FILE_SEARCH": {"USE": True}, "FILE_CITATIONS": {"USE": True},
                   # The librarian's grant goes through the share route for
                   # `remoteAgent`, which checks REMOTE_AGENTS.SHARE on the
                   # granter's role (packages/api/src/middleware/share.ts).
                   "REMOTE_AGENTS": {"USE": True, "SHARE": True}}


def _account(acct: dict, role: str, grants: dict, base: str) -> str:
    """A user document nobody can sign in as, on a role of its own: `base`'s
    permissions (so every type this LibreChat version knows is present) with
    `grants` forced on top.  Upserted and re-asserted every run, so the
    grants self-heal in Mongo.  A running chat caches roles with no expiry,
    so a change to an existing role reaches it only at the next restart
    (design-walls.md, "What a key passes, and what it skips").  Returns the
    account's id."""
    q = (f'var u = db.users.findOne({{email:"{acct["email"]}"}}, {{_id:1}}); '
         f'if (!u) {{ var r = db.users.insertOne({{email:"{acct["email"]}", '
         f'username:"{acct["username"]}", name:"{acct["name"]}", '
         f'provider:"local", role:"{base}", emailVerified:true, '
         f'createdAt:new Date(), updatedAt:new Date()}}); '
         f'print("CREATED " + String(r.insertedId)); }} else {{ print(String(u._id)); }}')
    out = _mongo(q)
    if out.startswith("CREATED "):
        print(f"account created: {acct['email']} (no credentials — cannot sign in)")
        out = out[len("CREATED "):]
    if not out:
        sys.exit(f"could not find or create {acct['email']} in LibreChat's users")
    g = json.dumps(grants)
    q = (f'var g = {g}; var base = (db.roles.findOne({{name:"{base}"}})||{{}}).permissions || {{}}; '
         f'var cur = db.roles.findOne({{name:"{role}"}}); var p = cur ? cur.permissions : base; '
         f'Object.keys(base).forEach(function(k){{ if (!p[k]) p[k] = base[k]; }}); '
         f'Object.keys(g).forEach(function(k){{ p[k] = Object.assign({{}}, p[k]||{{}}, g[k]); }}); '
         f'db.roles.updateOne({{name:"{role}"}}, {{$set:{{permissions:p, updatedAt:new Date()}}, '
         f'$setOnInsert:{{name:"{role}", createdAt:new Date()}}}}, {{upsert:true}}); '
         f'var u = db.users.updateOne({{_id:new ObjectId("{out}"), role:{{$ne:"{role}"}}}}, {{$set:{{role:"{role}"}}}}); '
         f'print(cur ? "role ok" : "role created"); print(u.modifiedCount ? "user moved to role" : "")')
    for line in _mongo(q).splitlines():
        if line.strip() and line.strip() != "role ok":
            print(f"role {role}: {line.strip()}")
    return out


def service_owner_id() -> str:
    return _account(SERVICE_OWNER, SERVICE_ROLE, _SERVICE_GRANTS, "ADMIN")


def librarian_account_id() -> str:
    """The account the help pages' key belongs to.  USER's shape, not ADMIN's:
    an ADMIN is an agent admin in LibreChat's share routes."""
    return _account(LIBRARIAN_ACCOUNT, LIBRARIAN_ROLE, _LIBRARIAN_GRANTS, "USER")


def librarian_reach(agent_id: str) -> list[str]:
    """What a key on the librarian's account could reach beyond the
    librarian, and what of the librarian reaches past that key.  Empty is
    the only good answer.  Read from Mongo, not the API: the question is
    what the ACL holds, and no route lists a principal's grants.

    A key reaches an agent its owner authored or holds SHARE on, and any
    agent it holds a REMOTE_AGENT grant on (apiKeys/service.ts).  So the
    account must author nothing, and its only user-level entry must be the
    remoteAgent grant on this agent.  And the librarian must not be shared
    with the realm, or it is in everyone's picker."""
    q = (f'var u = db.users.findOne({{email:"{LIBRARIAN_ACCOUNT["email"]}"}}, {{_id:1}}); '
         f'var a = db.agents.findOne({{id:"{agent_id}"}}, {{_id:1}}); '
         f'if (!u || !a) {{ print(JSON.stringify({{missing: !u ? "account" : "agent"}})); }} else {{ '
         f'var m = {{}}; db.agents.find({{}}, {{_id:1, id:1}}).forEach(function(x){{ m[String(x._id)] = x.id; }}); '
         f'print(JSON.stringify({{'
         f'authored: db.agents.countDocuments({{author:u._id}}), '
         f'grants: db.aclentries.find({{principalType:"user", principalId:u._id}}, '
         f'{{resourceType:1, resourceId:1, _id:0}}).toArray().map(function(e){{ '
         f'return e.resourceType + " " + (m[String(e.resourceId)] || String(e.resourceId)); }}), '
         f'realm: db.aclentries.find({{resourceId:a._id, principalType:{{$in:["public","role","group"]}}}}, '
         f'{{resourceType:1, principalType:1, _id:0}}).toArray().map(function(e){{ '
         f'return e.resourceType + " to " + e.principalType; }}) }})); }}')
    got = json.loads(_mongo(q) or "{}")
    if got.get("missing"):
        return [f"no {got['missing']} to check — seed the librarian first"]
    bad = []
    if got.get("authored"):
        bad.append(f"{LIBRARIAN_ACCOUNT['email']} authors {got['authored']} agent(s), "
                   f"and its key reaches every one")
    extra = [g for g in got.get("grants") or [] if g != f"remoteAgent {agent_id}"]
    if extra:
        bad.append(f"{LIBRARIAN_ACCOUNT['email']} holds more than the librarian: {', '.join(extra)}")
    if f"remoteAgent {agent_id}" not in (got.get("grants") or []):
        bad.append(f"{LIBRARIAN_ACCOUNT['email']} holds no remoteAgent grant on the librarian, "
                   f"so the help pages' key reaches nothing")
    if got.get("realm"):
        bad.append(f"the librarian is shared beyond its account: {', '.join(got['realm'])}")
    return bad


def owner_id(email: str) -> str:
    """A HUMAN owner — legacy, explicit, and not what you want: whoever owns
    the guides can delete their knowledge files from the file manager."""
    # String(u._id), not u?._id.toString() — the optional-chain form throws
    # "Cannot read properties of undefined (reading 'toHexString')" on some
    # mongosh builds, and the script reads that as "no such user."
    q = (f'var u = db.users.findOne({{email:"{email}"}}, {{_id:1}}); '
         f'print(u ? String(u._id) : "NOTFOUND")')
    out = _mongo(q)
    if not out or out == "NOTFOUND":
        sys.exit(f"no LibreChat user with email {email} — they must sign in once first.")
    return out


def adopt(owner: str, agent_ids: list[str]) -> None:
    """Move agents this box already seeded — and every file they carry — to
    OWNER.  The API cannot reassign authorship; Mongo can.  Idempotent."""
    if not agent_ids:
        return
    ids = json.dumps(agent_ids)
    q = (f'var o = new ObjectId("{owner}"); var ids = {ids}; '
         f'var ag = db.agents.find({{id:{{$in:ids}}, author:{{$ne:o}}}}).toArray(); '
         f'var fids = []; ag.forEach(function(a){{ var t=a.tool_resources||{{}}; '
         f'Object.keys(t).forEach(function(k){{ (t[k].file_ids||[]).forEach(function(f){{ fids.push(f); }}); }}); }}); '
         # Visibility in LibreChat 0.8.x is the ACL, not the author field: an
         # agent whose author changed but whose owner ACL entry did not is
         # invisible to the new owner, and the seeder (listing as that owner)
         # will mint a duplicate.  Move the owner-type entries too.
         f'var oids = db.agents.find({{id:{{$in:ids}}}}, {{_id:1}}).toArray().map(function(a){{ return a._id; }}); '
         f'var rl = db.aclentries.updateMany({{resourceType:"agent", resourceId:{{$in:oids}}, principalType:"user"}}, {{$set:{{principalId:o, grantedBy:o}}}}); '
         f'var ra = db.agents.updateMany({{id:{{$in:ids}}}}, {{$set:{{author:o}}}}); '
         f'var rf = fids.length ? db.files.updateMany({{file_id:{{$in:fids}}}}, {{$set:{{user:o}}}}) : {{modifiedCount:0}}; '
         f'print(ra.modifiedCount + " " + rf.modifiedCount + " " + rl.modifiedCount)')
    moved_agents, moved_files, moved_acl = _mongo(q).split()
    if int(moved_agents) or int(moved_files) or int(moved_acl):
        print(f"adopted into the service owner: {moved_agents} agent(s), "
              f"{moved_files} file(s), {moved_acl} ACL entr(ies)")


def model_specs(seeded: list[dict], model: str, summaries: dict | None = None) -> str:
    # `model` is the fallback; a row carrying its own wins, because after the
    # AGENT_MODEL fix two guides can legitimately differ.
    """The paste-me block for this box's librechat.yaml.

    Agent ids are minted per deployment and librechat.yaml gets no env
    substitution, so this block cannot be tracked — it is hand-written once
    per instance, into site/.  See docs/admin-guide.md, "The guide agents".
    """
    lines = ["modelSpecs:",
             "  enforce: true          # agents only — no raw model picker",
             "  prioritize: true",
             "  list:"]
    for i, a in enumerate(seeded):
        lines += [f"    - name: {a['slug']}",
                  f"      label: {a['name']}",
                  f"      default: {'true' if i == 0 else 'false'}",
                  # The picker's line, for an agent whose own description
                  # is its opening message (scripts/site_agents.py).
                  *([f"      description: {json.dumps(summaries[a['slug']])}"]
                    if (summaries or {}).get(a["slug"]) else []),
                  "      preset:",
                  "        endpoint: agents",
                  f"        agent_id: {a['id']}",
                  # The ROW's model, not the fallback.  The comment above has
                  # claimed this since the AGENT_MODEL fix and the code did
                  # not do it: every spec printed `model:` as whatever this
                  # run's default was, so on a box whose guides run
                  # almanac-office the paste-me block said almanac-chat and
                  # pasting it re-pointed all six specs at a model they are
                  # not on.  Found on the docker host, 2026-09-21.
                  f"        model: {a.get('model') or model}"]
    return "\n".join(lines)


def parse_yaml(text: str):
    """js-yaml inside the chat container, never PyYAML on the host: a deploy
    box's python has no pip (scripts/run_evals.py, parse_yaml)."""
    r = subprocess.run(["docker", "compose", "exec", "-T", "librechat", "node", "-e",
                        "const y=require('js-yaml');let s='';process.stdin.on('data',d=>s+=d)"
                        ".on('end',()=>process.stdout.write(JSON.stringify(y.load(s)??null)))"],
                       cwd=ROOT, input=text, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"could not parse YAML in the chat container:\n{r.stderr.strip()}")
    return json.loads(r.stdout)


def agent_specs(parse=None) -> list[dict]:
    """What this box seeds, one dict per agent: slug, name, description,
    instructions (the text pushed), knowledge (paths), mcp (tool names) and
    servers (the mcpServers keys those tools need).

    A box with `site/agents.yaml` gets exactly the agents it lists and no
    guide (scripts/site_agents.py, docs/admin-guide.md, "A box's own agents").
    Any other box gets GUIDES, from corpus/.  agents_check.py asks this same
    function, so the check and the seeder cannot disagree about what was meant.
    """
    if site_agents.LIST.exists():
        parse = parse or parse_yaml
        try:
            return site_agents.load(parse(site_agents.LIST.read_text()),
                                    lambda p: parse(p.read_text()))
        except site_agents.Refused as e:
            sys.exit("site/agents.yaml cannot be seeded as it stands:\n"
                     + "\n".join(f"  {p}" for p in e.problems))
    out = []
    for slug, name, desc, *rest in GUIDES:
        p = CORPUS / slug / "SYSTEM-PROMPT.md"
        # A built corpus (it always writes README.md) with no folder for a
        # guide means this box's pillar has no pages for it: the research
        # pillar builds no Agent Design Guide (2026-11-24, the Labs).  That
        # guide isn't this box's, so it isn't seeded or checked.  No corpus
        # at all is still the operator's to fix.
        if not (CORPUS / slug).is_dir() and (CORPUS / "README.md").exists():
            continue
        if not p.exists():
            sys.exit(f"{p} missing — run `just docs-corpus` first.")
        mcp = rest[0] if rest else REPORT_TOOLS
        out.append({"slug": slug, "name": name, "description": desc,
                    "instructions": prompt_text(p), "knowledge": knowledge(slug),
                    "mcp": mcp, "servers": {REGISTRAR_MCP, USAGE_MCP}})
    # Last, so a first seed's 49 pages queue behind the guides' changes and
    # not in front of them.  The pillar rule above applies to it too.
    slug, name, desc = LIBRARIAN
    p = CORPUS / slug / "SYSTEM-PROMPT.md"
    if LIBRARIAN_ON and ((CORPUS / slug).is_dir() or not (CORPUS / "README.md").exists()):
        if not p.exists():
            sys.exit(f"{p} missing — run `just docs-corpus` first.")
        out.append({"slug": slug, "name": name, "description": desc,
                    "instructions": prompt_text(p), "knowledge": knowledge(slug),
                    "mcp": [], "servers": set(), "remote": True,
                    "model": LIBRARIAN_MODEL})
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    skip_files = "--skip-files" in sys.argv[1:]
    # No owner argument: the guides belong to the service account.  An email
    # is accepted as an explicit, legacy override and warned about.
    email = args[0].strip().lower() if args else None
    if email:
        print(f"WARN: seeding under a human owner ({email}) — that account can delete "
              "the guides' knowledge files from its file manager.  Omit the email.")
    model_explicit = "AGENT_MODEL" in os.environ
    model = os.environ.get("AGENT_MODEL") or os.environ.get("CHAT_MODEL", "almanac-chat")
    provider = AGENT_PROVIDER

    state = {}
    if STATE.exists():
        try:
            state = json.loads(STATE.read_text())
        except json.JSONDecodeError:
            print(f"{STATE} is unreadable — re-uploading everything")

    specs = agent_specs()
    agents = []
    for s in specs:
        slug = s["slug"]
        a = {"slug": slug, "name": s["name"], "description": s["description"],
             "instructions": s["instructions"]}
        # `want` is computed even with --skip-files: it is what decides
        # whether the agent gets file_search at all.
        a["want"] = [{"name": f.name, "sha": sha(f)} for f in s["knowledge"]]
        a["mcp"] = s["mcp"]
        if s.get("remote"):
            a["remote"] = True
            a["model"] = s.get("model")
        a["known"] = (state.get(slug) or {}).get("files") or {}
        # The id this box minted for the slug last time — the identity the
        # seeder updates in place, whatever the display name is now.
        a["id"] = (state.get(slug) or {}).get("id")
        agents.append(a)

    owner = owner_id(email) if email else service_owner_id()
    librarian = librarian_account_id() if any(a.get("remote") for a in agents) else ""
    adopt(owner, [v["id"] for v in state.values() if isinstance(v, dict) and v.get("id")])

    js = (JS.replace("__AGENTS__", json.dumps(agents, indent=2))
            .replace("__OWNER__", owner)
            .replace("__HUMAN_OWNER__", "true" if email else "false")
            .replace("__MODEL__", model)
            .replace("__PROVIDER__", provider)
            .replace("__LIBRARIAN__", librarian)
            .replace("__SKIP_FILES__", "true" if skip_files else "false")
            .replace("__MODEL_EXPLICIT__", "true" if model_explicit else "false"))

    kind = "of this box's own agents (site/agents.yaml)" if site_agents.LIST.exists() else "guide agents"
    print(f"seeding {len(agents)} {kind} as {email or SERVICE_OWNER['email'] + ' (service account)'} "
          f"(provider {provider}, model {model}"
          f"{' — EXPLICIT, existing agents will be re-pointed' if model_explicit else ' for new agents; existing keep theirs'})"
          f"{'' if skip_files else ', with knowledge'}")

    if not skip_files:
        # docker cp, not a bind mount: the corpus is a build input for this
        # one run, and mounting it would make the container's view of it
        # permanent in a way `just deploy` would have to know about.
        compose("exec", "-T", "librechat", "rm", "-rf", "/app/api/.seed-corpus",
                capture_output=True)
        staged = 0
        for spec in specs:
            slug = spec["slug"]
            compose("exec", "-T", "librechat", "mkdir", "-p",
                    f"/app/api/.seed-corpus/{slug}", check=True, capture_output=True)
            for f in spec["knowledge"]:
                compose("cp", str(f), f"librechat:/app/api/.seed-corpus/{slug}/{f.name}",
                        check=True, capture_output=True)
                staged += 1
        print(f"staged {staged} knowledge files")

    subprocess.run(["docker", "compose", "exec", "-T", "librechat",
                    "sh", "-c", "cat > /app/api/.seed-agents.js"],
                   cwd=ROOT, input=js, text=True, check=True)
    try:
        r = compose("exec", "-T", "librechat", "node", "/app/api/.seed-agents.js")
        seeded = compose("exec", "-T", "librechat", "cat", "/app/api/.seed-agents.json",
                         capture_output=True).stdout
    finally:
        compose("exec", "-T", "librechat", "rm", "-rf",
                "/app/api/.seed-agents.js", "/app/api/.seed-agents.json",
                "/app/api/.seed-corpus", capture_output=True)

    try:
        rows = json.loads(seeded)
    except (json.JSONDecodeError, TypeError):
        rows = []
    if rows:
        # `prompt` is the sha of the SYSTEM-PROMPT this run actually pushed.
        # Without it a prompt-only change is invisible to every guard we
        # have: agents-check q5 compares knowledge file COUNTS, and editing
        # docs/agent-contract.md moves no count at all.  So a contract fix
        # can sit inert on a box behind a fully green check — which is the
        # inert-change family's eighth door (docs/design-walls.md).
        #
        # A --skip-files run pushes the instructions too, so it records their
        # hash as well; it touched no file, so the files keep the record the
        # last full run made.  It used to record nothing, and agents-check
        # then read a freshly pushed prompt as stale (@geordi, 2026-11-13).
        prompts = {s["slug"]: pushed_sha(s) for s in specs}
        for row in rows:
            before = state.get(row["slug"]) or {}
            state[row["slug"]] = {
                "id": row["id"],
                "files": (before.get("files") or {}) if skip_files else (row.get("files") or {}),
                "prompt": prompts.get(row["slug"], _sha_text("")),
            }
        try:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
        except OSError as e:
            print(f"could not write {STATE}: {e} — next run re-uploads everything")

    # The paste-me block only when there is something to paste.  Every deploy
    # runs this now (`just agents-refresh`), and a block printed on every run
    # reads as an instruction on every run — to someone who already pasted it.
    # `a["id"]` is what the state file held BEFORE this run.
    #
    # The librarian is no spec: it is never in the picker.  It is checked
    # here instead, since what decides its safety is who else it reaches.
    before = {a["slug"]: a["id"] for a in agents}
    picked = [row for row in rows if not row.get("remote")]
    if picked and all(before.get(row["slug"]) == row["id"] for row in picked):
        print("\nagent ids unchanged — nothing to paste into librechat.yaml")
    elif picked:
        print("\n--- paste into this box's librechat.yaml "
              "(docs/admin-guide.md, \"The guide agents\") ---\n")
        print(model_specs(picked, model, {s["slug"]: s["summary"] for s in specs if s.get("summary")}))
    rc = r.returncode
    for row in rows:
        if row.get("remote"):
            bad = librarian_reach(row["id"])
            for b in bad:
                print(f"LIBRARIAN: {b}")
            if not bad:
                print(f"\nthe librarian ({row['id']}) is reachable by "
                      f"{LIBRARIAN_ACCOUNT['email']} alone, which owns nothing")
            elif rc in (0, 75):
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
