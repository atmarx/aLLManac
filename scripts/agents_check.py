#!/usr/bin/env python3
"""Prove the vestibule is what we think it is.

`just agents-seed` makes the guides; this asks the running instance whether
they actually landed, and whether the config points at them.  Eight
questions, in the order they go wrong:

  1. Does the flagship serve a `modelSpecs` list at all?  A box that never
     got the hand-written block (docs/admin-guide.md, "The vestibule") serves
     `modelSpecs: {}` and looks fine until you open the picker.
  2. Is `enforce: true`?  Without it the specs are suggestions and the raw
     model list is still there.
  3. Does every spec's `agent_id` exist?  This is the orphan failure — an
     agent recreated instead of updated mints a new id, and the spec silently
     points at nothing.
  4. Does every guide carry `file_search` and some files?  An agent with the
     tool and no knowledge answers from the base model, which is exactly the
     fabrication the contract exists to stop.  The front desk is the one
     deliberate exception — it routes rather than answers, so it gets no
     corpus and no `file_search`, and `corpus/<slug>/` is what says which
     case a guide is in.
  5. Does the attached knowledge MATCH the rendered corpus, byte for byte?  This is the
     third door in the render-check family and it cost a real find
     (2026-09-21): a green deploy does not re-seed the guides, so a prompt
     or corpus change is inert on the box and NOTHING says so.  Five guides
     were serving knowledge weeks older than the tree while every other
     check was green.  Counts, not contents — cheap, and drift this class
     always moves the count.  Red means run `just agents-seed`.  The one
     exception: while `_agents-pace` is still landing a rate-limited
     refresh, drift is a warning that names its log, not a red — it is
     already being fixed, one upload window at a time.
  6. Can anyone actually tell us something is broken?  `report_problem` is
     an MCP tool, and MCP tool names fail closed and SILENT when they are
     wrong — the feature does not error, it just isn't there.  So this asks
     the agents whether they carry it rather than trusting the seeder ran.
  8. Are the guides running the CURRENT prompt?  q5 above compares knowledge
     files; a change to `docs/agent-contract.md` alters the agents'
     *instructions* and touches no knowledge file at all, so a contract fix
     can sit inert on a box behind every other section green.  The seeder
     records a hash of the prompt it actually pushed (`site/agents-state.json`);
     this compares it to the text the seeder would push now, which it asks
     of the seeder (`agent_specs()`), because the first version hashed the
     raw file while the seeder strips `<!-- -->` lines, and every guide read
     as permanently stale.  A box with no hash yet warns and does not redden.

  7. Can a signed-in person SEE any of this?  Every question above reads the
     agents collection with no ACL filter, which answers "does it exist" and
     is silent on "can anyone reach it."  Visibility in 0.8.x is the ACL, and
     an agent granted only to its owner sits in the picker's config while
     being invisible to the entire realm — the specs load, the client then
     resolves the agents behind them, and the ones it cannot read drop out.
     What a person sees is a label that flashes and is replaced by an empty
     selector, with no error anywhere.  Found from the outside, by signing
     in (2026-09-21), while all six checks above were green.

It reads the config **from inside the container**, with LibreChat's own YAML
parser, because `/api/config` will lie to you: unauthenticated requests get a
pre-login payload that simply omits `modelSpecs`, with a 200 and an otherwise
plausible body.  Curling it and seeing no specs proves nothing about whether
the config loaded — ask the file the container is actually reading.

Read-only.  Nothing here writes, mints, or restarts.
"""
import hashlib
import ipaddress
import json
import pathlib
import re
import socket
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Imported, never retyped: the whole failure this check exists to catch is
# two copies of this string drifting apart.
sys.path.insert(0, str(ROOT / "scripts"))
from seed_agents import (  # noqa: E402
    AGENT_PROVIDER, LIBRARIAN_ACCOUNT, REGISTRAR_MCP, agent_specs, librarian_reach,
    pushed_sha, sha, site_agents,
)

OK, BAD, MEH = "  ok   ", "  FAIL ", "  warn "

# What each agent should carry, agent_specs(), and sha() are IMPORTED, never
# retyped.  The file set was two identical literals in two files until
# 2026-09-21, which is one edit away from a check that reports a file as
# drifted because the seeder deliberately never uploads it.  A per-file
# comparison needs both sides to agree on the file SET as well as each file's
# bytes, so the set has one definition: the seeder's.


def dc(*args: str) -> str:
    return subprocess.run(["docker", "compose", "exec", "-T", *args], cwd=ROOT,
                          capture_output=True, text=True,
                          stdin=subprocess.DEVNULL).stdout


def chat_config() -> dict:
    """The flagship's config as the container sees it — override and all.

    js-yaml inside the container, not PyYAML on the host: it is the parser
    LibreChat itself uses, it needs nothing installed on a deploy box, and it
    reads whatever is mounted (so a `site/` override is picked up for free).
    """
    js = ("const y=require('js-yaml'),f=require('fs');"
          "process.stdout.write(JSON.stringify("
          "y.load(f.readFileSync(process.env.CONFIG_PATH||'/app/librechat.yaml','utf8'))"
          "||{}))")
    out = dc("librechat", "node", "-e", js).strip()
    if not out:
        sys.exit(f"{BAD}could not read the flagship's config — is librechat up?")
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        sys.exit(f"{BAD}the flagship's config is not valid YAML: {out[:200]}")


# ---- an OAuth door's sign-in hosts ------------------------------------------
# Before the chat makes a door's sign-in link it checks the pinned
# authorization_url and token_url (validateOAuthUrl, 0.8.8 and 0.8.9).  With
# mcpSettings.allowedDomains set, a URL whose host isn't on it passes only if
# it resolves to a public address, and our realms don't.  The failure is
# silent: the room says no tools are available, nobody is asked to sign in,
# and the log says "Failed to initiate OAuth flow" with no reason.  It held
# Et Al's check 1 on the homelab portal from 2026-11-19 to 11-30.
# _listed() mirrors isOAuthUrlAllowed (packages/api/src/auth/domain.ts).

def _spec(text: str):
    """(hostname, protocol or None, port or None, wildcard) — parseDomainSpec's
    reading of a URL or an allowedDomains entry."""
    t = (text or "").strip().lower()
    if not t:
        return None
    wild = t.startswith("*.")
    proto = re.match(r"^(https?|wss?)://", t)
    port = re.search(r":(\d+)(/|$|\?)", t)
    u = urlsplit(t if proto else "https://" + t)
    host = (u.hostname or "")
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return None
    return host, (proto.group(1) if proto else None), (port.group(1) if port else None), wild


def _listed(url: str, allowed: list) -> bool:
    got = _spec(url)
    if not got or not re.match(r"^[a-z][a-z0-9+.-]*://", url.strip().lower()):
        return False
    host, proto, port, _ = got
    for entry in allowed or []:
        a = _spec(str(entry))
        if not a:
            continue
        ahost, aproto, aport, wild = a
        if wild:
            base = ahost[2:] if ahost.startswith("*.") else ahost
            if not (host == base or host.endswith("." + base)):
                continue
        elif host != ahost:
            continue
        if aproto and aproto != proto:
            continue
        if aport and aport != port:
            continue
        return True
    return False


def _public(host: str) -> bool:
    """True only if every address the host resolves to is public."""
    try:
        addrs = {i[4][0] for i in socket.getaddrinfo(host, None)}
    except OSError:
        return False
    return bool(addrs) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addrs)


def _fill(text: str, env: dict) -> str:
    return re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), m.group(0)), text)


def oauth_gaps(cfg: dict, env: dict, public=_public) -> list[tuple[str, str, str]]:
    """(server, url, verdict) for each pinned OAuth URL the chat would refuse
    to make a sign-in link from.  verdict is "refused" (not listed and not
    public), "public" (not listed, allowed only because it resolves public),
    or "unfilled" (a ${VAR} the chat's env doesn't carry)."""
    allowed = (cfg.get("mcpSettings") or {}).get("allowedDomains") or []
    if not allowed:
        return []
    out = []
    for name, srv in sorted((cfg.get("mcpServers") or {}).items()):
        oauth = (srv or {}).get("oauth") or {}
        for key in ("authorization_url", "token_url"):
            raw = oauth.get(key)
            if not raw:
                continue
            url = _fill(str(raw), env)
            if "${" in url:
                out.append((name, url, "unfilled"))
            elif not _listed(url, allowed):
                host = (_spec(url) or ("",))[0]
                out.append((name, url, "public" if host and public(host) else "refused"))
    return out


def agents() -> dict:
    """id -> {name, tools, files} straight from Mongo.

    Not the API: this runs as nobody, and /api/agents wants a user's JWT and
    a browser User-Agent.  The database is the honest read for a check.
    """
    q = ('db.agents.find({}, {id:1, name:1, tools:1, tool_resources:1, _id:0})'
         '.toArray().forEach(a => print(JSON.stringify({'
         'id: a.id, name: a.name, tools: a.tools || [], '
         'files: ((a.tool_resources||{}).file_search||{}).file_ids || []})))')
    found = {}
    for line in dc("mongodb", "mongosh", "--quiet", "LibreChat", "--eval", q).splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        a = json.loads(line)
        found[a["id"]] = a
    return found


def visibility() -> dict:
    """agent id -> the principal types that grant access to it.

    `agents()` above reads the collection with no ACL filter, which is the
    honest read for "does this agent exist" and says NOTHING about whether a
    signed-in person can see it.  Those are different questions and the
    second one is the one a user experiences: specs render from the config,
    the client then resolves the agents behind them, and a guide the viewer
    cannot read drops out of the picker.  The symptom is a label that flashes
    and is replaced by an empty selector — not an error, anywhere.

    Visibility in 0.8.x is the ACL, not the author field.  `principalType`
    is one of user / group / role / public (PrincipalType in the pinned
    image); only the last two can reach a whole realm.
    """
    q = ('var m = {}; db.agents.find({}, {_id:1, id:1}).toArray()'
         '.forEach(a => m[a._id.toString()] = a.id); '
         'db.aclentries.find({resourceType:"agent"}, '
         '{resourceId:1, principalType:1, _id:0}).toArray()'
         '.forEach(e => print(JSON.stringify({'
         'agent: m[e.resourceId.toString()] || null, p: e.principalType})))')
    out = {}
    for line in dc("mongodb", "mongosh", "--quiet", "LibreChat",
                   "--eval", q).splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        e = json.loads(line)
        if e.get("agent"):
            out.setdefault(e["agent"], set()).add(e.get("p"))
    return out


def reach(file_ids: list[str]) -> dict:
    """file_id -> what stands between an ordinary person and that file.

    An agent's `file_ids` are only pointers.  What a person's search reads is
    the file's own record, and LibreChat 0.8.8 (primeFiles, then
    filterFilesByAgentAccess) drops a pointer whose record is gone or has no
    owner, silently: the search then answers "No files to search" and the
    agent says it has nothing loaded.  Every check above counted pointers, so
    the portal's explainer read "content matches" while no member could
    search its briefing (the box's eval run, 2026-11-12).  So: the record,
    its owner, any expiry on it (the deadline's sweep removes it), whether it
    was embedded, and whether the vector store still holds its chunks.
    Empty dict entry means nothing is wrong with that file.  A reason that
    starts with "?" is the vector store's, and only warns: it is read here for
    the first time (2026-11-12), and a deploy should show what boxes hold
    before it can turn one red.
    """
    ids = [i for i in file_ids if all(ch.isalnum() or ch in "-_" for ch in i)]
    if not ids:
        return {}
    q = ('db.files.find({file_id: {$in: %s}}, {file_id:1, user:1, expiresAt:1, embedded:1, _id:0})'
         '.toArray().forEach(f => print(JSON.stringify({id: f.file_id, user: !!f.user, '
         'expires: f.expiresAt ? String(f.expiresAt) : null, embedded: !!f.embedded})))') % json.dumps(ids)
    docs = {}
    for line in dc("mongodb", "mongosh", "--quiet", "LibreChat", "--eval", q).splitlines():
        if line.strip().startswith("{"):
            d = json.loads(line)
            docs[d["id"]] = d
    sql = ("SELECT custom_id, count(*) FROM langchain_pg_embedding WHERE custom_id IN ("
           + ",".join(f"'{i}'" for i in ids) + ") GROUP BY custom_id")
    # The vector store is read with its own exit code: a query that fails must
    # say "couldn't read", never "no chunks", or every guide goes red at once.
    r = subprocess.run(["docker", "compose", "exec", "-T", "vectordb", "psql", "-U", "rag", "-d", "vectordb",
                        "-tAF", "|", "-v", "ON_ERROR_STOP=1", "-c", sql], cwd=ROOT, capture_output=True,
                       text=True, stdin=subprocess.DEVNULL)
    chunks = None
    if r.returncode == 0:
        chunks = {}
        for line in r.stdout.splitlines():
            if "|" in line:
                k, n = line.split("|", 1)
                chunks[k.strip()] = int(n)
    out = {}
    for i in ids:
        d, why = docs.get(i), []
        if d is None:
            why.append("no file record")
        else:
            if not d["user"]:
                why.append("no owner on the record")
            if d["expires"]:
                why.append(f"set to expire ({d['expires']})")
            if not d["embedded"]:
                why.append("never embedded")
        if chunks is None:
            why.append("?vector store unreadable")
        elif not chunks.get(i):
            why.append("?no chunks in the vector store")
        out[i] = why
    return out


def pacing() -> str | None:
    """The pid of a paced refresh still landing knowledge, if one is.

    `just agents-refresh` leaves `_agents-pace` running when the upload
    limiter stops it, and records its pid.  The cmdline test is what makes a
    stale pid file harmless: a recycled pid is not the pacer.
    """
    try:
        pid = (ROOT / "site" / "agents-pace.pid").read_text().strip()
        if b"_agents-pace" in pathlib.Path(f"/proc/{int(pid)}/cmdline").read_bytes():
            return pid
    except (OSError, ValueError):
        pass
    return None


def seeded_prompts() -> tuple[dict, bool]:
    """slug -> sha of the SYSTEM-PROMPT the seeder last pushed, and whether
    the state file predates this field.

    The state lives in `site/`, so it is this box's record of what it sent —
    which is the only place the answer exists.  The agents API does not
    return instructions in the list, and comparing the rendered prompt to
    what a box last seeded is otherwise unanswerable.
    """
    f = ROOT / "site" / "agents-state.json"
    try:
        raw = json.loads(f.read_text())
    except (OSError, json.JSONDecodeError):
        return {}, True
    out = {k: v.get("prompt") for k, v in raw.items() if isinstance(v, dict)}
    # A state file written before `prompt` existed has ids and files but no
    # hashes.  That is "cannot tell", not "drifted" — going red there would
    # redden every box that has not re-seeded since this shipped.
    return out, not any(out.values())


def seeded_files() -> dict:
    """slug -> {filename: sha} the seeder last uploaded, as this box recorded.

    Same source and same reasoning as seeded_prompts(): `site/` is where a
    box records what it actually sent, and the agents API will not tell you
    the bytes behind a file_id.  Unlike the prompt there is no transform in
    this path — knowledge files are copied and uploaded raw — so the stored
    sha is sha() of the corpus file, and the check may hash the file
    directly.
    """
    try:
        raw = json.loads((ROOT / "site" / "agents-state.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    out = {}
    for slug, v in raw.items():
        if not isinstance(v, dict):
            continue
        files = v.get("files")
        if isinstance(files, dict):
            out[slug] = {name: (meta or {}).get("sha")
                         for name, meta in files.items()
                         if isinstance(meta, dict)}
    return out


def main() -> int:
    # Without a render there is nothing to compare against, and every guide
    # would read as "no corpus by design" — a green check on a box whose
    # guides are unverifiable.  `just deploy` renders first for this reason;
    # a hand run gets told rather than misled.
    own = site_agents.LIST.exists()
    if not own and not (ROOT / "corpus").is_dir():
        sys.exit(f"{BAD}corpus/ has not been rendered on this box, so the "
                 f"knowledge checks below would all pass vacuously.  "
                 f"Run `just docs-corpus` first.")
    cfg = chat_config()
    # What the seeder means to put on this box, asked of the seeder itself:
    # the guides from corpus/, or the box's own list (site/agents.yaml).
    meant = {m["slug"]: m for m in agent_specs()}
    live = agents()
    state = seeded_files()
    paced = pacing()
    specs = (cfg.get("modelSpecs") or {}).get("list") or []
    bad = 0

    print("the vestibule")
    if not specs:
        print(f"{BAD}no modelSpecs — this box never got the hand-written block "
              f"(docs/admin-guide.md, \"The vestibule\")")
        bad += 1
    else:
        print(f"{OK}{len(specs)} model specs")
        if (cfg.get("modelSpecs") or {}).get("enforce"):
            print(f"{OK}enforce: true — the raw model list is off")
        else:
            print(f"{BAD}enforce is not true — raw models are still selectable")
            bad += 1

    # Two names the seeder writes onto every guide and this box's config has
    # to declare.  Nothing errors when they don't match: the guides just lose
    # their tools, or their endpoint, without a word.  A fresh box that set
    # MCP_SERVER_PREFIX or MODEL_PROVIDER_NAME and copied the tracked config
    # unedited is exactly that box (docs/customizing.md).
    servers = set((cfg.get("mcpServers") or {}).keys())
    for key in sorted(set().union(*(m["servers"] for m in meant.values()))):
        if key in servers:
            print(f"{OK}mcpServers declares {key}")
        else:
            why = (f"site/agents.yaml gives its agents tools on it.  Declare it"
                   if own else f"the guides' tools are named for MCP_SERVER_PREFIX.  Rename the key")
            print(f"{BAD}mcpServers has no {key} (it has: {', '.join(sorted(servers)) or 'none'}) "
                  f"— {why} in site/librechat/librechat.yaml (docs/customizing.md).")
            bad += 1
    endpoints = {e.get("name") for e in ((cfg.get("endpoints") or {}).get("custom") or [])}
    if AGENT_PROVIDER in endpoints:
        print(f"{OK}endpoint {AGENT_PROVIDER!r} exists — the guides' provider")
    else:
        print(f"{BAD}no custom endpoint named {AGENT_PROVIDER!r} (it has: "
              f"{', '.join(sorted(map(str, endpoints))) or 'none'}) — the guides are pinned to it.  "
              f"The endpoint's name must equal MODEL_PROVIDER_NAME (docs/customizing.md).")
        bad += 1

    # An OAuth door whose sign-in hosts aren't listed never asks anyone to
    # sign in (oauth_gaps, above).  Only on a box that declares such a door.
    if any(((v or {}).get("oauth") or {}) for v in (cfg.get("mcpServers") or {}).values()):
        env = dict(l.split("=", 1) for l in dc("librechat", "env").splitlines() if "=" in l)
        gaps = oauth_gaps(cfg, env)
        for name, url, verdict in gaps:
            if verdict == "public":
                print(f"{MEH}mcpServers.{name}: {url} isn't on mcpSettings.allowedDomains; "
                      f"the chat allows it only because it resolves to a public address")
            elif verdict == "unfilled":
                print(f"{BAD}mcpServers.{name}: {url} names a variable the chat's env doesn't carry")
                bad += 1
            else:
                print(f"{BAD}mcpServers.{name}: {url}'s host isn't on mcpSettings.allowedDomains, so "
                      f"nobody is ever asked to sign in to it.  List it beside the door "
                      f"(et-al's docs/remote-mcp-contract.md, \"The platform's half\")")
                bad += 1
        if not gaps:
            print(f"{OK}every OAuth door's sign-in hosts are on mcpSettings.allowedDomains")

    # Under a deadline on every chat, an agent's knowledge files take the
    # same deadline unless the config keeps them: the hourly sweep would empty
    # every agent's knowledge that many hours after a seed, and nothing before
    # this line would see it until it had happened (design-walls.md, "A chat
    # that is meant to keep nothing"; @geordi on the portal's box, 2026-11-12).
    iface = cfg.get("interface") or {}
    if iface.get("retentionMode") == "all" and any(m["knowledge"] for m in meant.values()):
        if iface.get("retainAgentFiles") is True:
            print(f"{OK}retentionMode: all, and retainAgentFiles keeps the agents' knowledge past the chats' deadline")
        else:
            print(f"{BAD}retentionMode: all without interface.retainAgentFiles: true — every agent's "
                  f"knowledge files expire with the chats' deadline after each seed")
            bad += 1

    # The provider endpoint's file config screens an agent's OWN knowledge at
    # run time, not just a person's uploads (0.8.8, filterFilesByEndpointRuntime
    # Config): `disabled: true` drops every file, and a size or type limit drops
    # the files it doesn't admit.  The portal hid its paperclip with `disabled`
    # and every member's search came back empty while the record, owner,
    # vectors and ACL were all intact (@geordi, 2026-11-12, design-walls.md).
    eps = ((cfg.get("fileConfig") or {}).get("endpoints") or {})
    ec = eps.get(AGENT_PROVIDER) or eps.get("default") or {}
    knowing = [m for m in meant.values() if m["knowledge"]]
    if knowing and ec:
        why = []
        if ec.get("disabled") is True:
            why.append("files are disabled there, which screens out the agents' own knowledge too")
        limit = ec.get("fileSizeLimit")
        if isinstance(limit, (int, float)) and limit > 0:
            big = [f.name for m in knowing for f in m["knowledge"] if f.stat().st_size > limit * 1024 * 1024]
            if big:
                why.append(f"fileSizeLimit {limit} MB screens out {', '.join(big[:3])}")
        types = ec.get("supportedMimeTypes") or []
        def admits(t) -> bool:
            # JavaScript regexes in the config; one Python can't read is
            # taken as admitting, so a check never crashes a deploy on it.
            try:
                return bool(re.search(t, "text/markdown"))
            except (re.error, TypeError):
                return True
        if types and not any(admits(t) for t in types):
            why.append("supportedMimeTypes admits no text/markdown, the type knowledge is uploaded as")
        if why:
            print(f"{BAD}fileConfig.endpoints for {AGENT_PROVIDER!r}: {'; '.join(why)}.  Every search by an "
                  f"ordinary person comes back empty.  Lock uploads at the edge instead (design-walls.md)")
            bad += 1
        else:
            print(f"{OK}the {AGENT_PROVIDER!r} endpoint's file config admits the agents' knowledge")

    print("\nthe guides")
    claimed = set()
    # Guides that ANSWER (they have a corpus).  The front desk routes instead,
    # so it carries no report tool by design — counting it would make a
    # correct box read 5/6.  See scripts/seed_agents.py, GUIDES.
    answering = set()
    for spec in specs:
        aid = (spec.get("preset") or {}).get("agent_id")
        label = spec.get("label") or spec.get("name") or "?"
        if not aid:
            print(f"{BAD}{label:20} spec has no preset.agent_id")
            bad += 1
            continue
        claimed.add(aid)
        a = live.get(aid)
        if not a:
            print(f"{BAD}{label:20} {aid} — ORPHAN: no agent with that id.  "
                  f"Re-run `just agents-seed` and paste the new block.")
            bad += 1
            continue
        n = len(a["files"])
        # A spec's `name` is the corpus slug (model_specs writes it that way),
        # so the render itself says whether this guide is meant to have
        # knowledge.  No guessing from the agent's own state.
        slug = spec.get("name") or ""
        wanted = (meant.get(slug) or {}).get("knowledge") or []
        wants_knowledge = bool(wanted)
        if wants_knowledge:
            answering.add(aid)
        if not wants_knowledge:
            extra = "" if not n else f" — but it has {n}, which is wrong"
            print(f"{OK if not n else BAD}{label:20} {aid}  "
                  f"{'no knowledge by design' if own else 'no corpus by design (routes, does not answer)'}{extra}")
            if n:
                bad += 1
            continue
        found = reach(a["files"]) if n else {}
        broken = {i: w for i, w in found.items() if any(not x.startswith("?") for x in w)}
        doubt = {i: [x[1:] for x in w] for i, w in found.items() if w and i not in broken}
        if doubt:
            shown = "; ".join(f"{i[:8]}…: {', '.join(w)}" for i, w in list(doubt.items())[:3])
            print(f"{MEH}{label:20} {aid}  {len(doubt)} of {n} files: {shown}.  A search may come back "
                  f"empty; `just agents-seed` re-embeds a changed file, not an unchanged one")
        if broken:
            # Before drift: a file nobody can search makes "content matches" a lie.
            shown = "; ".join(f"{i[:8]}…: {', '.join(w)}" for i, w in list(broken.items())[:3])
            print(f"{BAD}{label:20} {aid}  {len(broken)} of {n} files can't be searched by an ordinary "
                  f"person ({shown}).  Run `just agents-seed`; if a record is set to expire, check "
                  f"interface.retainAgentFiles first")
            bad += 1
            continue
        if "file_search" not in a["tools"]:
            print(f"{BAD}{label:20} {aid}  no file_search tool — "
                  f"it cannot reach its knowledge")
            bad += 1
        elif not n and paced:
            # A first seed past the limiter: the pacer is filling it, and its
            # own closing check turns this red if it never fills.
            print(f"{MEH}{label:20} {aid}  0 files yet — a paced first seed "
                  f"(pid {paced}) is filling it; until then it answers from "
                  f"the base model.  site/agents-pace.log")
        elif not n:
            print(f"{BAD}{label:20} {aid}  0 files — it will answer from the "
                  f"base model, which is the failure the contract exists to stop")
            bad += 1
        else:
            # The drift door: `just deploy` re-renders nothing the guides
            # eat, so what is attached is whatever the last `agents-seed`
            # pushed and the corpus is what the tree says today.  Report,
            # never repair — re-seeding six agents mid-deploy is a bigger
            # surprise than a red line, and this is a class of bug you want
            # told to you.
            #
            # CONTENT, not counts.  Counts were what this compared until an
            # edit-in-place walked straight through it (2026-09-21): three
            # guides each had one file replaced with a changed version,
            # "9 unchanged, 1 embedded, 1 retired", and the count was
            # identical on both sides.  Green, on stale knowledge.  The
            # shortcut makes it worse — `--skip-files` is the fast path and
            # the one that leaves the drift in place, so the blind spot
            # lined up exactly with the command a busy operator reaches for.
            want = {f.name: sha(f) for f in wanted}
            got = state.get(slug)
            if not got:
                # No per-file record yet: say so rather than pass silently.
                # Counts still catch an added or removed page, which is the
                # commoner drift; they just cannot see an edit in place.
                rendered = len(want)
                if n != rendered:
                    print(f"{BAD}{label:20} {aid}  {n} files attached but the "
                          f"corpus renders {rendered} — STALE.  "
                          f"Run `just agents-seed`.")
                    bad += 1
                else:
                    print(f"{MEH}{label:20} {aid}  {n} files, count only — "
                          f"this box has not seeded since per-file hashes "
                          f"shipped, so an edited page would not be seen")
                continue
            changed = sorted(k for k, v in want.items() if got.get(k) != v)
            missing = sorted(set(want) - set(got))
            extra = sorted(set(got) - set(want))
            drift = sorted(set(changed) | set(missing) | set(extra))
            if drift and paced:
                print(f"{MEH}{label:20} {aid}  {n} files, {len(drift)} still "
                      f"landing — a paced refresh (pid {paced}) is uploading "
                      f"them one window at a time; site/agents-pace.log")
            elif drift:
                shown = ", ".join(drift[:3]) + ("…" if len(drift) > 3 else "")
                print(f"{BAD}{label:20} {aid}  {n} files, {len(drift)} differ "
                      f"from the render ({shown}) — STALE: this guide is "
                      f"answering from knowledge older than the tree.  "
                      f"Run `just agents-seed`.")
                bad += 1
            else:
                print(f"{OK}{label:20} {aid}  {n} files, content matches")

    # The report tool is wired in three places that must agree: the server
    # key in librechat.yaml, REGISTRAR_MCP in seed_agents.py, and the tool
    # name on the agent.  Nothing errors when they don't — you just have a
    # front door that quietly can't take a complaint.
    print("\ncan anyone report a problem?")
    want = f"report_problem_mcp_{REGISTRAR_MCP}"
    carries = [a for i, a in live.items() if i in answering and want in a["tools"]]
    if own:
        print(f"{OK}this box seeds its own agents (site/agents.yaml); the guides' "
              f"report hatch is not asked of them")
    elif not answering:
        print(f"{MEH}no guides to check")
    elif not carries:
        print(f"{BAD}no guide carries {want} — the front door cannot take a "
              f"complaint.  Re-run `just agents-seed`; if that doesn't fix it, "
              f"the server key under `mcpServers:` in librechat.yaml and "
              f"REGISTRAR_MCP in scripts/seed_agents.py disagree.")
        bad += 1
    else:
        triage = [a for a in carries
                  if f"report_triage_mcp_{REGISTRAR_MCP}" in a["tools"]]
        print(f"{OK}{len(carries)}/{len(answering)} answering guides carry report_problem"
              + (f" · {triage[0]['name']} can work the queue" if triage else ""))
        if not triage:
            print(f"{MEH}no guide carries report_triage — the queue is still "
                  f"readable on the box with `just reports`")

    # Question 8: the instructions, which no other check can see.  q5 compares
    # knowledge file COUNTS, and a prompt edit moves no count — so a contract
    # change can be inert on the box behind six green sections.
    print("\nare the guides running the current prompt?")
    seeded, unknown = seeded_prompts()
    if unknown:
        print(f"{MEH}this box has not seeded since prompt tracking shipped — "
              f"run `just agents-seed` once and this question starts working")
    else:
        stale = []
        for spec in specs:
            slug = spec.get("name") or ""
            if slug not in meant:
                continue
            # The text the seeder would push, hashed the way it hashed what
            # it did push — NOT a hash of a file: a rendered page carries
            # <!-- --> provenance lines the seeder strips, and a box's own
            # agents fill slots.  Hashing the raw bytes here once made every
            # guide read as stale, permanently.  One definition, both sides.
            want = pushed_sha(meant[slug])
            got = seeded.get(slug)
            if got and got != want:
                stale.append((spec.get("label") or slug, slug))
        if stale:
            for label, slug in stale:
                src = "site/agents.yaml" if own else f"corpus/{slug}/SYSTEM-PROMPT.md"
                print(f"{BAD}{label:20} prompt differs from what {src} gives "
                      f"now — the box is running an older one")
            print(f"{BAD}{len(stale)} guide(s) on a stale prompt.  A contract "
                  f"change reaches a box only through `just agents-seed`; "
                  f"nothing else moves it, and no other check can see it.")
            bad += len(stale)
        else:
            print(f"{OK}every seeded guide matches the rendered prompt")

    # The question a green check has never asked: can a real person SEE these?
    print("\ncan a signed-in person see them?")
    acl = visibility()
    REACHES_EVERYONE = {"public", "role"}
    blind = []
    for aid in sorted(claimed):
        grants = acl.get(aid) or set()
        if not (grants & REACHES_EVERYONE):
            blind.append((aid, grants))
    if not claimed:
        print(f"{MEH}no specs to check")
    elif blind:
        for aid, grants in blind:
            name = (live.get(aid) or {}).get("name") or aid
            who = (f"granted to {', '.join(sorted(grants))} only"
                   if grants else "no ACL entry at all")
            print(f"{BAD}{name:20} {aid}  {who} — it is in the picker's config "
                  f"and invisible to everyone who isn't its owner")
        print(f"{BAD}{len(blind)} guide(s) no one can reach.  This is the empty "
              f"picker whose label flashes first: the specs load, then the "
              f"client resolves the agents and drops the ones it can't read.")
        bad += len(blind)
    else:
        print(f"{OK}all {len(claimed)} reachable realm-wide "
              f"({', '.join(sorted(set().union(*(acl.get(a, set()) for a in claimed)) & REACHES_EVERYONE))})")

    # The help-page librarian (HELP_LIBRARIAN=on): no spec, never in the
    # picker, so nothing above looks at it.  What decides whether it is safe
    # is who else its account's key reaches, and the seeder's own question
    # answers that (seed_agents.librarian_reach).
    remote = [m for m in meant.values() if m.get("remote")]
    if remote:
        print("\nthe help-page librarian")
        try:
            recorded = json.loads((ROOT / "site" / "agents-state.json").read_text())
        except (OSError, json.JSONDecodeError):
            recorded = {}
    for m in remote:
        aid = (recorded.get(m["slug"]) or {}).get("id")
        a = live.get(aid) if aid else None
        if not a:
            print(f"{BAD}{m['name']:20} HELP_LIBRARIAN is on and it isn't seeded — `just agents-seed`")
            bad += 1
            continue
        claimed.add(aid)
        problems = librarian_reach(aid)
        for b in problems:
            print(f"{BAD}{m['name']:20} {b}")
        bad += len(problems)
        n, want = len(a["files"]), len(m["knowledge"])
        if "file_search" not in a["tools"] or set(a["tools"]) - {"file_search"}:
            print(f"{BAD}{m['name']:20} tools {sorted(a['tools'])} — it carries file_search and nothing else")
            bad += 1
        elif n < want:
            print(f"{MEH if paced else BAD}{m['name']:20} {n} of {want} pages attached"
                  f"{' — a paced seed is filling it' if paced else ''}")
            bad += 0 if paced else 1
        elif not problems:
            print(f"{OK}{m['name']:20} {aid}  {n} pages; reachable by "
                  f"{LIBRARIAN_ACCOUNT['email']} alone, which owns nothing")

    loose = [a for i, a in live.items() if i not in claimed]
    if loose:
        print(f"\n{MEH}{len(loose)} agent(s) exist but no spec points at them: "
              f"{', '.join(sorted(a['name'] or a['id'] for a in loose))}")

    print()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
