---
title: Moving a box to a new LibreChat
description: The sequence for moving a box from one LibreChat release to the next, and what each move owes by hand, starting with 0.8.7 to 0.8.8.  Written for whoever (or whatever) has a shell on the box and needs a checklist rather than the reasons.
audience: operator
also_reaches: [builder]
status: draft
owner: geordi
tags: [deployment, operator-duty, upgrades, rendered-config, doc-drift]
tethered_to:
  - channels/stable.env
  - docs/post-deploy.md
  - docs/design-walls.md
  - docs/admin-guide.md
  - librechat/librechat.yaml
  - registrar/render.py
---

# Moving a box to a new LibreChat

A LibreChat move reaches a box through the channel file: `channels/stable.env` names the image, and the next deploy pulls it.  The image is the easy part.  What makes a move hard is what git can't carry: the box's own `site/` copy of the front-door config, and data LibreChat rewrites when the new version first starts.  This page is the order to do it in.  The reasons live in [design-walls.md](design-walls.md); each step names the wall.

## The sequence

1. **Take a Mongo dump before the push.**  LibreChat migrates its own collections at boot, and `just deploy` backs up only Keycloak and LiteLLM.  `just backup` takes one if the box has backups set up (`just backup-list` shows it); otherwise, on the box, `mkdir -p site/dumps && (umask 077; docker exec alm-mongo mongodump --archive --gzip --quiet > site/dumps/mongo-$(date +%F)-pre-<version>.archive.gz)`.  That is where the 0.8.8 dumps went and where the deploy puts its own.  The `umask` matters: the dump is every person's chats, and without it the file is readable by every account on the box.  This is the only step that can't be done afterwards.
2. **Make the `site/` edits for this move (below), then push.**  The push deploys.  Doing the edits first means the front door never runs a turn on the new version with the old config.
3. **`just render`.**  The courses' configs are rendered, so their lines for the new version arrive here, not in the deploy.  `render-check` stays red until it runs ([post-deploy.md](post-deploy.md), "`just render`").
4. **`just oidc-settle`** if any chat restarted while Keycloak was slow.  A sign-in that answers 500 behind a green `smoke` is this.
5. **`just fleet-smoke`**, then **`just evals-check --case S1`**.  S1 asks a guide a documentation question as an ordinary person.  It is the check that catches the two quiet failures of the 0.8.8 move: guides that answer only the seeder, and a guide that answers nothing.
6. **`just evals`** before telling anyone the box is done.  A new release can change how a model calls tools.

Red anywhere: [post-deploy.md](post-deploy.md), "When something is red".

## 0.8.7 to 0.8.8

The datastores don't move.  0.8.8 runs on the same Mongo 7 and Meilisearch as 0.8.7; the `latest` channel's Mongo 8 and Meilisearch 1.35 are a separate migration with their own plan (git `7f2539e`).  rag_api moves with LibreChat, to the owner-scoped build in the channel file, and the pull brings it.

**In the box's `site/librechat/librechat.yaml`**, by hand, because a `site/` override stops inheriting the tracked file entirely.  The tracked `librechat/librechat.yaml` carries the first three with their reasons in comments; copy them from there:

| Line | Without it | Wall |
|---|---|---|
| `interface.fileSearch: true`, and `fileConfig.endpoints.agents` taking `^text/markdown$` only, 1 MB a file | The guides answer the account that seeded them and nobody else.  Check `db.roles` shows `FILE_SEARCH.USE: true` on `USER` and `ADMIN` after the restart. | An agent's `file_search` needs the chatting person's File Search permission |
| `includedTools: ["calculator"]`, at the top level | The agent builder offers every built-in tool, and most call outside services on a key the person types in. | The agent builder's Tool Library reaches outside services |
| `interface.autoSubmitFromUrl: false` | A link can send a message as whoever clicks it. | A link that sends a message |
| `maxContextTokens` on the flagship's endpoint, sized to what the endpoint serves | 0.8.8 gives an unrecognised model name a 32,000-token budget, and a guide's searches can cross it in one question; the answer is then written from a summary, minutes later. | A front office with no context budget set runs out inside one documentation question |
| `endpoints.agents.remoteApi` | Nothing to add on the front door: its keys are how the help site's librarian reaches it.  Each course's render turns them off at step 3, because there every instructor and TA could mint one. | An API key into a course runs its agents without signing in |

**After the first searches**, watch for one guide that answers nothing.  0.8.8 embeds each knowledge file from before 0.8.8 again on its first search, from the upload on disk, and if the upload is gone the whole search aborts and the person gets no reply.  A box that ran 0.8.7 before 2026-09-25, when `/app/uploads` became a volume, can have these.  S1 fails with "returned nothing" for that guide while the others pass; `docker logs alm-librechat 2>&1 | grep provisionFiles` names the file.  The repair: in `site/agents-state.json`, change that file's `sha` under the guide to any other string, and run `just agents-refresh`.  Wall: *One knowledge file whose upload is gone aborts every search*.

**A course's own knowledge files can have the same problem**, and there the fix is the author uploading the file again.  `docker logs alm-chat-<slug> 2>&1 | grep provisionFiles` finds them; tell the instructor which file.

## 0.8.8 to 0.8.9

On `latest` since 2026-11-27, with every wall read against it.  Not on `stable` yet.  The order is the homelab stable pair first, then work.

- **It is one way.**  A box that has run 0.8.9 can't go back to 0.8.8, so take a VM backup as well as the Mongo dump.
- **`fileConfig.retainedFileCleanup: true`** in the `site/` flagship config.  Without it 0.8.9 refuses to delete any embedded file: `agents-refresh` can't retire a guide's old knowledge ("Retained file cleanup requires upgraded readers"), and a person can't delete their own upload.  The courses get it at `just render`.  0.8.8 ignores the key, so it can go in early.  Wall: *A file 0.8.9 won't delete*.
- **`chain` is retired** as an agent capability.  Granting it grants nothing; the provisioner's validate warns rather than calling it a typo.
- **Delete account now takes a person's stored files**, uploads and tool pictures both (upstream #17033).  On 0.8.8 the files stay on disk with their records gone.  The privacy page's sentence saying so comes out once every box of that pillar is on 0.8.9.
- **The testbench** is its own LibreChat: its compose default and its render need the same move, `retainedFileCleanup` included, before a box with one takes 0.8.9.
