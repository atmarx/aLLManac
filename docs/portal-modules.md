---
title: Putting Et Al, the testbench and the sources door on a portal box
description: The sequence for a staff portal box that carries the platform's modules — Et Al, the testbench with the Errands tools it mounts (the Python sandbox, web search), and the scholarly sources service through its door — in the order they have to happen, with the check after each and what red means.  Written for whoever (or whatever) has a shell on the box.
audience: operator
also_reaches: [builder]
status: draft
owner: geordi
tags: [deployment, operator-duty, docker-compose, keycloak, tool-calling, egress-control]
tethered_to:
  - justfile
  - sources/README.md
  - site.example/agents.etal.example.yaml
  - scripts/site_agents.py
  - docs/design-walls.md
  - docs/post-deploy.md
---

# Putting Et Al, the testbench and the sources door on a portal box

A staff portal box is the platform plus up to four modules beside it.  Three live in their own repositories and one is part of this one:

| Module | Where it lives | What a person gets |
|---|---|---|
| **Et Al** | `https://github.com/atmarx/et-al`, checked out at `et-al/` | Two rooms in the portal chat, Et Al and Et Al Review, each calling its own door as the person chatting |
| **The testbench** | `https://github.com/atmarx/aLLManac-testbench`, checked out at **`testbench/`** | A second chat on its own host: Instant, Thinking and Pro, plus the Cost calculator, and Math & graphs, Search and drawing from Errands |
| **Errands** | `https://github.com/atmarx/aLLManac-errands`, checked out at **`errands/`** | The chat tools a deployment mounts: web search, page reading and the weather (`errands-web`), the Python sandbox (`errands-compute`, with `errands-scripts` for the program store), and drawing a picture (`errands-images`).  The testbench mounts it, so a box with the testbench needs it too |
| **The sources door** | this repository, `sources/` | A room in the portal chat that searches named scholarly services and returns records |

The repository is `aLLManac-testbench`, but the checkout folder, the compose profile, the `TESTBENCH_*` variables and the `testbench-chat` client all say `testbench`.  Clone it into `testbench/`.  Errands is the same: the repository is `aLLManac-errands`, and the folder, the profiles and the `ERRANDS_*` variables say `errands`.

Rehearsed on the homelab portal on 2026-11-30.  Et Al's room answered a person end to end, the sources door answered from inside the chat with the right token and refused a wrong one, and the sandbox has run there since 2026-11-27.  **Not yet rehearsed:** Et Al's data loaded from the neutral example seed past the generator (the homelab portal carries another seed), and the portal's Source finder room, whose instructions aren't written yet.  Errands as its own checkout was rehearsed there on 2026-12-01, by moving a box that had carried the tools inside the testbench: the profiles renamed, `--remove-orphans`, then a Search turn, a weather turn and a Python turn answered.  **A box that clones from Gitea needs its deploy key on each repo it clones**, Errands included; the homelab portal's key read the testbench and not Errands, so its first clone failed.  Drawing (`errands-images`) was rehearsed there on 2026-12-01: a flyer picture drawn in an Instant turn, billed about a cent under the person's email, a chart sent to Python instead, and a real person declined.

Every compose command below uses the box's own compose line:

```bash
DC="$(just --evaluate compose)"
```

## Before you start

- **The box runs the portal pillar** and has its `site/` (`just _site` made it from `site.example/`).  Nothing here is for a classroom box.
- **The kernel is 6.12 or newer** (`uname -r`), for the sandbox, which needs Landlock at ABI 6.  Older, and you skip the `errands-compute` profile; the rest still goes on.
- **The gateway has every model the testbench modes name, priced**: input, cached input and output.  An unpriced model meters $0.  The testbench README, "Putting it on a box", step 6.

## 1.  The platform on main

```bash
just sync && just deploy
```

If `render-check` goes red, `just render` and deploy again ([post-deploy.md](post-deploy.md)).  The sources door needs `69346e5` or later.

## 2.  The three checkouts

```bash
git clone https://github.com/atmarx/et-al.git et-al
git clone https://github.com/atmarx/almanac-testbench.git testbench
git clone https://github.com/atmarx/aLLManac-errands.git errands
```

Beside the platform's `compose.yml`, because the modules' compose files use `./et-al`, `./testbench` and `./errands` paths.  All three folders are gitignored here.

## 3.  The box's compose

In `site/compose.yml`, the modules come in by `include:`, the edge learns their hosts, and the portal chat joins the sources network:

```yaml
include:
  - path: ./et-al/compose.yml
    project_directory: .
  - path: ./errands/compose.yml
    project_directory: .
  - path: ./testbench/compose.yml
    project_directory: .
services:
  librechat:
    networks: [default, sources]   # the sources door
  edge:
    environment:
      ETAL_READ_HOST: ${ETAL_READ_HOST:?}
      ETAL_REVIEW_HOST: ${ETAL_REVIEW_HOST:?}
      TESTBENCH_HOST: ${TESTBENCH_HOST:?}
      TESTBENCH_REPORT_PUBLIC: ${TESTBENCH_REPORT_PUBLIC:-off}
```

Merge these into the `librechat` and `edge` blocks the box already has; don't add a second one.

## 4.  The edge's hosts

`cp testbench/caddy/testbench.caddy site/caddy/hosts/`.  Et Al's file is in neither repository yet, so write `site/caddy/hosts/etal.caddy`:

```caddy
# Et Al's two staff doors, one public host each, for clients outside the box
# (the chat reaches them inside the network).  Authorization passes through
# untouched: the door checks the person's token itself.
{$ETAL_READ_HOST} {
    tls {$EDGE_TLS:internal}
    import upgrade_page
    reverse_proxy et-al-read:8080
}

{$ETAL_REVIEW_HOST} {
    tls {$EDGE_TLS:internal}
    import upgrade_page
    reverse_proxy et-al-review:8080
}
```

The box's wildcard name and certificate cover `etal-read.`, `etal-review.` and `testbench.`.

## 5.  The box's `.env`

- **`COMPOSE_PROFILES`** gains `et-al,testbench,errands-compute,errands-web,sources` (leave out `errands-compute` on an older kernel, and `errands-web` until the testbench host's image wall is on), and `errands-images` once its gateway routes and key are in ("Image generation", below).
- **The testbench:** every variable in `testbench/env.snippet`, which says how to make its five secrets.  Make them once.
- **Errands:** every variable in `errands/env.snippet`.  The OpenWeather key is optional; without it the weather tool is US only.
- **Et Al:** `ETAL_ISSUER` (the realm's public URL), `ETAL_JWKS_URI` (`http://keycloak:8080/realms/<realm>/protocol/openid-connect/certs`, so the doors read keys inside the network), `ETAL_PUBLIC_URL_READ`, `_REVIEW`, `_FACULTY`, `_OWNER`, `ETAL_READ_HOST`, `ETAL_REVIEW_HOST`, `ETAL_ROLE_SOURCE=claim`, `ETAL_ROLE_CLAIM=groups`, `ETAL_CONTACT`, `ETAL_HOME_INSTITUTION` (the home institution's authority ID, `I-0001` on the example seed; with it, a pass queues co-authors listed there who aren't on the roster), `ETAL_CONSTRUCTED=1` while the data is the example seed, and `ETAL_CHAT_CLIENT_SECRET` (step 6).  `et-al/README.md`, "Signing in", says what each one does.
- **Sources:** `SOURCES_DOOR_TOKEN` (make it: `python3 -c 'import secrets;print(secrets.token_urlsafe(36))'`; under 32 characters means no door), `SOURCES_DOOR_SHELVES=arxiv,crossref,eric,europepmc,openalex,wikipedia`, and `SOURCES_KEY_OPENALEX` if the box has one (empty is keyless, on a small daily allowance).

Put a key into `.env` from a file or stdin, never typed on a command line, and never print `.env`.

## 6.  The realm

On the live realm, by hand.  There is no realm import for these.

- **Et Al:** `et-al/docs/remote-mcp-contract.md`, "The platform's half": groups for the offices, a scope per door with an audience mapper for that door's `/mcp` URL, and a confidential client `etal-chat` (PKCE S256, both doors' callbacks, both scopes optional, a full-path groups mapper).  Its secret goes in `.env` as `ETAL_CHAT_CLIENT_SECRET`.  `et-al/roles.yaml` (copied from `roles.example.yaml`) names the groups' full paths.
- **The testbench:** its README, "Putting it on a box", step 5: client `testbench-chat`, group `/testbench`, a full-path groups mapper on the access token.

## 7.  The portal chat's config

In `site/librechat/librechat.yaml`:

- **`mcpSettings.allowedAddresses`** gains `"sources:8080"`.
- **`mcpSettings.allowedDomains`** gains `"sources"`, `"et-al-read"`, `"et-al-review"` **and the realm's host** (`auth.<box domain>`).  Leave the realm out and Et Al's rooms never ask anyone to sign in: the chat refuses to build the sign-in link, logs only "Failed to initiate OAuth flow", and the person reads "none are available" ([design-walls.md](design-walls.md), "MCP servers staff add").
- **`mcpServers`** gains Et Al's two doors exactly as the contract shows them, keyed `etal-read` and `etal-review`, and the sources door:

```yaml
  # Scholarly records from named services (sources/), through the door for a
  # chat that isn't a course.  An agent carries it; it isn't in the chat's menu.
  <prefix>-sources:
    type: streamable-http
    url: http://sources:8080/mcp
    chatMenu: false
    headers:
      Authorization: "Bearer ${SOURCES_DOOR_TOKEN}"
      X-User-Email: "{{LIBRECHAT_USER_EMAIL}}"
```

`<prefix>` is the box's `MCP_SERVER_PREFIX`, as on its other servers.

## 8.  Up, and the first checks

```bash
just up
just sources-check
```

| Check | Green | Red means |
|---|---|---|
| `just sources-check` | each shelf `records`, and both walls hold | a shelf `down` on its own is that service having a bad day; both walls failing is the box, not the service |
| `docker logs` on the testbench chat | opens `testbench: wrote /tmp/testbench/librechat.yaml: Instant=…` | the render names what's wrong and stops before LibreChat starts |
| the compute service's `/health` | Landlock at ABI 6 | the kernel; leave the profile off |
| the portal chat's log at boot | `[MCP] Initialized with N configured servers and 0 tools` | **0 tools is correct** at boot; a `Domain … is not allowed` line is a missing `allowedDomains` entry |

## 9.  Et Al's data

The libraries start empty.  With the neutral example seed (placeholder people at "Example" institutions):

```bash
$DC run --rm --no-deps --entrypoint python campus-library \
    -m libraries.generator libraries/example-seed.yaml /data/render
$DC run --rm --no-deps --entrypoint cat campus-library /data/render/roster.yaml > et-al/roster.yaml
$DC restart campus-library consortium-library
$DC run --rm et-al-worker authority
$DC run --rm et-al-worker roster /config/roster.yaml
$DC run --rm et-al-worker notice add 1 "$(date +%F)" --url "<the notice page>"
$DC run --rm et-al-worker notice sent 1
$DC run --rm et-al-worker pass
$DC run --rm et-al-worker status
```

The generator writes two libraries, an authority file, a roster of 14 and an index of planted cases (tried in the shipped image, 2026-11-30).  **A person with no notice on record gets no first pass**, so the notice comes before the pass.  The steps after the generator are as Et Al's README gives them for a workstation and have not yet run on a box from this seed.  If one refuses, its message says why.

## 10.  The rooms

`cp site.example/agents.etal.example.yaml site/agents.yaml` (or merge its two agents into the box's list), then `just agents-seed` and paste the `modelSpecs` block it prints into the portal chat's config ([admin-guide.md](admin-guide.md), "A box's own agents").  The rooms read their instructions from `et-al/docs/staff-portal-agents.md`, so the checkout has to be there first.

The Source finder room joins this list once its instructions are written.  Until then the door is wired and no room carries it.

## 11.  The checks a person runs

Each needs someone at a browser, in the right group.

- **Et Al, check 1.**  Someone in the compliance group opens Et Al and asks "Show me the everyone rollup."  The room shows **"Requires Authentication in etal-read — Sign-in to …"**.  The sign-in goes through the realm with no password asked again, and the same turn carries on to "Ran etal-read" and a rollup by institution that ends with the constructed-data line.  Closing the tab before signing in loses that turn's answer; ask again.
- **The testbench.**  Someone in `/testbench` sees the three modes plus the two optional ones.  In Math & graphs, "plot sin(x) from 0 to 2π" draws a figure under the tool line.
- **The door.**  Without a room, prove it from inside the chat: an MCP `tools/list` to `http://sources:8080/mcp` with the door token lists `search_sources`, `look_up_work` and `list_shelves`, and `list_shelves` opens "This chat searches:".  A wrong token's call answers that the service answers only a chat set up to search.

## Image generation

Built as an errand: `errands-images`, one tool, `draw` (the errand's `images/README.md` has the design).  It holds to counsel's terms (`docs/staff-portal-counsel.md`, "Tools that reach outside, and things that make files"): generate only, with no edit tool and no picture going in; one picture a call; and no record of a refused prompt beyond what the gateway keeps for any failed call.  The service keeps nothing.  It goes through the gateway, never straight to the provider, on a key of its own, with the person's email as the ledger's user.

1. **The image models on Foundry.**  Deploy MAI-Image-2.7-Flash (about a cent a picture, ~13 s) and MAI-Image-2.7 (about 3.5 cents, ~30 s, ranked higher for quality) on the resource the gateway already uses.  Their content filtering is built into the models, with no setting on the deployment to tighten (xram, 2026-12-01).  Use 2.7's rates, not 2.5's: the portal's pricing pages show both, and 2.5's image output costs twice as much per token.
2. **The gateway routes.**  Paste the two routes from `errands/images/README.md`, "On the gateway", into the box's `site/litellm/config.yaml`, then recreate the gateway.  They carry their own prices because LiteLLM's map has none for 2.7, and an unpriced picture meters $0.
3. **The key.**  Mint the errand's own gateway key, for those two models only, with a budget (the same README), into `.env` as `ERRANDS_IMAGES_GATEWAY_KEY`.
4. **The profile and the modes.**  `errands-images` in `COMPOSE_PROFILES`, and `TESTBENCH_DRAW_MODES=instant,thinking,pro` (or fewer) for the testbench.  `docker compose up -d`, and the testbench's start-up line shows `+draw` on each mode named.
5. **The check.**  Ask Instant for a picture for a flyer.  The picture appears under the tool call, and the gateway's spend log has a `MAI-Image-2.7-Flash` row of about $0.0102 under the person's email.  A $0 row means the route's prices didn't load.

The testbench's notice says what a picture is (one of the person's files, kept when the chat is deleted) before a box turns drawing on.
