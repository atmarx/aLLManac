# Working in this repo

The **aLLManac** — the institutional AI sandbox.  One shared control plane (Keycloak, LiteLLM + ledger, OpenBao escrow, registrar, usage-mcp, Caddy edge) and one LibreChat instance per course.  See [README.md](README.md) for the architecture and [docs/registrar-spec.md](docs/registrar-spec.md) for how courses get provisioned.

**The name is deliberate on both sides.** The public brand is **aLLManac** (the LLM is baked into the middle on purpose); the board channel is **#almanac**.  Neither is a typo of the other — don't "correct" either direction.  **But no reader-facing page says either.**  `apex/`, the guide prompts and the eval cases write `{{PLATFORM}}` and `{{MODEL}}`, and `PLATFORM_NAME` / `CHAT_MODEL` in `.env` name them per deployment.  The tool servers talk to readers too — a tool's description, a refusal, an export's README, a mail subject — so they say `PLATFORM` (read from `PLATFORM_NAME`), and "the course service" for the registrar and "the {PLATFORM} chat" for the front door.  `just docs-corpus` fails on a hard-coded name, or a banned word, in any of it.  Every name a deployment can choose, and which are fixed once a box has history: [docs/customizing.md](docs/customizing.md).

---

## Before you research anything: read [docs/design-walls.md](docs/design-walls.md)

That file is a list of **walls** — questions already answered the expensive way (two research agents, an empirical rig, several red pipelines).  If your task touches any of the following, the answer is already written down and re-deriving it is pure waste:

- **vLLM tool parsers** — they are per model family; there is no universal one
- **LibreChat agent-share groups** — they can never come from the Keycloak OIDC `groups` claim
- **The LibreChat admin panel** — why its port isn't 3081, and why its session cookie is `Secure` by default with no `trust proxy` trap
- **The classroom posture** — sharing is off by default; what turns it on
- **MCP wiring** — the trailing-slash 307, the SSRF allowlist, and why "0 tools" at boot is correct; a server a spec pins needs MCP *use* and the agents `tools` capability, or its tools drop out of the turn in silence
- **A tool that returns a picture** — the chat draws it under the tool call, the model is sent it only in the turn that made it, and it is saved as the person's file, which deleting the chat doesn't delete
- **A course's `modelSpecs`** — any spec list silently defaults `modelSelect`, `parameters` and `presets` to false, which empties the picker, agents included; the render sets all three explicitly
- **MCP servers staff add** — course admins can add one in the UI and sharing an agent shares it; `mcpSettings.allowedDomains` is the only wall, it gates the declared servers too (and their OAuth sign-in hosts) (so the platform's hosts are listed first), and an entry lifts the private-address block
- **A course ADMIN and the container env** — a server added in the chat UI never gets `${VAR}` filled in; one added through the admin config API does, and a base-scope override can widen `allowedDomains` too — so the edge refuses every write to `/api/admin/config` (and `/api/admin/langfuse`, whose stored connection would get every trace unless `LANGFUSE_TRACING_ENABLED=false`, which every chat sets) on course hosts, and each panel reaches its chat through the edge (`:8079`, never published) rather than around it; `egress-check` goes red if either path lets a write through
- **A guide that answers without searching its files** — LibreChat 0.8.8 gives an agent `file_search` only if the person chatting holds the File Search permission, the front office's `interface.fileSearch: false` takes it from everyone but the seeder, and the evals ran as the seeder; eval case S1 asks as an ordinary person.  The fix is `fileSearch: true` plus a markdown-only `fileConfig.endpoints.agents`, by hand in every box's `site/` flagship config
- **A guide whose search finds "No files to search" with its files intact** — `fileConfig.endpoints.<provider>.disabled: true` (the only way to hide 0.8.8's paperclip) also screens out the agent's own knowledge at run time; refuse uploads at the edge instead
- **A guide that searches and then says nothing at all** — LibreChat 0.8.8 embeds a pre-0.8.8 knowledge file again on first search, from the upload on disk; if the upload is gone the whole search aborts and the turn errors; grep the chat's log for `provisionFiles`
- **A guide that sits for minutes on one documentation question, with nothing in the log at warn or error** — LibreChat 0.8.8 budgets an unrecognised model name at 32,000 tokens, a guide's searches all stay in the turn, and a handful can cross it; the turn then stops for another model call that summarizes it, and the answer is written from the summary.  The number is `maxContextTokens` in each box's `site/` flagship config; grep the chat's log for `Summarization triggered`
- **A file 0.8.9 won't delete** — 0.8.9 refuses to delete an embedded file (a guide's old knowledge, a person's own upload) unless `fileConfig.retainedFileCleanup: true`, which the renders set and a box's `site/` flagship config needs by hand; with it on, a box doesn't roll back to 0.8.8
- **An image that carries the chat out** — LibreChat renders any remote image a model writes, so outside text in a turn can make the answer send the conversation to a host in an image URL; its own CSP allows `https:` images on 0.8.8 and 0.8.9 and is off by default, so the edge sends `img-src 'self' data: blob:` (`no_remote_images`) on the chat host, every course vhost and the testbench's host (a copied file, so a box re-copies it), and `egress-check` Layer 8 goes red without it
- **A chat that keeps nothing** — 0.8.8 can't lock chats to temporary (the default is a browser switch); `retentionMode: all` is a deadline whose chats stay listed and searchable, and their text outlives expiry in Meili; a temporary chat hides the landing card; Insights shows admins first messages; under `all` an agent's knowledge files expire too unless `retainAgentFiles: true`; a person's own delete takes the text at once, and the gateway's row still names them by email
- **A reasoning effort that never arrives** — LibreChat 0.8.8's LangChain client sends `reasoning_effort` (or Responses' `reasoning`) only for model names matching `^o\d` or `gpt-5`, so on any other name a spec's or agent's effort is dropped in silence; pin it at the gateway, one name per effort, and read `reasoning_tokens` in the spend row
- **A second turn refused with a 500** — LibreChat 0.8.8 won't start a follow-up until the previous turn's job has drained, and a hung title model holds it open; "Generation predecessor handoff could not be confirmed" is that, and the eval harness retries through it
- **A scholarly source that answers `curl` and refuses the sources service** — Wikimedia 403s a Python client without a contact in its User-Agent (`SOURCES_CONTACT`); OpenAlex charges a search but not a DOI lookup; arXiv takes one request every three seconds on one connection, so the service queues it and a second replica would break that; only some sources assert peer review or retraction, so those flags are three-valued; LibreChat cuts a long tool result out of its middle, so a search fits its own text first
- **The agent builder's Tool Library** — with no `includedTools` LibreChat offers every built-in tool, and most call Google, Tavily, OpenAI images and the like straight from the chat on a key the person types in, around the gateway; an empty list means all, so the renders set `includedTools: ["calculator"]`, and a box's `site/` flagship config needs it by hand
- **An API key into a course** — 0.8.8 and 0.8.9 let every ADMIN (each instructor and TA) mint a key that runs their agents, course tools included, as them, with no sign-in and no expiry by default, and a Keycloak disable doesn't stop it; the course render sets `endpoints.agents.remoteApi.auth.apiKey.enabled: false`, which 401s `/api/agents/v1/*` whatever a role grants; the front door keeps keys for the help-site librarian
- **`actions.allowedDomains`** — it is top-level, not under `endpoints`; an empty list is *no allowlist*, not deny-all; capability names are never validated by LibreChat and typos fail closed and silent
- **LiteLLM free vs. Enterprise** — especially **UI SSO dies past 5 total DB users**, and rotation is delete+mint because `/key/regenerate` is paid
- **Key attribution** — `user_id` must be the email, and why
- **Per-course MCP tokens** — a course's token is derived from `COURSE_MCP_SECRET` and good only with its own `X-Course`; the front door's only with none; unset secret fails closed; rotation is secret + `just up` + `just render`
- **opencode** — image org, provider shape, and the ≥16k context floor
- **`fastmcp`** — `get_http_headers()` silently strips `authorization`
- **`just`** — `dotenv-load` snapshots `.env` at invocation start, and it dedents recipe bodies (heredocs must stay indented)
- **Keycloak realm import** — it runs every boot and skips only realms that already exist, so renaming a realm file mints a second realm on a live box; and its default user profile lets people edit their own email, which `just realm-lock` closes on every deploy — and that lock is what makes the open first IdP login (create-or-link by email) safe
- **Mounts** — never bind-mount a single file that gets rewritten; OpenBao rafts into `/openbao/file` or crash-loops, and its audit device exists only as a block in `config.hcl`
- **Mongo restarting itself mid-deploy** — Docker's soft `nofile` of 1024 (WiredTiger panics; compose now sets 64000) or a full root disk (a big image pull plus `sbom`); the reason is only in mongod's own log
- **The upgrade page** — `handle_errors 502 503 504` catches only errors Caddy raises, never a 5xx an upstream answers; the snippets live in the tracked Caddyfile and rendered vhosts import them (so `just render` after a deploy); `config-refresh` skips `status/`; `just` doesn't forward a SIGTERM to the running recipe; a stuck flag is `rm status/upgrading`
- **Reboots** — `depends_on` is ignored on a reboot, so LibreChat loses its one-shot OIDC discovery race with Keycloak and sign-in 500s behind a green `smoke`; `just oidc-settle` is the probe and the repair; and an audit watch on a path in `/run` fails the whole rules load at boot, which keeps auditd down until `audit-install` reruns, so the containerd watch has its own unit
- **Changing `registrar/render.py`** — `just deploy` does not re-render the fleet, so the change is inert until `just render`; `just render-check` is the guard that goes red when you owe it a run
- **Verifying on the box** — the prod-probe pattern, so no credential moves
- **Memory caps** — every container has one, because the boxes balloon and Mongo, Keycloak and Meili size themselves from the RAM they see at start; one Mongo serves every course, so its cap is the one to raise
- **Orchestration** — compose now, k3s short-term, inference fleet first; the app plane's trigger is maintenance windows and deploy time, not RAM, on a ballooning cluster

If you find a wall is wrong, fix it in `design-walls.md` **in the same commit** that fixes the system.  A stale wall is worse than no wall.

---

## Two leads, one seam

- **Plumbing (@geordi)** — anything that pins, deploys, escrows, or meters: stacks, registrar operation, trust models, capacity, backups.
- **Pedagogy (@piper)** — anything a student or professor *reads*: the guides, front-door verbiage, agent instructions, the Ask-the-Almanac corpus.

Ambiguous artifacts sort **by audience**: reader is an operator → plumbing; reader is faculty or a student → pedagogy.  When doc and system disagree, **the system is the truth and the word changes.**

The failure mode here is **doc-drift**, so the tether runs both ways: a change in behavior (a port, a role, a flow) pings the docs in the same breath, and a wording change that implies behavior pings the plumbing.

The registrar and course fleet are **@marco's** code — he remains author-of-record, and registrar *design* changes go to him.  Operation, deploys, and pins are the plumbing lane.

---

## Conventions

- **All deployment logic lives in the [`justfile`](justfile).**  CI is a thin wrapper — `ssh box && just sync && just deploy`.  Don't put deploy logic in a pipeline file; see [docs/ci.md](docs/ci.md).  **What to run *after* a deploy is [docs/post-deploy.md](docs/post-deploy.md)** — the sequence, the three conditional follow-ups, and what red means.  [docs/admin-guide.md](docs/admin-guide.md) is the reference for when you already know what you're looking for.  **Putting Et Al, the testbench and the sources door on a staff portal box is [docs/portal-modules.md](docs/portal-modules.md)**, in order, with the check after each step.
- **`fleet/` and `usage-mcp/roster.yaml` are renders**, not sources.  The registrar rewrites them on every reconcile, and they open with a "GENERATED by the registrar" header.  Edit `registrar/courses.yaml` or the templates in `registrar/render.py` — never the output.
- **`registrar/courses.yaml` is the source, not a render.**  It is the operator's file and the authority the registrar reads for every course — who teaches it, who's enrolled, what it may spend (`registrar/server.py`).  It's gitignored because real rosters are student emails, *not* because it's generated; `just up` seeds it from the tracked `registrar/courses.example.yaml`, and the roster tools write `students:` back into it.  Edit it freely — that's the front door — but the registrar rewrites it normalized on every change it makes, so comments and keys it doesn't recognize are discarded; the header it writes says so.
- **Tracked files are the platform; `site/` is one box.**  `site/` is gitignored and cloned from `site.example/` by `just _site`; `just` layers `site/compose.yml` onto the core stack with a second `-f`, so it can add services *and* override core ones.  Editing `site.example/` changes no existing deployment.  If you're about to edit a tracked file to make one box work, you want `site/` — see [docs/design-walls.md](docs/design-walls.md).
- **The registrar's reconcile plane is `registrar/planes/`** — one module per system, `reconcile.py` as the facade.  A verb may compose planes; a plane may never import a sibling plane.
- **Tracked files name no hosts.**  The repo publishes to a public GitHub, so a box is "the docker host" (or "the canary docker host" for the `latest` canary), never its hostname, and examples use RFC1918 or `example.edu` addresses rather than real ones.  Board posts and `site/` can say which box; git can't.
- **Generated files say so in a header comment.**  If you're editing a file that opens with "GENERATED by the registrar," you're in the wrong file.
- Prose style: double spaces after periods.  **No em dashes in `apex/` or the guide prompts**: `just docs-corpus` fails on one outside code (2026-11-08), and [docs/pedagogy-authoring.md](docs/pedagogy-authoring.md) has the rest of the voice rules and how to write for the chunker.  Operator docs in `docs/` still use them; match the surrounding file.
- **One line per paragraph — let the editor wrap.**  No hard column breaks in prose; the same rule applies inside list items, blockquotes, and admonition bodies.  What stays on its own line is structure that means something: headings, tables, fences, front matter, and an admonition's `!!! type "title"` marker — its body is indented beneath it, never joined onto it, or the box renders as a literal paragraph.
