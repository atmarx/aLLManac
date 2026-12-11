# The aLLManac — deployment contract.
# Every recipe here runs the same on a laptop, a docker host, or your cloud box.
# CI (Woodpecker/GitLab/GitHub) is just a thin wrapper that ssh's in and calls
# these — see .woodpecker/deploy.yml and docs/ci.md.

set shell := ["bash", "-euo", "pipefail", "-c"]
set dotenv-load := true

# The core stack, plus this box's own layer if it has one.  site/ is
# gitignored and seeded from site.example/ by `just _site`; the conditional
# is what makes it OPTIONAL rather than required — a box with no site/ runs
# core and nothing complains.  Evaluated once at parse time, so a site/ that
# appears mid-run isn't picked up until the next `just` (which is why _site
# runs before anything that would care).
site_compose := "site/compose.yml"
# The channel is the set of image pins this box runs — channels/<name>.env,
# tracked, chosen by ALMANAC_CHANNEL in .env (stable when unset).  It goes to
# compose as an env file AHEAD of .env, so a pin set in .env still wins; and
# it goes on every compose call, because a `just` that forgot it would
# resolve the compose.yml defaults instead and quietly deploy the wrong
# LibreChat.  A missing channel file fails at parse time, loudly.
channel := env_var_or_default("ALMANAC_CHANNEL", "stable")
channel_env := "channels/" + channel + ".env"
# The pillar is what this box is for: classroom, portal or research
# (pillars/README.md).  PILLAR in .env; a box that set only DOCS_PILLAR, its
# older name, still gets that one, and a box that sets both must agree.
# Unset is the classroom.  Its words file goes to compose ahead of the
# channel's and .env, so .env can override any one sentence.  Exported, so the
# help site, the corpora and compose all read the same value.
_pillar_new := env_var_or_default("PILLAR", "")
_pillar_old := env_var_or_default("DOCS_PILLAR", "")
pillar := if _pillar_new == "" {
    if _pillar_old == "" { "classroom" } else { _pillar_old }
} else if _pillar_old == "" { _pillar_new } else if _pillar_old == _pillar_new { _pillar_new } else {
    error("PILLAR=" + _pillar_new + " but DOCS_PILLAR=" + _pillar_old + "; keep PILLAR and drop DOCS_PILLAR")
}
pillar_words := "pillars/" + pillar + ".words"
export PILLAR := pillar
export DOCS_PILLAR := pillar
env_files := if path_exists(pillar_words) != "true" {
    error("PILLAR=" + pillar + " but " + pillar_words + " does not exist (classroom, portal or research)")
} else if path_exists(channel_env) == "true" {
    "--env-file " + pillar_words + " --env-file " + channel_env + " --env-file .env"
} else {
    error("ALMANAC_CHANNEL=" + channel + " but " + channel_env + " does not exist")
}
compose := "docker compose " + env_files + " -f compose.yml" + (
    if path_exists("site/compose.yml") == "true" { " -f site/compose.yml" } else { "" }
)
# The vLLM stack is separate on purpose (model stays loaded across app
# deploys) AND site-local on purpose (inference is behind INFERENCE_BASE_URL;
# a box with no GPU shouldn't carry a GPU stack).  --project-directory .
# makes it share the root .env.
vllm_compose := "site/inference/vllm.compose.yml"
vllm := "docker compose " + env_files + " --project-directory . -f site/inference/vllm.compose.yml"
# SBOM generator — pinned like everything else.  v1.57.1 since 2026-11-23
# (was 1.46.0): same CycloneDX 1.7 and SPDX shapes, checked on one image.
syft := "anchore/syft:v1.57.1@sha256:03215d0e98b661d0ecbc8575dbc14d65be1743b5de5df6410aecb7e80f95b060"
# Static docs builder. The edge serves the generated files; MkDocs' preview
# server never becomes part of the production stack.  9.8.1 since 2026-11-23
# (was 9.7.1): out of the search-suggestion XSS fixed in 9.7.7.  Every page
# and the corpus built byte-identical to 9.7.1's apart from the asset bundles.
# Material reaches end of life 2027-05-05 (it says so on every build); its
# successor is Zensical, and that move gets its own plan.
mkdocs := "squidfunk/mkdocs-material:9.8.1@sha256:f797da217ff01b20b298d2185eb9d88fb81f5a322c439eba854f2e4de8a48e65"

# List recipes
default:
    @{{just_executable()}} --list --unsorted

# Which channel this box runs, and the images that resolves to.  Also names
# any pin .env sets itself: that pin wins over the channel, which is right
# for a hotfix and wrong for an .env that predates channels and still carries
# the old image lines — a box like that never leaves the pins it was born with.
channel: _fleet
    #!/usr/bin/env bash
    set -euo pipefail
    echo "channel: {{channel}}  ({{channel_env}})"
    {{compose}} config --images 2>/dev/null | grep -E "librechat|litellm|rag-api|admin-panel|opencode|mongo|meili|postgres|pgvector|openbao|keycloak" | sort -u | sed 's/^/  /'
    for v in $(grep -oE '^[A-Z_]+_IMAGE=' {{channel_env}} | tr -d =); do
        if grep -qE "^$v=" .env; then
            echo "  WARN: .env sets $v itself — that overrides the channel.  Delete the line unless it is a deliberate hotfix."
        fi
    done

# Keycloak and LiteLLM both migrate their databases at first boot on a new
# release, one way — LiteLLM's is the ledger and every key, and 1.91 -> 1.103
# was 57 Prisma migrations — so going back is a restore of the dump taken
# before, and a deploy is the only thing that moves a pin.  So the deploy
# takes it, right before `up`.  Nothing to do for a service whose pin isn't
# moving, or on a box that doesn't run it yet.
# Dump Keycloak's and LiteLLM's databases when this deploy moves their images (rides deploy)
migrate-dump:
    #!/usr/bin/env bash
    set -uo pipefail
    images=$({{compose}} config --format json 2>/dev/null \
      | python3 -c 'import json, sys; s = json.load(sys.stdin)["services"]; print(s["keycloak"]["image"], s["litellm"]["image"])') \
      || { echo "  FAIL could not read the images from compose — not moving them undumped"; exit 1; }
    read -r want_keycloak want_litellm <<<"$images"
    # service  app container  db container  db user  db name  wanted image
    while read -r svc app db user name want; do
        have=$(docker inspect -f '{{{{.Config.Image}}' "$app" 2>/dev/null) || continue
        [ "$have" = "$want" ] && continue
        mkdir -p site/dumps
        f="site/dumps/$svc-$(date +%F-%H%M).pgdump"
        if ! (umask 077; docker exec "$db" pg_dump -Fc -U "$user" "$name" > "$f"); then
            rm -f "$f"
            echo "  FAIL $svc's image is moving and its database would not dump — not moving it."
            echo "       It migrates one way.  Fix the dump (just logs ${db#alm-}), then just deploy."
            exit 1
        fi
        short() { sed -E 's|.*/||; s|@sha256:([0-9a-f]{12})[0-9a-f]*|@\1|' <<<"$1"; }
        echo "  ok    $svc moves $(short "$have") → $(short "$want") — its database is in $f first"
        echo "        (one-way migration; going back is that dump: admin-guide, Channels)"
    done <<EOF
    keycloak alm-keycloak alm-keycloak-db keycloak keycloak $want_keycloak
    litellm  alm-litellm  alm-litellm-db  litellm  litellm  $want_litellm
    EOF
    # A database's OWN image moving (postgres, pgvector — core and every
    # course's) is a patch step inside a major and needs no dump/restore, but
    # it's the data under everything, so it gets the same dump.  pg-reindex
    # does the rest after `up`.
    {{compose}} config --format json 2>/dev/null | python3 -c '
    import json, sys
    for name, s in json.load(sys.stdin)["services"].items():
        img = s.get("image", "")
        if img.startswith(("postgres:", "pgvector/")):
            print(s.get("container_name") or name, img)' |
    while read -r db want; do
        have=$(docker inspect -f '{{{{.Config.Image}}' "$db" 2>/dev/null) || continue
        [ "$have" = "$want" ] && continue
        user=$(docker exec "$db" sh -c 'echo "$POSTGRES_USER"') name=$(docker exec "$db" sh -c 'echo "${POSTGRES_DB:-$POSTGRES_USER}"')
        mkdir -p site/dumps
        f="site/dumps/${db#alm-}-$(date +%F-%H%M).pgdump"
        if ! (umask 077; docker exec "$db" pg_dump -Fc -U "$user" "$name" > "$f"); then
            rm -f "$f"
            echo "  FAIL $db's image is moving and its database would not dump — not moving it."
            exit 1
        fi
        echo "  ok    $db moves ${have%%@*} → ${want%%@*} — dumped to $f first"
    done || exit 1

# A Postgres minor release can fix index corruption that only a REINDEX
# repairs (16.16, 2026-11-12: btree on bpchar, gist_trgm_ops, GIN vacuum,
# TOAST indexes), and a new pgvector image carries a newer extension that
# loads only after ALTER EXTENSION ... UPDATE.  Ours are small enough to
# reindex whole, so this does both, once per database per image: the image
# it last did is in site/pg-reindexed/<container>.  A box that never ran it
# does every database once.  Rides deploy, after `up`.
# Reindex each Postgres database once after its image moves (rides deploy)
pg-reindex:
    #!/usr/bin/env bash
    set -uo pipefail
    mkdir -p site/pg-reindexed
    bad=0; n=0
    for db in $(docker ps --filter "name=^alm-" --format '{{{{.Names}} {{{{.Image}}' | awk '$2 ~ /^(postgres:|pgvector\/)/ {print $1}' | sort); do
        img=$(docker inspect -f '{{{{.Image}}' "$db")
        [ "$(cat "site/pg-reindexed/$db" 2>/dev/null)" = "$img" ] && continue
        user=$(docker exec "$db" sh -c 'echo "$POSTGRES_USER"') name=$(docker exec "$db" sh -c 'echo "${POSTGRES_DB:-$POSTGRES_USER}"')
        q() { docker exec "$db" psql -qAtX -v ON_ERROR_STOP=1 -U "$user" -d "$name" -c "$1"; }
        for i in $(seq 1 30); do docker exec "$db" pg_isready -q -U "$user" -d "$name" && break; sleep 2; done
        ext=""
        if [ "$(q "select count(*) from pg_extension where extname = 'vector'")" = 1 ]; then
            q "ALTER EXTENSION vector UPDATE" >/dev/null && ext=", vector $(q "select extversion from pg_extension where extname = 'vector'")"
        fi
        if q "REINDEX DATABASE \"$name\"" >/dev/null; then
            printf '%s\n' "$img" > "site/pg-reindexed/$db"
            echo "  ok    $db reindexed on $(q "show server_version" | cut -d' ' -f1)$ext"; n=$((n+1))
        else
            echo "  FAIL  $db would not reindex — just logs ${db#alm-}"; bad=1
        fi
    done
    [ "$n" = 0 ] && [ "$bad" = 0 ] && echo "  ok    every database already reindexed on its image"
    exit $bad

# First-time setup: create .env from the example + generate every secret
setup: _env _site secrets
    @echo
    @echo "Now edit .env — set ALMANAC_HOST, INFERENCE_BASE_URL, and OPENID_ISSUER."
    @echo "Then the names readers see — PLATFORM_NAME, CHAT_MODEL and the rest: docs/customizing.md."
    @echo "This box's own compose layer (if it needs one) is site/compose.yml."

_env:
    @test -f .env || (cp .env.example .env && echo ".env created from .env.example")

# This deployment's own layer — gitignored, cloned from the template on
# first run so there is somewhere to put box-specific compose before you
# need it.  Never overwrites: a site/ that exists is the operator's.
_site:
    @test -d site || (cp -r site.example site \
      && echo "site/ created from site.example/ — this box's compose layer and infra live there")

# Generate secrets for any value still reading "change-me" (NEVER touches set values)
secrets:
    #!/usr/bin/env bash
    set -euo pipefail
    f=.env
    test -f "$f" || { echo "no .env — run: just setup"; exit 1; }
    fill() {  # fill VAR VALUE — generate if placeholder, APPEND if the var is
              # missing entirely (an .env older than the var), never touch a
              # value that's set.  This is how old .envs migrate on deploy.
        if grep -q "^${1}=.*change-me" "$f"; then
            sed -i "s|^${1}=.*|${1}=${2}|" "$f"
            echo "  ${1}  — generated"
        elif ! grep -q "^${1}=" "$f"; then
            echo "${1}=${2}" >> "$f"
            echo "  ${1}  — missing (new since this .env was created), added"
        else
            echo "  ${1}  — already set, left alone (pinned)"
        fi
    }
    fill LITELLM_MASTER_KEY   "sk-$(openssl rand -hex 24)"
    fill LITELLM_DB_PASSWORD  "$(openssl rand -hex 16)"
    fill JWT_SECRET           "$(openssl rand -hex 32)"
    fill JWT_REFRESH_SECRET   "$(openssl rand -hex 32)"
    fill CREDS_KEY            "$(openssl rand -hex 32)"
    fill CREDS_IV             "$(openssl rand -hex 16)"
    fill MEILI_MASTER_KEY     "$(openssl rand -hex 16)"
    fill RAG_DB_PASSWORD      "$(openssl rand -hex 16)"
    fill OPENID_SESSION_SECRET "$(openssl rand -hex 32)"
    fill ADMIN_PANEL_SESSION_SECRET "$(openssl rand -hex 32)"
    fill USAGE_MCP_TOKEN      "$(openssl rand -hex 32)"
    fill USAGE_DB_PASSWORD    "$(openssl rand -hex 16)"
    fill REGISTRAR_MCP_TOKEN  "$(openssl rand -hex 32)"
    fill COURSE_MCP_SECRET    "$(openssl rand -hex 32)"
    fill SBOM_TOKEN           "$(openssl rand -hex 24)"
    fill KC_ADMIN_PASSWORD    "$(openssl rand -hex 12)"
    fill KC_DB_PASSWORD       "$(openssl rand -hex 16)"
    # Fixed-value vars introduced after older .envs were created — appended if
    # missing, same never-touch rule.  Values mirror .env.example:
    fill OPENID_ADMIN_ROLE                "faculty"
    fill OPENID_ADMIN_ROLE_PARAMETER_PATH "realm_access.roles"
    fill OPENID_ADMIN_ROLE_TOKEN_KIND     "access"
    echo
    echo "CREDS_KEY/CREDS_IV are now PINNED — never regenerate them on a live"
    echo "instance or every user's saved key becomes undecryptable."

# _site seeds site/ if it's missing, and the seeded layer is EMPTY — so the
# one run where `compose` was resolved before the folder existed is also the
# one run where the folder had nothing to say.  Every run after it layers.
#
# Bring the stack up (profiles come from COMPOSE_PROFILES in .env)
up: _roster _fleet _site _sbom-dir _status-dir docs-build && usage-role bao-unseal
    {{compose}} up -d --remove-orphans

# The edge bind-mounts sbom/ — make sure it exists as OURS before compose
# creates it as root's and the next `just sbom` can't replace latest/.
_sbom-dir:
    @mkdir -p sbom/latest sbom/archive

# Same for status/, the deploy's status board (docs/upgrade-page.md): a
# root-owned one is a deploy that can never raise the upgrade page.
_status-dir:
    @mkdir -p status

# Build the human-readable site from apex/, which remains the RAG corpus too.
# PILLAR (classroom, portal, research; unset is classroom; exported above as
# DOCS_PILLAR too) keeps only the pages written for this box's pillar, here and
# in docs-corpus alike (docs/help-layers.md).
# The output is a read-only bind in the edge container; there is no docs daemon.
docs-build:
    @mkdir -p site-dist
    docker run --rm --user "$(id -u):$(id -g)" \
      --env PLATFORM_NAME --env CHAT_MODEL --env DOCS_SITE_NAME --env DOCS_SITE_URL --env DOCS_PRODUCT_NAME --env DOCS_COPYRIGHT --env DOCS_PILLAR --env DOCS_LIBRARIAN_AGENT \
      --env OPERATOR_NAME --env OPERATOR_CONTACT --env POLICY_DATE --env MODEL_NOTICE --env REGISTRAR_EXPORT_DAYS --env BACKUP_KEEP_DAYS \
      --volume "$PWD:/docs" {{mkdocs}} build --clean --strict

# Render the per-audience RAG corpora from front matter.  A guide is a query,
# not a directory — see docs/audience-projection.md.  corpus/ is a RENDER:
# gitignored, never edited, regenerable.  Reuses the pinned mkdocs image
# because it already carries PyYAML; no second dependency to track.
docs-corpus:
    docker run --rm --user "$(id -u):$(id -g)" \
      --env PLATFORM_NAME --env CHAT_MODEL --env DOCS_PRODUCT_NAME --env ALMANAC_FALLBACK_ASSISTANT --env DOCS_PILLAR \
      --env OPERATOR_NAME --env OPERATOR_CONTACT --env POLICY_DATE --env MODEL_NOTICE --env REGISTRAR_EXPORT_DAYS --env BACKUP_KEEP_DAYS \
      --volume "$PWD:/docs" --entrypoint python3 {{mkdocs}} /docs/docs/corpus.py
    @echo "corpus/ rendered — read corpus/README.md for what landed where and why"

# The live roster is deployment data (student emails) — gitignored, seeded
# from the example on first up.  It is a RENDER now: the registrar rewrites
# it from registrar/courses.yaml on every roster change.
_roster:
    @test -f usage-mcp/roster.yaml || (cp usage-mcp/roster.example.yaml usage-mcp/roster.yaml \
      && echo "usage-mcp/roster.yaml created from the example — put your real courses in it")

# The fleet dir is all registrar-rendered (gitignored) — but compose parses
# the include on EVERY invocation, so fresh clones need the stubs first:
_fleet:
    @mkdir -p fleet/caddy
    @test -f fleet/fleet.yml || printf '# seeded by `just _fleet` — the registrar renders the real one\nservices: {}\n' > fleet/fleet.yml
    @test -f fleet/caddy/_stub.caddy || printf '# seeded stub — keeps the edge import glob non-empty before the first course\n' > fleet/caddy/_stub.caddy
    @test -f registrar/courses.yaml || (cp registrar/courses.example.yaml registrar/courses.yaml \
      && echo "registrar/courses.yaml created from the example — the demo courses live there")

# The usage service reads the ledger through usage_ro — the master key never
# enters that container.  USAGE_DB_PASSWORD is hex, so inlining is quote-safe.
# Provision usage_ro, the SELECT-only ledger role (idempotent; rides `just up`)
usage-role:
    #!/usr/bin/env bash
    set -euo pipefail
    # Read the password from the FILE, not the environment: dotenv-load
    # snapshots .env when just starts, and on a first deploy `secrets`
    # appends this var DURING the same `just deploy` run — the env var is
    # stale-empty exactly when it matters most (ask pipeline #13).
    pw=$(grep '^USAGE_DB_PASSWORD=' .env 2>/dev/null | head -1 | cut -d= -f2-)
    if [ -z "$pw" ]; then
        echo "usage-role: USAGE_DB_PASSWORD not in .env yet — run: just secrets"
        exit 0
    fi
    # </dev/null matters: CI pipes this whole deploy over ssh as a heredoc,
    # and a bare `exec -T` would eat the remaining script as its stdin
    # (the psql below is safe — its stdin IS the SQL heredoc):
    for i in $(seq 1 18); do
        {{compose}} exec -T litellm-db pg_isready -U litellm -q </dev/null 2>/dev/null && break
        sleep 5
    done
    {{compose}} exec -T litellm-db psql -q -U litellm -d litellm <<SQL
    SELECT 'CREATE ROLE usage_ro LOGIN'
      WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'usage_ro') \gexec
    ALTER ROLE usage_ro LOGIN PASSWORD '$pw';
    GRANT CONNECT ON DATABASE litellm TO usage_ro;
    GRANT USAGE ON SCHEMA public TO usage_ro;
    GRANT SELECT ON ALL TABLES IN SCHEMA public TO usage_ro;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO usage_ro;
    SQL
    echo "usage_ro — provisioned (SELECT-only on the ledger)"

# Stop the stack (data survives)
down: _fleet
    {{compose}} down

# Stop + WIPE ALL DATA (volumes included) — asks first
nuke:
    #!/usr/bin/env bash
    read -r -p "This deletes ALL almanac data (chats, keys, users, model cache). Type 'yes': " a
    [ "$a" = "yes" ] && {{compose}} down -v || echo "aborted"

# Pull current images
pull: _fleet
    {{compose}} pull

# Build local images (registrar, usage-mcp, the edge Caddy when that profile
# is on) — and then the SBOM, because what we just built is exactly the part
# of the dependency tree no upstream pin describes.
build: _fleet && sbom
    {{compose}} build

# `secrets` here is the .env migration path: vars introduced by an upgrade get
# appended/generated; values you've set are never touched.
#
# egress-check runs LAST and it CAN FAIL THE DEPLOY.  That is the intent: the
# floor is policy, and policy nothing enforces is policy that drifts — which is
# exactly how the front office carried `actions` with no allowlist until a
# machine looked.
#
# config-refresh runs between `up` and `smoke`, and it is not optional.  `up`
# recreates a container when its DEFINITION changes — image, env, mount spec —
# and a bind-mounted config file's CONTENTS are none of those.  So editing
# librechat.yaml and deploying gets the new file into the container (that is
# what the directory mounts bought) and leaves the process holding the old one.
# Pipeline #46 failed exactly here, on a comment-only edit, which is the check
# doing its job: it cannot know a diff is harmless and must not guess.
#
# bao-unseal appears TWICE and the second one is essential: `up` ends with
# an unseal, but config-refresh may then RESTART openbao (its config changed),
# and a restarted bao comes back sealed.  smoke can't catch it — its health
# probe passes sealedcode=200 because sealed is a normal boot state, not an
# outage.  Without the re-unseal, an openbao config change deploys green and
# leaves the escrow sealed until a human notices the registrar can't mint.
#
# render-check runs after egress-check, and it can fail the deploy.
# It is config-refresh one level up: config-refresh catches a changed FILE that
# a running process never re-read; render-check catches a changed TEMPLATE that
# never reached the file.  `deploy` builds the registrar image, so a new
# render.py is IN the container and inert — fleet/ still holds the old render
# and compose recreates nothing.  A Secure-cookie fix landed on the flagship
# and silently skipped every course panel exactly this way (2026-09-18).
#
# Last on purpose, for two reasons.  A stale render doesn't make the box
# unhealthy — it makes it not-what-you-shipped — so it must not rob you of
# smoke and egress-check output on its way to red.  And it must sit after the
# second bao-unseal: a guard that aborts the deploy before that one leaves the
# escrow sealed, which is a worse outcome than the drift it was reporting.
#
# The THIRD render door, and it cost the same find twice.  `render-check`
# guards the fleet render; nothing guarded the one the GUIDES eat.  A deploy
# ships a prompt or a corpus change and the agents go on serving whatever the
# last `agents-seed` attached — inert, and silent about it.  Five guides on
# the docker host were weeks stale while `agents-check` itself was green
# (2026-09-21).  `docs-corpus` renders first so the comparison is against the
# tree you just shipped, not against whatever corpus/ happened to hold; it
# writes only the gitignored render, never the box.
#
# And then the deploy REPAIRS it, which render-check deliberately does not.
# This used to report and stop, on the theory that re-seeding six agents
# mid-deploy was the bigger surprise.  It wasn't: most pushes here are docs,
# every docs push turned CI red until someone ran the seeder by hand, and
# three deploys on 2026-09-24 alone went red for nothing else.  A red that
# fires on every ordinary change teaches people to ignore red.  The seed is
# cheap after the first one — content-hashed, so a page edit is one upload —
# and it updates in place, so no agent id moves.  agents-refresh does the
# seed; agents-check stays after it as the proof it landed.  What the deploy
# still never does is the FIRST seed on a box: that one mints the ids you
# paste into librechat.yaml, which is an operator's act (agents-refresh).
#
# THE UPGRADE PAGE (docs/upgrade-page.md) is why this is a script and not a
# dependency list.  Same recipes, same order — each one a fresh `just` of its
# own, with the status board written around it: status/status.json (what the
# page shows, served at /_status.json) and status/history.json (the last ten
# runs' step times, for "about two minutes").  The flag, status/upgrading,
# goes up just before `up` and comes down after `oidc-settle`: that is the
# stretch that restarts things, and every check after it has to see the real
# system, not the page.  The EXIT trap takes the flag down and writes the
# final state on ANY exit it can see — a failed step, Ctrl-C, a closed
# terminal — so the site is never left behind the page.  (CI's ssh has no
# terminal: a dropped connection sends no signal, and the deploy simply
# finishes.)  Only SIGKILL beats it; then `rm status/upgrading` by hand
# (docs/post-deploy.md).
#
# What the split changes, and doesn't.  A failing step stops the run with
# that step's exit code, as before.  Each step re-reads .env, so a variable
# `secrets` appends is visible to the steps after it (it wasn't, inside one
# invocation — the `just` wall), and a step's prior dependencies (_fleet) now
# run once per step instead of once per deploy; they are all idempotent.
# The board itself can never fail the deploy: a status write that fails is a
# warning, and a status/ this user can't write turns the board off.
#
# What CI runs on the box: images, build, .env, restart, re-read config, verify
deploy:
    #!/usr/bin/env bash
    set -uo pipefail
    steps="channel pull build secrets migrate-dump up pg-reindex config-refresh bao-unseal smoke oidc-settle realm-lock audit-check egress-check course-tokens-check render-check docs-corpus agents-refresh agents-check"
    # One deploy at a time.  A hand deploy and a CI one collided on the docker
    # host 2026-10-02: CI's build failed under the other's, and its EXIT trap
    # wiped the status board out from under the run still going.  The lock is
    # on the checkout's directory, whose inode `just sync` never replaces;
    # it's released when this shell exits, however it exits.
    exec 9<.
    if ! flock -n 9; then
        echo "  another deploy is running in this checkout — waiting for it (up to 30 min)"
        flock -w 1800 9 || { echo "deploy: still locked after 30 min — not starting"; exit 1; }
    fi
    # The page comes down after this step; deploy_status.py counts its ETA to it.
    export ALM_REOPEN_AFTER=oidc-settle
    flag=status/upgrading
    mkdir -p status 2>/dev/null || true
    board_on=1
    if [ ! -w status ]; then
        echo "  (status/ is not writable by $(id -un) — no upgrade page this run; the deploy carries on)"
        board_on=0
    fi
    board() {
        [ "$board_on" = 1 ] || return 0
        python3 scripts/deploy_status.py "$@" </dev/null || echo "  (status board: '$1' not recorded — the deploy carries on)"
    }
    # A failed step tells the desk — the upgrade page's failure wording says
    # "The team knows", and this is what makes it true.  Same path `backup`
    # uses: the registrar holds the mail and webhook settings.  Never changes
    # the deploy's exit code; if the registrar is what broke, CI's red is the
    # record.  A signal (someone pressed Ctrl-C) is not a failure to report.
    failed_step=""
    tell_desk() {
        {{compose}} exec -T registrar python -c 'import asyncio, sys, reconcile as R
    print(asyncio.run(R.notify_desk(R.load_courses()["admins"], f"Deploy FAILED on {sys.argv[1]}", sys.argv[2:])))' \
            "$(hostname -s)" "\`just deploy\` stopped at \`$failed_step\` (exit $1), on $(git log -1 --format='%h %s')." \
            "Anything still down shows the upgrade page with \"taking longer than planned\"." \
            "On the box: just $failed_step — then docs/post-deploy.md, \"When something is red\"." \
            </dev/null >/dev/null 2>&1 || echo "  (the desk could not be told — the registrar did not answer)"
    }
    finish() {
        rc=$?
        trap - EXIT INT TERM HUP
        rm -f "$flag"
        if [ "$rc" -eq 0 ]; then board finish done; else board finish failed; fi
        if [ "$rc" -ne 0 ] && [ -n "$failed_step" ]; then tell_desk "$rc"; fi
        exit "$rc"
    }
    trap finish EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    trap 'exit 129' HUP
    board begin $steps
    for s in $steps; do
        if [ "$s" = up ] && [ "$board_on" = 1 ]; then touch "$flag"; fi
        board start "$s"
        "{{just_executable()}}" --justfile "{{justfile()}}" "$s"
        rc=$?
        if [ "$rc" -ne 0 ]; then
            board end "$s" failed
            failed_step=$s
            exit "$rc"
        fi
        board end "$s" done
        if [ "$s" = "$ALM_REOPEN_AFTER" ]; then rm -f "$flag"; fi
    done
    exit 0

# The gap this closes: `docker compose up` recreates on a changed DEFINITION,
# never on changed bind-mount CONTENTS.  Directory mounts got the new file into
# the container; nothing made the process re-read it.  Same failure as the
# pinned inode, one level up — the file is current and the process is not.
#
# Every read-only bind mount is treated as config by definition.  Scope is
# `alm-*`, which is both the core stack and the course fleet (they are separate
# compose projects); any other LibreChat on the box is not ours to restart.
#
# Restart containers whose mounted config changed since they booted
config-refresh:
    #!/usr/bin/env bash
    set -uo pipefail
    n=0; checked=0; drifted=0
    # ANCHORED — docker's name filter is a substring match, and a recipe that
    # restarts things has no business matching `foo-alm-bar`:
    for c in $(docker ps --filter "name=^alm-" --format '{{{{.Names}}'); do
      started=$(docker inspect "$c" --format '{{{{.State.StartedAt}}' 2>/dev/null || echo "")
      boot=$(date -d "$started" +%s 2>/dev/null || echo 0)
      [ "$boot" -gt 0 ] || continue
      checked=$((checked+1))
      newest=0; which=""
      # read-only binds only: a rw bind is data, and its mtime means nothing here.
      # And not the edge's content mounts: /srv/status is the deploy's status
      # board, which `deploy` rewrites before this step runs; /srv/docs is
      # `docs-build`'s output (mkdocs --clean empties site-dist/ but keeps the
      # directory, so the mount never goes stale); /srv/sbom is renamed into
      # under a mounted parent on purpose.  The edge serves all three per
      # request.  Counting them restarted the edge on every deploy, because
      # `up` rebuilds the docs — seconds with nothing serving, in the middle
      # of the window the upgrade page exists to cover.
      srcs=$(docker inspect "$c" --format '{{{{range .Mounts}}{{{{if and (eq .Type "bind") (not .RW) (ne .Destination "/srv/status") (ne .Destination "/srv/docs") (ne .Destination "/srv/sbom")}}{{{{println .Source}}{{{{end}}{{{{end}}' 2>/dev/null)
      for src in $srcs; do
        [ -e "$src" ] || continue
        # No -type f: a DELETED config file bumps only its parent directory's
        # mtime, and filtering to files made deletions invisible — a course
        # vhost removed by git sync left the edge serving the dead route.
        # Directories ride along in the scan precisely to catch removals.
        m=$(find "$src" -printf '%T@\n' 2>/dev/null | sort -rn | head -1)
        m=${m%%.*}
        [ -n "$m" ] || m=0
        if [ "$m" -gt "$newest" ]; then newest=$m; which=$src; fi
      done
      if [ "$newest" -gt "$boot" ]; then
        # GUARD before restarting: a restart re-resolves bind sources but keeps
        # the container's old DEFINITION.  If compose.yml changed the mount
        # topology since this container was created, the new config was written
        # for the new topology — restarting boots new config into the old shape.
        # (The concrete case: the edge's Caddyfile importing /etc/caddy-fleet,
        # restarted into a container that only mounts /etc/caddy/fleet — empty
        # import glob, fatal, edge down and unable to boot.)  Fail CLOSED: if
        # the definition drifted or can't be checked, refuse the restart and
        # fail the run — `just up` (recreate) is the verb for definition
        # drift, not restart.  In `deploy` this never fires, because `up`
        # reconciles definitions first.
        #
        # The oracle is compose's OWN diff: `up --dry-run` says "Recreate" for
        # a container whose definition moved and "Running" for one that
        # didn't.  It used to be `config --hash` against the config-hash
        # label, and that was a false positive for every service with an
        # env_file: compose 5.3 stamps one hash at create and computes a
        # different one from `config`, for the same files, seconds apart,
        # with or without --no-env-resolution (measured 2026-09-15 on
        # librechat and keycloak; registrar, no env_file, matched).  Pipeline
        # #72 went red on a container `up` had just declined to recreate.
        svc=$(docker inspect "$c" --format '{{{{index .Config.Labels "com.docker.compose.service"}}' 2>/dev/null)
        pdir=$(docker inspect "$c" --format '{{{{index .Config.Labels "com.docker.compose.project.working_dir"}}' 2>/dev/null)
        files=$(docker inspect "$c" --format '{{{{index .Config.Labels "com.docker.compose.project.config_files"}}' 2>/dev/null)
        verdict=""
        if [ -n "$svc" ] && [ -n "$pdir" ] && [ -n "$files" ]; then
          fargs=""; IFS=','; for f in $files; do fargs="$fargs -f $f"; done; unset IFS
          # The env files too, or the dry-run resolves image pins from .env
          # alone, sees a different image than the channel gave the running
          # container, and reports drift that is not there.
          efiles=$(docker inspect "$c" --format '{{{{index .Config.Labels "com.docker.compose.project.environment_file"}}' 2>/dev/null)
          eargs=""; IFS=','; for f in $efiles; do [ -n "$f" ] && eargs="$eargs --env-file $f"; done; unset IFS
          plan=$(docker compose --project-directory "$pdir" $eargs $fargs up -d --dry-run --no-deps "$svc" 2>&1 || true)
          case "$plan" in
            *"$c Recreate"*) verdict="drifted" ;;
            *"$c Running"*|*"$c Started"*|*"$c Healthy"*) verdict="same" ;;
          esac
        fi
        if [ "$verdict" != "same" ]; then
          echo "  SKIP     $c — config changed AND its compose definition drifted (or can't be checked)."
          echo "           A restart would boot the new config into the old container shape."
          echo "           Run \`just up\` to recreate it, then re-run config-refresh."
          drifted=$((drifted+1))
          continue
        fi
        echo "  restart  $c — $which is newer than its boot"
        if docker restart "$c" >/dev/null 2>&1; then
          n=$((n+1))
        else
          echo "  FAIL     $c — restart failed"
          exit 1
        fi
      fi
    done
    if [ "$drifted" -gt 0 ]; then
      echo "config-refresh — $drifted container(s) SKIPPED on definition drift ($n restarted, $checked checked)"
      exit 1
    elif [ "$n" -eq 0 ]; then
      echo "config-refresh — $checked containers, all holding current config"
    else
      echo "config-refresh — restarted $n of $checked"
    fi

# The MERGED compose — core plus site/, with every variable resolved.  The
# honest way to answer "did my site/ override actually take?", which compose
# merge rules make genuinely hard to guess (volumes merge by target, command
# replaces wholesale).
#
# Show the resolved stack:  just config [service]
config svc="":
    @{{compose}} config {{svc}}

# Sync the checkout to origin/main (destructive to local edits — it's a deploy box)
sync:
    git fetch origin
    git reset --hard origin/main
    @echo "synced to $(git rev-parse --short HEAD)"

# Prove the stack is actually serving (not just "containers exist")
smoke:
    #!/usr/bin/env bash
    set -uo pipefail
    fail=0
    check() {  # check NAME URL — retries ~90s so cold boots (Keycloak realm
               # import, first pulls) don't read as failures
        for i in $(seq 1 18); do
            if curl -fso /dev/null --max-time 10 "$2"; then
                echo "  ok    $1"
                return
            fi
            sleep 5
        done
        echo "  FAIL  $1  ($2)"
        fail=1
    }
    echo "smoke:"
    check "librechat (UI)"     "http://localhost:${CHAT_PORT:-3080}/"
    check "admin panel"        "http://localhost:${ADMIN_PANEL_PORT:-3082}/"
    check "litellm (gateway)"  "http://localhost:${GATEWAY_PORT:-4000}/health/liveliness"
    # A live gateway is not a working chat.  The docker host served 500s on
    # every course message for a day (2026-10-07) behind a green smoke: its
    # inference box became a hypervisor, and liveliness only asks LiteLLM
    # about itself. Ask for a tiny reply with a small, valid output budget:
    # Responses endpoints can reject max_tokens=1, and reasoning models can
    # exhaust it before producing text. A warning, never
    # a FAIL: inference is outside this box, a cold model can take a minute,
    # and a red smoke would stop the deploy before the checks that matter.
    # The key goes in as a header on stdin, never on curl's argv.
    code=$(printf 'Authorization: Bearer %s\n' "${LITELLM_MASTER_KEY:-}" | curl -s -o /dev/null -w '%{http_code}' --max-time 90 -H @- \
        -H 'Content-Type: application/json' "http://localhost:${GATEWAY_PORT:-4000}/v1/chat/completions" \
        -d "{\"model\": \"${CHAT_MODEL:-almanac-chat}\", \"messages\": [{\"role\": \"user\", \"content\": \"Reply only OK.\"}], \"max_tokens\": 512}" || true)
    if [ "$code" = 200 ]; then
        echo "  ok    ${CHAT_MODEL:-almanac-chat} answers"
    else
        echo "  warn  ${CHAT_MODEL:-almanac-chat} does NOT answer (HTTP ${code:-none}) — chat is down for everyone on it; check INFERENCE_BASE_URL"
    fi
    check "usage-mcp (stats)"  "http://127.0.0.1:${USAGE_MCP_PORT:-8090}/health"
    check "registrar (rosters)" "http://127.0.0.1:${REGISTRAR_PORT:-8091}/health"
    # sealed/uninitialized read as 200 here — a sealed bao is a boot state,
    # not an outage (just bao-unseal / bao-init):
    check "openbao (escrow)"   "http://127.0.0.1:${BAO_PORT:-8200}/v1/sys/health?uninitcode=200&sealedcode=200"
    # ...but not a silent one.  Sealed, chat still works on the keys already
    # rendered, and every path that mints or reads one fails: enrollment,
    # my_key, rotation, approving a course.  After a reboot this line is the
    # only thing on the page that says so.
    if curl -fs --max-time 5 "http://127.0.0.1:${BAO_PORT:-8200}/v1/sys/seal-status" | grep -q '"sealed":true'; then
        echo "  warn  openbao is SEALED — no key can be minted or fetched until: just bao-unseal"
    fi
    check "keycloak (realm)"   "http://localhost:${AUTH_PORT:-8080}/realms/${KC_REALM:-classroom}/.well-known/openid-configuration"
    # A live realm is not a working sign-in.  The portal's first box served a
    # green smoke and a green deploy for half a day while nobody could sign
    # in (2026-11-12): its client had no https callback registered, and
    # OPENID_CLIENT_SECRET still read the template's paste-from-keycloak line.
    # Both are hand steps on a fresh box (docs/admin-guide.md), so ask
    # Keycloak the two questions the chat's sign-in asks it.  The auth
    # endpoint answers 400 for an unregistered redirect; the token endpoint,
    # handed a bogus code, says invalid_grant when the secret is right and
    # unauthorized_client when it isn't (each run logs one CODE_TO_TOKEN_ERROR
    # event — that's this).  The secret goes in on stdin, never on argv.
    oidc="http://localhost:${AUTH_PORT:-8080}/realms/${KC_REALM:-classroom}/protocol/openid-connect"
    cb="${DOMAIN_SERVER:-http://localhost:3080}${OPENID_CALLBACK_URL:-/oauth/openid/callback}"
    cbq=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$cb")
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 \
        "$oidc/auth?client_id=${OPENID_CLIENT_ID:-librechat}&response_type=code&scope=openid&redirect_uri=$cbq" || true)
    if [ "$code" = 200 ]; then echo "  ok    sign-in callback registered ($cb)"
    else echo "  FAIL  sign-in callback NOT registered in Keycloak's ${OPENID_CLIENT_ID:-librechat} client (HTTP ${code:-none}): add $cb to its Valid redirect URIs"; fail=1; fi
    tok=$(printf 'user = "%s:%s"\n' "${OPENID_CLIENT_ID:-librechat}" "${OPENID_CLIENT_SECRET:-}" | curl -s -K - --max-time 10 \
        -d grant_type=authorization_code -d code=smoke-not-a-code --data-urlencode "redirect_uri=$cb" "$oidc/token" || true)
    case "$tok" in
        *invalid_grant*) echo "  ok    sign-in client secret matches Keycloak" ;;
        *) echo "  FAIL  OPENID_CLIENT_SECRET does not match Keycloak's ${OPENID_CLIENT_ID:-librechat} client: copy it from Clients -> ${OPENID_CLIENT_ID:-librechat} -> Credentials into .env, then just up"; fail=1 ;;
    esac
    exit $fail

# Prove every rendered course instance answers through the edge (TLS + vhost)
fleet-smoke:
    #!/usr/bin/env bash
    set -uo pipefail
    dom="${ALMANAC_DOMAIN:-localhost}"
    port="${EDGE_HTTPS_PORT:-443}"
    fail=0; found=0
    for envf in fleet/*.env; do
        [ -e "$envf" ] || continue
        found=1
        slug=$(basename "$envf" .env)
        for host in "$slug.$dom" "$slug-admin.$dom"; do
            ok=""
            for i in $(seq 1 18); do
                if curl -fsko /dev/null --max-time 10 --resolve "$host:$port:127.0.0.1" "https://$host:$port/"; then
                    ok=1; break
                fi
                sleep 5
            done
            if [ -n "$ok" ]; then echo "  ok    $host"; else echo "  FAIL  $host"; fail=1; fi
        done
    done
    [ "$found" = 1 ] || echo "  (no course instances rendered yet — just course ...)"
    exit $fail

# ---- Is the egress guardrail actually enforced? ------------------------------
# `just smoke` proves the stack is serving.  This proves a SECURITY CONTROL is
# doing something, which is a different question and a harder one: a control
# that parses is not a control that runs.
#
# Layers 1-3 are Actions, and the third is the one that matters:
#   1  placement — is the knob where the enforcing code actually reads it?
#   2  posture   — what does this configuration MEAN? (an empty allowlist is
#                  no allowlist; there is no way to spell deny-all)
#   3  enforcement — ask the pinned image's OWN isActionDomainAllowed, with
#                  this instance's real list.  Not our reimplementation of
#                  the rule, not the vendor's description of it.  The code.
#   4  MCP servers — the image's own isMCPDomainAllowed, the same way.
#   5  a course only: the edge refuses writes to the admin config API on
#      the course's host and on its panel's way in, and passes Groups.  Sent
#      with no credential, so nothing can change even if one got through —
#      and getting through, to any LibreChat status, is the failure.
#
# The probe is piped in over stdin and never written to disk inside a running
# container — same spirit as the prod-probe pattern in docs/design-walls.md:
# verify on the box without changing the box.

# Prove the egress allowlists and the admin-config wall enforce:  just egress-check [slug]
egress-check slug="":
    #!/usr/bin/env bash
    set -uo pipefail
    if [ -n "{{slug}}" ]; then
        targets="alm-chat-{{slug}}"
    else
        targets=$(docker ps --format '{{{{.Names}}' \
            | grep -E '^(alm-librechat|alm-chat-)' | sort || true)
    fi
    [ -n "$targets" ] || { echo "  no LibreChat instances running — just up"; exit 1; }
    fail=0
    for c in $targets; do
        echo
        echo "######## $c ########"
        # No -e CONFIG_PATH: `docker exec` already inherits the container's
        # own environment, so the probe reads the config THAT instance was
        # told to read rather than one we guessed at.  ALM_STARTED_AT is the
        # one thing the probe can't see from inside — it's how Layer 0 tells
        # "fixed" apart from "fixed on disk, not yet restarted."
        started=$(docker inspect --format '{{{{.State.StartedAt}}' "$c" 2>/dev/null || true)
        # The mount SOURCE on the host for this instance's config, so Layer 0a
        # can compare its inode against the one the container actually sees.
        # Every template stays on ONE line: `just` dedents recipe bodies, and a
        # continuation sitting at column 0 ends the recipe instead (this file's
        # own wall, walked into once — pipeline #37).
        src=$(docker inspect "$c" --format '{{{{range .Mounts}}{{{{if eq .Destination "/app/conf"}}{{{{.Source}}{{{{end}}{{{{end}}' 2>/dev/null || true)
        if [ -n "$src" ]; then
            hostfile="$src/librechat.yaml"
        else
            # Pre-b258123 shape: the config was bind-mounted as a single FILE.
            # That is the very thing Layer 0a exists to catch, so resolve it and
            # let the probe fail rather than skipping the check.
            hostfile=$(docker inspect "$c" --format '{{{{range .Mounts}}{{{{if eq .Destination "/app/librechat.yaml"}}{{{{.Source}}{{{{end}}{{{{end}}' 2>/dev/null || true)
        fi
        ino=""
        [ -n "$hostfile" ] && [ -e "$hostfile" ] && ino=$(stat -c %i "$hostfile")
        # Layer 5 (a course only): the edge must refuse admin-config writes on
        # the course's own host AND on the way its panel calls the API.  The
        # panel's API_SERVER_URL is read by name — the template picks that one
        # variable, so no other line of the panel's env (its course's secrets)
        # ever reaches this shell.
        # Layer 8 (every instance): the edge's img-src CSP, read off the
        # public host this instance answers on.
        course_host=""; panel_api=""; public_host="${CHAT_HOST:-}"
        case "$c" in alm-chat-*)
            slug="${c#alm-chat-}"
            course_host="$slug.${ALMANAC_DOMAIN:-localhost}"; public_host="$course_host"
            panel_api=$(docker inspect "alm-panel-$slug" --format '{{{{range .Config.Env}}{{{{if eq (index (split . "=") 0) "API_SERVER_URL"}}{{{{index (split . "=") 1}}{{{{end}}{{{{end}}' 2>/dev/null || true)
        esac
        docker exec -i -w /app -e ALM_STARTED_AT="$started" -e ALM_HOST_INO="$ino" \
            -e ALM_COURSE_HOST="$course_host" -e ALM_PANEL_API="$panel_api" -e ALM_PUBLIC_HOST="$public_host" \
            "$c" node < scripts/egress-probe.js || fail=1
    done
    # Layer 8 for the testbench (a portal box's second LibreChat, its own repo):
    # a box that serves TESTBENCH_HOST must send the same img-src wall there,
    # since its turns carry outside text too.  Read through the edge from the
    # front office's container; the testbench's other layers aren't ours.
    if [ -z "{{slug}}" ] && [ -n "${TESTBENCH_HOST:-}" ]; then
        echo
        echo "######## testbench ($TESTBENCH_HOST) ########"
        docker exec -i -w /app -e ALM_ONLY_LAYER8=1 -e ALM_PUBLIC_HOST="$TESTBENCH_HOST" \
            alm-librechat node < scripts/egress-probe.js || fail=1
    fi
    echo
    if [ "$fail" = 0 ]; then
        echo "  every aLLManac instance checked: the allowlists are enforced, and every"
        echo "  course's edge refuses admin-config writes on both ways in, Insights is off,"
        echo "  and every chat host refuses an answer's image from anywhere else."
        echo "  (Scope is this stack — containers named alm-librechat / alm-chat-*."
        echo "   A LibreChat on this box that isn't ours is not ours to vouch for.)"
    else
        echo "  at least one instance FAILED — read the layer that reported it."
        echo "  A finding here is a real hole, not a flaky test: the check asks"
        echo "  the running image's own guard, so a FAIL is what an agent would"
        echo "  actually be permitted to reach."
    fi
    exit $fail

# ---- Does each course's service token speak for that course alone? ----------
# Decision 32 (docs/registrar-spec.md, "Service tokens — one per course").
# Every course holds its own two MCP tokens, derived from COURSE_MCP_SECRET;
# the front door's are good only with no X-Course.  This asks the two live
# services, from inside the registrar — it mounts fleet/, so it reads each
# course's env where it lies and nothing is copied out.  No token is printed.
#
# Right after a deploy that brings decision 32 (or rotates the secret) this is
# RED until `just render` rewrites the course envs — it says so per course,
# and that red is the truth: those courses' tools are refusing.  Run
# `just render`, then this again.
#
# Prove each course's MCP tokens work for that course and no other
course-tokens-check:
    {{compose}} exec -T -w /app registrar python - < scripts/course-tokens-probe.py

# The sources service (profile `sources`) against the live services, through
# its own egress proxy: one small call per connector this box runs (OpenAlex by
# its free DOI lookup, so no budget is spent), then the wall, which must hold:
# no direct route out, and the proxy refuses a host that isn't a connector's.
#
# Check each scholarly source answers, and the egress wall holds
sources-check:
    {{compose}} exec -T sources python - < scripts/sources-probe.py

# Show container status
ps:
    {{compose}} ps
    @test -f {{vllm_compose}} && {{vllm}} ps 2>/dev/null || true

# Every build owes infosec a fresh dependency tree.  Versions move under a
# pin (the images we build here move on every build), so this is not a
# tarball someone remembers to email — it is rewritten by `just build`, and
# the edge serves sbom/latest/ at https://<CHAT_HOST>/sbom/ behind
# SBOM_TOKEN, so the scanner's list holds one live URL per box.
#
# Only images ON THIS BOX are scanned (build runs after pull, so that is the
# whole app stack; the multi-GB vLLM image counts on the GPU box, where it
# already lives).  Absent ones are listed as skipped in index.json — a
# missing entry is visible, never silently streamed from a registry mid-deploy.
# sbom/latest/ is REPLACED by rename (the edge mounts sbom/, the parent, for
# exactly the inode reason in design-walls.md), and each run also leaves a
# dated tarball in sbom/archive/ (last 30 kept).
#
# SBOMs (SPDX + CycloneDX JSON) for every image on this box → sbom/latest/
sbom:
    #!/usr/bin/env bash
    set -euo pipefail
    rev=$(git describe --always --dirty)
    now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    work="sbom/.build-$$"
    rm -rf "$work"; mkdir -p "$work" sbom/archive
    images=$( (COMPOSE_PROFILES=edge,workbench {{compose}} config --images; \
               [ -f {{vllm_compose}} ] && {{vllm}} config --images || true) | sort -u )
    # syft runs as THIS user (plus the socket's group) so the output is ours
    # to replace next build, not root's — which means the image's /tmp is
    # not writable, so it gets a scratch dir of ours mounted there.
    sockgid=$(stat -c %g /var/run/docker.sock)
    mkdir -p "$work/.tmp"
    entries=""; skipped=""
    for img in $images; do
        safe=$(echo "$img" | tr '/:@' '___')
        if ! docker image inspect "$img" >/dev/null 2>&1; then
            echo "  skip (not on this box)  $img"
            skipped="${skipped}${skipped:+,}\"$img\""
            continue
        fi
        id=$(docker image inspect --format '{{{{.Id}}' "$img")
        digest=$(docker image inspect --format '{{{{if .RepoDigests}}{{{{index .RepoDigests 0}}{{{{end}}' "$img")
        # syft unpacks the whole image into $work/.tmp, which sits on the same
        # disk as Mongo's data.  Filling it killed Mongo mid-deploy on the
        # stable box (2026-11-05: a 13 GB rag_api image, 9 GB free).  An SBOM
        # is worth less than the database, so a tight disk skips the scan.
        size=$(docker image inspect --format '{{{{.Size}}' "$img")
        avail=$(df --output=avail -B1 "$work" | tail -1 | tr -d ' ')
        if [ $(( avail - 2 * size )) -lt $(( 4 * 1024 * 1024 * 1024 )) ]; then
            echo "  skip (disk: $((avail >> 30)) GiB free, image $((size >> 30)) GiB — free space with: docker image prune)  $img" >&2
            skipped="${skipped}${skipped:+,}\"$img\""
            continue
        fi
        echo "scanning  $img"
        docker run --rm --user "$(id -u):${sockgid}" -e HOME=/tmp \
            -v "$PWD/$work/.tmp":/tmp \
            -v /var/run/docker.sock:/var/run/docker.sock \
            -v "$PWD/$work":/out \
            {{syft}} scan "$img" \
              -o spdx-json=/out/"$safe".spdx.json \
              -o cyclonedx-json=/out/"$safe".cdx.json
        spdx_sha=$(sha256sum "$work/$safe.spdx.json" | cut -d' ' -f1)
        cdx_sha=$(sha256sum "$work/$safe.cdx.json" | cut -d' ' -f1)
        entries="${entries}${entries:+,}
    {\"image\": \"$img\", \"image_id\": \"$id\", \"repo_digest\": \"${digest:-}\",
     \"spdx\": \"$safe.spdx.json\", \"spdx_sha256\": \"$spdx_sha\",
     \"cyclonedx\": \"$safe.cdx.json\", \"cyclonedx_sha256\": \"$cdx_sha\"}"
    done
    channel="{{channel}}"
    cat > "$work/index.json" <<JSON
    {
      "generator": "aLLManac just sbom",
      "generated": "$now",
      "git": "$rev",
      "channel": "$channel",
      "syft": "{{syft}}",
      "formats": ["spdx-json", "cyclonedx-json"],
      "images": [$entries
      ],
      "skipped": [$skipped]
    }
    JSON
    rm -rf "$work/.tmp"
    chmod -R a+rX "$work"
    # Replace by rename — a scanner mid-fetch sees the old set or the new
    # set, never a half-written one.  The edge mounts sbom/ (the parent).
    if [ -d sbom/latest ]; then mv sbom/latest "sbom/.old-$$"; fi
    mv "$work" sbom/latest
    rm -rf "sbom/.old-$$"
    tar czf "sbom/archive/almanac-sbom-${stamp}-${rev}.tar.gz" -C sbom latest
    ls -t sbom/archive/*.tar.gz 2>/dev/null | tail -n +31 | xargs -r rm -f
    echo
    echo "sbom/latest: $(ls sbom/latest | grep -c spdx) images  (git ${rev}, ${now})"
    echo "live at: https://${CHAT_HOST:-chat.localhost}/sbom/   (Authorization: Bearer \$SBOM_TOKEN)"

# ---- Local inference (site-local: site/inference/vllm.compose.yml) -----------
# Separate stack so the model stays loaded while the app stack
# deploys/bounces.  SITE-local because inference is whatever
# INFERENCE_BASE_URL points at — a box with no GPU deletes site/inference/
# and these recipes say so instead of failing at docker.
# Needs the NVIDIA Container Toolkit.  Same .env drives it (VLLM_* vars).

# Refuse clearly rather than handing docker a path that isn't there.
_vllm-here:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -f {{vllm_compose}} ]; then
        echo "no {{vllm_compose}} — this box doesn't run local inference."
        echo
        echo "That is a supported state, not a broken one.  The gateway uses"
        echo "whatever INFERENCE_BASE_URL points at:"
        grep '^INFERENCE_BASE_URL=' .env 2>/dev/null | sed 's/^/  /' || echo "  (not set in .env)"
        echo
        echo "To run vLLM here after all:  cp -r site.example/inference site/"
        exit 1
    fi

# Start local vLLM (first boot downloads the model — be patient)
vllm-up: _vllm-here
    {{vllm}} up -d

# Stop local vLLM (unloads the model; app stack is untouched)
vllm-down: _vllm-here
    {{vllm}} down

# Tail vLLM logs (watch a cold model load here)
vllm-logs: _vllm-here
    {{vllm}} logs -f --tail=100

# Pull the pinned vLLM image
vllm-pull: _vllm-here
    {{vllm}} pull

# Prove inference is actually serving (health + the model list)
vllm-smoke:
    #!/usr/bin/env bash
    set -uo pipefail
    for i in $(seq 1 18); do
        if curl -fso /dev/null --max-time 10 "http://localhost:${VLLM_PORT:-8000}/health"; then
            echo "  ok    vllm /health"
            curl -fs "http://localhost:${VLLM_PORT:-8000}/v1/models" | python3 -m json.tool
            exit 0
        fi
        sleep 5
    done
    echo "  FAIL  vllm (http://localhost:${VLLM_PORT:-8000}/health) — cold model loads take minutes: just vllm-logs"
    exit 1

# ---- Pre-staged models (nothing is fetched at runtime) -----------------------
# The RAG service embeds with a local CPU model and will DOWNLOAD IT ON FIRST
# USE if the cache is cold.  That is one runtime fetch too many: it is egress
# from a service that should need none, it is a model nobody approved, and on
# an air-gapped box it simply fails — leaving every agent talking and knowing
# nothing, because knowledge files cannot embed.  So stage it deliberately,
# once, as an operator act.  See docs/design-walls.md, "The inference runtime
# gets no egress".

# What is actually staged?  Reads the cache, touches no network.
embed-check:
    #!/usr/bin/env bash
    set -uo pipefail
    {{compose}} run --rm --no-deps -T rag_api sh -c '
        m="${EMBEDDINGS_MODEL:-?}"
        d="/root/.cache/huggingface/hub/models--$(echo "$m" | tr "/" "-" | sed "s/-/--/")"
        echo "  model    $m"
        if [ ! -d "$d" ]; then
            echo "  FAIL     not staged — first embed will try to download it"
            echo "           stage it:  just embed-stage"
            exit 1
        fi
        n=$(find "$d/snapshots" \( -type f -o -type l \) 2>/dev/null | wc -l)
        echo "  ok       staged, $n files, $(du -sh "$d" | cut -f1)"
        find "$d/snapshots" -name "*.safetensors" -o -name "*.bin" | head -3 | sed "s|.*/|           |"
    '

# Air-gapped sites: run this on a staging box, then `just embed-export` there
# and `just embed-import` here.
# Download the embedding model into the cache volume now (needs egress ONCE).
embed-stage:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "staging the embedding model (needs network for this command only)"
    {{compose}} run --rm --no-deps -T rag_api python -c 'import os; from huggingface_hub import snapshot_download; m=os.environ["EMBEDDINGS_MODEL"]; print("  downloading "+m); print("  cached at "+snapshot_download(m))'
    just embed-check

# Tar the staged cache for transport to a box with no internet.
embed-export out="hf-cache.tar":
    #!/usr/bin/env bash
    set -euo pipefail
    d=$(cd "$(dirname "{{out}}")" && pwd); f=$(basename "{{out}}")
    {{compose}} run --rm --no-deps -T -v "$d:/xfer" rag_api \
        tar -C /root/.cache/huggingface -cf "/xfer/$f" .
    echo "  wrote $d/$f  ($(du -h "$d/$f" | cut -f1))"
    echo "  copy it to the target box, then:  just embed-import $f"

# Load a tarball from `just embed-export` into this box's cache volume.
embed-import tarball="hf-cache.tar":
    #!/usr/bin/env bash
    set -euo pipefail
    [ -f "{{tarball}}" ] || { echo "no such file: {{tarball}}"; exit 1; }
    d=$(cd "$(dirname "{{tarball}}")" && pwd); f=$(basename "{{tarball}}")
    {{compose}} run --rm --no-deps -T -v "$d:/xfer" rag_api \
        tar -C /root/.cache/huggingface -xf "/xfer/$f"
    just embed-check

# Tail logs (all services, or one: just logs librechat)
logs svc="": _fleet
    {{compose}} logs -f --tail=100 {{svc}}

# ---- The course fleet & the escrow -------------------------------------------
# One LibreChat instance per course (docs/registrar-spec.md).  The registrar
# renders everything; these recipes own the docker lifecycle around it —
# no docker socket ever enters a service container.

# Create/update a course + provision everything:  team, service key, OIDC
# client + door roles, instance render, vhost — then start it.  Idempotent;
# extra flags pass through (e.g. --budget 1500 --ta ta@x.edu --college natsci):
#   just course engr301-2026fall "ENGR 301 (Fall 2026)" prof.vex@example.edu
course slug name +instructors:
    {{compose}} exec -T registrar python course_admin.py create "{{slug}}" "{{name}}" {{instructors}} </dev/null
    @{{just_executable()}} course-up

# Re-run a course's provisioning against courses.yaml as it is now — team,
# service key, roles, renders — and enroll everyone on `students:`.  This is
# also what carries a raised `key_fuse` onto keys people already hold: a key
# keeps the fuse it was born with until this runs, and then rises by the
# difference (a rotated key keeps its debt).  Up only.  Idempotent.
#   just course-reconcile engr301-2026fall
course-reconcile slug:
    {{compose}} exec -T registrar python course_admin.py reconcile "{{slug}}" </dev/null

# Start newly rendered instances + reload the edge's vhosts (graceful).
#
# Serialized on a lock since 2026-09-22, when this got a second caller: the
# fleet watcher (below) runs it whenever the registrar rewrites fleet.yml,
# and `just course` both rewrites fleet.yml AND runs this — so without the
# lock one course created by hand is two `compose up`s racing each other.
# Start newly rendered instances + reload the edge's vhosts (graceful)
course-up: _status-dir
    #!/usr/bin/env bash
    set -uo pipefail
    exec 9>fleet/.course-up.lock
    flock -w 600 9 || { echo "course-up: another run held the lock for 10 minutes"; exit 1; }
    {{compose}} up -d --remove-orphans || exit 1
    {{compose}} ps --status=running --services 2>/dev/null | grep -qx edge \
      && {{compose}} exec -T edge caddy reload --config /etc/caddy/Caddyfile </dev/null \
      && echo "edge reloaded" || echo "(edge not running — vhosts load when it starts)"

# The fleet watcher: start what the registrar renders, without a shell.
#
# The registrar may never hold the docker socket (docs/registrar-spec.md),
# so a course created from CHAT — course_create, course_approve — is fully
# provisioned and rendered but not running until something on the host runs
# `just course-up`.  This installs that something: a systemd --user path
# unit on fleet/fleet.yml, which every provision rewrites last, after the
# course's own files.  Runs as whoever installs it — the repo owner, the
# same uid the registrar renders as.  `just course-up` by hand is always
# the fallback, and the watcher changes nothing else about the box.
#
# Install the fleet watcher + boot unseal (systemd --user) — once per box
fleet-watch-install:
    #!/usr/bin/env bash
    set -euo pipefail
    d="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$d"
    cat > "$d/almanac-fleet.service" <<EOF
    [Unit]
    Description=aLLManac: start course instances the registrar rendered
    [Service]
    Type=oneshot
    WorkingDirectory={{justfile_directory()}}
    # Let a burst of renders settle into one run.
    ExecStartPre=/bin/sleep 3
    ExecStart={{just_executable()}} course-up
    EOF
    cat > "$d/almanac-fleet.path" <<EOF
    [Unit]
    Description=aLLManac: watch the rendered fleet
    [Path]
    PathChanged={{justfile_directory()}}/fleet/fleet.yml
    Unit=almanac-fleet.service
    [Install]
    WantedBy=default.target
    EOF
    # The escrow comes back SEALED from every reboot, and until 2026-09-23 only
    # `just up`/`deploy` unsealed it — so a box that rebooted on its own served
    # chat and refused every key until someone pushed.  Same lingering user
    # manager, same once-per-box install, so it rides along here.
    cat > "$d/almanac-unseal.service" <<EOF
    [Unit]
    Description=aLLManac: unseal the escrow after boot
    [Service]
    Type=oneshot
    WorkingDirectory={{justfile_directory()}}
    # Up to ten minutes for docker and openbao to answer on a cold boot.
    ExecStart={{just_executable()}} bao-unseal 120
    # Then sign-in: every LibreChat raced Keycloak at boot, and one that lost
    # stays unable to sign anyone in until restarted (see oidc-settle).  The
    # leading "-" runs it even when the unseal failed.
    ExecStart=-{{just_executable()}} oidc-settle 120
    TimeoutStartSec=25min
    [Install]
    WantedBy=default.target
    EOF
    systemctl --user daemon-reload
    systemctl --user enable --now almanac-fleet.path
    systemctl --user enable almanac-unseal.service
    echo "fleet watcher on — journalctl --user -u almanac-fleet shows each run"
    echo "boot unseal on  — journalctl --user -u almanac-unseal after a reboot"
    if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
      echo "WARN: lingering is off for $USER, so the watcher stops when you log out."
      echo "      sudo loginctl enable-linger $USER"
    fi

# Is the fleet running the templates we shipped?  Renders every course into
# MEMORY and diffs against the fleet volume — changes nothing, reads no
# escrow, calls no Keycloak (the two pass-through credentials come out of the
# render being checked), so it is safe in the middle of a deploy.
#
# It reports and never repairs, deliberately: recreating a course instance
# during a routine deploy is a bigger surprise than a red pipeline, and this
# is a class of bug you want told to you.  Red means run `just render`.
#
# A course in courses.yaml with no render yet is listed, not red — an
# unprovisioned record must not fail every deploy on the box.
#
# Refuse to answer a render question with a registrar that isn't this tree.
#
# `render-check` renders INSIDE the container and diffs against the fleet
# volume.  If the container predates a change to render.py, it renders the
# OLD template and compares it to files the OLD template wrote — both sides
# stale, and the check reports green.  It is structurally blind to exactly
# the drift it exists to catch, and it was: on 2026-09-21 the running
# registrar had zero occurrences of `context_tokens` against nine in the
# tree, and `render-check` said "every rendered file current."
#
# Inside `just deploy` this cannot happen — `build` and `up` run first, so
# the container is current by the time render-check runs.  It is the HAND
# run that lies, which is the one the "verify on the box" wall tells you to
# make.  So: prove the deployed registrar is this tree before believing
# anything it says about renders.  The Dockerfile COPYs these verbatim, so
# the bytes are comparable.
_registrar-current:
    #!/usr/bin/env bash
    set -euo pipefail
    # Per-file digests, SORTED — not a concatenation.  `planes/*.py` expands
    # in a different order inside the container (C locale puts __init__.py
    # first; the host's does not), so concatenating compares the sort order
    # as well as the bytes and reports a difference that isn't one.  Cost me
    # a false FAIL on a container that was already correct.
    files="server.py reconcile.py render.py course_admin.py"
    host=$(cd registrar && sha256sum $files planes/*.py \
      | LC_ALL=C sort | sha256sum | cut -d" " -f1)
    cont=$({{compose}} exec -T registrar sh -c \
      "cd /app && sha256sum $files planes/*.py" </dev/null \
      | LC_ALL=C sort | sha256sum | cut -d" " -f1)
    if [ "$host" != "$cont" ]; then
      echo "  FAIL the deployed registrar is NOT this working tree."
      echo "       Anything it says about renders describes the OLD templates,"
      echo "       including a green render-check.  Run \`just deploy\` first."
      exit 1
    fi

# Report (never repair) course renders the deployed templates would change
render-check: _registrar-current
    #!/usr/bin/env bash
    set -uo pipefail
    {{compose}} exec -T registrar python course_admin.py render --check </dev/null && exit 0
    rc=$?
    # A fresh box still holds _fleet's seed, so its first deploy is red here
    # with nothing having changed (2026-10-12, a new test box).  Same fix —
    # but say why, and that the steps after this one never ran.
    if head -1 fleet/fleet.yml 2>/dev/null | grep -q '^# seeded by'; then
      echo "  This box has never rendered its fleet — every fresh box's first deploy stops here."
      echo "  just render, then just deploy again: the steps after render-check did not run."
    fi
    exit $rc

# Re-render every course from courses.yaml with the registrar image you just
# deployed, then recreate what changed and reload the edge.  This is the
# verb the "a render-template change is INERT until something reconciles"
# wall asks for: `just deploy` ships render.py; `just render` makes it true.
# `just render-check` is the guard that tells you when you owe it a run.
#
# course-up recreates only what changed DEFINITION.  A template change that
# lands only in a course's librechat.yaml changes the file in a mounted dir
# and nothing else, so up leaves the instance on its old config — and
# render-check goes green anyway, because it diffs files, not processes.
# Measured 2026-09-29: the course-chat spec rendered, render-check green,
# both chats still booted from the day before.  config-refresh is the step
# that restarts on changed mount contents; render ends with it.
#
# Re-render every course from the deployed templates, then recreate + reload
render:
    {{compose}} exec -T registrar python course_admin.py render </dev/null
    @{{just_executable()}} course-up
    @{{just_executable()}} config-refresh

# List the registrar's course records
courses:
    {{compose}} exec -T registrar python course_admin.py list </dev/null

# The fleet from above: every instance, its people, agents, files, size and
# pool on one page — fleet/inventory.md (+ .json for whoever wants a feed).
# Metadata only; the same census the fleet_* chat tools give platform admins.
fleet:
    {{compose}} exec -T registrar python course_admin.py inventory </dev/null

# Nominated agents ("this one is worth copying") and the export that turns
# one into fleet/templates/<id>-<name>.yaml — a file to read, fork, and seed.
nominations:
    {{compose}} exec -T registrar python course_admin.py nominations </dev/null

template id:
    {{compose}} exec -T registrar python course_admin.py template "{{id}}" </dev/null

# What broke, and — for reports about an answer — the question and the answer
# that came back.  That second half is the point: it turns "the guide didn't
# know about X" into a retrieval trace you can take to the corpus.
# Problem reports filed from the chat: open (default), triaged, closed or all
reports status="open":
    {{compose}} exec -T registrar python course_admin.py reports --status "{{status}}" </dev/null

report-close id note:
    {{compose}} exec -T registrar python course_admin.py report-close "{{id}}" --note "{{note}}" </dev/null

# Prove the notification channels from the box: prints what's configured
# (never a secret), sends one test email (to EMAIL, else the `admins:` list)
# and one desk-webhook post.  With no SMTP_HOST the email lands in
# registrar/outbox.log, which is the right answer on a box with no relay.
# Send one test through the configured mail and webhook channels
notify-test email="":
    {{compose}} exec -T registrar python course_admin.py notify-test "{{email}}" </dev/null

# The list is operator-edited like the rest of courses.yaml, so this is the
# read-only look at it — add or remove names by editing the file.
# Who may work the report queue from chat (`devs:` in courses.yaml)
devs:
    {{compose}} exec -T registrar python -c "import reconcile as R; d=R.load_courses(); print('devs:  ' + (', '.join(d['devs']) or '(none)')); print('admins:' + (', '.join(d['admins']) or '(none)') + '  (triage implicitly)')" </dev/null

# Check courses.yaml without touching anything — run it after hand-editing.
# `just course` runs the same checks itself and refuses on errors; this is
# the read-only version for when you want to look before you provision.
course-check:
    {{compose}} exec -T registrar python course_admin.py validate </dev/null

# ---- The term: close, reopen, archive (docs/registrar-spec.md, "The term") ----
# A course is one term (engr301-2026fall); `address:` is the stable name that
# redirects to whichever term claims it.  Closing is two steps and only the
# second is irreversible — neither deletes anything.

# Its team is blocked (no key spends, chat included); sign-in, history and
# agents stay up for the 14-day export window.  Undo: course-reopen.
#
# Freeze a course at the end of its term (the export window opens)
course-close slug:
    {{compose}} exec -T registrar python course_admin.py close "{{slug}}" </dev/null
    @{{just_executable()}} course-up

# Undo a course-close (not an archive): unblock the team, clear the date
course-reopen slug:
    {{compose}} exec -T registrar python course_admin.py reopen "{{slug}}" </dev/null
    @{{just_executable()}} course-up

# Every key revoked, sign-in disabled, the instance and its vhost gone — data
# and volumes stay.  Refused inside the export window without --force:
#   just course-archive engr301-2026fall --force
#
# End a closed course: keys revoked, sign-in shut, instance down
course-archive slug *flags:
    {{compose}} exec -T registrar python course_admin.py archive "{{slug}}" {{flags}} </dev/null
    @{{just_executable()}} course-up

# The new term takes its predecessor's address; '-' drops one:
#   just course-address engr301-2027fall engr301
#
# Point a stable address (engr301) at a course's current term
course-address slug address:
    {{compose}} exec -T registrar python course_admin.py address "{{slug}}" "{{address}}" </dev/null
    @{{just_executable()}} course-up

# ---- OpenBao: the escrow ------------------------------------------------------

# The once-per-box ritual: init, unseal, audit device, kv2 mount, policy,
# AppRole — then writes BAO_UNSEAL_KEY + the registrar's role creds into
# .env (fill pattern: never touches set values) and prints the ROOT TOKEN
# EXACTLY ONCE.  Store that token in a password manager; it is not saved.
# Re-provisioning an already-initialized bao: BAO_ROOT_TOKEN=... just bao-init
bao-init:
    #!/usr/bin/env bash
    set -euo pipefail
    b() {  # run bao inside the container; token via env when provisioning
        # The name only: compose fills the value from this environment, so the
        # token never sits in a command line (ps, /proc, an audit log).
        BAO_TOKEN="${ROOT_TOKEN:-}" {{compose}} exec -T ${ROOT_TOKEN:+-e BAO_TOKEN} openbao bao "$@" </dev/null
    }
    for i in $(seq 1 18); do
        {{compose}} exec -T openbao bao status </dev/null >/dev/null 2>&1 && break
        rc=$?; [ $rc -eq 2 ] && break   # sealed = answering
        sleep 5
    done
    st=$({{compose}} exec -T openbao bao status -format=json </dev/null || true)
    initialized=$(printf '%s' "$st" | python3 -c "import sys,json; print(json.load(sys.stdin).get('initialized'))" 2>/dev/null || echo "")
    ROOT_TOKEN="${BAO_ROOT_TOKEN:-}"
    fresh=""
    if [ "$initialized" != "True" ] && [ "$initialized" != "true" ]; then
        out=$({{compose}} exec -T openbao bao operator init -key-shares=1 -key-threshold=1 -format=json </dev/null)
        UNSEAL_KEY=$(printf '%s' "$out" | python3 -c "import sys,json; print(json.load(sys.stdin)['unseal_keys_b64'][0])")
        ROOT_TOKEN=$(printf '%s' "$out" | python3 -c "import sys,json; print(json.load(sys.stdin)['root_token'])")
        {{compose}} exec -T openbao bao operator unseal "$UNSEAL_KEY" </dev/null >/dev/null
        fresh=1
    else
        UNSEAL_KEY=$(grep '^BAO_UNSEAL_KEY=' .env 2>/dev/null | head -1 | cut -d= -f2- || true)
        if [ -z "$ROOT_TOKEN" ]; then
            if grep -q '^BAO_REGISTRAR_ROLE_ID=.' .env 2>/dev/null; then
                echo "bao-init: already initialized and provisioned — nothing to do"
                exit 0
            fi
            echo "bao-init: already initialized but the registrar isn't provisioned."
            echo "re-run with the root token:  BAO_ROOT_TOKEN=... just bao-init"
            exit 1
        fi
    fi
    # The audit device is declared in openbao/config.hcl, never enabled here:
    # 2.x refuses it over the API, and this line used to swallow that refusal
    # and print "audit on" over an empty log directory.  Check it instead.
    if ! b audit list -format=json | grep -q '"file/"'; then
        echo "bao-init: no audit device — openbao/config.hcl has no audit block, or bao hasn't restarted since it gained one"
        exit 1
    fi
    b secrets enable -path=almanac kv-v2 2>/dev/null || true
    BAO_TOKEN="${ROOT_TOKEN:-}" {{compose}} exec -T ${ROOT_TOKEN:+-e BAO_TOKEN} openbao bao policy write registrar - <<'POL'
    path "almanac/data/courses/*"     { capabilities = ["create", "read", "update", "delete", "list"] }
    path "almanac/metadata/courses/*" { capabilities = ["read", "delete", "list"] }
    POL
    b auth enable approle 2>/dev/null || true
    b write auth/approle/role/registrar token_policies=registrar token_ttl=1h token_max_ttl=4h >/dev/null
    ROLE_ID=$(b read -field=role_id auth/approle/role/registrar/role-id)
    SECRET_ID=$(b write -f -field=secret_id auth/approle/role/registrar/secret-id)
    fill() {  # same contract as `just secrets`: append if missing, never touch set values
        if ! grep -q "^${1}=" .env; then echo "${1}=${2}" >> .env; echo "  ${1}  — written"
        elif grep -q "^${1}=$" .env; then sed -i "s|^${1}=$|${1}=${2}|" .env; echo "  ${1}  — written"
        else echo "  ${1}  — already set, left alone"; fi
    }
    [ -n "${UNSEAL_KEY:-}" ] && fill BAO_UNSEAL_KEY "$UNSEAL_KEY"
    fill BAO_REGISTRAR_ROLE_ID "$ROLE_ID"
    fill BAO_REGISTRAR_SECRET_ID "$SECRET_ID"
    {{compose}} up -d registrar >/dev/null 2>&1 || true
    echo
    echo "the escrow is open: kv2 at almanac/, audit on, registrar AppRole provisioned"
    if [ -n "$fresh" ]; then
        echo
        echo "ROOT TOKEN (shown ONCE — password manager, not .env):  $ROOT_TOKEN"
    fi

# `tries` is how many 5s waits for openbao to answer: a minute inside
# `deploy`, where `up` just ran; the boot unit (fleet-watch-install) passes
# more, because at boot the daemon itself may not be up yet.  A wrong key
# exits 1 — it used to print FAILED and exit 0, and a deploy went green with
# the escrow shut.
#
# Unseal after a restart (no-op when unsealed, uninitialized, or key unset).
# Reads .env directly — same dotenv-snapshot trap usage-role documents.
bao-unseal tries="12":
    #!/usr/bin/env bash
    set -uo pipefail
    key=$(grep '^BAO_UNSEAL_KEY=' .env 2>/dev/null | head -1 | cut -d= -f2-)
    [ -z "$key" ] && exit 0
    # An open escrow with no receipts is a broken promise, not a quirk: every
    # page that says "key reads are audited" leans on this file existing.  The
    # device opens it at unseal (openbao/config.hcl); no token needed to look.
    audited() {
        if {{compose}} exec -T openbao test -f /openbao/logs/audit.log </dev/null; then return 0; fi
        echo "openbao — unsealed, but NOT AUDITING: no /openbao/logs/audit.log (openbao/config.hcl's audit block)"
        return 1
    }
    restarted=""
    for i in $(seq 1 {{tries}}); do
        {{compose}} exec -T openbao bao status </dev/null >/dev/null 2>&1; rc=$?
        if [ $rc -eq 0 ]; then           # already unsealed
            {{compose}} exec -T openbao test -f /openbao/logs/audit.log </dev/null && exit 0
            # Open, but booted before its config gained the audit block — the
            # block is read only at startup.  `up` runs this BEFORE
            # config-refresh would restart bao, so repair it here, once: a
            # restart reseals, and the loop unseals it with the device loaded.
            [ -n "$restarted" ] && { audited; exit 1; }
            echo "openbao — open but not auditing; restarting it once to load the audit block"
            {{compose}} restart openbao >/dev/null 2>&1; restarted=1; sleep 3
            continue
        fi
        [ $rc -eq 2 ] && break           # sealed and answering — unseal it
        sleep 5
    done
    # Not answering (no openbao yet) — leave it, but SAY so: from the boot
    # unit this line is the journal's only account of a box left sealed.
    if [ ${rc:-1} -ne 2 ]; then
      echo "openbao — not answering after {{tries}} tries; left as it is (sealed until: just bao-unseal)"
      exit 0
    fi
    if {{compose}} exec -T openbao bao operator unseal "$key" </dev/null >/dev/null; then
      echo "openbao — unsealed"
      audited || exit 1
    else
      echo "openbao — unseal FAILED (check BAO_UNSEAL_KEY)"
      exit 1
    fi

# ---- Who you are is not yours to edit -----------------------------------------
# Every tool trusts `X-User-Email`, which is the Keycloak `email` claim, and
# the roster decides who teaches what BY EMAIL.  Keycloak 26's default user
# profile lets a user edit their own email in the account console, with no
# verification on our realms, so a student could take any address that hasn't
# signed in yet (an instructor before day one) and be them everywhere.
# `duplicateEmailsAllowed: false` only stops taking one already in use.
# Found live on the docker host 2026-10-02: `email` had edit [admin, user] in
# every realm.  The realm import can't fix it (it skips realms that exist), so
# this is a repair that runs every deploy, like oidc-settle: it narrows edit
# to admin in every realm but master and says what it changed.
# Make email admin-only in every realm (repairs, then verifies)
realm-lock:
    #!/usr/bin/env bash
    set -euo pipefail
    kc() {  # kcadm inside the container; the password rides the env, never argv
        # The name only: `-e NAME=value` would put the password in docker's own
        # command line, where ps, /proc and an audit log all read it.
        KC_CLI_PASSWORD="${KC_ADMIN_PASSWORD:?}" {{compose}} exec -T -e KC_CLI_PASSWORD keycloak \
            /opt/keycloak/bin/kcadm.sh "$@" --no-config --server http://localhost:8080 \
            --realm master --user "${KC_ADMIN:-admin}" 2>/dev/null
    }
    realms=$(kc get realms --fields realm </dev/null | python3 -c 'import json,sys; print(" ".join(r["realm"] for r in json.load(sys.stdin) if r["realm"]!="master"))')
    [ -n "$realms" ] || { echo "realm-lock: no realms answered — is keycloak up?"; exit 1; }
    bad=0
    for r in $realms; do
        prof=$(kc get "realms/$r/users/profile" </dev/null)
        fixed=$(printf '%s' "$prof" | python3 -c '
    import json, sys
    d = json.load(sys.stdin)
    hit = False
    for a in d.get("attributes", []):
        if a["name"] == "email":
            perm = a.setdefault("permissions", {})
            if "user" in perm.get("edit", []):
                perm["edit"] = [x for x in perm["edit"] if x != "user"] or ["admin"]
                hit = True
    print(json.dumps(d) if hit else "")')
        if [ -n "$fixed" ]; then
            printf '%s' "$fixed" | kc update "realms/$r/users/profile" -f - >/dev/null
            echo "  fixed  $r — users could edit their own email; now admin-only"
        fi
        now=$(kc get "realms/$r/users/profile" </dev/null | python3 -c 'import json,sys; print(" ".join(next(a for a in json.load(sys.stdin)["attributes"] if a["name"]=="email").get("permissions",{}).get("edit",[])))')
        case " $now " in
            *" user "*) echo "  FAIL   $r — email is still user-editable"; bad=1 ;;
            *) echo "  ok     $r — email editable by: ${now:-nobody}" ;;
        esac
        # Globus's token endpoint takes client_secret_basic and nothing else
        # (its discovery document, 2026-10-16), and Keycloak's broker posts the
        # secret in the body by default.  realm-classroom.json carries it now,
        # but the import never touches a realm that exists — same gap as above.
        # Matched by alias or token URL.  The GET masks the secret and a PUT
        # of the mask keeps it — the registrar's flow wiring relies on the same.
        for idp in $(kc get "realms/$r/identity-provider/instances" </dev/null | python3 -c '
    import json, sys
    for i in json.load(sys.stdin):
        c = i.get("config", {})
        globus = i.get("alias") == "globus" or "auth.globus.org" in c.get("tokenUrl", "")
        if globus and c.get("clientAuthMethod") != "client_secret_basic":
            print(i["alias"])'); do
            kc get "realms/$r/identity-provider/instances/$idp" </dev/null \
              | python3 -c 'import json, sys; d = json.load(sys.stdin); d["config"]["clientAuthMethod"] = "client_secret_basic"; print(json.dumps(d))' \
              | kc update "realms/$r/identity-provider/instances/$idp" -f - >/dev/null
            echo "  fixed  $r — $idp posted its secret in the body; Globus takes basic auth only"
        done
        # The sign-in page's heading and title are the realm's display name,
        # and a realm with none shows its own name: "classroom", on every
        # pillar (pillars/README.md).  The realm can't be renamed (the import
        # would mint a second one on a live box), so it gets PLATFORM_NAME.
        # Only when it has no display name or its bare name: a heading a box
        # set itself, or a branding overlay did, stays.
        dn=$(kc get "realms/$r" --fields displayName,displayNameHtml </dev/null | python3 -c '
    import json, sys
    d = json.load(sys.stdin)
    print("|".join([d.get("displayName") or "", d.get("displayNameHtml") or ""]))')
        name="${PLATFORM_NAME:-aLLManac}" shown="${dn%%|*}" shown_html="${dn#*|}"
        if [ -z "$shown" ] || [ "$shown" = "$r" ]; then
            kc update "realms/$r" -s "displayName=$name" </dev/null >/dev/null
            if [ -z "$shown_html" ] || [ "$shown_html" = "$r" ]; then
                html=$(printf '%s' "$name" | python3 -c 'import html, sys; print(html.escape(sys.stdin.read()))')
                kc update "realms/$r" -s "displayNameHtml=$html" </dev/null >/dev/null
            fi
            echo "  fixed  $r — the sign-in page was headed \"$r\"; now \"$name\""
        fi
        # The first sign-in through an IdP creates the account or links it by
        # email.  Since Keycloak 26.8.2 (CVE-2026-97175) that link is refused
        # unless the IdP has Trust Email on or vouches for the address itself,
        # and the person is stuck at a "review your profile" page.  Trusting
        # an IdP's email is a decision, so this says so and does not flip it.
        for idp in $(kc get "realms/$r/identity-provider/instances" </dev/null | python3 -c '
    import json, sys
    for i in json.load(sys.stdin):
        if i.get("enabled") and not i.get("trustEmail"):
            print(i["alias"])'); do
            echo "  FAIL   $r — $idp is on without Trust Email; on Keycloak 26.8.2+ its first sign-in won't link an existing account"
            bad=1
        done
        # The realm file's demo people sign in with a password this public
        # repository publishes, and prof.* hold `faculty`, which is the chat's
        # ADMIN role.  On the portal's first box two of them were chat admins
        # (2026-11-12).  A box says what it is: DEMO_ACCOUNTS=off disables
        # them here on every deploy and goes red if one is still enabled;
        # =allowed is a lab or demo box; unset warns by name.
        demo=$(python3 -c 'import json; print(" ".join(u["username"] for u in json.load(open("keycloak/realm-classroom.json")).get("users", []) if any(c.get("type") == "password" for c in u.get("credentials", []))))')
        live=""
        for u in $demo; do
            row=$(kc get users -r "$r" -q "username=$u" -q exact=true --fields id,enabled </dev/null \
                | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d[0]["id"], str(d[0].get("enabled")).lower() if d else "") if d else None' || true)
            [ -n "$row" ] && [ "${row#* }" = true ] || continue
            if [ "${DEMO_ACCOUNTS:-}" = off ]; then
                kc update "users/${row%% *}" -r "$r" -s enabled=false </dev/null >/dev/null && echo "  fixed  $r — demo account $u disabled (DEMO_ACCOUNTS=off)"
                still=$(kc get "users/${row%% *}" -r "$r" --fields enabled </dev/null | python3 -c 'import json, sys; print(str(json.load(sys.stdin).get("enabled")).lower())')
                [ "$still" = true ] && live="$live $u"
            else
                live="$live $u"
            fi
        done
        if [ -n "$live" ]; then
            case "${DEMO_ACCOUNTS:-}" in
                off)     echo "  FAIL   $r — demo account(s) still enabled:$live"; bad=1 ;;
                allowed) echo "  ok     $r — demo accounts allowed on this box:$live" ;;
                *)       echo "  warn   $r — demo account(s) enabled, with the password keycloak/realm-classroom.json publishes:$live.  Set DEMO_ACCOUNTS=off in .env (the next deploy disables them) or =allowed on a lab box" ;;
            esac
        fi
    done
    exit $bad

# ---- Sign-in survives a reboot ------------------------------------------------
# LibreChat discovers its OpenID issuer ONCE, at boot, and never retries.
# compose's `depends_on: keycloak: service_healthy` holds that off on `up` —
# but a reboot brings every container back at once and ignores depends_on.
# Measured on the docker host, 2026-09-28: the host came back at 08:27, Keycloak
# and all three LibreChats started in the same second, each logged "OpenID
# Connect configuration failed - strategy not registered," and sign-in 500'd
# on every instance for 26 hours behind a green `smoke` and a green deploy
# (a deploy recreates only what changed, so it never touched them).
#
# The probe is the sign-in route itself, from inside each container: 302 to
# Keycloak is registered, 500 is not.  /api/config is no help — it goes on
# saying openidLoginEnabled: true.  Restarts only the instances that fail, so
# it's safe on every deploy; the boot unit runs it after the unseal.
# Restart any LibreChat whose sign-in didn't register at boot
oidc-settle tries="60":
    #!/usr/bin/env bash
    set -uo pipefail
    probe() {  # probe CONTAINER → status of GET /oauth/openid, 0 if no answer
        docker exec "$1" node -e 'fetch("http://localhost:3080/oauth/openid",{redirect:"manual"}).then(r=>console.log(r.status)).catch(()=>console.log(0))' 2>/dev/null || echo 0
    }
    # Keycloak first — restarting a chat before the realm answers only
    # re-runs the race it lost.
    for i in $(seq 1 {{tries}}); do
        curl -fso /dev/null --max-time 5 "http://localhost:${AUTH_PORT:-8080}/realms/${KC_REALM:-classroom}/.well-known/openid-configuration" && break
        [ "$i" = {{tries}} ] && { echo "oidc-settle: keycloak not answering after {{tries}} tries — nothing restarted"; exit 1; }
        sleep 5
    done
    fail=0
    for c in $(docker ps --format '{{{{.Names}}' | grep -E '^alm-(librechat|chat-.+)$' | sort); do
        # 0 is "not listening yet" — on a cold boot that's a container still
        # starting, not a broken one, so wait for an answer before judging.
        for i in $(seq 1 24); do
            code=$(probe "$c")
            [ "$code" != 0 ] && break
            sleep 5
        done
        [ "$code" = 302 ] && { echo "  ok    $c"; continue; }
        # The route sits behind LibreChat's login limiter (7 per 5 min per IP,
        # in memory), and the limiter answers BEFORE the strategy does — so a
        # 429 says nothing about sign-in.  Measured 2026-09-29: forty rounds
        # of polling this probe turned three 500s into three 429s.  Never
        # restart on it; a healthy box would bounce for being looked at.
        if [ "$code" = 429 ]; then
            echo "  skip  $c — rate-limited (429), can't tell; re-run in five minutes"
            continue
        fi
        echo "  $c answered $code — restarting"
        docker restart "$c" >/dev/null
        code=0
        for i in $(seq 1 24); do  # a cold LibreChat takes ~30s to listen
            sleep 5
            code=$(probe "$c")
            [ "$code" = 302 ] && break
        done
        if [ "$code" = 302 ]; then echo "  fixed $c"; else echo "  FAIL  $c still answers $code"; fail=1; fi
    done
    exit $fail

# ---- Backups (docs/registrar-spec.md, "Backups") -----------------------------
# Two bundles, never one: `.env` is kept apart from the escrow so that a stolen
# copy of either is useless without the other, so they go to two restic
# repositories under two passwords.  Where they go is this box's business —
# site/backup.env (template: site.example/backup.env).  restic runs from its
# image, so the box installs nothing.
restic := "restic/restic:0.19.1@sha256:136600b6ff6843d61d355f7f71f460a166429f35de6fd11b568fece3c9a4d510"

# The escrow's backup credential: a policy that can read a raft snapshot and
# nothing else, and an AppRole the nightly run logs in with.  Nothing else on
# the box can take a snapshot — the registrar's role can't, and the root token
# is shown once and never kept — so this runs once per box, with the root
# token from the password manager:
#   BAO_ROOT_TOKEN=... just bao-backup-role
#
# Mint the escrow's snapshot-only backup credential (once per box, root token)
bao-backup-role:
    #!/usr/bin/env bash
    set -euo pipefail
    : "${BAO_ROOT_TOKEN:?the root token, once:  BAO_ROOT_TOKEN=... just bao-backup-role}"
    export BAO_TOKEN="$BAO_ROOT_TOKEN"
    # docker exec -e NAME passes the value from this environment, so the token
    # never sits in an argv where `ps` can read it.
    b() { docker exec -i -e BAO_TOKEN alm-openbao bao "$@"; }
    b policy write backup - >/dev/null <<'POL'
    path "sys/storage/raft/snapshot" { capabilities = ["read"] }
    POL
    b write auth/approle/role/backup token_policies=backup token_ttl=15m token_max_ttl=30m </dev/null >/dev/null
    ROLE_ID=$(b read -field=role_id auth/approle/role/backup/role-id </dev/null)
    SECRET_ID=$(b write -f -field=secret_id auth/approle/role/backup/secret-id </dev/null)
    fill() {  # same contract as `just secrets`: append if missing, never touch set values
        if ! grep -q "^${1}=" .env; then echo "${1}=${2}" >> .env; echo "  ${1}  — written"
        elif grep -q "^${1}=$" .env; then sed -i "s|^${1}=$|${1}=${2}|" .env; echo "  ${1}  — written"
        else echo "  ${1}  — already set, left alone"; fi
    }
    fill BAO_BACKUP_ROLE_ID "$ROLE_ID"
    fill BAO_BACKUP_SECRET_ID "$SECRET_ID"
    echo "the backup role can read a raft snapshot, and nothing else"

# Creates both repositories.  Deliberately NOT part of `backup`: a share that
# failed to mount is an empty directory, and a backup that initialised
# whatever it found would write the box's only copy onto its own disk and
# report success.  `backup` refuses a repository that isn't one.
#
# Create the two restic repositories named in site/backup.env (once)
backup-init: (_backup "init")

# Nightly (see backup-install), or by hand before anything risky.  Takes what
# it can when one part fails — a snapshot without the escrow still holds the
# class's work — but tags it `partial`, skips the prune, pings the desk and
# exits 1, so a quiet week can never age the last complete copy out.
#
# Back up this box: data bundle + secrets bundle, then prune to BACKUP_KEEP_DAYS (14)
backup: (_backup "backup")

# What's in the repositories — every snapshot, newest last
backup-list: (_backup "list")

_backup mode:
    #!/usr/bin/env bash
    # No -E: an ERR trap inherited into $(...) fires inside the substitution
    # and its output becomes the loop's word list.  A function that fails
    # still trips the trap where it's called.
    set -euo pipefail
    [ -f site/backup.env ] || { echo "no site/backup.env — copy site.example/backup.env and fill it in"; exit 1; }
    set -a; . site/backup.env; set +a
    : "${BACKUP_DATA_REPO:?site/backup.env sets no BACKUP_DATA_REPO}"
    : "${BACKUP_SECRETS_REPO:?site/backup.env sets no BACKUP_SECRETS_REPO}"
    keep="${BACKUP_KEEP_DAYS:-14}"
    case "$keep" in ''|*[!0-9]*|0) echo "BACKUP_KEEP_DAYS must be a whole number of days, 1 or more (it's '$keep')" >&2; exit 1;; esac
    [ "$BACKUP_DATA_REPO" != "$BACKUP_SECRETS_REPO" ] || { echo "the two repositories must differ — that is the point of two"; exit 1; }
    host=$(hostname -s)

    password() {  # password DATA|SECRETS — from a command or a file, never from site/backup.env itself
        local c="BACKUP_${1}_PASSWORD_COMMAND" f="BACKUP_${1}_PASSWORD_FILE"
        if [ -n "${!c:-}" ]; then bash -c "${!c}"
        elif [ -n "${!f:-}" ]; then cat "${!f}"
        else echo "site/backup.env sets neither $c nor $f" >&2; return 1; fi
    }
    DATA_PW=$(password DATA); SECRETS_PW=$(password SECRETS)
    [ -n "$DATA_PW" ] && [ -n "$SECRETS_PW" ] || { echo "a backup password came back empty"; exit 1; }
    [ "$DATA_PW" != "$SECRETS_PW" ] || { echo "the two passwords must differ — one password is one bundle"; exit 1; }

    # rs REPO PASSWORD [docker-args...] -- restic-args...
    # A repo that is a path is bind-mounted; anything else (s3:, azure:,
    # sftp:, rest:) goes to restic as written, with site/backup.env as the
    # container's environment for its credentials.
    rs() {
        local repo=$1 pw=$2; shift 2
        local args=()
        while [ "$1" != -- ]; do args+=("$1"); shift; done; shift
        local target=$repo
        # --mount, not -v: -v creates a missing path on the local disk, which
        # is the unmounted-share trap all over again.
        case "$repo" in /*) args+=(--mount "type=bind,src=$repo,dst=/repo"); target=/repo ;; esac
        RESTIC_PASSWORD="$pw" docker run --rm -e RESTIC_PASSWORD -e RESTIC_REPOSITORY="$target" \
            --env-file site/backup.env -v almanac-restic-cache:/root/.cache/restic \
            "${args[@]}" {{restic}} "$@"
    }
    is_repo() { rs "$1" "$2" -- cat config >/dev/null 2>&1; }

    case "{{mode}}" in
    init)
        for pair in "DATA $BACKUP_DATA_REPO" "SECRETS $BACKUP_SECRETS_REPO"; do
            set -- $pair; pw=$([ "$1" = DATA ] && echo "$DATA_PW" || echo "$SECRETS_PW")
            if is_repo "$2" "$pw"; then echo "  $1  $2 — already a repository"; continue; fi
            case "$2" in /*) mkdir -p "$2" ;; esac
            rs "$2" "$pw" -- init >/dev/null && echo "  $1  $2 — created"
        done
        echo "Both passwords are needed to restore this box, and neither may live only here."
        exit 0 ;;
    list)
        echo "== data";    rs "$BACKUP_DATA_REPO" "$DATA_PW" -- snapshots --compact
        echo "== secrets"; rs "$BACKUP_SECRETS_REPO" "$SECRETS_PW" -- snapshots --compact
        exit 0 ;;
    esac

    # ---- backup ----
    step="start"; missing=()
    ping_desk() {  # the registrar holds the mail + webhook settings; if it's the thing that's down, the unit's failure is the record
        {{compose}} exec -T registrar python -c 'import asyncio, sys, reconcile as R
    host, title = sys.argv[1], sys.argv[2]
    print(asyncio.run(R.notify_desk(R.load_courses()["admins"], f"Backup {title} on {host}", sys.argv[3:])))' \
            "$host" "$@" </dev/null || echo "  and the desk could not be told — the registrar did not answer" >&2
    }
    trap 'rc=$?; echo "backup FAILED at: $step" >&2; ping_desk FAILED "\`just backup\` stopped at: $step (exit $rc)." "Whatever finished before that step was kept; nothing after it ran, and nothing was pruned." "On the box: journalctl --user -u almanac-backup"; exit $rc' ERR

    step="checking the repositories"
    for r in "$BACKUP_DATA_REPO:$DATA_PW" "$BACKUP_SECRETS_REPO:$SECRETS_PW"; do
        is_repo "${r%%:*}" "${r#*:}" || { echo "${r%%:*} is not a restic repository (unmounted share?  first run: just backup-init)"; false; }
    done

    # A fresh directory every run — never a glob against a variable that
    # might be empty (the rm-rf-slash wall).
    stage=$(mktemp -d "${BACKUP_STAGE_DIR:-/var/tmp}/almanac-backup.XXXXXX")
    trap 'rm -rf "${stage:?}"' EXIT
    chmod 700 "$stage"; mkdir -p "$stage/data/dumps" "$stage/data/state" "$stage/secrets"

    soft() {  # soft LABEL command... — a part that fails is named, not fatal
        local label=$1; shift
        if "$@"; then echo "  ok    $label"; else echo "  MISS  $label"; missing+=("$label"); fi
    }
    running() { docker ps --format '{{{{.Names}}' | grep -qx "$1"; }
    pgdump() {  # pgdump CONTAINER USER DB — -Fc, so a restore can --clean into a live database
        running "$1" && docker exec "$1" pg_dump -Fc -U "$2" "$3" > "$stage/data/dumps/$1.pgdump"
    }
    baosnap() {
        local rid sid tok
        rid=$(grep '^BAO_BACKUP_ROLE_ID=' .env | cut -d= -f2-); sid=$(grep '^BAO_BACKUP_SECRET_ID=' .env | cut -d= -f2-)
        [ -n "$rid" ] && [ -n "$sid" ] || { echo "        no backup role on this box — BAO_ROOT_TOKEN=... just bao-backup-role" >&2; return 1; }
        tok=$(printf '%s' "$sid" | docker exec -i alm-openbao bao write -field=token auth/approle/login role_id="$rid" secret_id=-) || return 1
        BAO_TOKEN="$tok" docker exec -e BAO_TOKEN alm-openbao bao operator raft snapshot save /tmp/almanac-backup.snap >/dev/null || return 1
        docker cp alm-openbao:/tmp/almanac-backup.snap "$stage/data/dumps/bao.snap" >/dev/null
        docker exec alm-openbao rm -f /tmp/almanac-backup.snap
    }

    # BACKUP_CHATS=skip (site/backup.env) leaves out everything a chat's text
    # can land in: the collections below, in every database, plus the uploads
    # and images volumes and the document index.  A restore then brings back
    # accounts, agents, roles and configuration, and no chats.  The staff
    # portal runs this way; a classroom box keeps the default.  This dump tool
    # has no --nsExclude (that's mongorestore), so it's one archive per
    # database with --excludeCollection.  docs/admin-guide.md#backups.
    chats=${BACKUP_CHATS:-keep}
    case "$chats" in keep|skip) ;; *) echo "BACKUP_CHATS is '$chats' — it takes keep or skip"; false ;; esac
    chat_collections=(conversations messages toolcalls sharedlinks conversationtags files
                      agentqueuedturns memoryentries scheduleruns agenttriggerdeliveries)
    mongo_without_chats() {
        local dbs db ex=()
        for c in "${chat_collections[@]}"; do ex+=(--excludeCollection "$c"); done
        dbs=$(docker exec alm-mongo mongosh --quiet --eval \
            'db.adminCommand({listDatabases:1}).databases.map(d=>d.name).filter(n=>!["admin","config","local"].includes(n)).join("\n")') || return 1
        for db in $dbs; do
            docker exec alm-mongo mongodump --db "$db" "${ex[@]}" --excludeCollectionsWithPrefix checkpoint \
                --archive --quiet > "$stage/data/dumps/mongo-$db.archive" || return 1
        done
    }

    step="dumping the databases"
    if [ "$chats" = skip ]; then
        soft "mongo (accounts, agents and config — no chats)" mongo_without_chats
    else
        soft "mongo (every instance's chats and agents)" bash -c "docker exec alm-mongo mongodump --archive --quiet > '$stage/data/dumps/mongo.archive'"
    fi
    soft "litellm (keys, budgets, the ledger)"       pgdump alm-litellm-db  litellm  litellm
    soft "keycloak (identity)"                       pgdump alm-keycloak-db keycloak keycloak
    if [ "$chats" = keep ]; then
        soft "vectordb (the flagship's embeddings)"      pgdump alm-vectordb    rag      vectordb
        for c in $(docker ps --format '{{{{.Names}}' | { grep -E '^alm-vectordb-.+' || true; } | sort); do
            soft "${c#alm-} (embeddings)" pgdump "$c" rag vectordb
        done
    fi
    soft "openbao (the escrow, raft snapshot)" baosnap
    # The staff portal's intake (a box that layers intake/ from site/): a SENT
    # submission is the office's record and is backed up; an unsent draft is
    # the conversation in another shape and stays out, as a chat does.  And of
    # a sent one, only what the office receives (drafts.submission): the
    # person's value where they confirmed it, when, and the changed mark —
    # never the agent's draft text.  docs/staff-portal.md.
    intake_sent() {
        docker exec -i alm-intake python - <<'PY' || return 1
    import sqlite3
    src = sqlite3.connect("file:/data/intake.sqlite?mode=ro", uri=True)
    dst = sqlite3.connect("/tmp/intake-sent.sqlite")
    dst.executescript("""DROP TABLE IF EXISTS draft; DROP TABLE IF EXISTS field;
    CREATE TABLE draft (id TEXT PRIMARY KEY, owner TEXT, created_at TEXT, sent_at TEXT, reference TEXT);
    CREATE TABLE field (draft_id TEXT, field_id TEXT, value TEXT, confirmed_at TEXT, changed INTEGER, PRIMARY KEY (draft_id, field_id));""")
    dst.executemany("INSERT INTO draft VALUES (?,?,?,?,?)", src.execute(
        "SELECT id, owner, created_at, sent_at, reference FROM draft WHERE sent_at IS NOT NULL"))
    dst.executemany("INSERT INTO field VALUES (?,?,?,?,?)", src.execute(
        "SELECT f.draft_id, f.field_id, CASE WHEN f.confirmed_at IS NOT NULL THEN f.value END, f.confirmed_at, f.changed"
        " FROM field f JOIN draft d ON d.id = f.draft_id WHERE d.sent_at IS NOT NULL"))
    dst.commit(); dst.close()
    PY
        docker cp alm-intake:/tmp/intake-sent.sqlite "$stage/data/dumps/intake-sent.sqlite" >/dev/null || return 1
        docker exec alm-intake rm -f /tmp/intake-sent.sqlite
    }
    if running alm-intake; then soft "intake (sent submissions only, no drafts)" intake_sent; fi

    step="copying the operator's files"
    # The registrar's source and queues, and the guides' id map — not in any
    # volume, and the only copies.
    for f in registrar/courses.yaml registrar/reports.yaml registrar/requests.yaml \
             registrar/nominations.yaml registrar/front-door.md site/agents-state.json; do
        if [ -f "$f" ]; then install -D -m 600 "$f" "$stage/data/state/$f"; fi
    done
    # Secrets bundle: every credential, and site/ (this box's own config) —
    # minus the backup passwords themselves, if they live under site/.
    install -m 600 .env "$stage/secrets/.env"
    mkdir -p "$stage/secrets/fleet"; for f in fleet/*.env; do if [ -f "$f" ]; then install -m 600 "$f" "$stage/secrets/$f"; fi; done
    cp -a site "$stage/secrets/site"
    # The eval harness writes its transcripts under site/evals — chats, too.
    [ "$chats" = keep ] || rm -rf "${stage:?}/secrets/site/evals"
    for f in "${BACKUP_DATA_PASSWORD_FILE:-}" "${BACKUP_SECRETS_PASSWORD_FILE:-}"; do
        [ -n "$f" ] || continue
        rel=$(realpath -m --relative-to="$PWD/site" "$f")
        case "$rel" in ../*|/*) ;; *) rm -f "$stage/secrets/site/$rel" ;; esac
    done

    # Volumes that are plain files go in as they are — dedup does the rest.
    # The testbench module's own Mongo (testbench-mongo-data) is deliberately
    # not here: its NOTICE.md tells people their testbench chats aren't backed
    # up.  Add it and that sentence changes in the same breath.
    project=$(docker inspect alm-mongo --format '{{{{index .Config.Labels "com.docker.compose.project"}}')
    vols=()
    keepvols=(caddy-data bao-logs)
    [ "$chats" = skip ] || keepvols+=(librechat-uploads librechat-images)
    for v in "${keepvols[@]}"; do
        docker volume inspect "${project}_$v" >/dev/null 2>&1 && vols+=(-v "${project}_$v:/backup/volumes/$v:ro")
    done
    if [ "$chats" = keep ]; then
        for v in $(docker volume ls --format '{{{{.Name}}' | { grep -E "^${project}_chat-.+-(uploads|images)$" || true; }); do
            vols+=(-v "$v:/backup/volumes/${v#${project}_}:ro")
        done
    fi

    tags=(--tag almanac --tag "${ALMANAC_DOMAIN:-unset}")
    [ "$chats" = keep ] || tags+=(--tag no-chats)
    [ ${#missing[@]} -eq 0 ] || tags+=(--tag partial)

    step="writing the data bundle"
    rs "$BACKUP_DATA_REPO" "$DATA_PW" -v "$stage/data:/backup/data:ro" "${vols[@]}" -- \
        backup --host "$host" "${tags[@]}" --quiet /backup
    step="writing the secrets bundle"
    rs "$BACKUP_SECRETS_REPO" "$SECRETS_PW" -v "$stage/secrets:/backup/secrets:ro" -- \
        backup --host "$host" "${tags[@]}" --quiet /backup

    if [ ${#missing[@]} -gt 0 ]; then
        step="the partial run's report"
        echo "backup PARTIAL — missing: ${missing[*]}.  Nothing pruned." >&2
        ping_desk PARTIAL "\`just backup\` wrote both bundles without: ${missing[*]}." \
            "The snapshot is tagged partial and nothing was pruned, so the last complete copy still stands." \
            "On the box: journalctl --user -u almanac-backup"
        exit 1
    fi

    # Retention is a privacy number as well as a storage one: a deleted chat,
    # or a deleted account, lives here until the last snapshot holding it ages
    # out, BACKUP_KEEP_DAYS after it was taken (14 unless the box says).  The
    # reader pages say so (apex/your-data/how-long-we-keep-it.md).
    # --keep-within counts back from the newest snapshot, not from now, so a
    # box whose backups stop keeps its last two weeks rather than losing them.
    step="pruning to the last $keep days"
    for r in "$BACKUP_DATA_REPO:$DATA_PW" "$BACKUP_SECRETS_REPO:$SECRETS_PW"; do
        rs "${r%%:*}" "${r#*:}" -- forget --host "$host" --keep-within "${keep}d" --prune --quiet
    done
    echo "backup — both bundles written$([ "$chats" = keep ] || echo ', no chats in either'), pruned to the last $keep days"

# ---- The operator's access, on the record (AUDIT_LOG=on) -------------------
# Every way into this box's databases runs through the docker command: Mongo,
# the ledger and Keycloak publish no port.  Signing in and `sudo` already land
# in the journal; what doesn't is a database command run through docker
# without sudo.  So auditd records every run of docker and its compose plugin
# WITH ITS ARGUMENTS (the command, never its output), and watches the docker
# and containerd sockets so a script that skips the command shows too.  rsyslog
# forwards those lines and the journal's sign-in and sudo lines, as they are
# written, to AUDIT_FORWARD (host:port, TCP), with a disk queue so an outage
# delays lines rather than dropping them.  AUDIT_RETENTION_DAYS bounds both
# the audit log and the journal on the box; the far end keeps its own period,
# and the notice states both.  A command line is recorded whole, so nothing
# here may pass a secret as `-e NAME=value` (the fix of 2026-11-13).
# Staff portal: docs/staff-portal.md; the far end is the deployer's to name.
#
# Install the audit log of the operator's access (auditd + forwarding) — once per box
audit-install:
    #!/usr/bin/env bash
    set -euo pipefail
    : "${AUDIT_RETENTION_DAYS:?set AUDIT_RETENTION_DAYS in .env — how many days the box keeps these lines}"
    case "$AUDIT_RETENTION_DAYS" in ''|*[!0-9]*) echo "AUDIT_RETENTION_DAYS must be a whole number of days"; exit 1 ;; esac
    sudo -n true 2>/dev/null || { echo "audit-install needs sudo on this box"; exit 1; }
    sudo apt-get install -y -qq auditd rsyslog >/dev/null
    sudo tee /etc/audit/rules.d/almanac.rules >/dev/null <<EOF
    ## GENERATED by just audit-install — the operator's access to the stack.
    -a always,exit -F arch=b64 -S execve -F path=/usr/bin/docker -F key=almanac-docker
    -a always,exit -F arch=b64 -S execve -F path=/usr/libexec/docker/cli-plugins/docker-compose -F key=almanac-docker
    -w /run/docker.sock -p rwa -k almanac-docker-sock
    -w /etc/audit/ -p wa -k almanac-audit-config
    -w /etc/rsyslog.d/ -p wa -k almanac-audit-config
    EOF
    sudo augenrules --load >/dev/null
    # The containerd socket's watch is NOT in the rules file.  The rules load
    # at boot before containerd starts, /run is empty then, and a watch whose
    # directory doesn't exist yet fails the whole load: audit-rules.service
    # fails, auditd (which Requires it) never starts, and the box records
    # nothing after every reboot (the portal and labs, 2026-11-28).  A unit of
    # its own adds the watch once containerd is up (Type=notify, so its socket
    # is listening), and after audit-rules, whose -D wipes it.  audit-rules is
    # a oneshot that doesn't stay active, so anything that starts auditd (even
    # a running one) runs it again; a drop-in on it puts the watch back after
    # every reload once the socket exists.
    sudo tee /etc/systemd/system/almanac-audit-containerd.service >/dev/null <<EOF
    # GENERATED by just audit-install — watch containerd's socket once it exists.
    [Unit]
    Description=Audit watch on the containerd socket (almanac)
    After=containerd.service audit-rules.service auditd.service
    Requires=containerd.service
    [Service]
    Type=oneshot
    RemainAfterExit=yes
    ExecStart=/bin/sh -c '/usr/sbin/auditctl -l | grep -q /run/containerd/containerd.sock || exec /usr/sbin/auditctl -w /run/containerd/containerd.sock -p rwa -k almanac-docker-sock'
    [Install]
    WantedBy=multi-user.target containerd.service
    EOF
    sudo mkdir -p /etc/systemd/system/audit-rules.service.d
    sudo tee /etc/systemd/system/audit-rules.service.d/almanac-containerd.conf >/dev/null <<EOF
    # GENERATED by just audit-install — the containerd watch survives a rules reload.
    [Service]
    ExecStartPost=-/bin/sh -c 'test -S /run/containerd/containerd.sock || exit 0; /usr/sbin/auditctl -l | grep -q /run/containerd/containerd.sock || exec /usr/sbin/auditctl -w /run/containerd/containerd.sock -p rwa -k almanac-docker-sock'
    EOF
    sudo systemctl daemon-reload
    sudo systemctl is-active -q auditd || sudo systemctl restart auditd
    sudo systemctl enable -q almanac-audit-containerd.service
    sudo systemctl restart almanac-audit-containerd.service
    # The period on the box: rotated audit logs older than the period go, and
    # the journal (sign-ins, sudo) is held to the same number of days.
    sudo mkdir -p /etc/systemd/journald.conf.d
    printf '[Journal]\nMaxRetentionSec=%sday\n' "$AUDIT_RETENTION_DAYS" | sudo tee /etc/systemd/journald.conf.d/almanac-audit.conf >/dev/null
    sudo systemctl restart systemd-journald
    printf '#!/bin/sh\nfind /var/log/audit -name "audit.log.*" -mtime +%s -delete\n' "$AUDIT_RETENTION_DAYS" | sudo tee /etc/cron.daily/almanac-audit-prune >/dev/null
    sudo chmod 755 /etc/cron.daily/almanac-audit-prune
    if [ -n "${AUDIT_FORWARD:-}" ]; then
        h=${AUDIT_FORWARD%:*}; port=${AUDIT_FORWARD##*:}
        [ "$h" != "$port" ] || { echo "AUDIT_FORWARD is host:port"; exit 1; }
        sudo tee /etc/rsyslog.d/60-almanac-audit.conf >/dev/null <<EOF
    # GENERATED by just audit-install — forward the operator's access as it happens.
    module(load="imfile")
    input(type="imfile" File="/var/log/audit/audit.log" Tag="almanac-audit:" Ruleset="almanac_fwd")
    auth,authpriv.* call almanac_fwd
    ruleset(name="almanac_fwd") {
      action(type="omfwd" Target="$h" Port="$port" Protocol="tcp"
             queue.type="LinkedList" queue.filename="almanac_fwd" queue.saveOnShutdown="on"
             action.resumeRetryCount="-1")
    }
    EOF
    else
        sudo rm -f /etc/rsyslog.d/60-almanac-audit.conf
        echo "  warn   no AUDIT_FORWARD — the lines stay on this box only"
    fi
    sudo systemctl enable --now auditd rsyslog >/dev/null 2>&1
    sudo systemctl restart rsyslog
    echo "audit-install — rules loaded, $AUDIT_RETENTION_DAYS days kept here${AUDIT_FORWARD:+, forwarding to $AUDIT_FORWARD}.  Check: just audit-check"

# Red when a box that says AUDIT_LOG=on isn't recording or forwarding; silent elsewhere
audit-check:
    #!/usr/bin/env bash
    set -uo pipefail
    [ "${AUDIT_LOG:-}" = on ] || exit 0
    bad=0
    systemctl is-active -q auditd && echo "  ok    auditd running" || { echo "  FAIL  auditd is not running — just audit-install"; bad=1; }
    if sudo -n true 2>/dev/null; then
        rules=$(sudo -n auditctl -l 2>/dev/null || true)
        n=$(grep -c 'almanac-docker' <<<"$rules" || true)
        [ "$n" -ge 4 ] && echo "  ok    $n docker rules loaded" || { echo "  FAIL  $n of 4 docker rules loaded — just audit-install"; bad=1; }
        grep -q '/run/containerd/containerd.sock' <<<"$rules" && echo "  ok    containerd's socket is watched" \
            || { echo "  FAIL  containerd's socket isn't watched — just audit-install"; bad=1; }
    else
        echo "  warn  no sudo here, so the loaded rules can't be read; auditd is running"
    fi
    if [ -n "${AUDIT_FORWARD:-}" ]; then
        systemctl is-active -q rsyslog && [ -f /etc/rsyslog.d/60-almanac-audit.conf ] \
            && echo "  ok    forwarding to $AUDIT_FORWARD" || { echo "  FAIL  not forwarding to $AUDIT_FORWARD — just audit-install"; bad=1; }
    else
        echo "  warn  AUDIT_FORWARD is unset — the lines stay on this box"
    fi
    exit $bad

# The nightly run: a lingering user timer, the fleet-watch-install pattern.
# 04:30 UTC stays clear of the 07:00 UTC guide evals; Persistent catches a
# night the box was off.  A failure pings the desk from inside `backup`.
#
# Install the nightly backup timer (systemd --user) — once per box
backup-install:
    #!/usr/bin/env bash
    set -euo pipefail
    [ -f site/backup.env ] || { echo "no site/backup.env yet — fill it in and run: just backup-init"; exit 1; }
    d="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$d"
    cat > "$d/almanac-backup.service" <<EOF
    [Unit]
    Description=aLLManac: nightly backup (data + secrets bundles)
    [Service]
    Type=oneshot
    WorkingDirectory={{justfile_directory()}}
    ExecStart={{just_executable()}} backup
    Nice=10
    IOSchedulingClass=idle
    TimeoutStartSec=3h
    EOF
    cat > "$d/almanac-backup.timer" <<EOF
    [Unit]
    Description=aLLManac: nightly backup
    [Timer]
    OnCalendar=*-*-* 04:30:00 UTC
    RandomizedDelaySec=15m
    Persistent=true
    [Install]
    WantedBy=timers.target
    EOF
    systemctl --user daemon-reload
    systemctl --user enable --now almanac-backup.timer
    systemctl --user list-timers almanac-backup.timer --no-pager --no-legend
    if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
      echo "WARN: lingering is off for $USER, so the timer stops when you log out."
      echo "      sudo loginctl enable-linger $USER"
    fi

# ---- On paper (docs/admin-guide.md, "Paper copies") --------------------------
# Three secrets a rebuild can't do without and the box can't hold for itself:
# the escrow's unseal key and the two backup passwords.  Each prints as BIP39
# words — 24 for the key, 12 for a password — one page apart, with a checksum
# in the last word so a mistyped word is refused instead of becoming a wrong
# key.  scripts/dr_sheet.py is host python3 and stdlib only, on purpose: the
# day it's needed may be a day nothing else here runs.  Nothing is printed to
# the terminal but fingerprints.
#
# The paper sheets: the unseal key + both backup passwords, as a PDF in RAM
dr-sheet out="":
    #!/usr/bin/env bash
    set -euo pipefail
    out="{{out}}"
    if [ -z "$out" ]; then
        d=$(mktemp -d "${XDG_RUNTIME_DIR:-/dev/shm}/almanac-dr.XXXXXX")
        out="$d/dr-sheet-$(date +%F).pdf"
    fi
    python3 scripts/dr_sheet.py sheet "$out"
    echo "  when it's printed:  rm -r '$(dirname "$out")'"

# A new 12-word backup password, written to FILE (0600) — never to the terminal
dr-phrase file:
    @python3 scripts/dr_sheet.py phrase "{{file}}"

# Type a sheet back: unseal (fills .env, or checks it) | data / secrets (checks, or writes FILE)
dr-words what file="":
    @python3 scripts/dr_sheet.py words "{{what}}" {{ if file == "" { "" } else { quote(file) } }}

# ---- Keys & accounting -------------------------------------------------------
# `owner` is REQUIRED: the org unit that answers for the spend (class/lab slug,
# e.g. engr301 or coe-materials-vexlab).  It's stamped into the key's metadata +
# spend tags so monthly usage rolls up to an owner — the join key the
# accounting/FOCUS export will consume later.  No owner, no key.

# Use the person's SIGN-IN EMAIL: that's what joins their key spend to their
# chat spend in the usage tools (a non-email user_id needs an aliases: entry
# in usage-mcp/roster.yaml to fold back onto the student).  Budget defaults to
# the course's key_fuse.
#
# This prints METADATA, never the key.  It used to call /key/generate straight
# at the gateway, which made a key that was outside the course team (so it drew
# on no pool), outside OpenBao (so nobody could ever read it back), and outside
# every audit — a fresh orphan on every run.  All durable minting now goes
# through the registrar's mint-and-escrow transaction.  See `just key-show`.
#
# Mint a per-user virtual key, escrowed:  just key engr301 amaya@example.edu [budget]
key slug email budget="0":
    {{compose}} exec -T registrar python course_admin.py mint "{{slug}}" "{{email}}" --budget {{budget}} </dev/null

# Prompts AND knowledge, in one pass: instructions from corpus/<slug>/
# SYSTEM-PROMPT.md, knowledge from that guide's corpus (replaced wholesale —
# corpus/ is a render, so what is attached has no authority worth keeping).
# Ends by printing this box's modelSpecs block when any id is new — it is
# hand-written once per instance into site/ (docs/admin-guide.md, "The
# vestibule").
#
# Idempotent, and UPDATE-IN-PLACE on purpose: modelSpecs entries reference
# agent_id, so recreating an agent mints a new id and silently orphans every
# spec pointing at the old one — the guides just vanish from the picker.
# The guides are owned by a SERVICE ACCOUNT the seeder creates in Mongo
# (guides@almanac.invalid — no credentials, cannot sign in).  Never a person:
# whoever owns the guides can delete their knowledge files from "Manage
# files," and a faculty owner did exactly that (2026-09-15).  The account has
# its own role, ALMANAC_GUIDES, because the vestibule seeds its lockdown into
# ADMIN and USER at every boot and never visits a third.  Never edit an agent's
# instructions in the UI — every deploy now re-runs this and overwrites them;
# the version that matters is docs/agent-contract.md.
#
# --skip-files refreshes only the prompts (seconds, not minutes).
#
# Seed/refresh the guide agents on the flagship:  just agents-seed
agents-seed *flags="":
    @{{just_executable()}} docs-corpus
    python3 scripts/seed_agents.py {{flags}}

# The deploy's seed: a REFRESH, never a first seed.  site/agents-state.json is
# the seeder's own record that this box has guides and which ids they are; a
# box without one has never been seeded, and seeding it here would mint agents
# that no modelSpecs block points at yet.  So it says so and steps aside, and
# agents-check after it reports the empty vestibule in its own words.  Delete
# the state file and the deploy stops refreshing until the next hand seed.
# No docs-corpus here: deploy has just run it.
#
# The upload limiter is the other half (docs/design-walls.md, "The file-upload
# limiter").  Fifty uploads per user per fifteen minutes, and a docs pass that
# touches every page is 129 of them — three windows.  That used to turn the
# deploy red and leave the rest to whoever noticed, which on 2026-10-02 was a
# hand-run loop on two boxes.  A red that clears itself by waiting is noise,
# so it waits: the seeder exits 75 when the limiter is all that stopped it,
# and this hands the rest to `_agents-pace` in the background and says so.
# The prompts and tools are already in by then; only knowledge is behind, and
# the old knowledge is still attached.  A pace already running means this
# deploy doesn't knock at all — its next try reads the corpus this deploy
# just rendered.
#
# Refresh the guides if this box has any (deploy runs this)
agents-refresh:
    #!/usr/bin/env bash
    set -uo pipefail
    if [ ! -f site/agents-state.json ]; then
      echo "agents-refresh — no guides seeded on this box yet; the first seed is by hand (just agents-seed), because it mints the ids you paste into librechat.yaml"
      exit 0
    fi
    pid=$(cat site/agents-pace.pid 2>/dev/null || true)
    if [ -n "$pid" ] && grep -qa _agents-pace "/proc/$pid/cmdline" 2>/dev/null; then
      echo "agents-refresh — a paced refresh is already running (pid $pid, site/agents-pace.log); its next try picks up this tree"
      exit 0
    fi
    rc=0; python3 scripts/seed_agents.py || rc=$?
    [ "$rc" -eq 75 ] || exit "$rc"
    # setsid + nohup: it outlives CI's ssh.  9<&-: deploy's lock fd must not
    # ride along, or the next deploy waits on a pacer that is only sleeping.
    setsid nohup "{{just_executable()}}" --justfile "{{justfile()}}" _agents-pace \
        </dev/null >site/agents-pace.log 2>&1 9<&- &
    echo $! > site/agents-pace.pid
    echo "  warn  RATE LIMITED — the rest uploads in the background, one window at a time (site/agents-pace.log)."
    echo "        Until it lands, agents-check warns on knowledge instead of failing; if it gives up, it tells the desk."

# What agents-refresh leaves running when the limiter stops it.  One try per
# window, each under the deploy's lock (so never across a restart) and none
# for longer than eight windows.  It ends one of three ways: landed and
# agents-check green, which needs no one; or red, or out of windows, which
# tells the desk — the same notice a failed deploy step sends.
_agents-pace:
    #!/usr/bin/env bash
    set -uo pipefail
    trap 'rm -f site/agents-pace.pid' EXIT
    stamp() { echo "$(date -u +%FT%TZ) $*"; }
    desk() {
        if {{compose}} exec -T registrar python -c 'import asyncio, sys, reconcile as R
    print(asyncio.run(R.notify_desk(R.load_courses()["admins"], sys.argv[1], sys.argv[2:])))' \
            "Guide refresh FAILED on $(hostname -s)" "$@" \
            "On the box: site/agents-pace.log, then just agents-seed once the window clears." \
            </dev/null >/dev/null 2>&1; then stamp "told the desk"
        else stamp "the desk could not be told — the registrar did not answer"; fi
    }
    stamp "pacing the guide refresh past the upload limiter (50 per user per 15 min)"
    for try in 1 2 3 4 5 6 7 8; do
      sleep "${ALM_PACE_SLEEP:-960}"
      stamp "try $try"
      # -E 75: a deploy holding the lock past the wait is one more window, not a failure.
      rc=0; flock -E 75 -w 1800 . python3 scripts/seed_agents.py || rc=$?
      case $rc in
        75) continue ;;
        0)  rm -f site/agents-pace.pid          # so the check below reads red as red
            if python3 scripts/agents_check.py; then stamp "landed — agents-check green"; exit 0; fi
            stamp "landed, but agents-check is red"
            desk "The paced refresh finished on try $try, but agents-check is red."; exit 1 ;;
        *)  stamp "seeder failed (exit $rc) — not the rate limit"
            desk "The seeder failed on try $try (exit $rc) — not the rate limit."; exit 1 ;;
      esac
    done
    stamp "still rate limited after 8 windows"
    desk "Still rate limited after 8 windows (about two hours).  The old knowledge is still attached."; exit 1

# Read-only, and safe to run any time.  The four ways the vestibule goes
# wrong, in the order it goes wrong: no modelSpecs block on this box, enforce
# not set, a spec pointing at an agent id that no longer exists, or a guide
# with no knowledge attached.
#
# Verify the flagship's guides:  just agents-check
agents-check:
    @python3 scripts/agents_check.py

# Ask every guide every case in docs/agent-contract.md and write down what it
# said.  Scores nothing -- a human reads the transcript against each case's
# passing condition, because "answers from the roster documentation" is not a
# string match.  Results land in site/evals/ (per-box, gitignored).
#
# Run it after a prompt change, after a model change, and before anyone
# outside touches the guides.  Results are per MODEL, not per prompt: a
# smaller local model fails these more often than a frontier one.
#
#   just evals
#   just evals --guide student-guide --case F1,M1
evals *flags="":
    @python3 scripts/run_evals.py {{flags}}

# The tool cases that score themselves (`expect:` in docs/agent-contract.md),
# red on any wrong call — what the nightly Woodpecker cron runs
# (.woodpecker/evals.yml).  Safe on a live box: the personas' writes are
# rehearsed.  The transcript is still in site/evals/ for the prose.
# Run the self-scoring tool cases; exit 1 if a guide calls the wrong thing
evals-check *flags="":
    @python3 scripts/run_evals.py --check {{flags}}

# OpenBao audits the read, and this must never run from CI, a health check, or
# anything a model can reach.
#
# Break-glass: print one escrowed key.  just key-show engr301 amaya@example.edu
key-show slug email:
    {{compose}} exec -T registrar python course_admin.py show-key "{{slug}}" "{{email}}" </dev/null

# Spend grouped by owner tag (the month-to-date "who used what")
spend:
    @curl -sf "http://localhost:${GATEWAY_PORT:-4000}/spend/tags" \
      -H "Authorization: Bearer ${LITELLM_MASTER_KEY}" \
      | python3 -m json.tool || echo "(older LiteLLM builds: use the admin UI -> Usage)"

# The month's bill as FOCUS rows for OpenChargeback: one row per day × owner ×
# model, priced from the ledger, billed to each course's `billing:` block (or
# its first instructor).  No student appears in it.  The database reads the
# ledger, the registrar shapes it — neither credential crosses — and the file
# lands in billing/ (gitignored).  The summary on stderr says who pays, and
# every row OpenChargeback would bounce.  Default: last month.
#
# Month-end export:  just focus [2026-10]
focus month="":
    #!/usr/bin/env bash
    set -euo pipefail
    m="{{month}}"
    [ -n "$m" ] || m=$(date -u -d "$(date -u +%Y-%m-01) -1 day" +%Y-%m)
    # The month goes into SQL, so it's checked before it gets there.
    [[ "$m" =~ ^[0-9]{4}-(0[1-9]|1[0-2])$ ]] || { echo "want YYYY-MM, got '$m'" >&2; exit 1; }
    mkdir -p billing
    out="billing/focus-$m.csv"
    tmp=$(mktemp billing/.focus-XXXXXX)
    trap 'rm -f "$tmp"' EXIT
    # Owner: the `owner:<slug>` tag every key carries, else the course team
    # chat spends on — the same test usage-mcp's course_usage uses — else
    # `platform` for the master key (the front door's chat, until the office
    # has a service key of its own).  LiteLLM logs that key by this name.
    {{compose}} exec -T litellm-db psql -q -v ON_ERROR_STOP=1 -U litellm -d litellm -c "
      COPY (
        SELECT s.\"startTime\"::date AS day,
               COALESCE(o.owner, NULLIF(s.team_id, ''),
                        CASE WHEN s.api_key = 'litellm_proxy_master_key' THEN 'platform' END,
                        '') AS owner,
               COALESCE(NULLIF(s.model_group, ''), NULLIF(s.model, ''), 'unknown') AS model,
               count(*) AS requests,
               COALESCE(sum(s.prompt_tokens), 0) AS input_tokens,
               COALESCE(sum(s.completion_tokens), 0) AS output_tokens,
               COALESCE(sum(s.spend), 0) AS spend
        FROM \"LiteLLM_SpendLogs\" s
        LEFT JOIN LATERAL (
          SELECT substr(t, 7) AS owner
          FROM jsonb_array_elements_text(CASE WHEN jsonb_typeof(s.request_tags) = 'array'
                                              THEN s.request_tags ELSE '[]'::jsonb END) t
          WHERE t LIKE 'owner:%' LIMIT 1) o ON true
        WHERE s.\"startTime\" >= DATE '$m-01'
          AND s.\"startTime\" <  DATE '$m-01' + INTERVAL '1 month'
        GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
      ) TO STDOUT WITH CSV HEADER" </dev/null \
      | {{compose}} exec -T registrar python course_admin.py focus "$m" > "$tmp"
    mv "$tmp" "$out"
    trap - EXIT
    echo "wrote $out"

# The month closes in UTC (FOCUS and Azure's invoice both use UTC days).  The
# 2nd at 06:00 UTC leaves a day for a gateway that was down or behind at
# midnight; nothing writes a row for an earlier day once its 10-second flush
# is done.  A re-run is safe while OpenChargeback's period is open: its
# import is an upsert on (period, source, ResourceId, day, category, SKU).
# OpenChargeback fetches the file; nothing on this box holds a credential of
# its.  Persistent catches a 2nd the box was off.  Reg's design, 2026-11-22.
#
# Install the monthly FOCUS export timer (systemd --user) — once per box
focus-install:
    #!/usr/bin/env bash
    set -euo pipefail
    d="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$d"
    cat > "$d/almanac-focus.service" <<EOF
    [Unit]
    Description=aLLManac: last month's FOCUS export (billing/focus-<month>.csv)
    [Service]
    Type=oneshot
    WorkingDirectory={{justfile_directory()}}
    ExecStart={{just_executable()}} focus
    TimeoutStartSec=30min
    EOF
    cat > "$d/almanac-focus.timer" <<EOF
    [Unit]
    Description=aLLManac: monthly FOCUS export
    [Timer]
    OnCalendar=*-*-02 06:00:00 UTC
    RandomizedDelaySec=10m
    Persistent=true
    [Install]
    WantedBy=timers.target
    EOF
    systemctl --user daemon-reload
    systemctl --user enable --now almanac-focus.timer
    systemctl --user list-timers almanac-focus.timer --no-pager --no-legend
    if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
      echo "WARN: lingering is off for $USER, so the timer stops when you log out."
      echo "      sudo loginctl enable-linger $USER"
    fi

# Roles: proxy_admin_viewer = read-only everything (the usual faculty pick);
# internal_user = own keys/usage only.  Email+password via a one-time link is
# the FREE path — SSO into this UI is Enterprise past 5 total DB users.
# Invite faculty into the LiteLLM UI:  just invite prof@x.edu [role]
invite email role="proxy_admin_viewer":
    #!/usr/bin/env bash
    set -euo pipefail
    base="http://localhost:${GATEWAY_PORT:-4000}"
    uid=$(curl -sf -X POST "$base/user/new" \
      -H "Authorization: Bearer ${LITELLM_MASTER_KEY}" -H "Content-Type: application/json" \
      -d '{"user_email": "{{email}}", "user_role": "{{role}}", "auto_create_key": false}' \
      | python3 -c "import sys,json; print(json.load(sys.stdin)['user_id'])")
    inv=$(curl -sf -X POST "$base/invitation/new" \
      -H "Authorization: Bearer ${LITELLM_MASTER_KEY}" -H "Content-Type: application/json" \
      -d "{\"user_id\": \"$uid\"}" \
      | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
    echo "send {{email}} this link (expires in 7 days; they set a password there):"
    echo "  http://${ALMANAC_HOST:-localhost}:${GATEWAY_PORT:-4000}/ui/onboarding?id=$inv"
    echo "(edge profile: swap host for your GATEWAY_HOST)"

# ---- Coding harness (opencode, profile: workbench) ----------------------------
# Run-on-demand, never a daemon.  Proves a vAPI key end to end from inside the
# stack; students use the same provider block on their laptops (user guide).
# NOTE: the key lands in shell history — fine for test keys; for real ones,
# pass it from an env var:  just workbench "$MY_KEY"

# Open the opencode TUI wired to the gateway:  just workbench sk-...
workbench key:
    ALMANAC_API_KEY="{{key}}" {{compose}} --profile workbench run --rm workbench

# One-shot proof a key works (mints nothing; spends a few tokens as that key)
workbench-smoke key:
    ALMANAC_API_KEY="{{key}}" {{compose}} --profile workbench run --rm workbench \
      run -m "almanac/${CHAT_MODEL:-almanac-chat}" "Reply with exactly: almanac-ok"
