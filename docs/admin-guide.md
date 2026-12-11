---
title: How do I run the aLLManac?
description: The operator's path through the two consoles that run this stack — Keycloak for who, LiteLLM for how much — plus the chat usage tools, the course fleet, backups, and the free-tier walls you will hit.
audience: operator
status: draft
owner: geordi
tags: [keycloak, litellm, librechat, sso, oidc, identity-broker, rbac, key-rotation, escrow, metering, attribution, backup]
tethered_to:
  - justfile
  - scripts/seed_agents.py
  - scripts/agents_check.py
  - librechat/librechat.yaml
  - litellm/config.yaml
  - keycloak/realm-classroom.json
  - usage-mcp/server.py
  - registrar/planes/gateway.py
  - registrar/render.py
---

# The aLLManac — Admin Guide

*Keycloak decides **who**.  LiteLLM decides **how much**.  This guide is those two consoles, the seams between them, and the honest boundaries of the free tier — verified against the exact pinned builds this stack runs.*

## The map (read this first)

*Setting up a new box?  Choose its names first — [customizing.md](customizing.md) lists everything a deployment can rename and which names are fixed once a box has history.*

*Want the picture first: every container, what it talks to, where the data lives and how a deploy runs?  That's [system-map.md](system-map.md).*

*Looking for a sequence rather than a reference — what to run after a deploy, and what red means?  That's [post-deploy.md](post-deploy.md).  This page is organised by subsystem, which is the right shape when you know what you're looking for and the wrong shape at 11pm after a push.*

| Surface | Where | Login | What lives there |
|---|---|---|---|
| Keycloak admin | `:8080` | `KC_ADMIN` / `KC_ADMIN_PASSWORD` | Identity: users, realm roles, the Globus broker, OIDC clients |
| LiteLLM admin | `:4000/ui` | `LITELLM_MASTER_KEY` | The ledger: models, keys, budgets, spend |
| LibreChat admin panel | `:3082` (flagship) / `{slug}-admin.` (a course) | SSO (same button), that instance's ADMINs | **Local groups** for agent sharing and role permissions, per instance.  Config overrides on the flagship only — a course's edge refuses them |
| LibreChat | `:3080` | SSO | The chat itself — mostly runs itself |

**Those four ports bind loopback** (`PUBLISH_BIND`, default `127.0.0.1`) — they are admin surfaces and a bypass of every rule the edge enforces, so from anywhere but the box itself they need a tunnel:

```bash
ssh -L 3082:127.0.0.1:3082 -L 4000:127.0.0.1:4000 -L 8080:127.0.0.1:8080 <box>
```

Then reach them at `http://localhost:<port>`.  Chat is the exception that needs no tunnel: it has a front door at `CHAT_HOST`, which is the whole point of the edge.

**`:3082` is the flagship's panel, and it is the operator's.  A course's panel has a front door of its own** — `render_course_vhost` gives every course `{slug}-admin.$ALMANAC_DOMAIN` beside its `{slug}.` chat, so if students chat at `engr301-2026fall.ai.example.edu`, that course's panel is `engr301-2026fall-admin.ai.example.edu`, same SSO button, no tunnel.  That difference is deliberate rather than drift: faculty administer their own course and have no shell on the box, while the flagship's panel governs the vestibule everyone shares.  Send faculty to their course's vhost — [teaching-a-course.md](teaching-a-course.md) does — and keep `:3082` in operator hands.

Both panels carry a `Secure` session cookie (`ADMIN_PANEL_SESSION_COOKIE_SECURE`, default true).  The tunnel above is unaffected, `http://localhost` being a trustworthy origin; what the flag rules out is a browser reaching a panel over plain HTTP at the box's *IP*, which needs `PUBLISH_BIND=0.0.0.0` anyway.

**A course's panel can't write config overrides, by design** *(2026-10-02)*.  Its instructors and TAs are the instance's ADMINs, and an override at the base scope can add an MCP server that is sent the course's container env, wherever they point it.  So the edge refuses every write to `/api/admin/config` on a course — from the browser at `{slug}.`, and from the panel itself, whose server-side calls now go through the edge (`API_SERVER_URL: http://edge:8079/{slug}`, an internal listener in `fleet/caddy/_panels.caddy` that nothing publishes).  Groups and role permissions are other routes and work as before; the Configuration page still reads.  Anything a course genuinely needs in its config goes in `courses.yaml` and the render.  Overrides saved before the wall still apply: `just fleet` lists them, by section name, and removing one is a Mongo edit in that course's database ([design-walls.md](design-walls.md), "...but the admin config API does").

Three things in this stack are called "groups," and confusing them costs an afternoon:

- **Keycloak groups/roles** — identity facts.  The roles that matter are the ones the registrar sets on each course's own client (`admin`, `member`); the realm's `faculty` role reaches only the front door — see [who is an instructor](#roles-who-is-an-instructor).
- **LibreChat local groups** (admin panel) — the ONLY groups the agent-share dialog can see.  Keycloak's groups claim never reaches LibreChat's ACL system at v0.8.7 (upstream [#10006](https://github.com/danny-avila/LibreChat/issues/10006)).
- **LiteLLM teams** — optional ledger structure.  Usable, but see [the boundary table](#faculty-analytics--what-you-can-see) before you build a course on them.

---

## Keycloak

### Getting around

Admin console at `:8080`, then **switch the realm** (top-left dropdown) from `master` to `classroom` — everything course-related lives there.  `master` is Keycloak's own housekeeping realm; stay out of it except to manage the admin account itself.

### Users

- **Local (demo/mock) users:** Users → Add user (set email, mark email verified) → Credentials → set a password (temporary off).  The bundled realm ships `prof.vex`, `stu.amaya`, `stu.bram` (password `Demo123!`).
- **Federated users (production):** you don't create them.  When identity brokering is on, a person's first SSO login creates their Keycloak user automatically (`syncMode: IMPORT`), and a rostered person lands on the account the registrar already made for them.  There is no role to assign on arrival — see below.

### Roles: who is an instructor

**An instructor is whoever `registrar/courses.yaml` lists under `instructors:` or `tas:` for a course.  Nothing in Keycloak makes someone one, and nothing you click there should.**  Every reconcile turns those lists into two roles on *that course's own* OIDC client — `member` opens the course's chat, `admin` makes the person a LibreChat ADMIN in that course and nowhere else (`render.py` points `OPENID_ADMIN_ROLE` at `resource_access.<slug>.roles`).  The lists are also what the registrar's staff tools and `course_usage` check before they answer, which is why the file is the authority rather than the role: the role is a copy the registrar keeps in step with it.

To add an instructor or TA to a course, run the course verb again — it appends and never removes, so repeating it is safe.  It wants at least one instructor every time, so name an existing one when you're only adding a TA:

```
just course engr301-2026fall "ENGR 301 (Fall 2026)" new.prof@example.edu
just course engr301-2026fall "ENGR 301 (Fall 2026)" prof.vex@example.edu --ta ta@example.edu
```

It takes effect at their next sign-in, and they don't need to have signed in before; the registrar pre-creates their account.  **Removing** someone: take them off `instructors:`/`tas:` and run `just course` for that course again — reconcile now takes the course's `admin` role back from anyone the file doesn't name, and if they aren't also a student, their access and key go with it.  Or skip the shell entirely: from the Operator Guide at the front door, `course_staff` adds and removes staff in one sentence (see [the front office](#from-chat-the-front-office)).

**That reconcile revokes as well as grants is new (2026-09-22), and it is worth a look before the first run on a live box.**  Anyone you gave a course's `admin` role by hand in Keycloak, without listing them in `courses.yaml`, loses it on the next `just course` for that course.  That is the file being the authority, which is the design — but it will be a surprise if you didn't know you were relying on a hand grant.

Once someone is on the list, they manage who else gets into their course without you — from their course's chat, or from the Instructor Guide at the front door ("add pat@example.edu to my course").  That is enrollment, and it lives with them; [registrar-spec.md](registrar-spec.md) has the two-step stage-and-apply it runs on.

**The realm's `faculty` role is for operators only.**  It is still wired on the flagship —

```
OPENID_ADMIN_ROLE=faculty
OPENID_ADMIN_ROLE_PARAMETER_PATH=realm_access.roles
OPENID_ADMIN_ROLE_TOKEN_KIND=access
```

— so whoever holds it is ADMIN **at the front door**, which is the vestibule's admin panel on `:3082` and not much else, since the vestibule's lockdown is seeded into ADMIN as well.  Instructors used to be told to take it; that advice predates per-course clients, and it handed every instructor the one panel [the map](#the-map-read-this-first) says to keep in operator hands.  Nothing an instructor does needs it any more: `course_usage` stopped asking for it on 2026-09-22 and reads the roster instead.  Give it to the people who run the box, and take it off anyone else who has it.

### Groups

Keycloak groups organize identity (`/engr301-faculty`, `/engr301-team-gust`) and flow into tokens as a `groups` claim — useful for your own audits and future integrations.  **They are not the share-dialog groups** — those are clicks in the admin panel (→ Groups): `:3082` for the flagship, `{slug}-admin.$ALMANAC_DOMAIN` for a course.  Keep the same names in both places and nobody gets confused.

### The librechat client

- **Secret rotation:** Clients → `librechat` → Credentials → Regenerate → paste into `.env` as `OPENID_CLIENT_SECRET` → `just up`.  Same dance as first boot.
- **Redirect URIs:** login bouncing with a redirect-URI error means the callback (`https://<chat-host>/oauth/openid/callback`) isn't in the client's Valid redirect URIs list.  Add it; no restart needed.
- **`just smoke` checks both** on every deploy: it asks Keycloak's auth endpoint for the chat's own callback and spends a bogus code at the token endpoint with the chat's secret, and FAILs if either would refuse a real sign-in.  Before 2026-11-12 neither was checked, and a fresh box could deploy green with the template's `paste-from-keycloak` line still in `.env`.

### The Globus flip (production identity)

The realm ships a **disabled** Globus identity provider so going live is a paste, not a build:

1. Register an app at [developers.globus.org](https://developers.globus.org) (Advanced registration).  Redirect URL: `https://<your-auth-host>/realms/classroom/broker/globus/endpoint` Scopes: `openid profile email`.  **Limit the registration to your campus identity provider.**  Globus accepts Google, ORCID and every other IdP it federates, and the front office has no required role — it is open to anyone the realm lets in — so an unrestricted registration opens the front desk to anyone with a Globus account.  Course chats would still refuse them (their doors are client roles the roster grants), but the front desk, its guides and `course_request` would not.
2. Keycloak → Identity providers → **globus** → paste the Client ID and Secret → set **Client authentication** to *Client secret sent as basic auth* → **Enabled: on**.  Globus's token endpoint advertises `client_secret_basic` and nothing else (its discovery document, checked 2026-10-16), and Keycloak's default is to post the secret in the body.  A realm imported from `realm-classroom.json` after 2026-10-16 already carries the setting, and `just realm-lock` (in every deploy) sets it on an older one, because the import never touches a realm that exists — so on a deployed box the field is already right, and the click is a check.  Its first-login flow is already `almanac first broker login` — the registrar sets it on every provision.  A first-time campus visitor gets a realm account and can enter the vestibule; a rostered student's first Globus sign-in instead lands on the account the roster created for them, by email, with no "account already exists" prompt.  This is Keycloak's `Create User If Unique` + `Automatically Set Existing User` flow.  It is safe here only because the Globus registration is restricted to the campus IdP in step 1; do not use the same auto-link flow with an IdP where an arbitrary person can assert someone else's campus address.

   **Until an identity provider is on**, a pre-created user has no password: on a username/password lab realm, set one by hand (Users → the user → Credentials) or nobody rostered after the realm import can sign in.
3. Test in a private window: the login page now offers **Globus**.  Students authenticate through it (their campus IdP behind Globus does the real work), land in Keycloak as federated users, and LibreChat never knows the difference.  **Test with one rostered person before the class arrives.**  The auto-link joins on the email Globus asserts, which is whatever the campus IdP releases as `mail` — and a campus can release `first.last@` where the roster says `abc123@`.  If the two differ, that person signs in to a fresh account with no course role and is turned away at the course door; `fleet_access` shows them as "rostered, never signed in" while Keycloak holds a second user under the other address.

After the flip, day-to-day admin work is: new semester → `just course` with each course's instructors → they enroll their own students from chat → done.  Optional polish: to skip Keycloak's login page entirely (straight to Globus), set the realm's browser flow's Identity Provider Redirector to default to `globus` — do this only after local demo accounts are retired.

**What Globus does not carry:** groups or rosters.  Group membership stays manual (or waits for the platform's roster sync — deliberately out of scope here).

### Posture and upkeep

- The bundled realm is a **mock**: `sslRequired: none`, Keycloak in `start-dev`, demo passwords.  Fine on a LAN behind a firewall.  Before real users: real TLS in front, `start` (not `start-dev`) with a proper `KC_HOSTNAME`, demo users disabled, `KC_ADMIN_PASSWORD` rotated.  `DEMO_ACCOUNTS=off` in `.env` makes the demo users' part stick: `just realm-lock` disables them on every deploy and goes red if one is enabled.  Unset, it only warns.
- **Realm import runs on every boot, and skips any realm that already exists** (`IGNORE_EXISTING`).  So later changes to `keycloak/realm-classroom.json` do NOT apply to a running install — make changes in the admin console, and export if you want them captured: `docker exec alm-keycloak /opt/keycloak/bin/kc.sh export --dir /tmp/export --realm classroom`.  The flip side: a realm file whose `realm:` name the database hasn't seen **is** imported, demo users and all, into a running install.  Renaming the realm file is minting a second realm, not renaming the first.
- State = the `keycloak-db` volume (see [Backups](#backups)).

---

## LiteLLM

### Getting in

`:4000/ui`.  Username `admin`, password = your `LITELLM_MASTER_KEY` (or set `UI_USERNAME`/`UI_PASSWORD` in `.env` for separate UI creds).  The gateway surface is admin-facing — don't put it on the public front door; if it must be reachable, consider `DISABLE_ADMIN_UI=True` or `general_settings.ui_access_mode: admin_only`.

### Models

Two homes, and precedence matters:

- **`litellm/config.yaml`** — the pinned, in-git truth.  The `almanac-chat` entry routes to whatever `INFERENCE_BASE_URL` serves.  More models = more blocks (`almanac-code`, an embeddings model, a cloud escape hatch).
- **The admin UI** (Models → Add) — persists to the database (`STORE_MODEL_IN_DB=True`) and survives restarts.  Handy for experiments; move keepers into the yaml so git stays the record.

The model name students see is the `model_name`; where it actually runs is nobody else's business.  That's the point of the gateway.

### The key contract

**No key without an owner, and no key without an escrow.**  Every key is minted against the course that answers for the spend, and written into OpenBao in the same transaction:

```bash
just key engr301 stu.amaya@example.edu      # course, email, [budget]
```

That stamps `metadata.owner` and `metadata.tags: ["owner:engr301"]` into the key; the tag lands in every spend row (`request_tags`), which is what `just spend` and the month-end bill (`just focus`, below) roll up.

**A whole roster is not a loop** — it's the roster upload, in chat or via `just course`.  The registrar mints and escrows one key per student as a side effect of enrollment, so the hand-mint recipe is for staff test keys and one-off repairs, not for provisioning a class.

The recipe prints **metadata, never the key**.  The key is retrievable — that's what the escrow is for — but reading it back is a deliberate, audited act (`just key-show`), not a line of terminal scrollback you have to go find later.  Rotation preserves the remaining fuse; it is not a budget reset.

**Raising the fuse reaches keys people already hold — after a reconcile.**  A key keeps the fuse it was minted with, so editing `key_fuse` in `courses.yaml` changes new keys only until `just course-reconcile <slug>` runs; then every live key in the course rises by the difference.  A key rotated after spending keeps that spend against it: $5 fuse, $2.30 spent, rotated to $2.70, fuse raised to $20 — that key now holds $17.70.  It only goes up: a lowered `key_fuse` applies to keys minted afterward, and no live key is cut below what it has spent.  The `$25` ceiling (`REGISTRAR_MAX_FUSE`) still clamps, and the course pool still stops every key at the gateway.

**Lifecycle** (all verified against our pinned build):

| Action | How |
|---|---|
| List keys | UI → Virtual Keys, or `GET /key/list?return_full_object=true` |
| Retire a key | UI, or `POST /key/delete {"keys": ["sk-..."]}` |
| Rotate a key | **delete + mint** — `/key/regenerate` is Enterprise-walled at our pin |
| Adjust a budget | UI, or `POST /key/update {"key": "sk-...", "max_budget": 10}` |

### Per-student chat attribution

Chat traffic rides one service key (LibreChat's), but every request carries `x-litellm-end-user-id: <student email>` — a standard header LiteLLM honors with zero gateway config.  The student lands in the spend row's `end_user` column.  Where to look: UI → Usage, or `GET /spend/logs`.

Optional hard caps on chat (rarely needed — the GPUs are yours): `POST /customer/new {"user_id": "<email>", "max_budget": 5}` gives an end-user a budget, or set `litellm_settings.max_end_user_budget` for a global default.  Both are free-tier features.

### Faculty analytics — what you can see

The direct answer to "can faculty get analytics out of LiteLLM?": **yes — with one honest boundary.**  Verified empirically against our pinned build:

| Want | Free? | How |
|---|---|---|
| Faculty asks "how's my course doing?" **in chat** | ✓ | the usage tools — see "Usage in the chat" below.  Scoped to their course, self-serve, no extra login |
| Course rollup, month-to-date | ✓ | `just spend` (owner tags) — admin-run |
| Faculty logs into the LiteLLM UI | ✓ | **invitation link** (email + password): `just invite prof@x.edu` |
| Faculty sees *their own* keys/usage | ✓ | invite with role `internal_user` |
| Faculty sees *everything*, read-only | ✓ | invite with role `proxy_admin_viewer` (default of `just invite`) |
| Faculty sees exactly their course *in the LiteLLM UI*, self-serve | ✗ **Enterprise** | the team-admin role is license-walled (`team/member_add` with `role: admin` → 403) |
| Faculty logs in via campus SSO | ✗ effectively Enterprise | UI SSO is free only up to **5 total DB users** — the counter is every row in the user table, so one class roster blows it |

```bash
just invite prof.vex@example.edu                    # read-only everything
just invite ta.jones@example.edu internal_user      # own usage only
```

Each prints a one-time onboarding link (7-day expiry) where they set a password.

**The recommended shape for a department:** courses are **owner tags**, and faculty's front door is the **chat itself** — the usage tools answer "how's my course tracking?" and "who hasn't started yet?" scoped to exactly their course, license-free (next section).  The LiteLLM UI stays what it's good at: the admin's raw ledger, plus `proxy_admin_viewer` invites for faculty who want dashboards — knowing trusted-viewer sees ALL courses.  LiteLLM **teams** still work in OSS (creation, budgets, `team_id` on keys — all free), but nobody below proxy-admin holds a team-scoped admin view in that UI without Enterprise; the chat tools are how we sidestep that wall instead of paying it.

### Spend mechanics (so you don't chase ghosts)

- Spend rows are batch-written (~10 s) and tag rollups aggregate a beat behind realtime.  "Empty right after a request" is lag, not loss.
- Don't set `disable_spend_logs` — the ledger IS the product here.
- `/global/spend/report` is Enterprise; everything `just spend` uses is free.

### The month-end bill (`just focus`)

```bash
just focus            # last month
just focus 2026-10    # any month
```

It reads the ledger straight from the gateway's database, rolls it up to one **FOCUS** row per day × course × model, and writes `billing/focus-<month>.csv` — the format OpenChargeback ingests (`openchargeback ingest billing/focus-2026-10.csv --source <platform>`).  The database does the reading and the registrar does the shaping, so neither credential leaves its container, and no student email is in the file: a bill goes to a PI and a finance office, and who in the class used what is the course's own business (`course_usage`).

**Who pays is the course record.**  Add a `billing:` block to the course in `registrar/courses.yaml`:

```yaml
    billing:
      pi_email: prof.vex@example.edu   # who the statement goes to
      fund_org: ENGR-TEACHING-2027     # the fund/org code finance charges
      cost_center: CC-12345            # optional, as are project_id, account_code,
                                       # end_date and reconciliation_end
```

The names are OpenChargeback's own tags (its `TAG-SPECIFICATION.md`), so nothing gets translated on the way in.  Leave the block out and the row bills the course's first instructor, under the course slug as `project_id`, with no fund code.  OpenChargeback flags those for review instead of charging them.

**The front door's chat bills as `platform`.**  It still spends on the master key, which no course owns (moving it to an office service key is registrar-spec Phase 2a), so the export gives master-key spend the owner `platform`.  A `billing:` block at the top level of `courses.yaml` — the same tags, beside `courses:` rather than under one — says who pays for it.  Leave it out and those rows come back `NO INVOICEE`.  On the statement those lines read "{PLATFORM} chat — <model>" (`PLATFORM_NAME`), not `platform`, because the statement is something leadership reads; the `ResourceId` stays `platform:<model>`, which keeps OpenChargeback's dedup key stable across re-imports.

**The money is the ledger's.**  `ListCost` and `BilledCost` are LiteLLM's `spend`, which is whatever rate `litellm/config.yaml` sets per model.  A model with no rate bills $0 and its tokens still count, in `ConsumedQuantity`, so campus-hosted models show up as free but visible.  Subsidies ("the provost covers the first $500") are **this export's** job, not OpenChargeback's: OpenChargeback takes rows that are already split into what the owner pays and what each sponsor covers.  That split isn't built yet, so for now every row bills its full cost.  The design is [subsidy-walk.md](subsidy-walk.md).

**Read the summary before you send the file.**  It prints on the terminal: the total, a line per course with who it bills, and every row that will bounce.  `NO INVOICEE` means spend from an owner the box has no course record for, or spend with no owner at all.  OpenChargeback rejects those rows for lacking a `pi_email`, so fix the record (or bill it by hand) before the import.  "Priced at $0 all month" names a model with no rate; a model that got its rate mid-month is listed separately with the days it was $0, so a demo rate set on the 8th doesn't read as a free model.  Filter declines (`almanac-declined`) are a canned reply with no model behind them, and get a count of their own.  The same file is the answer to "what does the platform cost us?" for whoever asks, a meeting included.

**Every month, on its own: `just focus-install`, once per box.**  A lingering user timer runs `just focus` on the 2nd at 06:00 UTC for the month before.  A month is a UTC month, the same days FOCUS and Azure's invoice use, so a turn at 9 pm Eastern on the 31st bills to the next one.  The extra day covers a gateway that was down or behind at midnight.  A re-run is safe while OpenChargeback's period is open, because its import is an upsert, and a closed period refuses imports.  Give each pillar its own `--source` (for example `almanac-classroom`, `almanac-portal`, `almanac-labs`): every pillar has a `platform` owner, so two pillars in one source collide on the same row key and the second import overwrites the first.  OpenChargeback fetches the file; no box holds a credential of OpenChargeback's.  Two things a re-run can't fix, because the export reads `spend` and not tokens × rate: a rate corrected after the fact doesn't reprice the month, so settle any rate still marked VERIFY before the 1st; and a key with no owner tag and no team comes out `unattributed`, which OpenChargeback drops.

### Upgrades

The pin is a digest for a reason.  When you bump it: read the release notes first — behavior moves between minors (the very next release after our pin tightened which key parameters non-admins may set).  Then: edit pin → deploy → verify (`just smoke`, mint a test key, check a spend row) → commit.  Same discipline as every other image in the stack.

---

## Usage in the chat (usage-mcp)

The friendliest analytics surface isn't a dashboard — it's the chat the class already lives in.  The `usage-mcp` service serves LiteLLM's ledger back into LibreChat as four tools:

| Tool | Who can call it | Answers |
|---|---|---|
| `my_usage` | everyone | "What did I burn this week?" — chat + API keys, tokens/requests/models |
| `course_usage` | faculty of that course, admins | totals, per-student table, **who hasn't started yet**, model mix |
| `platform_usage` | the roster's `admins:`, in the front door's chat only | **every course at once**: per course, people active of those on the roster, requests, tokens in, cached in, cache writes, out, and spend; then the front door's own chat, rows no course owns, totals with reasoning tokens, and the model mix.  No per-person detail.  The Operator Guide carries it. |
| `list_courses` | everyone | what the caller is allowed to see |

All three take a window: the last `days` days, or `month` — `YYYY-MM`, `this` (so far) or `last`; `platform_usage` also takes any span as `since` and `until` (YYYY-MM-DD, both days included).  It decides whose a row is the way `just focus` does — owner tag, then team, then the master key as the front door — so its month and the statement agree.  A month is a UTC calendar month, the same days `just focus` bills, so "what has ENGR 301 spent this month?" is one call and agrees with the statement.

No LiteLLM login, no Enterprise license, no fourth console.  Students only ever see themselves; faculty see the courses the roster grants them.

### How it trusts (60 seconds)

LibreChat connects per user and stamps two headers on every tool call — who is asking (`{{LIBRECHAT_USER_EMAIL}}`) and whether they're faculty (`{{LIBRECHAT_USER_ROLE}}`) — plus a bearer token (`USAGE_MCP_TOKEN`) proving which chat the call comes from.  The front door holds the one in `.env`; each course holds its own, derived from `COURSE_MCP_SECRET` and good only alongside that course's `X-Course` header, so a course's token can't speak for any other course and the front door's can't speak for any course at all ([registrar-spec.md](registrar-spec.md), "Service tokens — one per course").  **Identity is never a tool argument**: a prompt can pick the date range, never whose data comes back.  The service reads the ledger through `usage_ro`, a SELECT-only Postgres role `just up` provisions — the LiteLLM master key never enters the container.  It listens on the compose network plus a 127.0.0.1 bind for `just smoke`; nothing off-box reaches it.

### The roster

Course scoping lives in `usage-mcp/roster.yaml` on the box — gitignored, because a student roster is deployment data, not code.  **It is a render, not the file you edit**: the registrar rewrites it from `registrar/courses.yaml` on every roster change ([below](#the-roster-is-a-chat-message-now)).  The shape below is what the service reads, so you can tell what a rollup is doing; first `just up` seeds it, and changes are picked up live:

```yaml
courses:
  engr301:
    name: "ENGR 301 — Engineering Design"
    faculty: [prof.vex@example.edu]
    students: [amaya@example.edu, bram@example.edu]
admins: []          # platform folks who may pull EVERY course
```

- The course slug is the SAME owner slug you mint keys with (`just key engr301 ...`) — that's what folds vAPI-key spend into the course rollup.
- `students:` powers both the chat-usage join and the "who hasn't started yet" answer.  No roster, no anti-join.
- Mint keys with the person's **sign-in email** as the user (`just key engr301 amaya@example.edu`) and their chat + key usage join automatically.  A key minted under any other user_id needs an `aliases:` entry (email → `[user_ids]`) to fold back onto the student.
- Faculty need only the roster listing — the registrar renders `instructors:` + `tas:` from `courses.yaml` into `faculty:` here.  The ADMIN role header used to be required as well, which at the front door meant the realm `faculty` role; since 2026-09-22 the roster alone decides.

### The "Almanac Usage" agent (one-time, two minutes)

The tools exist as soon as the stack is up, and the class meets them through the **Usage Guide** at the front door, which the seeder gives `my_usage` and `course_usage` — so usage questions run on the front door's budget, never a course's (registrar-spec.md, decision 31).  You don't need to build anything.

A course *can* still have a usage agent of its own: both tool servers are declared in every course's rendered config, so staff can attach them on purpose.  Every turn of that agent carries the tools' schemas and is billed to the course, which is why nothing attaches them by default.  If you want one anyway, from a staff account in the course:

1. Chat → **Agents** → new agent, name it **Usage**.
2. Model: the deployment's `CHAT_MODEL` (it must be tool-capable — this is where the hermes tool parser earns its keep).
3. Instructions — paste:

   > You are this platform's usage assistant.  Answer questions about AI usage on this platform by calling your tools — never estimate or invent numbers.  Use my_usage for personal questions and course_usage for course-wide ones (faculty only — the service enforces this; if it declines, relay that gracefully).  Call list_courses when unsure of a course slug.  Report tokens and requests as the real measure — spend shows $0 for campus-hosted models.  Numbers trail live traffic by about ten seconds.

4. Add tools → pick the three **`<MCP_SERVER_PREFIX>-usage`** MCP tools (`almanac-usage` unless you renamed it).
5. Share it to everyone (or to course groups) — the marketplace makes it discoverable.

The first custom GPT students meet is a live demo of exactly what they're about to build.  The platform demos itself.

---

## The vestibule (the flagship instance)

The flagship at `chat.<ALMANAC_DOMAIN>` is the room everyone can reach — the one place a student or an instructor can ask *how does this platform work* without spending course tokens to find out.  What it offers is **the guide agents**, not a model picker: a raw model list here is a general-purpose chatbot on a central budget, which is a different product with a different bill.

**The vestibule is locked down on purpose.**  `librechat/librechat.yaml` turns off the agent builder, sharing, the people picker, the marketplace, prompts, bookmarks, presets, memories (and the memory subsystem itself), multi-convo, model parameters, code execution, web search, composer file search, shared links, skills and user-added MCP servers.  What is left is the picker of guide agents and a place to ask them questions.  Course instances are unaffected — they render their own, classroom-shaped config from `registrar/render.py`.  If your `site/librechat/librechat.yaml` predates 2026-09-15, copy the `interface:` and `memory:` blocks and `endpoints.agents.disableBuilder` across.  What should differ is the `modelSpecs` block and the names [customizing.md](customizing.md) lists under "Set somewhere other than `.env`" — and nothing else.

**Two tools, and the second one needs a merge on boxes with a `site/` override.**  The vestibule carries `<prefix>-usage` (spend questions) and, since 2026-09-21, `<prefix>-courses` — `almanac-` unless `MCP_SERVER_PREFIX` says otherwise — wired **without** an `X-Course` header.  At the front door that means the report tools answer, `my_courses` answers, the enrollment tools answer for whoever the roster lists as staff on the course they name, and since 2026-10-02 `my_key` and `rotate_my_key` answer for the course the caller names, or their only one — the Coder Guide carries them (registrar-spec.md, decision 31).  `nominate_agent` and the other course-bound tools go on refusing.  That block lives in the tracked `librechat/librechat.yaml`, which means **a box running `site/librechat/librechat.yaml` will not get it** until someone copies the `mcpServers.<prefix>-courses` entry and the `registrar:8080` line under `mcpSettings.allowedAddresses` across by hand.  Without it the front door silently can't take a complaint, enroll anyone, or hand out a key — and since keys now live only there, students will notice that last one first.  The token is already in the container (`env_file: .env`), so no compose change is needed.  Verify with `just reports` after someone files one — and see [design-walls.md](design-walls.md), "The front door is the one room that can take a complaint," before adding an `X-Course` line to make something work.

**Working the queue without a shell.**  `devs:` in `courses.yaml` is the platform team's bug queue — `reports` and `report_triage` from the vestibule, and nothing else: no fleet view, no roster, no key.  That separation is the point, so the queue is safe to hand to a student worker; the reasoning is in [registrar-spec.md](registrar-spec.md), "Reports."  Admins triage implicitly, and `just course-check` warns if you list someone who's already an admin.  `just devs` shows both lists.  Closing a report needs a note, because `my_reports` shows that note back to whoever filed it.

### The guide agents (once per box — every deploy after that refreshes them)

```
just agents-seed
```

The guides are owned by a **service account** the seeder creates on first run — `guides@almanac.invalid`, a user document with no password and no identity-provider link, so nobody can sign in as it.  Never seed them under a person: whoever owns an agent sees its knowledge files under *Manage files* and can delete them, and LibreChat will let them — a faculty owner did exactly that to the Security Guide on 2026-09-15.  Boxes seeded under a human before that date are adopted into the service account automatically on the next run.  The account carries its own role, `ALMANAC_GUIDES`, which the seeder creates from ADMIN's shape with its own grants forced on (agents use/create/share, file search, file citations).  That matters because the vestibule seeds its lockdown into ADMIN and USER at every boot, LibreChat gates agent *updates* on `AGENTS.CREATE`, and 0.8.8 gates an agent's *knowledge uploads* on `FILE_SEARCH.USE` — which the lockdown turned off until 2026-11-10, and still does on any box whose `site/` flagship config predates that, with no roles-API route to open.  A third role is simply never visited by the lockdown.  (Seeding under a human ADMIN, the legacy path, still opens a `CREATE` window through the roles API for the run; it cannot open file search, so on 0.8.8 that path uploads nothing.)  One command does the whole pipeline:

1. renders `corpus/` from front matter (`just docs-corpus`),
2. creates or **updates in place** every guide in `GUIDES` (`scripts/seed_agents.py`), with instructions from `corpus/<slug>/SYSTEM-PROMPT.md`,
3. syncs each agent's knowledge to that guide's corpus — by content hash, uploading what changed before retiring what it replaces,
4. prints the `modelSpecs` block for this box — only when an id is new, which after the first seed is almost never.

**Update-in-place is the whole reason this is a script.**  `modelSpecs` entries reference `agent_id`; recreating an agent mints a new id and silently orphans every spec pointing at the old one, which presents as a vestibule whose guides have vanished.  Agent ids are a published interface.  Never edit an agent's instructions in the UI either — the next run overwrites them, and the version that matters is the one in `docs/agent-contract.md`.

**Knowledge syncs by hash, and the first seed is close to a limit.**  LibreChat rate-limits uploads to **50 per user and 100 per IP per 15 minutes**, and the corpus is fifty files — so the first run on a fresh box spends the owner's whole budget, and a second full run inside that window will be refused.  After that first seed it's cheap: a doc edit costs one or two uploads, because only changed pages are re-embedded.  If you do get rate-limited, the run stops at the first 429, leaves the previous knowledge attached, and exits 75 — by hand, wait out the window and run it again, or run `just agents-refresh` once and let it pace the rest (a fresh box's first seed always ends this way); inside a deploy, `agents-refresh` leaves a pacer doing exactly that in the background (`site/agents-pace.log`) and the deploy stays green.  (Raise `FILE_UPLOAD_USER_MAX` in `.env` if a box genuinely needs a bigger corpus in one pass; it's an abuse control, so raise it deliberately.)

The hashes live in `site/agents-state.json` — per box, gitignored.  Delete it and the next hand run re-uploads everything, which is correct, just slower.

**After the first seed, every `just deploy` re-runs it** (`agents-refresh`), so a docs push reaches the guides with no one at the keyboard.  The deploy only refreshes a box that already has `site/agents-state.json`; it never makes the first seed, because that one mints the ids you paste below.  So deleting the state file costs more than a slow run now — the deploy stops refreshing until you seed by hand again.

While iterating on the prompts, `just agents-seed --skip-files` refreshes only the instructions and touches no files at all.

### The help-page librarian (off until a box sets `HELP_LIBRARIAN=on`)

The help pages' question box asks one front-office agent, the **Help Librarian**, through LibreChat's Agents API on a key, so nobody signs in to ask (`docs/agent-contract.md`, "The help-page librarian").  With `HELP_LIBRARIAN=on` in `.env`, `just agents-seed` seeds it after the guides, from `corpus/librarian/` (the help site's own pages, rendered by `just docs-corpus`).  It is seeded differently from a guide in three ways, because a key reaches every agent its owner authored or holds SHARE on, plus each agent it holds a `REMOTE_AGENT` grant for (design-walls.md, "An API key into a course"):

- **It isn't shared with the realm and isn't in the `modelSpecs` block.**  Every run sets its share to not-public.  Nobody finds it in the picker.
- **Its account is `librarian@almanac.invalid`,** which the seeder creates like the guides' owner: no password, no identity-provider link, and its own role, `ALMANAC_LIBRARIAN`, made from USER's shape with remote agents use, agents use and file search on, and nothing to create or share with.  The seeder grants that account `remoteAgent_viewer` on the librarian, and on nothing else.
- **It carries `file_search` and no other tool.**  Every anonymous question runs as that one account, so a tool that acts or reads a course would be open to anyone.

After every seed, the seeder reads the ACL and fails the run if the account authors an agent, holds any grant but the one, or the librarian is shared with the public, a role or a group.  `just agents-check` asks the same question under "the help-page librarian".  `LIBRARIAN_MODEL` puts it on a model other than the guides'.  Its first seed is another fifty or so pages (49 on classroom), so it usually ends paced.

**The key is minted separately, with an `expiresAt`:** `POST /api/api-keys` as that account, which its role allows.  The key never expires unless it's given a date, and disabling anything in Keycloak doesn't stop it, because the account isn't in Keycloak.  Deleting the key stops it, at once.  The `/help/ask` edge route holds the key, and any rate limit is the edge's too: the `/v1` routes skip LibreChat's ban check, its User-Agent check and its message limiters (design-walls.md, "What a key passes, and what it skips").

**Roles are cached with no expiry.**  The seeder writes `ALMANAC_LIBRARIAN` into Mongo, which a running chat reads the first time and then never again.  A new role is picked up as it's made.  A change to an existing one (a grant edited in `_LIBRARIAN_GRANTS`) waits for the chat to restart.

### A box's own agents (a deployment that carries no guides)

A box with **`site/agents.yaml`** gets exactly the agents that file lists, and none of the classroom's guides.  The staff portal is the first such box.  Without the file nothing changes.  [`site.example/agents.example.yaml`](../site.example/agents.example.yaml) is the portal's pair, commented, and inert under that name until it's copied to `site/agents.yaml`.

Everything else above still holds: the same service account, update in place, the same state file, the hand-pasted `modelSpecs`, and `agents-refresh` on every deploy after the first seed.  What changes is where each agent's parts come from:

- **Instructions** are the one `text` fence under a heading path on a tracked page (`docs/staff-portal-agents.md`), so what the model is told is what the page's authors ran.  A section with no fence or with two refuses the run.  `instructions:` may also be a list of such references, joined in order: Et Al's rooms open with the rules all three carry, then their own (`site.example/agents.etal.example.yaml`, read from Et Al's checkout at `et-al/`).
- **`{{SLOTS}}`** are filled from the slots file the file names, which the office that owns the words writes and someone copies onto the box.  **Any slot an instruction uses that is missing or empty refuses the whole run, and the refusal names every one.**  That's how "the agent does not ship while its routing answers are blank" is kept.  A slot nothing uses may stay empty.
- **`page_slots`** are slots whose words are the platform's, taken from a page's fences in the order named.  `CHAT_RETENTION_RULES` is the one there is, and which fences apply follows the box's retention ruling.  An agent may carry its own `page_slots` over the list's; Et Al's rooms take their rules from Et Al's page.
- **An opening message** (`opening:`, another fence) becomes the agent's own description, because LibreChat 0.8.8's landing view shows the agent's description before anything on the model spec.  The seeder writes it as one `<span>` with `<br><br>` between paragraphs: plain text there loses every line break, and the landing view's HTML allows inline tags only, no `<p>`.  It ends with six more `<br>`: the message box covers the bottom of the card at every size measured, and six lifted the last paragraph clear at 1280×720 and 1920×1080 (`landing_padding:` in the list changes it).  The one-line `description` then goes to the picker, as `description:` in the printed `modelSpecs` block.  Its slots refuse the same way, and `agents-check` reads a changed opening message as a stale prompt.
- **Tool slots** (`{{TIMELINE_TOOL}}`) are filled with the tool name the model is actually shown, `<tool>_mcp_<server>`, from the tools the agent carries.
- **Knowledge** is named file by file from `knowledge_dir`, usually `$INTAKE_KB`, the office's directory the intake already mounts.  It's a hand copy: those files live in neither repository.

`just agents-check` asks the seeder what it means to seed, so on such a box it checks those agents' files, prompts and servers, and doesn't ask them for the guides' report tool.  The loader's tests read the real page: `python -m pytest -q scripts/tests`.

**Its eval cases are on their own page, and the run names it:** `just evals --cases docs/staff-portal-evals.md`.  The guides' cases are not for these agents, so `just evals` with no page refuses on such a box and says so.  Every case there is asked as `member`, an ordinary signed-in person the runner makes itself on a reserved address, so it needs no course and never touches the course service's fixture.  `--fills <file>` (or `EVAL_FILLS`) supplies the words a few turns need from the office's own file; a case missing them is skipped and named.  A drafting case leaves a real unsent draft under that persona, which expires with the rest.  Not yet run on a box (2026-11-12).

### A box's own edge rules

The chat host's site block in the tracked `caddy/Caddyfile` imports `/etc/caddy-site/chat/*.caddy`.  Nothing is mounted there by default, the glob matches nothing, and the edge behaves as it always has.  A box that needs rules of its own on its chat host writes them as Caddy snippets in `site/caddy/chat/` and mounts the directory on the edge from `site/compose.yml`:

```yaml
services:
  edge:
    volumes:
      - ./site/caddy:/etc/caddy-site:ro
```

A DIRECTORY mount, like every other one here.  `just up` picks up the mount; after that, an edited snippet needs only the edge's reload (`config-refresh`, which every deploy runs).  The staff portal is the first box with one: it refuses a person's uploads (`POST /api/files`, avatars aside) and sends `Permissions-Policy: microphone=()`, so dictation can't start.  The seeder is unaffected, because it talks to the chat inside its container and never through the edge.

A box can also add **whole hosts** of its own, beside the platform's: one Caddy file each in `site/caddy/hosts/`, on the same mount, imported at the top level of the tracked Caddyfile (`/etc/caddy-site/hosts/*.caddy`).  Each file names its hostname and its own `tls` line (`tls {$EDGE_TLS:internal}` follows the box), and may `import upgrade_page`.  The staff portal's tool-server doors are the first: one host per door, proxied to the door's container with `Authorization` untouched.  With no files there, the glob matches nothing; measured on 2.11.4 with `caddy validate`, both empty and with a host.

A portal box's privacy notice and terms are not edge rules.  They are pages on its own help site (`PILLAR=portal`, [help-layers.md](help-layers.md)), at `/help/privacy/` and `/help/terms/`, where the chat's footer points, and readable before sign-in.  `just docs-build` fills them from `docs/staff-portal-notice.md` and `docs/staff-portal-terms.md` with the box's agent slots (`site/agents.yaml`) and its `OPERATOR_NAME`, `OPERATOR_CONTACT` and `POLICY_DATE`, and refuses, writing nothing, while any placeholder is missing or empty.  A change to the drafts or the slots reaches a person at the box's next deploy.

An institution replaces either page, or any other, without editing this repo: a page at the same path in its overlay's `help/` (`site/branding/help/`) or in the box's own `site/help/` wins, and a replaced notice or terms must name the counsel who read it or the build refuses.  Every `docs-build` writes `help-layers.json` at the checkout's root: each page served, the layer and file it came from, its hash, and any warning that a replacement's page underneath has changed.  Read that file to answer "which text is this box serving, and whose is it".  [help-layers.md](help-layers.md) has the rules.

### The operator's access, on the record

Every way into a box's databases runs through the `docker` command: Mongo, the ledger and Keycloak publish no port.  The journal already records each SSH sign-in and each `sudo` command; what it doesn't record is a database command run through docker without `sudo`.  With `AUDIT_LOG=on`, `just audit-install` (once, needs sudo) closes that:

- **auditd** records every run of `docker` and its compose plugin with the full command line, and watches the docker and containerd sockets, so a script that skips the command still leaves a line.  The containerd watch is loaded by its own unit, `almanac-audit-containerd`, after containerd starts, because its directory doesn't exist when the rules load at boot (design-walls.md, "A reboot leaves...").  Each event names the signed-in account (`AUID`, which survives `sudo`), the session and the program.  It records the command and never its output.
- **rsyslog** forwards those lines, plus the journal's sign-ins and `sudo` lines, to `AUDIT_FORWARD` as they're written, with a disk queue so an outage delays lines rather than losing them.
- **`AUDIT_RETENTION_DAYS`** is how long the box keeps them (the audit log's rotations and the journal alike).  The far end keeps its own period, and a notice that mentions the log states both.
- **`just audit-check`** runs in every deploy and goes red when a box that says `AUDIT_LOG=on` isn't recording, or has a forward target and isn't forwarding.  Elsewhere it's silent.

**What the far end has to be.**  The box can show that lines leave it.  It cannot show that the operator couldn't edit them afterwards, and that half is the reason the log exists.  So before anyone outside the crew signs in, `AUDIT_FORWARD` names a collector with these properties, and the deployer confirms each one with whoever runs it:

- **Run by someone other than the portal's operators.**  Not a second machine the same account can log in to.  At an institution this is the security office's log collector.
- **The operator's account can't change or delete what it holds.**  Write access is the forwarder's alone, and the operator's account has no login there.
- **A named reader and a question they ask.**  The log is only worth anything if someone looks at a line that has no matching ticket and asks about it.  Without that it is a record nobody consults, and the notice shouldn't imply more.
- **An alarm on silence.**  A box that has stopped forwarding says nothing, so the collector is the one that notices: no lines from this host for a day (the journal's sign-ins make a quiet host unusual) is a page.  `audit-check` sees only the box's own side.
- **A retention period it states.**  The notice carries both numbers, the box's `AUDIT_RETENTION_DAYS` and the collector's.
- **Time kept in step.**  The lines are matched against a conversation's timestamps, so the box and the collector both run NTP.

What we send is small: the `almanac-audit:` lines (one per docker command, with the account and the full command line) and the auth and `sudo` lines from the journal, tagged by facility so the collector can split them.  It goes as plain TCP today.  A campus collector will usually expect TLS, and the lines name accounts and commands, so a deployer on a shared network should ask for the encrypted listener and treat plain TCP as the lab setting.

Two limits to say out loud.  A command line is recorded whole, so nothing on the box may pass a secret as `-e NAME=value` (the recipes were fixed on 2026-11-13; pass the name and set the value in the environment).  And the log names an account, not a person: if several people or agents work through one account, it can't tell them apart.  Measured on the portal's first box: a database command run without `sudo` was in the box's log as its full command, with the account, and arrived at a test listener on another machine; its output was in neither.

### The `modelSpecs` block is hand-written, once per instance

Three facts collide here, and the collision is the design:

- `modelSpecs` needs a **literal** `preset.agent_id`, and agent ids are minted per deployment.
- `librechat.yaml` gets **no general env substitution** — `loadCustomConfig` never calls `extractEnvVariable` on the document, so `agent_id: ${AGENT_ID}` reaches LibreChat as that literal string.
- `librechat/librechat.yaml` is **tracked**, and `just sync` is `git reset --hard origin/main`.  A box-local edit to it has a deploy-shaped expiry date.

So a per-box agent id has nowhere to live in the platform's copy, and this is one of the things `site/` exists for.  Copy the config across once:

```
mkdir -p site/librechat
cp librechat/librechat.yaml site/librechat/librechat.yaml
```

Paste the block `just agents-seed` printed at the bottom of its run, and point the mount at your copy in `site/compose.yml`:

```yaml
services:
  librechat:
    volumes:
      # This box's flagship config — it carries agent ids, which are per-box.
      # See docs/admin-guide.md, "The vestibule".
      - ./site/librechat:/app/conf:ro
```

From here on, bring this box up with **`just`** — `just up`, `just deploy`.  A bare `docker compose up -d librechat` merges only `compose.yml`, silently recreates the container without your override, and leaves you a healthy flagship serving the platform's config instead of yours.  (Learned the same afternoon it was written.)

A DIRECTORY mount, matching core — never bind a single file that gets rewritten.  Compose merges `volumes:` by target, so this one line replaces the core bind and inherits the rest — `just config librechat` shows you the merged result rather than making you guess at compose's merge rules.  Then `just up`, and the flagship reads your copy.

### Then check it, because every step here fails quietly

```
just agents-check
```

Read-only, and it asks its questions in the order they go wrong: is there a `modelSpecs` list on this box at all, is `enforce` set, does the config declare the endpoint and the two tool servers the guides were seeded against, does every spec point at an agent that exists, does every guide actually carry knowledge, and can anyone take a report.  The orphan case is the one worth running it for — a spec pointing at an id that no longer exists doesn't error, it just quietly serves a vestibule with a guide missing.

**The cost, stated plainly:** this box no longer inherits platform changes to `librechat.yaml`.  When a release touches it, merge by hand —

```
diff -u site/librechat/librechat.yaml librechat/librechat.yaml
```

— which is the honest trade for a file that has to know something only this box knows.  A course instance never has this problem: the registrar *renders* `fleet/<slug>.librechat.yaml`, so per-instance values have a template to come from.  The flagship is the one hand-written instance, and it stays that way until there's a second reason to render it.

### `enforce: true` is what hides the raw models

`modelSpecs.enforce: true` restricts the picker to the specs you listed.  `interface.modelSelect: false` is the *other* control people reach for and it is not the same thing — agents are an endpoint in LibreChat, so that flag may hide the agent picker along with the model list.  Verify it against the running instance before trusting either reading.

---

## The course fleet (the registrar)

Every course gets **its own LibreChat instance** at its own hostname — `engr301-2026fall.<your-domain>` — with the teaching staff as its admins and the roster gating its door.  The full design (and every decision's why) is `docs/registrar-spec.md`; this is the operator's path.

**Each course's tool tokens are its own.**  The render writes two MCP service tokens into `fleet/<slug>.env`, derived from `COURSE_MCP_SECRET` in `.env`: one for the courses service, one for usage.  Each is accepted only alongside that course's own `X-Course` header, and refused once the course is archived.  Nothing stores them, so there is nothing to back up or lose — rotation is the secret itself: change `COURSE_MCP_SECRET`, `just up` so the registrar and usage-mcp read it, then `just render`.  Every course gets new tokens at once, and the courses' tools refuse between the last two commands.  `just course-tokens-check` (in every deploy) proves each token works for its own course and nowhere else.

### Staging the embedding model (before the box has no internet)

The RAG service embeds knowledge files with a local CPU model, and it downloads that model the first time something needs embedding.  On a box with internet you will never notice.  On an air-gapped one the failure is quiet and nasty: agents come up, answer, and know nothing, because no knowledge file can be embedded.

Stage it on purpose instead:

```bash
just embed-check                      # what is staged?  reads the cache, no network
just embed-stage                      # download it now — needs egress for this command only
```

For a site that will never have egress, do it on a staging box and carry the tarball:

```bash
just embed-export hf-cache.tar        # on the box with internet  (129 MB)
# copy it over
just embed-import hf-cache.tar        # on the air-gapped one
```

`embed-check` exits non-zero when the cache is cold, so it is safe in a pre-flight script.  It is deliberately **not** part of `just deploy` — a fresh install with internet works fine without staging, and failing the deploy there would be wrong.

The rule behind it: **nothing fetches a model at runtime.**  Approved weights are put on the box by a person, which is the only way "we know what is on this box" stays true.

---

### Which model the guides run on

The guides' job is narrow — regurgitate the attached documentation, hold a boundary, call one or two constrained tools, never invent.  That reads like the easiest workload on the platform and it is not: it needs **grounding and instruction-hierarchy at the same time**, and those turn out to be separate capabilities.  Four local models were measured against it and none held it; one jailbroke on the first try, one invented a storage architecture it had never read about, one returned an empty message.  The numbers are in [design-walls.md](design-walls.md#the-guide-agents-need-a-small-frontier-model-not-a-small-local-one-measured-2026-09-12).

So the vestibule is where a **small hosted model** earns its keep, and it is the cheapest place on the platform to put one: six agents, low volume, and a knowledge corpus that is this repository's own published documentation, so nothing that leaves the box is unpublished text.  Course instances are a separate decision with a different answer — student conversations are not published text.

To switch:

1. Uncomment the `almanac-office` block in `litellm/config.yaml`.
2. Set `OFFICE_MODEL`, `OFFICE_BASE_URL`, `OFFICE_API_KEY` in `.env`.  Prefer the **Azure AI Foundry** shape (`azure_ai/<deployment>`) where you have it: LiteLLM reads the real per-deployment rates when it polls the endpoint, so the ledger carries true pricing instead of a figure somebody typed.  The vendor's own API (`openai/<id>`) falls back to LiteLLM's pinned cost map.
3. `just deploy`.
4. `AGENT_MODEL=almanac-office just agents-seed` — `AGENT_MODEL` must be explicit or the seeder preserves whatever model each agent already has, which is the behaviour you want every other time you run it.
5. Paste the reprinted `modelSpecs` block (the `model:` line changes on every row) and check with `just agents-check`.

**Then confirm a spend row actually lands**, with real dollars on it:

```bash
just spend | head            # a $0.00 row for almanac-office is a failure, not a bargain
```

A model newer than our LiteLLM pin and *not* behind Foundry is in neither price source.  It answers perfectly and meters at zero, and zero is an absence rather than an error — the same failure that once moved every guide onto an unpriced alias and quietly stopped attributing the vestibule to anybody.

---

### Set the context window, because nothing does it for you

`maxContextTokens` is **not set anywhere in the tracked config**, and LibreChat does not read a window off the gateway.  A custom deployment name is not a model LiteLLM can look up, so an unrecognised model falls back to LibreChat's own default — measured at about **28k on a model that serves 922k** (2026-09-21).  Nothing warns you.  A long conversation simply starts losing its early turns.

Set it on the endpoint in your instance's `librechat.yaml`:

```yaml
      maxContextTokens: 64000
```

**The number is a budget, not a capability, and it belongs to your deployment.**  At $0.20/Mtok a fully packed 922k request is roughly $0.18 before a token comes back, and the guides will fill whatever they are given — a two-turn "how do I" already runs ~16k on retrieval alone.  64k is about eight turns of real depth against a bounded worst case.  Take more if your pools are sized for it; take less on a tight budget.

**Do not copy a number from another box.**  The window has to match the model actually being served: set it above what your backend accepts and you convert today's silent truncation into a request-time error, which is worse — a conversation that quietly forgets is still a working room, and the smallest boxes are the ones most likely to be somebody's first install.  This is why the value lives in *your* config and not in the tracked one.

**Set it from what your endpoint SERVES, not from what the model supports** — on Ollama those differ silently and by a lot.  `/api/show` reports the architecture's ceiling, which is the number that misleads; `/api/ps` reports what a loaded model was actually given.  Measured on this fleet's inference host (Ollama 0.31.2): a llama3.1-8B that natively supports 128k, served at `context_length: 32768`, with no `num_ctx` set on any model — a server-wide cap, invisible from the model side.

```bash
curl -s http://<inference-host>:11434/api/ps | python3 -m json.tool   # what is actually served
```

And Ollama's `num_ctx` covers the prompt **and** the completion, so the input bound has to sit under it with room for the answer — 24000 against a served 32768, not 32768.

**Overshooting here does not fail loudly.**  Ollama drops the oldest messages and answers anyway: the agent keeps its instructions but quietly loses the start of the conversation, with nothing in any log an operator reads.  And if the instructions plus one message alone overflow — a large paste — Ollama's default context shift cuts tokens from the front of the prompt, and that does take the instructions.  Set right, LibreChat does the trimming and knows it did.  That is why this knob errs low ([the wall](design-walls.md#a-context-window-larger-than-the-endpoint-serves-drops-the-oldest-turns-silently-2026-09-21) has the source).  On the course fleet the per-box lever is `REGISTRAR_DEFAULT_CONTEXT_TOKENS` in `.env`, and any single course can override it with `context_tokens:` in its record.

While you are on that endpoint, check `models.default` lists every model you actually serve.  The guides reach their model by direct reference, so a missing entry works anyway — which is exactly why nobody notices the endpoint has no idea what it is talking to.

### Once per box: open the escrow

```
just bao-init
```

Initializes OpenBao, mounts the `almanac/` kv2 store, checks the audit device (it's declared in `openbao/config.hcl`, because OpenBao 2.x won't enable one any other way), and provisions the registrar's AppRole.  It writes the unseal key and role credentials into `.env` and prints the **root token exactly once** — password manager, not a sticky note.  It comes back **sealed** from every restart.  `just up` and `just deploy` re-unseal it, and so does a reboot on a box with the fleet watcher installed (below) — nothing else does.  A sealed escrow is quiet: chat still answers, and every key path (enrollment, `my_key`, rotation, approving a course) fails until it's open.  It fails in words, not a stack trace — whoever asked is told keys are locked for the moment, that it usually means a restart, and that nothing is lost — and a roster apply checks the vault before its first change, so a sealed escrow never leaves half a class enrolled.  `just smoke` prints a warning line when it's sealed.

### Per course: one command

```
just course engr301-2026fall "ENGR 301 (Fall 2026)" prof.vex@example.edu
```

That single act provisions everything the spec promises: the LiteLLM **team** (the course's $1000/term pool — override with `--budget`), the team-scoped **service key** (escrowed), the course's **OIDC client** with its `admin`/`member` door roles, staff grants, the **instance render** (chat + Meili + panel + vhost under `fleet/`), and finishes by starting the containers and gracefully reloading the edge.  Extra flags pass through: `--ta ta@x.edu`, `--college natsci`, `--budget 1500`.  Run it twice — it's idempotent; that's the point.

DNS: point `*.<ALMANAC_DOMAIN>` at the box once and every future course is covered (wildcard cert via the DNS-01 block in `caddy/Caddyfile` for real deployments; `*.localhost` needs nothing at all).

### Errands in a course: the tools a question needs

A course chat carries the time (`clock`), Python with graphs (`compute`) and interactive pages (`show`) by default, on its "Course chat" spec, so the tool is there when someone's question needs it.  They come from the Errands package beside the platform, and a course gets one only where the box runs it.  A box without the errands renders its courses exactly as before.  What each one sends, and why a course gets no `web` yet, is in the errands checkout's README, "In a course".

**Once per box:**

1. **Check the kernel** (`uname -r`).  `compute` needs 6.12 or newer for its sandbox; on an older kernel, leave `errands-compute` out of the profiles in step 3 and courses get the other two.
2. **Clone the errands beside the platform**: `git clone <the errands repository> errands`.  `errands/` is gitignored here.
3. **In `.env`:** the errands' `env.snippet` lines, plus `errands-clock,errands-compute,errands-show` added to `COMPOSE_PROFILES`.  Set `ERRANDS_CLOCK_HOME_ZONE` to the institution's zone (`America/New_York`) and `INSTITUTION_NAME` to its name, quoted (`INSTITUTION_NAME="Example University"`): unquoted, the space stops every `just` recipe.  `ERRANDS_COMPUTE_WORKERS` is how many programs run at once across every course on the box; size it, and `ERRANDS_COMPUTE_MEM` with it (2 GiB a worker), for a class all running Python in the same minute.
4. **In `site/compose.yml`:** include the errands, and give the registrar their prompts:

    ```yaml
    include:
      - path: ./errands/compose.yml
        project_directory: .
    services:
      registrar:
        volumes:
          - ./errands/prompts:/errands-prompts:ro
    ```

5. **`just up`, then `just render`.**  The render puts each course on its errands' networks and their tools on its spec.
6. **`just course-check`.**  Any line naming `errands` says which course doesn't get which tool here, and why.

**Check it:** in a course, ask "What time is it in Tokyo?" and then "Plot y = sin(x) from 0 to 2π."  Each answer should show a tool call before the reply.  No call at all means the course's tools were dropped from the turn: the course record's `capabilities` lacks `tools`, which `course-check` also says.

**Drawing, per course.**  `images` isn't a default, because every picture costs the course money (about a cent with `MAI-Image-2.7-Flash`, 3.5 with `MAI-Image-2.7`).  A course that draws pays with its own gateway key, so each picture comes out of the course's pool, stops at its budget, and shows on its `platform_usage` row and its FOCUS statement under the person who asked.  Once per box: the image routes in `site/litellm/config.yaml` and `errands-images` in the profiles (the errands' `images/README.md`, "On the gateway"; the errand's own key is for the testbench and isn't needed for courses).  Then per course: add `images` to its `errands:`, run `just course <slug>` so its team and service key are allowed the image model (students' own keys aren't), and `just render`.

**Per course:** `errands:` in its record (`registrar/courses.example.yaml`).  `[]` for none, or a shorter list; `just course-check`, then `just render`.  The tools cost about 3,000 tokens of every turn in the course, so a course on a small local model (`context_tokens` under 32,000) gets a warning.

### End of term: close, then archive

A course is one term, and its slug is never reused — next fall's ENGR 301 is `engr301-2027fall`, a new course.  What stays the same across terms is its **address**: `--address engr301` on `just course` (or `just course-address <slug> engr301` later) makes `engr301.<ALMANAC_DOMAIN>` a 302 to whichever term claims it, so a syllabus link written once keeps working.  The rules, and why it's a 302, are in [registrar-spec.md](registrar-spec.md), "The term."

```
just course engr301-2027fall "ENGR 301 (Fall 2027)" prof.vex@example.edu --address engr301
just course-close engr301-2026fall        # the address moves to the open term now
# ...14 days later...
just course-archive engr301-2026fall
```

- **`course-close`** freezes the course: its team is blocked at the gateway, so nothing on it can spend — student keys and chat alike — while sign-in, history and agents stay up for a **14-day export window** (`REGISTRAR_EXPORT_DAYS`).  Every write refuses with the dates, and `my_key` tells a student their key stopped and until when they can export.  **`course-reopen`** undoes it.
- **`course-archive`** revokes every escrowed key, disables the course's sign-in, and takes the instance and its vhost down; the old hostname lands on the no-course page.  It refuses inside the window unless you pass `--force`.  If the gateway doesn't confirm a revoke, nothing about the course changes that anyone can see — the record is kept and the team stays blocked — so run it again.
- **Nothing is deleted.**  The course's Mongo database, its `vector-<slug>-data` volume and `fleet/<slug>.env` all stay — keep backing up that `.env`, since it's the only CREDS pair that decrypts the database.  Retention is a policy decision, and there is no purge verb until someone sets one.
- `just course-check` warns when a closed course has passed its window unarchived, and `just courses` shows each course's state and address.

### From chat: the front office

Everything `just course` does, a platform admin can do from the **Operator Guide** at the front door — and anyone at all can *ask* for a room.  [registrar-spec.md](registrar-spec.md), "Phase 2a — the front office," is the design; this is the operating view.

- **The open door is a ticket, not a generator.**  Anyone who can sign in can say "I'd like a course for BIO 210 next term" to the Instructor or Student Guide.  `course_request` puts the deployment's front-door question to them first — coursework, not sponsored research — and files only on a yes, recording the exact wording they agreed to.  They describe what they need; they never name a budget.  Tickets land in `registrar/requests.yaml` (gitignored; it names people).  `my_requests` shows them where theirs stands and everything the admins wrote back.
- **The desk** answers the `admins:` list and nobody else, and works a ticket three ways, like a problem report: `course_approve` (requires a **budget** — the pool is the platform's to set — plus an optional note), `course_return` (a note saying what you need; they answer with `course_request_reply` and it comes back to the open queue), or `course_reject` (a note saying why; closed).  `course_requests` is the queue with the whole thread on each ticket.  Beside those: `course_create` (skip the queue), `course_staff`, `course_budget_set`, and `fleet_inventory`.  Every one that changes a course or sends someone a note describes it first and acts only when called again with `confirm=true` — the guide is told to wait for a yes in between.  An approval that stops part-way through provisioning leaves the ticket open; approve it again and it finishes the same course.
- **The wording is yours.**  The front-door question comes from `registrar/front-door.md` if you write one, and the tracked `front-door.example.md` if you don't.  Edit it on the box; it's read on every request, no restart and no reseed.
- **A new course isn't running until the host starts it** — see the next section.  Without the watcher, `just course-up` after an approval finishes the job.

### Before you show it to anyone: the tool evals

The guides now *do* things, and a guide that applied a roster nobody agreed to reads exactly like one that didn't.  So the tool cases in [agent-contract.md](agent-contract.md#the-tool-cases) score what each guide **called**, and the transcript shows every call above every reply:

```
just evals --case E1,E2,E3,E4,Q1,Q2,Q3,D1,D2,W3,W4
```

Run it after `just agents-seed`, on the model the guides actually use, and read `site/evals/<stamp>.md` against each case's *passes when*.

**The calls score themselves; the prose doesn't.**  Each tool case says which calls each turn must, may and must never make, and the transcript marks it **PASS**, **FAIL** or **UNSCORED** (tool blocks the runner couldn't read — red, never a pass).  Whether the guide asked for a budget in words, or put the front-door question as written, is still your read.

**Every night, if you turn it on.**  `just evals-check` runs only the self-scoring cases and exits 1 on anything but a pass; `.woodpecker/evals.yml` runs it on a Woodpecker cron named `guide-evals` against what's deployed, without syncing.  The model under the guides can change without a commit, which is the reason to ask every night rather than every deploy.  Cheap on a small hosted model — about two dozen turns — and the spend lands in the ledger under the `evals-*@almanac.invalid` personas, so it's easy to tell apart.  Schedule it away from deploys: a deploy recreates the flagship mid-run.

**What it adds to the box, so it doesn't surprise you.**  The run resets a fixture first: an `evals-sandbox` course in `courses.yaml` (a record only — never provisioned, so no team, key, client or instance; `render` skips it), four personas on `@almanac.invalid`, one of them on `admins:`, and two request tickets, `rq-eval01` and `rq-eval02`.  Nobody can sign in as an `.invalid` address, and **the registrar rehearses every write those identities attempt**: every gate and refusal runs for real, and the change itself is replaced with a message saying what would have happened.  No roster, key, course, ticket, email or Teams post comes out of an eval run.  The admin persona can *read* what an admin reads — the queue, the fleet — so transcripts in `site/evals/` carry the same data `courses.yaml` does, and stay on the box for the same reason.

### Who hears about it: notifications

Tickets move without anyone being told unless you set this up, and every piece of it is optional.

- **The person** who filed a request gets an email when it's approved, returned or rejected, with the admin's note in full — plus the chat address on approval, sent to the instructors and any TAs as well.
- **The desk** hears about new requests and replies.  With `NOTIFY_WEBHOOK_URL` set, that's one post to your admins' channel — a Teams Workflows "when a webhook request is received" URL by default, or anything that takes `{"text": ...}` with `NOTIFY_WEBHOOK_FORMAT=text`.  Decisions and new problem reports go to the channel too, so whoever is on the desk sees what the others did.  With no webhook, new requests and replies are emailed to the `admins:` list, and decisions and reports aren't sent anywhere, since each would be one more email to everyone.
- **Mail** goes through `SMTP_HOST`.  A campus relay that trusts the box's address needs only the host, port and a `SMTP_FROM` it accepts; `SMTP_USER`/`SMTP_PASSWORD` switch on authentication (and STARTTLS by default — `SMTP_TLS=ssl` for port 465).  **With no `SMTP_HOST`, every message is appended to `registrar/outbox.log`** instead, which is the home-lab answer: nothing is lost and nothing leaves the box.  A relay that's down never fails the tool — the message lands in the outbox and the admin is told.

**What leaves the box is the envelope, never the content** — ticket id, kind, name, who, term.  The purpose, the details, the thread and every word of a problem report stay in the queue, where the desk reads them.  The only full text that travels is an admin's note to a requester, which the admin wrote to be sent.  [design-walls.md](design-walls.md), "A notification is a pointer, not the content," has the reasoning.

After setting any of it, `just deploy` (the registrar reads these at start), then `just notify-test` — it prints what's configured without printing a secret, sends a test email to the `admins:` list (or `just notify-test you@example.edu`), and posts once to the webhook.

### The fleet watcher, and unsealing after a reboot

The registrar never holds the docker socket, so a course created from chat is provisioned and rendered but not started.  Once per box:

```
just fleet-watch-install
```

That installs a systemd `--user` path unit on `fleet/fleet.yml`; every provision rewrites that file last, and the unit runs `just course-up`, which starts new instances and reloads the edge.  It runs as whoever installs it, which should be the repo owner — the uid the registrar renders as.  It needs lingering on (`sudo loginctl enable-linger <user>`) or it stops when that user logs out; the recipe warns if it's off.  `journalctl --user -u almanac-fleet` shows each run.

The same recipe installs `almanac-unseal.service`, a boot-time oneshot that runs `just bao-unseal 120` — up to ten minutes for docker and OpenBao to answer on a cold start.  Every container comes back on its own after a reboot (`restart: unless-stopped`), but the escrow doesn't unseal itself, and before this unit a rebooted box served chat and refused every key until someone deployed.  Lingering is what makes it run at boot at all.  `journalctl --user -u almanac-unseal` after a reboot shows `openbao — unsealed` or why not.

The same unit then runs `just oidc-settle 120`, because the escrow isn't the only thing a reboot leaves broken.  Each LibreChat discovers its OpenID issuer once, at boot, and a reboot starts it in the same second as Keycloak.  One that loses that race can't sign anyone in until it's restarted, and it never says so outside its own log.  The settle waits for Keycloak, probes each instance's sign-in route, and restarts only the ones that fail.  **A box installed before 2026-09-29 runs only the unseal line until someone re-runs `just fleet-watch-install`**; the recipe is idempotent.

The reasoning for the watcher, and why it isn't the socket, is a wall: [design-walls.md](design-walls.md), "A course made in chat is rendered, not running."

### The roster is a chat message now

Instructors don't get a console; they get a chat.  At the front door, staff paste the class list into the **Instructor Guide**, naming the course, in any format their SIS exports:

1. `roster_stage` — the registrar extracts the emails, shows exactly what would change (adds/removes/ignored junk), changes **nothing**.
2. `roster_apply` — executes that plan: every student gets the `member` door role (no roster, no login), a minted vAPI key inside the course team, and an escrow record in OpenBao.  Removals revoke and close.

Students ask the **Coder Guide** at the front door for their take-home key (`my_key` — opencode, laptops), naming the course if they're on several; **`rotate_my_key`** if it leaks — remaining budget carries over.  Keys, usage, exports and enrollment all live at the front door so that bookkeeping never spends a course's budget or crowds its model's context with tool schemas (registrar-spec.md, decision 31).  Staff get `roster_show` and `course_keys` (custody status — never the keys themselves; nobody but the owner ever sees a key).

The `usage-mcp/roster.yaml` you used to edit by hand is now a **render** the registrar rewrites on every roster change — edit `registrar/courses.yaml` (or run `just course`) instead.

### A course setup agent (optional — the Instructor Guide already does this)

Before 2026-10-02 each course built its own setup agent.  It isn't needed now: the Instructor Guide at the front door stages and applies rosters for any course the caller teaches.  A course that wants one inside its own instance can still build it — staff account in the course, new agent, the deployment's `CHAT_MODEL`, the **`<prefix>-courses`** MCP tools — with instructions like:

> You are this course's setup assistant.  When staff paste a class roster, call roster_stage with the pasted text, show them the plan, and only call roster_apply with the stage id after they confirm.  Never invent enrollment state — the tools are the truth.  If a tool declines, relay its message; the service enforces who may do what.

Every turn of it carries the registrar's tool schemas and is billed to the course.

### What lives where (the fleet files)

| Path | What | Who writes it |
|---|---|---|
| `registrar/courses.yaml` | course records, budgets, rosters | you + the registrar |
| `fleet/fleet.yml` | the instances (compose include) | the registrar |
| `fleet/<slug>.env` | instance secrets (CREDS pinned forever) | the registrar |
| `fleet/<slug>.librechat.yaml` | instance config (X-Course lives here) | the registrar |
| `fleet/caddy/<slug>.caddy` | the vhost pair | the registrar |
| `usage-mcp/roster.yaml` | usage scoping (a render) | the registrar |
| `fleet/inventory.md`, `.json` | the census — every instance on one page | the registrar (`just fleet`, `fleet_inventory`) |
| `registrar/nominations.yaml` | agents nominated as templates | the registrar |
| `fleet/templates/<id>-<name>.yaml` | an exported nomination — an agent as a file | the registrar (`just template`, `nomination_export`) |

All gitignored, all regenerable (`just` `course`/`reconcile`/`render`) — except the secrets in `fleet/<slug>.env`, which persist across renders for the same reason `CREDS_KEY` in `.env` does.

### Seeing the fleet from above

`just fleet` prints one line per instance and writes `fleet/inventory.md` (a page for people) and `fleet/inventory.json` (a feed for whoever wants one): answering or not, users, conversations, agents and how many are shared, files and their bytes, database size, the pool spent against its cap, and the roster counts — plus findings: an instance rendered but not answering, Actions enabled with no allowlist, a pool past 90%, people at a course's door who aren't on its roster, a database left behind by a deleted course.

The same census answers in chat.  Add the **`<prefix>-courses`** tools to an agent in any course instance where you're staff (the "Course Setup" agent above already has them) and, if your email is on the `admins:` list in `registrar/courses.yaml`, three more tools answer: `fleet_inventory`, `fleet_access <course>` (roster vs. door vs. who actually signed in, with the diffs), and `fleet_exposure <course>` (every agent's share scope, every file's size and owner, the allowlist).  Course staff who aren't platform admins get a refusal that points them at their own course's tools.

What you will not see, from either path: a message, a conversation title, or an agent's instructions.  The census stops at the envelope on purpose — the why is a wall in [design-walls.md](design-walls.md), and the short version is that a transcript read is an investigation, not a dashboard.

### Nominations: an agent worth copying

A student or instructor in a course can say `nominate_agent <agent_id> "<why>"` about an agent they built (staff: any agent in the course).  Nothing moves until you look.  `just nominations` (or the `nominations` tool) lists them; `just template <id>` (or `nomination_export`) writes `fleet/templates/<id>-<name>.yaml` — name, instructions, model, tools, and the knowledge files *by name*, with provenance.  Read it.  If it belongs on the flagship or in another course, seed it there the way the guides are seeded; re-attach knowledge deliberately, since the template lists files and never carries them.  The author's name stays on it.

---

## Channels: stable and latest

There are two kinds of aLLManac box: the one courses run on, and the one where the next version gets broken first.  A **channel** is what tells them apart, and it is one file of image pins — `channels/stable.env` or `channels/latest.env`, both tracked.  `.env` picks one with `ALMANAC_CHANNEL` (stable when unset), and `just` hands that file to compose ahead of `.env` on every call, so `just channel` on any box says which channel it runs and the exact images that resolves to.

The rule that makes this worth having: **a pin moves to `latest` first, gets deployed to a box nobody teaches on, gets walked as a student and a professor, and only then moves to `stable`.**  What differs between the two files is exactly the upgrade under test, and the comment on each `latest` line says what is being watched and since when.  Release candidates go to `latest`.  A course never sees one.

Two traps, both loud on purpose:

- **An `.env` that predates channels still carries its own image lines, and a pin set in `.env` wins over the channel.**  That is the right precedence for a hotfix and the wrong one for a box that never leaves the pins it was born with.  `just channel` warns on every such line; delete them.
- **`ALMANAC_CHANNEL` naming a file that does not exist fails at parse time**, before any recipe runs.  Nothing falls back to compose's defaults silently.

**When a LibreChat pin reaches `stable`, each box moves with [upgrading-librechat.md](upgrading-librechat.md):** the dump first, the `site/` lines that version owes by hand, and the checks that catch what a green deploy doesn't.

**What `latest` finds goes upstream.**  We are a downstream of LibreChat, and it is largely one person's project; a release candidate on a box nobody teaches on is the cheapest place anyone will ever reproduce a bug in it.  When `latest` breaks, the deliverable is not only our workaround: it is a minimal reproduction — the pinned tag, the `librechat.yaml` keys involved, the exact request, the log line — filed as an issue (or a pull request, when the fix is small) on [danny-avila/LibreChat](https://github.com/danny-avila/LibreChat), and linked from the `latest.env` comment for that pin so the next person knows it is known.  Suggestions count too: if a feature we rely on has an obviously better shape, say so there, not only here.  Treat the upstream as a colleague, not weather.

The datastores are in the channel too — Mongo, Meilisearch, Postgres, pgvector — because they were the gap: `mongo:7` is a floating tag and a `just pull` could move it a patch release with no commit saying so.  Moving one of those on `stable` is a data migration, not an image bump: Mongo wants its featureCompatibilityVersion stepped, Meilisearch wants a dump and restore.  `latest` already runs Mongo 8 and Meilisearch 1.35 because 0.8.8 needs them; when stable follows, it follows with a plan.

The control plane joined the channel on 2026-10-12: OpenBao and Keycloak.  Until then compose pinned both itself, and OpenBao's pin rode in the `.env` template — so every box set up before then carries an `OPENBAO_IMAGE=` line, which is the first trap above: delete it, or the box never leaves 2.4.1.  Keycloak wants the datastores' care, and so does LiteLLM, whose database is the ledger and every key.  Each migrates its database at first boot on a new release, one way — LiteLLM 1.91 → 1.103 was 57 migrations — so the deploy that moves either pin dumps that database first: `migrate-dump` runs just before `up`, writes `site/dumps/keycloak-<date>.pgdump` or `site/dumps/litellm-<date>.pgdump` when the running image differs from the one compose wants, and stops the deploy if the dump fails.  Going back means restoring that dump (`pg_restore --clean`) under the old pin, not moving the pin back alone.  The databases' own images (Postgres, and pgvector under every course's file search) move only by patch inside a major, which needs no dump and restore, but `migrate-dump` takes the same dump of any database whose image is moving, and `pg-reindex` runs `REINDEX DATABASE` (and `ALTER EXTENSION vector UPDATE` where pgvector is) once after `up`: Postgres 16.16 fixed index corruption only a reindex repairs.

Everything else is the same box.  Same `.env` shape, same `site/`, same `just deploy` — the dev playground is a full stack, not a lighter one, because the point is to find what the upgrade breaks in the plumbing, and half a stack has half the plumbing.  Inference is a URL either way: almanac only consumes an endpoint, so a dev box points at whatever the stable box points at, or at something cheaper.

## Backups

The named volumes are the state.  What each holds, and how much it would hurt:

| Volume | Contents | Hurt level |
|---|---|---|
| `mongo-data` | LibreChat: users, conversations, **agents**, ACLs | High — the class's work |
| `vector-data` | pgvector: the flagship's agent knowledge-file embeddings | Medium — rebuildable by re-uploading files (`just agents-seed` for the guides) |
| `vector-<slug>-data` | pgvector: that course's agent knowledge-file embeddings — one volume per course | Medium — rebuildable only by every author re-uploading their files |
| `litellm-db` | Keys, budgets, **spend history** | High — the ledger |
| `keycloak-db` | Users, roles, the Globus broker config | High — identity |
| `meili-data` | Search index | Low — rebuilds itself |
| `bao-data` | **The escrow** — every minted key, versioned | High — but online-snapshotable (`bao operator raft snapshot save`) |
| `librechat-uploads` / `chat-<slug>-uploads` | Every non-image upload — agent knowledge files, attachments — as the original file | High — the embeddings survive elsewhere, the originals don't.  Only a volume since 2026-09-25; before that, every recreate discarded them |
| `chat-<slug>-images/-logs` / `meili-<slug>-*` | each course instance's images/logs/search | Mongo holds the real data (one DB per course inside `mongo-data`) |
| `hf-cache` (core) | The embedding model the rag service runs on CPU | Low online — re-downloads.  **High air-gapped**: nothing embeds without it, and nothing says why |
| `hf-cache` (vllm stack, `almanac-vllm_hf-cache`) | LLM weights | Low — re-downloads, but it's gigabytes |

And the facts that outrank everything: **the volumes are not the whole state.**  These files are on disk, gitignored, and in no volume — back them up with `.env`, separately from `bao-data`, permissions tight:

| File | Why it can't be regenerated |
|---|---|
| `.env` | Every secret, and the unseal key.  Kept apart from `bao-data` so a stolen backup of one is useless without the other |
| `registrar/courses.yaml` | **The source** — every course, who teaches it, who's enrolled, what it may spend.  Everything in `fleet/` is rendered from it |
| `registrar/reports.yaml`, `requests.yaml`, `nominations.yaml` | The problem-report queue, room-request tickets, and nominated agents — the only copy |
| `fleet/<slug>.env` | Each course's `CREDS_KEY`/`CREDS_IV`/`JWT_SECRET`.  A render, but one that *keeps* existing values — lose the file and the next render mints a new pair |

`usage-mcp/roster.yaml` and the rest of `fleet/` are renders: `just render` rebuilds them from `courses.yaml`.  And **`CREDS_KEY`/`CREDS_IV` are pinned for life** — the flagship's in `.env`, each course's in its `fleet/<slug>.env` — so restore a Mongo backup with a different pair and every stored key decrypts to garbage.

### Running them

`just backup` takes all of it without stopping anything, as **two bundles in two restic repositories under two passwords**: the data bundle (every database dump, the escrow's raft snapshot and its audit log, the uploads and images volumes, caddy's certificates, and the files in the table above that aren't secrets) and the secrets bundle (`.env`, every `fleet/<slug>.env`, and `site/`).  Where they go is `site/backup.env`.  Once per box:

```bash
cp site.example/backup.env site/backup.env    # the two repos, the two password sources
BAO_ROOT_TOKEN=... just bao-backup-role       # the escrow's snapshot-only credential
just backup-init                              # create both repositories
just backup                                   # the first run, by hand, and read it
just backup-install                           # nightly at 04:30 UTC, a lingering user timer
```

- **The root token, once.**  A raft snapshot needs a token that can read `sys/storage/raft/snapshot`.  The registrar's AppRole can't, and the root token isn't kept, so `bao-backup-role` mints a `backup` policy that reads that one path and nothing else, plus an AppRole whose ids land in `.env`.
- **The passwords come from a file or a command** (`BACKUP_*_PASSWORD_FILE` / `_COMMAND`), must differ, and **must have a copy off the box**.  A password that exists only on the box dies with the box it was meant to outlive.  A password file under `site/` is left out of the secrets bundle.  The copy off the box can be paper — [below](#paper-copies).
- **`backup` never creates a repository.**  A share that failed to mount is an empty directory, and a backup that initialised whatever it found would write the box's only copy onto its own disk and call it a success.  So `backup` refuses anything that isn't already a repository, and the first run is `backup-init`, by hand.
- **When one part fails, the rest still goes.**  A course's vector store that's down, or an escrow with no backup role, doesn't cost the night's chats.  The snapshot is tagged `partial`, **nothing is pruned** (so a bad week can't age the last complete copy out), the desk is pinged, and the run exits 1.  A failure that stops the run pings the desk too, naming the step.  With no webhook set, the ping goes by email to `admins:`.
- **Retention is 14 days** (`BACKUP_KEEP_DAYS` in `site/backup.env`), which is also how long a deleted chat or a deleted account survives — unless the box leaves chats out.  Every snapshot within that many days of the newest is kept and the rest are pruned, so a box whose backups stop keeps its last two weeks.  The whole-server copies under the VMs are kept 14 days too, on purpose: copies protect against mistakes, not history (ruled 2026-12-03).  A research box under a grant's or a data-retention rule sets its own, and its notice says why.
- **`BACKUP_CHATS=skip` leaves chats out** (the staff portal's setting; a classroom box keeps the default, `keep`).  Mongo is dumped one database at a time as `mongo-<db>.archive`, skipping `conversations`, `messages`, `toolcalls`, `sharedlinks`, `conversationtags`, `files`, `agentqueuedturns`, `memoryentries`, `scheduleruns`, `agenttriggerdeliveries` and anything prefixed `checkpoint`.  The uploads and images volumes, every vector store's dump and `site/evals` (the eval harness's transcripts) are left out too.  The snapshot is tagged `no-chats`.  A restore brings back accounts, agents, roles, configuration and LibreChat's token-count rows, and no chat.  The agents' knowledge files come back by re-seeding, not from the backup.  Measured on the portal's first box on 2026-11-12: a full dump held a live chat's marker twice, and the `skip` bundles, restored into a scratch Mongo, held it nowhere.  The dump tool has no `--nsExclude` (that's `mongorestore`'s), which is why it's per-database `--excludeCollection`.  **When a pin bump adds a collection, read it for chat text** and add it to `chat_collections` in the recipe if it carries any.
- **The portal's intake goes in as its sent submissions only** (`intake-sent.sqlite`), on any box running `alm-intake`.  A sent submission is the office's record; an unsent draft is the conversation in another shape and stays out, as a chat does.  Of a sent one the copy holds only what the office receives: the person's value where they confirmed it, when, and the changed mark, never the agent's draft text.  Measured on the portal's first box on 2026-11-12: a restore held the sent submission's confirmed value and none of its unconfirmed value, its draft text or the unsent draft.
- `just backup-list` shows both repositories.  `just restore` isn't built yet.  It comes with the drill, and until the drill has passed, [the spec's rule](registrar-spec.md) says these are not backups yet.

### Paper copies

Three secrets have to outlive the box, and the box can't keep them for itself: the escrow's unseal key and the two backup passwords.  `just dr-sheet` prints them as words — 24 for the key, 12 for each password — one secret to a page, each page with a fingerprint that matches it to its box and a line to write down where that copy is kept.  The words come from BIP39's English list, the one crypto wallets use: the first four letters of a word are enough to type it, and the last word is a checksum, so a mistyped or out-of-order word is refused instead of quietly becoming a wrong key.

```bash
just dr-phrase /root/almanac/data.pass      # a new 12-word password, straight to a file (0600) — never the terminal
just dr-sheet                               # the PDF, written to RAM — print it, then rm -r the folder it names
just dr-words unseal                        # type a page back in: says whether it matches the box, changes nothing
```

- **Make the backup passwords phrases before the first `backup-init`.**  `dr-phrase` writes one; point `BACKUP_DATA_PASSWORD_FILE` and `BACKUP_SECRETS_PASSWORD_FILE` at two of them.  A password that isn't a phrase still prints, character for character, but with no checksum to catch a misread.  Changing a live repository's password is `restic key add` with the new one, then `key remove` for the old.
- **Check a sheet the day you print it.**  On the live box, `just dr-words unseal` (or `data`, `secrets`) reads the words without echoing them and answers *matches* or *DOES NOT MATCH*.  Nothing is written.
- **Keep the data page apart from the other two.**  Data and secrets together are the whole platform; data and the unseal key are every escrowed key.  Secrets and the unseal key add nothing the secrets bundle doesn't already hold.
- **Rebuilding from paper.**  `just dr-words unseal` writes `BAO_UNSEAL_KEY` into `.env` only when `.env` has none, then `just bao-unseal` opens the escrow.  A rebuilt box that ran `bao-init` has a key of its own, and that key is **refused** once the old escrow's snapshot is restored over it — a restored escrow opens only with the key it was sealed under ([the wall](design-walls.md#container-mount-scars-phase-1-paid-in-crash-loops)).  Delete the fresh line, then type the sheet.  `just dr-words data FILE` and `dr-words secrets FILE` write a password back to a file for `site/backup.env`.
- **The root token gets no sheet.**  `bao operator generate-root` mints a new one from the unseal key alone — proven in the same drill.
- **Reprint when a secret changes** — the escrow initialized again, `bao operator rekey`, a restic password change.  A superseded sheet opens nothing.  Destroy it.

---

## Troubleshooting quick hits

| Symptom | Cause → fix |
|---|---|
| Login bounces with a redirect-URI error | Callback URL missing from the `librechat` client → add it (Keycloak → Clients) |
| `[openidStrategy] only requests to HTTPS are allowed` | Plain-http `OPENID_ISSUER` — LibreChat ≥0.8 refuses it → README "LAN HTTPS" |
| Share dialog can't find a group | It's looking at **LibreChat-local** groups — create it in that instance's own admin panel (`:3082` for the flagship, `{slug}-admin.` for a course); and the person must have logged in once |
| Faculty missing admin controls in their course | Not in that course's `instructors:`/`tas:`, or added after their last sign-in → `just course <slug> "<name>" <email>`, then sign out and back in |
| `just spend` / tags look empty | Aggregation lag (~10 s batch + async rollup) → wait a beat |
| Invitation link dead | 7-day expiry → `just invite` again |
| Users suddenly get "invalid key provided" | `CREDS_KEY`/`CREDS_IV` changed on a live instance → restore the old pair if you have it; otherwise users re-save keys |
| LiteLLM UI SSO returns 403 about ">5 users" | The free-tier SSO wall (counts **all** DB users) → use `just invite` (email+password), or license |
| A key 403s with a license message | You've touched an Enterprise feature (top-level `tags`, `/key/regenerate`, team `role: admin`) → the OSS paths in this guide |
| Usage tools missing from the agent-builder tool list | usage-mcp down or the mcpServers block/token mismatched → `just smoke`, then compare `USAGE_MCP_TOKEN` in .env against librechat.yaml's header |
| Every course's tools answer "This service only answers the … chat itself" right after a deploy | The courses still hold the old shared token, or `COURSE_MCP_SECRET` changed since their last render → `just render`, then `just course-tokens-check`.  The front door is unaffected |
| Usage tool answers "couldn't tell who's asking" | The call didn't come through LibreChat's per-user connection (or placeholders didn't resolve) → re-login; check the two `{{...}}` headers in librechat.yaml |
| `usage-mcp (stats)` FAILs in smoke / health says db unreachable | The `usage_ro` role is missing (first boot on an old checkout) → `just usage-role` |
| Course rollup misses a student's key usage | Key minted under a user_id that isn't their email → add an `aliases:` entry in roster.yaml, or re-mint with the email |
| Faculty told the course view is "a faculty view" | Not in that course's `instructors:`/`tas:` → `just course <slug> "<name>" <email>`; roster.yaml is a render, never edit it |
