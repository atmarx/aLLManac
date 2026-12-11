"""The aLLManac usage service.

Spend stats as MCP tools, so "how much have I used?" is a chat question
instead of a second dashboard login.  LibreChat connects here per user and
injects WHO IS ASKING as trusted headers; every tool scopes its answer by
those headers and nothing else.  Identity is never a tool argument — a
prompt can pick the date range, but never whose data comes back.

Trust model, in one breath: this container is reachable only on the compose
network (plus a 127.0.0.1 bind for smoke tests), LibreChat proves itself
with a bearer token — the front door's, or a course's own, good only with
that course's X-Course — and the database role (usage_ro) can read the ledger
but touch nothing.  The LiteLLM master key never enters this process.
"""

import hashlib
import hmac
import json
import os
import re
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import asyncpg
import yaml
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from starlette.requests import Request
from starlette.responses import JSONResponse

# The FRONT DOOR's token — good only on a call with no X-Course header.  A
# course instance presents its own token, derived from COURSE_MCP_SECRET
# (decision 32; see _service_token_or_refuse).
TOKEN = os.environ.get("USAGE_MCP_TOKEN", "")
COURSE_MCP_SECRET = os.environ.get("COURSE_MCP_SECRET", "")
# What readers call this place (PLATFORM_NAME, docs/customizing.md).  A
# string a person can read says this, never the project's name.
PLATFORM = (os.environ.get("PLATFORM_NAME") or os.environ.get("DOCS_PRODUCT_NAME")
            or "aLLManac").strip()
# quote(): `just secrets` generates hex, but .env.example ships
# USAGE_DB_PASSWORD as an operator-editable value, and an @ / : or # in it
# silently builds a DSN pointing somewhere else.
DB_URL = os.environ.get("USAGE_DB_URL") or (
    "postgresql://usage_ro:%s@litellm-db:5432/litellm"
    % quote(os.environ.get("USAGE_DB_PASSWORD", ""), safe="")
)
ROSTER_PATH = os.environ.get("USAGE_ROSTER", "/app/roster.yaml")

# mask_error_details: fastmcp defaults it to False, which puts the text of
# any UNHANDLED exception into the tool response — and a tool response is
# read by a student.  Every message in this file that is meant for a human
# is a ToolError, and ToolError is exempt from masking.  So this flag
# costs us nothing and stops `asyncpg.InvalidPasswordError: ... usage_ro`
# and friends from being answers.
mcp = FastMCP("almanac-usage", mask_error_details=True)


# ---- roster: courses, faculty, students --------------------------------------
# One YAML file, mounted read-only, re-read whenever it changes on disk — no
# restart to add a student.  The roster only powers the course-level tools;
# my_usage works with no roster at all.

_roster_cache: dict = {"mtime": None, "data": None, "error": None}
_EMPTY = {"courses": {}, "admins": []}


def _load_roster() -> dict:
    try:
        mtime = os.stat(ROSTER_PATH).st_mtime
    except OSError:
        return _EMPTY
    if _roster_cache["mtime"] == mtime and _roster_cache["data"] is not None:
        return _roster_cache["data"]
    try:
        with open(ROSTER_PATH) as f:
            raw = yaml.safe_load(f) or {}
        courses = {}
        for slug, c in (raw.get("courses") or {}).items():
            c = c or {}
            courses[str(slug).strip().lower()] = {
                "name": str(c.get("name") or slug),
                "faculty": [str(e).strip().lower() for e in (c.get("faculty") or [])],
                "students": [str(e).strip().lower() for e in (c.get("students") or [])],
                # email -> [litellm user_ids], for keys minted under a
                # user_id that is not the email:
                "aliases": {
                    str(k).strip().lower(): [str(a).strip().lower() for a in (v or [])]
                    for k, v in (c.get("aliases") or {}).items()
                },
                # Rendered by the registrar for an archived course.  Its
                # history stays readable; its service token stops working.
                "archived": bool(c.get("archived")),
            }
        data = {
            "courses": courses,
            "admins": [str(e).strip().lower() for e in (raw.get("admins") or [])],
        }
        _roster_cache.update(mtime=mtime, data=data, error=None)
    except Exception as e:  # bad YAML must degrade, not crash the tools
        # The class only — a YAML parse error quotes the offending line,
        # which in a roster is a student's email, and /health is public.
        _roster_cache.update(mtime=mtime, data=_EMPTY, error=type(e).__name__)
    return _roster_cache["data"]


# ---- identity: from the headers LibreChat injects, never from arguments ------

def _course_token(slug: str) -> str:
    """This service's token for one course: hex HMAC-SHA256 of "usage|<slug>"
    under COURSE_MCP_SECRET.  A COPY of registrar/render.py course_mcp_token
    (this image has no shared module with the registrar) — the two must
    derive the same value, or every course's usage tools refuse.  "" when
    the secret is unset, which never matches: fail closed."""
    if not COURSE_MCP_SECRET or not slug:
        return ""
    return hmac.new(COURSE_MCP_SECRET.encode(), f"usage|{slug}".encode(),
                    hashlib.sha256).hexdigest()


def _service_token_or_refuse(h: dict) -> None:
    """Which chat is calling, proven (decision 32).  No X-Course: the bearer
    must be the front door's token.  X-Course: the bearer must be that
    course's derived token, and roster.yaml must know the course and not
    mark it archived.  One sentence for every failure — no message says
    which half was wrong."""
    auth = h.get("authorization", "")
    supplied = auth[7:] if auth[:7].lower() == "bearer " else ""
    course = h.get("x-course", "").strip().lower()
    expected = _course_token(course) if course else TOKEN
    # Bytes, not str: compare_digest raises TypeError on a non-ASCII str,
    # and a bearer is whatever the caller sent.
    ok = hmac.compare_digest(supplied.encode(), expected.encode()) and bool(expected)
    if ok and course:
        c = _load_roster()["courses"].get(course)
        ok = c is not None and not c["archived"]
    if not ok:
        raise ToolError(
            f"This service only answers the {PLATFORM} chat itself "
            "(missing or wrong service token)."
        )


def _ident() -> tuple[str, str, str]:
    """(email, role, course-or-empty).  The course is the room the call
    came from — proven by the token check, since a course's token is good
    only with its own X-Course — and "" at the front door."""
    # include= because get_http_headers strips authorization by default
    # (it's meant for forwarding; we're the ones checking it):
    h = get_http_headers(include={"authorization"})
    _service_token_or_refuse(h)
    email = h.get("x-user-email", "").strip().lower()
    role = h.get("x-user-role", "").strip().upper()
    if not email or email.startswith("{{"):
        raise ToolError(
            "I couldn't tell who's asking — these stats only work from inside "
            f"the {PLATFORM} chat, where signing in identifies you."
        )
    return email, role, h.get("x-course", "").strip().lower()


# ---- the ledger ---------------------------------------------------------------

_pool: asyncpg.Pool | None = None


async def _db() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            DB_URL, min_size=0, max_size=4, command_timeout=30
        )
    return _pool


def _clamp_days(days: int) -> int:
    return max(1, min(int(days), 366))


_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_THIS = ("this", "current", "this month")
_LAST = ("last", "previous", "last month")


def _window(days: int, month: str = "") -> tuple[datetime, datetime, str]:
    """-> (start, end, label): the ledger rows to count, as naive UTC (what
    `startTime` holds), and the words the answer opens with.

    `month` wins over `days` when given.  It exists because "so far this
    month" is the question a statement makes people ask, and a window of
    days can't say it: the Usage Guide once walked `days` from 10 down to 1
    and called the ten-day window the month.  Calendar months in UTC, the
    same days `just focus` bills, so the chat and the statement agree."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    m = (month or "").strip().lower()
    if not m:
        d = _clamp_days(days)
        start = now - timedelta(days=d)
        # No row is dated in the future; the slack is clock skew, not policy.
        return start, now + timedelta(days=1), \
            f"last {d} days (since {start:%Y-%m-%d})"
    if m in _THIS:
        y, mo = now.year, now.month
    elif m in _LAST:
        y, mo = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    else:
        hit = _MONTH_RE.match(m)
        if not hit:
            raise ToolError(f"'{month}' isn't a month.  Use YYYY-MM (like "
                            f"{now:%Y-%m}), or 'this' or 'last'.")
        y, mo = int(hit.group(1)), int(hit.group(2))
    start = datetime(y, mo, 1)
    end = datetime(y + (mo == 12), mo % 12 + 1, 1)
    name = f"{start:%B %Y}"
    if start > now:
        raise ToolError(f"{name} hasn't started yet.  It's {now:%B %Y} now.")
    if end > now:
        return start, now + timedelta(days=1), \
            f"{name} so far ({start:%Y-%m-%d} to {now:%Y-%m-%d}, UTC)"
    last_day = monthrange(y, mo)[1]
    return start, end, f"{name} ({start:%Y-%m-%d} to {y}-{mo:02d}-{last_day:02d}, UTC)"



def _usd(d: float) -> str:
    """Dollars with resolution at the low end, the way upstream's formatCost
    does it: cost intuition is built from ratios, and "$0.00" vs "$0.01"
    can't express a 10x difference.  Below a cent says so; under a dollar
    keeps four places; from a dollar up, the two everyone expects."""
    if d <= 0:
        return "$0.00"
    if d < 0.01:
        return "<$0.01"
    if d < 1:
        return f"${d:.4f}"
    return f"${d:,.2f}"

def _n(v) -> str:
    return f"{int(v or 0):,}"


def _ts(v) -> str:
    return v.strftime("%Y-%m-%d %H:%M UTC") if v else "—"


def _my_ids(email: str) -> list[str]:
    """Every LiteLLM user_id that is this person: the email itself, plus any
    roster aliases (keys minted under a non-email user_id)."""
    ids = {email}
    for c in _load_roster()["courses"].values():
        ids.update(c["aliases"].get(email, []))
    return sorted(ids)


def _course_or_refuse(email: str, role: str, course: str,
                      here: str = "") -> tuple[str, dict]:
    r = _load_roster()
    slug = course.strip().lower()
    if slug not in r["courses"]:
        # By display name too — the registrar's my_courses shows both, and
        # a model passes whichever column it read.
        hits = [s for s, x in r["courses"].items()
                if str(x.get("name", "")).strip().casefold()
                == course.strip().casefold()]
        slug = hits[0] if len(hits) == 1 else slug
    # Inside a course chat the header wins, the registrar's rule
    # (_my_course): a course's token can name any email, so without this,
    # course A's token + a B instructor's address + `course=B` read B's
    # per-student numbers.
    if here and slug != here:
        raise ToolError(f"This chat belongs to {here}.  For any other course, "
                        f"ask in the {PLATFORM} chat.")
    c = r["courses"].get(slug)
    if c is None:
        if _roster_cache["error"]:
            raise ToolError(
                "The course roster can't be read right now, so I can't answer "
                "for any course.  This is a platform fault — tell the "
                "platform admins.")
        # Only the courses this caller could ask about — a student gets the
        # same answer for a real course as for a typo, and never the list.
        mine = sorted(s for s, x in r["courses"].items()
                      if email in r["admins"] or email in x["faculty"])
        raise ToolError(f"No course '{course}' that you teach."
                        + (f"  Yours: {', '.join(mine)}." if mine else ""))
    # The roster decides, not the instance's ADMIN role.  The role used to be
    # required too, and at the front door ADMIN comes only from the realm's
    # `faculty` role — which instructors don't need for anything else, and
    # which hands its holder the flagship's admin panel.  The registrar
    # gates its staff tools on the roster alone for the same reason.
    # `role` stays in the signature so the callers read the same.
    if email not in r["admins"] and email not in c["faculty"]:
        raise ToolError(
            f"Course-wide stats are a faculty view, and the roster doesn't "
            f"list you as teaching staff on {slug}.  Your own numbers are "
            "always available — ask for my_usage."
        )
    return slug, c


# ---- tools ---------------------------------------------------------------------

@mcp.tool
async def my_usage(days: int = 7, month: str = "") -> str:
    """The caller's own usage: requests, tokens, and models — chat
    and API keys combined.  Always and only the caller's numbers: everywhere
    on the platform when asked in the platform's own chat, this course only
    when asked in a course's chat.  The window is the last `days` days, or a
    calendar month: `month` is YYYY-MM, or 'this' for this month so far, or
    'last' — one call, and it overrides `days`.  Data notes: the ledger
    trails live traffic by ~10 seconds, and campus-hosted models carry no
    dollar price, so token counts are the real measure."""
    email, _role, here = _ident()
    start, end, span = _window(days, month)
    # In a course chat, this course's rows only — the same team-or-owner-tag
    # test course_usage uses.  A course's token can name any email, and the
    # platform-wide answer would hand that course everyone's numbers from
    # everywhere else (decision 32: a course's token reaches that course and
    # no further).  At the front door there's no room to scope by, and the
    # front door's token can only come from the front door.
    scope = ""
    args = [email, start, end, _my_ids(email)]
    if here:
        scope = "AND (team_id = $5 OR request_tags @> $6::jsonb)"
        args += [here, json.dumps([f"owner:{here}"])]
    pool = await _db()
    rows = await pool.fetch(
        f"""
        SELECT COALESCE(NULLIF(model_group, ''), NULLIF(model, ''), 'unknown') AS m,
               count(*)                                     AS reqs,
               count(*) FILTER (WHERE lower(end_user) = $1) AS chat_reqs,
               COALESCE(sum(prompt_tokens), 0)              AS toks_in,
               COALESCE(sum(completion_tokens), 0)          AS toks_out,
               COALESCE(sum(total_tokens), 0)               AS toks,
               COALESCE(sum(spend), 0)                      AS dollars,
               max("startTime")                             AS last_seen
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= $2 AND "startTime" < $3
          AND (lower(end_user) = $1 OR lower("user") = ANY($4::text[]))
          {scope}
        GROUP BY 1 ORDER BY toks DESC
        """,
        *args,
    )
    where = ""
    if here:
        name = _load_roster()["courses"].get(here, {}).get("name", here)
        where = f" in {name} (everything else you've used is in the {PLATFORM} chat)"
    head = f"Usage for {email}{where} — {span}"
    if not rows:
        return f"{head}\n\nNothing in the ledger for this window."
    reqs = sum(r["reqs"] for r in rows)
    chat = sum(r["chat_reqs"] for r in rows)
    toks_in = sum(r["toks_in"] for r in rows)
    toks_out = sum(r["toks_out"] for r in rows)
    dollars = sum(r["dollars"] for r in rows)
    out = [head, ""]
    out.append(
        f"Total: {_n(reqs)} requests · {_n(toks_in + toks_out)} tokens "
        f"({_n(toks_in)} in / {_n(toks_out)} out)"
    )
    out.append(f"Chat: {_n(chat)} requests · API keys: {_n(reqs - chat)} requests")
    out += ["", "| model | requests | tokens (in / out) | last used |",
            "|---|---:|---|---|"]
    for r in rows:
        out.append(
            f"| {r['m']} | {_n(r['reqs'])} | {_n(r['toks'])} "
            f"({_n(r['toks_in'])} / {_n(r['toks_out'])}) | {_ts(r['last_seen'])} |"
        )
    # Always printed, even when it rounds to $0.00: the meter exists so a
    # student can *tell* what things cost, and the light user is exactly
    # who a hidden line teaches nothing (docs/budgets-and-meters.md).
    out += ["", f"Spend: {_usd(dollars)}"]
    return "\n".join(out)


@mcp.tool
async def course_usage(course: str, days: int = 30, month: str = "") -> str:
    """Course-wide usage — a faculty view: totals, per-student activity, who
    hasn't started yet, and the model mix.  `course` is the course's id or its
    name (my_courses or list_courses when unsure).  The window is the last
    `days` days, or a calendar month: `month` is YYYY-MM, or 'this' for this
    month so far, or 'last' — one call, and it overrides `days`.  A month
    here covers the same days as that month's statement.  Covers this
    course's chat and the API keys minted for it — nothing a student did in
    another course or in the platform's own chat."""
    email, role, here = _ident()
    start, end, span = _window(days, month)
    slug, c = _course_or_refuse(email, role, course, here)
    emails = c["students"]
    tag = json.dumps([f"owner:{slug}"])
    # The COURSE decides which rows count, never the person.  This used to
    # match any row whose end_user or user was one of the course's students —
    # and a student's email rides every chat turn they make anywhere, so an
    # instructor saw that student's other courses and front-door use too, and
    # "not started yet" read a student active in course B as started in A.
    # Every row this course produces carries its team (the service key and
    # every minted key are team-scoped, registrar/planes/gateway.py) and its
    # owner tag; the tag also catches a key minted outside the team.
    where = """
        "startTime" >= $1 AND "startTime" < $2
          AND (team_id = $3 OR request_tags @> $4::jsonb)
    """
    pool = await _db()
    per_ident = await pool.fetch(
        f"""
        SELECT COALESCE(NULLIF(lower(end_user), ''), NULLIF(lower("user"), ''),
                        '(untagged key)')  AS ident,
               count(*)                        AS reqs,
               COALESCE(sum(total_tokens), 0)  AS toks,
               COALESCE(sum(spend), 0)         AS dollars,
               max("startTime")                AS last_seen
        FROM "LiteLLM_SpendLogs" WHERE {where}
        GROUP BY 1
        """,
        start, end, slug, tag,
    )
    mix = await pool.fetch(
        f"""
        SELECT COALESCE(NULLIF(model_group, ''), NULLIF(model, ''), 'unknown') AS m,
               count(*) AS reqs, COALESCE(sum(total_tokens), 0) AS toks
        FROM "LiteLLM_SpendLogs" WHERE {where}
        GROUP BY 1 ORDER BY toks DESC
        """,
        start, end, slug, tag,
    )
    # Fold key-user aliases back onto the student's email:
    rev = {a: e for e in emails for a in c["aliases"].get(e, [])}
    folded: dict[str, dict] = {}
    for r in per_ident:
        who = rev.get(r["ident"], r["ident"])
        f = folded.setdefault(
            who, {"reqs": 0, "toks": 0, "dollars": 0.0, "last_seen": None}
        )
        f["reqs"] += r["reqs"]
        f["toks"] += r["toks"]
        f["dollars"] += r["dollars"]
        if f["last_seen"] is None or (r["last_seen"] and r["last_seen"] > f["last_seen"]):
            f["last_seen"] = r["last_seen"]

    head = f"{c['name']} ({slug}) — {span}"
    if not folded:
        started = 0
    else:
        started = sum(1 for e in emails if e in folded)
    out = [head, ""]
    out.append(
        f"Total: {_n(sum(f['reqs'] for f in folded.values()))} requests · "
        f"{_n(sum(f['toks'] for f in folded.values()))} tokens · "
        f"{started} of {len(emails)} students active"
        if folded else "No activity in the ledger for this window."
    )
    if folded:
        out += ["", "| who | requests | tokens | last active |", "|---|---:|---:|---|"]
        for who, f in sorted(folded.items()):  # by who, never by how much — no rankings
            out.append(
                f"| {who} | {_n(f['reqs'])} | {_n(f['toks'])} | {_ts(f['last_seen'])} |"
            )
        dollars = sum(f["dollars"] for f in folded.values())
        out += ["", f"Spend: {_usd(dollars)}"]
    not_started = [e for e in emails if e not in folded]
    if not_started:
        out += ["", f"Not started yet: {', '.join(not_started)}"]
    if mix:
        out += ["", "Model mix: " + " · ".join(
            f"{r['m']} {_n(r['reqs'])} req / {_n(r['toks'])} tok" for r in mix
        )]
    return "\n".join(out)


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _range(days: int, month: str, since: str, until: str
           ) -> tuple[datetime, datetime, str]:
    """_window, plus any span of whole UTC days: `since` (and optionally
    `until`, inclusive) as YYYY-MM-DD.  Given dates win over `month` and
    `days`.  Only platform_usage takes them; the other tools' windows are
    the ones a person asks about their own work."""
    s, u = (since or "").strip(), (until or "").strip()
    if not s and not u:
        return _window(days, month)
    if not s:
        raise ToolError("`until` needs a `since` to go with it (YYYY-MM-DD).")
    for v in (s, u):
        if v and not _DATE_RE.match(v):
            raise ToolError(f"'{v}' isn't a date.  Use YYYY-MM-DD.")
    try:
        start = datetime.strptime(s, "%Y-%m-%d")
        last = datetime.strptime(u, "%Y-%m-%d") if u else None
    except ValueError:
        raise ToolError(f"'{u or s}' isn't a real date.")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if start > now:
        raise ToolError(f"{s} hasn't happened yet.  It's {now:%Y-%m-%d} (UTC).")
    if last is not None and last < start:
        raise ToolError(f"`until` ({u}) is before `since` ({s}).")
    if last is None or last >= now.replace(hour=0, minute=0, second=0, microsecond=0):
        return start, now + timedelta(days=1), f"{s} to today ({now:%Y-%m-%d}, UTC)"
    return start, last + timedelta(days=1), f"{s} to {u} (UTC, both days included)"


# Who a ledger row belongs to: the same test, in the same order, as the FOCUS
# export (justfile `focus`), so a month here and that month's statement name
# the same owners and the same dollars.  The owner tag every minted key
# carries; else the team chat spends on, which is the course; else the
# master key, which is the front door's own chat; else nobody.
_OWNER_SQL = """
    COALESCE(
      (SELECT substr(t, 7)
         FROM jsonb_array_elements_text(
                CASE WHEN jsonb_typeof(request_tags) = 'array'
                     THEN request_tags ELSE '[]'::jsonb END) t
        WHERE t LIKE 'owner:%' LIMIT 1),
      NULLIF(team_id, ''),
      CASE WHEN api_key = 'litellm_proxy_master_key' THEN 'platform' END,
      '')
"""

# Cached tokens live in the usage LiteLLM keeps on each row
# (metadata.usage_object).  OpenAI-style providers report a cache read as
# prompt_tokens_details.cached_tokens; Anthropic-style ones as
# cache_read_input_tokens, which LiteLLM also copies into the details, so
# GREATEST and never a sum.  Both are already inside prompt_tokens: "cached"
# is the part of the input that was billed at the cache rate.  Writes are
# the same story under three names.  Output is never cached.
_U_OBJ = "metadata->'usage_object'"
_TOKENS_SQL = f"""
    COALESCE(sum(prompt_tokens), 0)      AS t_in,
    COALESCE(sum(completion_tokens), 0)  AS t_out,
    COALESCE(sum(GREATEST(
      ({_U_OBJ}->'prompt_tokens_details'->>'cached_tokens')::bigint,
      ({_U_OBJ}->>'cache_read_input_tokens')::bigint, 0)), 0)          AS t_cread,
    COALESCE(sum(GREATEST(
      ({_U_OBJ}->>'cache_creation_input_tokens')::bigint,
      ({_U_OBJ}->'prompt_tokens_details'->>'cache_creation_tokens')::bigint,
      ({_U_OBJ}->'prompt_tokens_details'->>'cache_write_tokens')::bigint, 0)), 0) AS t_cwrite,
    COALESCE(sum(
      ({_U_OBJ}->'completion_tokens_details'->>'reasoning_tokens')::bigint), 0) AS t_reason,
    COALESCE(sum(spend), 0)              AS dollars
"""
_SUMS = ("reqs", "t_in", "t_out", "t_cread", "t_cwrite", "t_reason", "dollars")


def _rollup(rows, roster: dict) -> dict:
    """Ledger rows grouped by (owner, ident) -> one entry per owner: the sums,
    and the distinct people.  A key minted under a non-email user_id is
    folded back onto its person with the course's aliases, so one person
    with a chat and a key counts once.  Rows with no person (a bare key)
    count toward the sums and never toward people."""
    courses = roster["courses"]
    out: dict[str, dict] = {}
    for r in rows:
        owner = r["owner"] or ""
        e = out.setdefault(owner, {k: 0 for k in _SUMS} | {"people": set()})
        for k in _SUMS:
            e[k] += r[k] or 0
        ident = r["ident"]
        if ident:
            aliases = courses.get(owner, {}).get("aliases", {})
            rev = {a: em for em, al in aliases.items() for a in al}
            e["people"].add(rev.get(ident, ident))
    return out


def _tok_row(label: str, e: dict, people: str) -> str:
    return (f"| {label} | {people} | {_n(e['reqs'])} | {_n(e['t_in'])} | "
            f"{_n(e['t_cread'])} | {_n(e['t_cwrite'])} | {_n(e['t_out'])} | "
            f"{_usd(e['dollars'])} |")


@mcp.tool
async def platform_usage(days: int = 30, month: str = "", since: str = "",
                         until: str = "") -> str:
    """Every course at once — the platform admins' rollup, answered in the
    platform's own chat, never inside a course.  Per course: how many people
    used it, requests, tokens in, cached in, cache writes, out, and spend;
    then the platform's own chat, anything no course owns, the totals, and
    the model mix.
    No per-person detail: for one course's people, course_usage.

    The window: the last `days` days (1 for a day, 7 a week, 30 a month,
    365 a year), or `month` as YYYY-MM, 'this' or 'last' (a UTC calendar
    month, the same days as the statement), or any span as `since` and
    optionally `until`, both YYYY-MM-DD and both days included.  Dates win
    over `month`, and `month` over `days`."""
    email, _role, here = _ident()
    if here:
        raise ToolError(f"The all-courses rollup is answered in the {PLATFORM} "
                        "chat, not inside a course.")
    r = _load_roster()
    if _roster_cache["error"]:
        raise ToolError("The course roster can't be read right now, so I can't "
                        "say whose usage is whose.  This is a platform fault.")
    if email not in r["admins"]:
        raise ToolError("The all-courses rollup is for platform admins, and the "
                        "roster doesn't list you as one.  Your own numbers are "
                        "always available — ask for my_usage.")
    start, end, span = _range(days, month, since, until)
    pool = await _db()
    rows = await pool.fetch(
        f"""
        SELECT {_OWNER_SQL} AS owner,
               COALESCE(NULLIF(lower(end_user), ''), NULLIF(lower("user"), ''))
                 AS ident,
               count(*) AS reqs,
               {_TOKENS_SQL}
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= $1 AND "startTime" < $2
        GROUP BY 1, 2
        """,
        start, end,
    )
    mix = await pool.fetch(
        f"""
        SELECT COALESCE(NULLIF(model_group, ''), NULLIF(model, ''), 'unknown') AS m,
               count(*) AS reqs,
               {_TOKENS_SQL}
        FROM "LiteLLM_SpendLogs"
        WHERE "startTime" >= $1 AND "startTime" < $2
        GROUP BY 1 ORDER BY 1
        """,
        start, end,
    )
    by = _rollup(rows, r)
    courses = r["courses"]
    zero = {k: 0 for k in _SUMS} | {"people": set()}

    out = [f"All usage on {PLATFORM} — {span}", ""]
    head = ["| | people | requests | in | cached in | cache writes | out | spend |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    out += ["**By course**", ""] + head
    idle = []
    for slug in sorted(courses):
        e = by.get(slug)
        if not e:
            idle.append(slug)
            continue
        c = courses[slug]
        roster_n = len(set(c["students"]) | set(c["faculty"]))
        tail = " (archived)" if c["archived"] else ""
        out.append(_tok_row(f"{slug} — {c['name']}{tail}", e,
                            f"{len(e['people'])} of {roster_n}"))
    # Owners the ledger knows and the roster doesn't: a lab's key, a course
    # since removed.  Named as the ledger names them.
    for owner in sorted(o for o in by if o and o != "platform" and o not in courses):
        out.append(_tok_row(f"{owner} (not on the roster)", by[owner],
                            str(len(by[owner]["people"]))))
    if not any(o and o != "platform" for o in by):
        out.append("| (no course has activity in this window) | | | | | | | |")
    out += ["", "**Outside the courses**", ""] + head
    out.append(_tok_row(f"the {PLATFORM} chat", by.get("platform", zero),
                        str(len(by.get("platform", zero)["people"]))))
    if "" in by:
        out.append(_tok_row("no owner (a key or row with no course)", by[""],
                            str(len(by[""]["people"]))))

    total = {k: sum(e[k] for e in by.values()) for k in _SUMS}
    everyone = set().union(*(e["people"] for e in by.values())) if by else set()
    out += ["", f"**Total:** {len(everyone)} people · {_n(total['reqs'])} requests · "
            f"{_n(total['t_in'])} in ({_n(total['t_cread'])} of it cached) · "
            f"{_n(total['t_cwrite'])} cache writes · {_n(total['t_out'])} out "
            f"({_n(total['t_reason'])} of it reasoning) · {_usd(total['dollars'])}"]
    if idle:
        out += ["", f"No activity: {', '.join(idle)}."]
    if mix:
        out += ["", "**Model mix**", "",
                "| model | requests | in | cached in | cache writes | out | spend |",
                "|---|---:|---:|---:|---:|---:|---:|"]
        for m in mix:
            out.append(f"| {m['m']} | {_n(m['reqs'])} | {_n(m['t_in'])} | "
                       f"{_n(m['t_cread'])} | {_n(m['t_cwrite'])} | "
                       f"{_n(m['t_out'])} | {_usd(m['dollars'])} |")
    out += ["",
            "A request is one model call: a chat message that uses tools makes "
            "several.  Cached input is part of input, billed at the cache rate; "
            "output is never cached.  A person who used two courses counts once "
            "in each and once in the total.  Spend is the gateway's list price; "
            "a model it has no price for, like one hosted on campus, shows $0.00."]
    return "\n".join(out)


@mcp.tool
async def list_courses() -> str:
    """Which courses the caller can see usage for, and how.  Start here when
    unsure of a course slug."""
    email, _role, here = _ident()
    r = _load_roster()
    # A course chat sees only itself, for the reason course_usage refuses
    # any other: its token can name anyone.
    courses = {s: c for s, c in r["courses"].items() if not here or s == here}
    is_admin = email in r["admins"]
    out = []
    vis = sorted(
        s for s, c in courses.items() if is_admin or email in c["faculty"]
    )
    if vis:
        out.append("Courses you can pull usage for:")
        for s in vis:
            c = r["courses"][s]
            out.append(f"- {s} — {c['name']} ({len(c['students'])} students)")
        out.append("")
        out.append("Ask course_usage with a slug, e.g. course_usage('%s')." % vis[0])
        if is_admin and not here:
            out.append("Every course at once: platform_usage.")
    enrolled = sorted(s for s, c in courses.items() if email in c["students"])
    if enrolled:
        out.append("You're on the roster for: " + ", ".join(enrolled) + ".")
    if not r["courses"]:
        out.append("The roster has no courses yet (usage-mcp/roster.yaml).")
    out.append("Your own numbers are always available — ask for my_usage.")
    return "\n".join(out)


# ---- liveness ------------------------------------------------------------------
# Unauthenticated on purpose (it serves no user data) — this is what
# `just smoke` curls on the 127.0.0.1 bind.  Not-ok DB => 503 so a missing
# usage_ro role reads as a failed smoke, not a silent one.

@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    r = _load_roster()
    body = {"status": "ok", "db": "ok", "courses": len(r["courses"])}
    if _roster_cache["error"]:
        body["roster_error"] = _roster_cache["error"]
    try:
        pool = await _db()
        await pool.fetchval("SELECT 1")
    except Exception as e:
        body.update(status="degraded", db=f"unreachable ({type(e).__name__})")
        return JSONResponse(body, status_code=503)
    return JSONResponse(body)


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8080)
