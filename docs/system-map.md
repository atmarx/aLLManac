---
title: The system map
description: Three pictures for the people who run a box — every container and what it talks to, where the data lives and what the backup takes, and how a push becomes a deploy — drawn from data files that docs-corpus holds to compose.yml.
audience: operator
also_reaches: [builder]
status: draft
owner: geordi
tags: [deployment, docker-compose, backup, rendered-config, operator-duty]
tethered_to:
  - compose.yml
  - justfile
  - caddy/Caddyfile
  - registrar/render.py
  - docs/system_map.py
---

# The system map

*For the people who run a box.  [The admin guide](admin-guide.md) is the reference by subsystem, [post-deploy.md](post-deploy.md) is the sequence after a push, and [customizing.md](customizing.md) is what a deployment names.  This page is the picture they all assume.*  Drafted by @piper from `compose.yml`, the `justfile` and the edge's Caddyfile on 2026-12-11; checked by @geordi against the code and a live box the same day.

## One box, everything on it

![Every container on a box, grouped into the front office, each course, the control plane and the optional modules, with the edge in front and four arrows leaving the box](system-map/overview.svg)

- **The edge is the only thing that publishes web ports** (80, 443, and 8443 for a sign-in host on a LAN address).  It sends each hostname to one service: the chat host to the front office (plus `/help/`, `/exports/` and `/sbom/`), the auth host to Keycloak, the gateway host to LiteLLM, and `<slug>.` and `<slug>-admin.` to a course's chat and panel.
- **The admin screens bind loopback** unless `PUBLISH_BIND` says otherwise: the chat on `:3080`, the front office's panel on `:3082`, LiteLLM on `:4000` and Keycloak on `:8080`.  The course service (`:8091`), the usage tools (`:8090`) and the escrow (`:8200`) bind loopback always.  Reach them by ssh tunnel ([the admin guide's map](admin-guide.md#the-map-read-this-first)).  Publishing one skips every rule the edge enforces.
- **A course is five containers** — chat, panel, search, rag service and vector store — rendered from its record in `registrar/courses.yaml` into `fleet/` by `just render`.  Its conversations aren't in any of the five: every chat has its own database in the one shared Mongo, which asks for no password, so anything on the box's network can read any course's chats ([keeping courses apart](../apex/how-we-built-it/keeping-courses-apart.md)).
- **The control plane is shared**, and every chat reaches it the same way: sign-in by OIDC, model calls on the chat's own key, and the tool servers by MCP with the person in trusted headers.
- **Four things leave the box all the time**, in orange: sign-in to the campus identity provider, model calls to inference, the course service's mail and webhooks, and source searches, which may only go out through `sources-egress`.  **Two more leave now and then:** the edge asks a certificate authority for its certificates, unless `EDGE_TLS` is `internal`; and each knowledge-file service, the front office's and every course's, downloads its embedding model from Hugging Face at first start and a spaCy model from GitHub the first time it reads a document.  A box that may not reach those hosts needs the models in its images or caches first.  A course's agent actions and the tool servers instructors add are a fifth, governed per course by `allowedDomains` ([design walls](design-walls.md)).
- **Optional parts** come in by profile (`COMPOSE_PROFILES`: `edge`, `sources`, `workbench`) or by `site/compose.yml` (errands, the testbench, Et Al, the portal's intake: [portal-modules.md](portal-modules.md)).  Where a box runs the errands, each course's chat joins the networks of the errands its record lists, `clock`, `compute` and `show` by default ([the admin guide](admin-guide.md), "Errands in a course").  Local inference is its own compose project (`site/inference/`, `just vllm-up`), so a loaded model survives an app deploy.

## Where the data lives, and what the backup takes

![The state on a box in the left column, sorted by just backup into a data bundle and a secrets bundle, each going to its own restic repository](system-map/data-and-backups.svg)

- **Two bundles, two repositories, two passwords** (`site/backup.env`), so a stolen copy of one is useless without the other.  Both keep `BACKUP_KEEP_DAYS` of copies, 14 unless the box says, and the help pages state the same number (`{{BACKUP_DAYS}}`).
- **Nothing stops for a backup.**  The databases are dumped live, and the escrow is copied by a raft snapshot on its own snapshot-only credential (`just bao-backup-role`).
- **`BACKUP_CHATS=skip`** (the portal's setting) leaves out everything a chat's text can land in: the chat collections in every database, and the uploads and pictures.
- **The files in no container are the ones that hurt most:** `.env` (every secret and the unseal key), `courses.yaml` (the source of every course), and `fleet/<slug>.env` (each course's `CREDS_KEY`/`CREDS_IV`, pinned for life).  The full table of what each volume and file holds is [the admin guide's Backups](admin-guide.md#backups).
- **There is no `just restore` yet.**  Until the restore drill passes, the platform's own rule says these copies are not backups.

## How a change reaches a box

![A push to main runs CI, which runs just deploy on the box through six groups of steps, with the upgrade page up until sign-in is proven, and four things a deploy leaves to the operator](system-map/deploy.svg)

- **Every push to main deploys** ([ci.md](ci.md)): ssh to the box, sync, `just deploy`.  All the logic is in the `justfile`, and the pipeline is three lines.
- **The upgrade page is up from just before `up` until `oidc-settle` passes**, and a failed step stops the deploy and tells the desk by the course service's mail and webhook.
- **A deploy doesn't re-render the course fleet.**  A change to `registrar/render.py` reaches no course until `just render`, and `render-check` is what goes red when one is owed.
- **A deploy doesn't touch `site/`.**  The flagship's LibreChat config and a box's own edge rules are edited by hand; [post-deploy.md](post-deploy.md) lists the lines a release owes them.

## What differs by pillar

The three maps hold for every pillar.  What changes is which optional parts a box runs and a few settings; [pillars.md](pillars.md) has the full list.

| | Classroom | Portal | Research |
|---|---|---|---|
| **Rooms** | Courses, one five-container set each | The front office's one chat; an office that needs a room gets one as a course | A group's room, as a course |
| **The front office's agents** | The guides | The office's own (`site/agents.yaml`) | The guides, less the Agent Design Guide |
| **Optional parts** | `sources` | Intake, and Et Al, the testbench and errands as the box needs | As the box needs |
| **Backup** | Chats kept | `BACKUP_CHATS=skip`; the intake's sent records only | Chats kept |

## Keeping the maps true

Each picture is drawn from a data file in `docs/system-map/` by [`docs/system_map.py`](system_map.py), and the drawn SVG is committed beside it, because this page is read in the repository, where nothing builds.  To change a map, edit its YAML and run `python3 docs/system_map.py`.

`just docs-corpus`, and so every deploy, fails when a committed picture is older than its YAML, or when `compose.yml` has a service that no box on the overview names (`services:`).  So a new core service can't ship without a place on the map.  The per-course containers and the optional modules aren't in `compose.yml`, so that check can't see them; when one of those changes, change the map in the same commit.
