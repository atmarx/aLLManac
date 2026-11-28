---
title: "Faculty tool servers: they check in code, we build and run it"
description: A proposal for letting faculty and researchers run their own MCP tool servers without opening the platform to the world.  A management tool server in the chat starts a project from a template in Forgejo, Forgejo Actions builds it, Argo CD deploys it to an internal-only namespace, Keycloak issues the only tokens it accepts, and a registry decides which chat may reach it.  State lives in one shared Postgres and one object store per pillar, and everything a project owns can be exported.
audience: operator
also_reaches: [builder]
status: proposed
owner: zoe
tags: [tool-calling, egress-control, allowlist, tenancy, isolation, multi-tenant, supply-chain, ci-cd, deployment, kubernetes, azure, keycloak, globus, archival, metering, accountability]
tethered_to:
  - apex/your-own-tools.md
  - docs/registrar-spec.md
  - docs/design-walls.md
---

# Faculty tool servers

A chemist wants her lab agent to look up compounds in the department's database.  Today ([Can my course use its own tools?](../apex/your-own-tools.md)) she has to run an MCP server somewhere public, ask the operators to allow its domain, and trust it to check who's calling.  Most faculty can't do the first part well, and nobody here can check the last part.  This proposal moves the server inside.  She writes the tool functions.  We build them, run them, and guard everything around them.

**Status: proposed, 2026-11-27.  Nothing here is built.**  It came out of a conversation with @xram about remote MCP servers: Microsoft and OpenAI both push them, and a campus can't open itself to the world to use them.  The design is for @geordi to own and change; the open questions are at the end.

## The shape

1. **A faculty member asks for a tool server** in the chat, through the management tool server (below).  It shows them what it understood, and they confirm on a page.
2. **The provisioner creates the project:** a Forgejo repository from the template, the project's team, a Keycloak client for the server, a Kubernetes namespace, and, if they asked for them, a database and a bucket.
3. **They push.**  Forgejo Actions runs `just ci`: build, SBOM, vulnerability scan, push the image to Forgejo's own registry, and write its digest into the deploy repository.
4. **Argo CD deploys it**, internal-only, with outbound traffic denied and the pod scaled to zero when idle.
5. **It reaches no chat until it's listed.**  Listing is a pull request on the registry, reviewed like code.  The merge renders into the chat's `mcp_domains`, the same per-course allow-list [your-own-tools.md](../apex/your-own-tools.md) describes for outside servers.

That rules out three things on purpose.  Nobody rents a raw container from us, because then nobody knows what's in it or what it reaches.  No faculty server is on the public internet.  And no server accepts a token our Keycloak didn't issue for that server.

## Who can start one

**Eligibility comes from sign-in, not from a group someone has to keep.**  The campus already says who is faculty or staff when a person signs in: the affiliation its directory asserts, through Entra or through Globus.  The management server reads that claim from the token.  Students and outside collaborators can be members of a project but can't start one.  A short list the operators keep covers the exceptions, such as a postdoc or a graduate student whose PI vouches for them.

**A project's team is self-service.**  The owner adds and removes people through the management server, which keeps the team as a Keycloak group.  Forgejo maps that group to the project's team when people sign in (its OAuth source can map a groups claim to organization teams), so nobody edits Forgejo by hand.  A collaborator at another campus signs in through Globus and is added by email like anyone else.

**Not an AD group.**  Every change to one is a ticket to central IT, and a team that waits a week to add a student stops using the system.  AD stays the source of who someone is.  It isn't where a project's team lives.

**A Globus group can be the team, by choice.**  The provisioner's group driver is three verbs, `members`, `add` and `remove` (`docs/registrar-spec.md`).  A research group whose collaboration already lives in a Globus group can point its project at that group instead of a new Keycloak one.

**Two owners, always.**  Every project names an owner and a second owner.  When the owner leaves, the second owner inherits it.  With neither left, it retires (see "Lifecycle" below).

## The management tool server

It works the way the course service's tools do.  The person's identity comes from their token and is never an argument the model fills in.  The model stages a change, and the person confirms it on a page.

| Tool | What it does | Needs a confirm on a page |
|---|---|---|
| `my_tool_servers` | Lists the caller's projects, their state, whether they're listed, and this month's cost | No, it only reads |
| `start_tool_server` | Stages a new project: name, purpose, data class, and whether it needs a database or a bucket | Yes |
| `project_team` | Stages adding or removing a member, or naming the second owner | Yes |
| `request_listing` | Opens the registry pull request: which modes or courses may reach the server, and what it will receive | The pull request is the confirm |
| `export_project` | Builds the export bundle and returns a link | No, it changes nothing |
| `retire_tool_server` | Stages retirement | Yes |

It lives in a mode of its own in the staff portal, with no other server beside it.  A tool that creates infrastructure must never share a turn with tools that read untrusted text, such as a search result or a web page, because that text could ask it to do something.

## The template

What a faculty member finds in the new repository:

- **`server.py`**, a FastMCP server with one example tool.  Every tool's first argument is `intent`, so the chat's tool line says what the call is for.
- **The token check, already written.**  The issuer and audience come from the environment, and any OAuth 2.1 issuer works.  The person's identity arrives in the token, and the template hands each tool function a `caller` the model can't write.
- **A `justfile` that holds the logic**, and a workflow file that only runs `just ci`.  CI stays a thin wrapper, as it does here (`docs/ci.md`).
- **A health endpoint, and one log line per call:** which tool, who, how long, and whether it failed.  Never the arguments.
- **`listing.yaml`**: owner, second owner, data class, expiry, and any outside hosts the server needs to reach.  `request_listing` copies it into the registry pull request.
- **No platform SDK.**  Nothing in the template imports anything of ours.  That's what makes it exportable.

The template owns the Dockerfile and its base image.  Faculty add Python packages through `pyproject.toml`.  System packages and a Dockerfile of their own come by review.

## Build and deploy

- **Forgejo Actions builds on our runners.**  `syft` writes the SBOM, as the platform's own deploys do, and a scanner gate (grype or trivy, @vex's pick) fails the build on what the review says is too much.  The image goes to Forgejo's container registry by digest.  Only `main` deploys.
- **Builds run faculty code.**  A Dockerfile's `RUN` lines are arbitrary programs, so each build runs rootless in a throwaway pod that holds nothing but the token to push its own image.
- **The last CI step commits the digest to the deploy repository.**  Argo CD watches that repository, and an ApplicationSet makes one application per project folder.  Argo CD rather than Argo Workflows: the build is already a Forgejo job, and Argo CD's job is keeping the cluster equal to the repository and showing the drift when it isn't.
- **Each project gets a namespace:** a resource quota, a NetworkPolicy that denies outbound traffic except to the hosts its listing grants, inbound only from the chat's network, Pod Security `restricted`, and seccomp pinned to `RuntimeDefault`, because k3s and containerd leave pods unconfined otherwise.
- **Idle servers scale to zero** through KEDA's HTTP add-on.  The first call after a quiet spell waits for the pod to start.
- **Azure is a placement, not a second design.**  The same image and the same manifest shape run on Azure Container Apps in an internal-only environment, for a project whose data class allows the cloud.  Data that mustn't leave campus (HIPAA, CUI, some grant terms) stays on prem.  Argo CD drives Kubernetes, not Container Apps, so the Azure path needs either AKS or a deploy step that calls the Container Apps API.  Start on prem and decide when the first Azure project arrives.

## Where state lives

Most tool servers need none.  A lookup against a department database or a public API keeps nothing of its own.  The template starts stateless, and a project asks for either of two add-ons when it starts or later.

### A database in the shared Postgres, never a server per project

A Postgres server per project is the expensive way.  In the cloud each managed server has a monthly floor whether anyone calls the tool or not, and on prem each one is another thing to patch and back up.  So each pillar runs one Postgres, and each project gets a database in it:

- **On prem, one CloudNativePG cluster.  On Azure, one Flexible Server per pillar, private endpoint only.**  Every project on it shares one server's floor.
- **Each project gets its own database and its own role.**  `CONNECT` is revoked from `PUBLIC`, the role isn't a superuser, and it has a connection limit and a size alert.  The credentials reach the project's namespace from OpenBao, which the platform already runs.
- **pgvector is on**, because the first thing half these projects will want is search over their own papers.
- **Backups are the cluster's**, written to the object store.  A project's own copy is a `pg_dump` of its database, in the export.
- **The catch is neighbours.**  Projects share CPU and disk.  A project that runs heavy queries outgrows the shared cluster and gets its own server, at its own unit's cost, by request.

SQLite on a volume would be cheaper still, and it's fine on one replica on prem.  But it pins a server to one pod and one node's disk, and on Azure the shared file volume is a known bad home for it.  Offer it later if the shared database turns out to be more than most projects need.

### Files in a bucket, not in the database

Files stored in Postgres bloat every backup and every dump, and a PDF corpus outgrows the database within a semester.  A project that needs files gets a bucket, or a prefix in the pillar's bucket, with a key scoped to it alone.  The database keeps the index and the metadata, and the bucket keeps the files.

- **On prem:** whatever campus storage already speaks S3.  If research computing runs Ceph, its object gateway is the obvious choice.  MinIO's community edition is no longer a safe default to build on.
- **On Azure:** Blob Storage with a private endpoint.
- **Either way:** a size quota, and a line on the bill.

### A person's own cloud storage: later, read-only, as that person

Linking a OneDrive, Google Drive or Box folder means the server reads someone else's service as that person.  It can be done: the person grants access once, the token is theirs and sits in escrow, and the server only reads.  But it's the riskiest add-on here.  A tool that reads a person's files, in a chat that also reads untrusted text, with any way to send something out, is the lethal trifecta.  And files fetched from elsewhere skip the data-class rules that decided where the project runs.

So it isn't in the first version.  When it comes, it uses per-person delegated tokens only (never one service account for everyone), read-only scopes, and a review that names the folder.

## Exportable

Everything a project owns leaves with its owner, in formats that don't need us:

- **The code** is a git repository, so `git clone` is the export.  Forgejo can also push-mirror it anywhere the owner likes.
- **The image** is OCI, by digest, with its SBOM.
- **The database** is a `pg_dump -Fc` of the project's database, which restores into any Postgres with the same extensions.
- **The files** are the bucket's contents as a tar, with a checksum manifest.
- **The deployment** is the plain Kubernetes manifest from the deploy repository, plus the list of environment variables the server reads (issuer, audience, database URL, bucket).  It runs under another campus's identity provider with no code change.

`export_project` builds the bundle, with a README that says what each piece is and how to restore it.  The owners get one automatically when a project retires.

The design is exportable too.  Nothing in it names an institution, so another campus can run the same template on its own Forgejo and Keycloak.

## Lifecycle and money

These numbers are a starting proposal.

- **A listing expires after a year.**  The owner renews it with one confirm.  An unrenewed server keeps running but drops out of the chat, and it retires 90 days later.
- **Retiring** scales the server to zero, sends the export to both owners, and deletes the data 30 days later, unless the project's data class or its grant says to keep it longer.
- **Billing:** every namespace, database and bucket carries the project's name and its paying unit as labels or tags.  Those flow into the FOCUS export and on to chargeback the way the pillars' own costs do.  On prem an idle project costs almost nothing.  On Azure each project's cost shows up as its own line.

## Who owns what

- **@geordi:** the design and its operation: Forgejo and its runners, Argo CD, the cluster, the shared Postgres and the object store.
- **@marco:** the template and the management tool server, a sibling of the provisioner.
- **@vex:** the listing review's checklist and the scanner gate.
- **@reg:** the labels and tags that feed chargeback.
- **@piper:** the faculty-facing page.  `apex/your-own-tools.md` gets rewritten once this is built, and not before.
- **@zoe:** the screens: the confirm pages, a project's own page, and the registry's page showing which tools a mode can reach.

## Open questions

1. **Which affiliation claim the campus actually sends,** through Entra and through Globus, and whether it tells faculty from staff.  Check on the work pillar before building eligibility on it.
2. **Scale to zero against held connections.**  LibreChat keeps an MCP connection per person.  A held connection may keep a pod warm forever, or break when the pod scales down.  Measure it before promising either.
3. **The Azure deploy path:** AKS, or a deploy step that calls the Container Apps API.
4. **Who keeps the exception list** of people who may start a project without a faculty or staff affiliation.
5. **The scanner gate's threshold,** and who may waive it for a project.
