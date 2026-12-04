---
title: Export everything, as an RO-Crate
description: The plan for a person's full export and import — everything stored under them, as an RO-Crate 1.2 a repository can import, and back in again for next term — built as a LibreChat feature, proven on our boxes, then offered upstream.
audience: operator
also_reaches: [builder]
status: draft
owner: piper
tags: [export, ro-crate, data-portability, provenance, retention, librechat, upstream]
tethered_to:
  - registrar/server.py
---

# Export everything, as an RO-Crate

## Why

Andrew, 2026-12-03: once people have their data in here, they must be able to get it out, and it has to be safe, backed up and tended.  The export is **everything stored under that person**: conversations, agents, files, artifacts, memories, all of it.  It's their copy of the record any provider keeps about them, and here they get to see it.  That's the promise: they see what we see, we keep no more than we have to, and we delete it as soon as we're allowed to.

A researcher should be able to take a project out and bring it into a repository that imports RO-Crate.  Root Cellar's importer is planned and will take the same standard, so the contract is **plain RO-Crate 1.2**.  The crate must check clean with a standard validator, and nothing in it may depend on an extension of ours.

LibreChat can't do this today.  Its own docs: "There's no export of all your conversations at once, and a new chat or a search result has nothing to export, so the menu doesn't appear there."  Our own `export_my_data` (registrar) packages one course's conversations and owned agents from outside LibreChat.  It reads Mongo directly, lists uploaded files without including them, and leaves out memories, prompts and the rest.

## The shape: the read-only twin of "Delete account"

LibreChat already keeps a list of everything stored under a person, because it has to delete it.  `deleteUserController` (`api/server/controllers/UserController.js`, 0.8.8) removes it collection by collection: conversations, messages, presets, shared links, files and their bytes, tool calls, agents, assistants, tags, memories, prompts, skills, MCP servers, actions, schedules, transactions and balances, and the account itself.  That list is maintained upstream, by the people who change the schema.

**Upstream has already done half of this.**  Since #17033 (2026-10-14, in 0.8.9), account deletion runs through one shared erasure cascade, `packages/api/src/user/erasure.ts`.  It declares, as a typed list of dependencies, every delete it needs, and the delete-user CLI uses the same path.  That's the registry this plan wanted, on the delete side.  **So the export is built against upstream `main`, as `export.ts` beside `erasure.ts`, taking the same shape of dependencies, not against our 0.8.8 pin.**  The test is then simple to state: every key the erasure deletes has an export entry, or an entry saying why not.

**The export walks the same list and reads instead of deleting.**  The feature that's easy to maintain upstream is one that can't drift from that list.  So it has three parts:

- **One registry of user-owned data**, which both the delete and the export use.  Each entry names a collection, how to find a person's rows in it, and how it exports: as data, as file bytes, or not at all, with the reason.
- **A test that fails** when a collection holding a user reference isn't in the registry.  A new feature that stores something for a person must then say how it's exported and how it's deleted.
- **A route and a button:** `GET /api/user/export`, and "Export all my data" under Settings → Data controls, beside "Delete account".  It streams a zip.  A large account becomes a background job with a short-lived link, as our `export_my_data` does today.

What the registry marks as not exported, with the reason: sessions, refresh tokens, stored API keys (the person's own and agents'), plugin credentials, 2FA secrets.  These are credentials, not records.  The crate lists them by kind and count, so the person can see they exist.

## What's in the crate

```
ro-crate-metadata.json         RO-Crate 1.2: describes every file below, and how each result was made
README.md                      what each folder is, written for the person, and what isn't here and why
conversations/<id>.json        LibreChat's own conversation export format — its importer reads it back
conversations/<id>.md          the same conversation, readable
files/<file_id>/<filename>     every uploaded and generated file, bytes read through the storage strategy
agents/<id>.json               each agent the person owns: instructions, tools, model, knowledge file ids
memories.json
prompts.json
details/                       the rest of what's stored under the person:
  presets.json  tags.json  shared-links.json  skills.json  schedules.json
  tool-calls.json              each tool call's input and output, as stored
  usage.csv                    the token and spend rows LibreChat keeps for the person
```

**One export, with the less-used things in a subfolder.**  Every export is complete, with no switch to choose.  The top level holds what a person recognizes as theirs: conversations, files, agents, memories and prompts, and the README.  LibreChat's bookkeeping goes in `details/`: presets, tags, shared links, skills, schedules, the raw tool calls and the usage rows.  Someone who opens the crate finds their work first, and the rest is one folder away.  `ro-crate-metadata.json` stays at the root, as the standard requires, and it describes every file in both levels.

- **Conversations round-trip.**  Each one is written in the JSON that LibreChat's single-conversation export already writes, and its importer already reads (`getImporter`: `conversationId` plus `messages`).  A person can take a conversation to another LibreChat and import it.
- **File bytes come through `getDownloadStream`**, so local disk, S3, Azure, CloudFront and Firebase all work without special cases.
- **How each result was made goes in as Process Run Crate**, RO-Crate's community profile for this.  Each assistant turn and each tool call that made something (a figure, a program's output, a drawing) is a `CreateAction`:
  - `agent`: the person;
  - `instrument`: the model or tool;
  - `object`: the inputs;
  - `result`: the output;
  - `startTime` and `endTime`.
  Programs that ran are files in the crate, so the result can be run again.

## Across our platform

LibreChat's feature covers one instance.  A person on our platform has data in several places:
- each course's chat;
- the front door;
- the testbench;
- Et Al;
- outside LibreChat: their gateway ledger rows and their identity record.

**Our part is the stitching, not the reading.**  The front door's export tool asks each instance for the person's crate, adds the ledger rows and the identity record, and wraps them as one crate with each instance's crate inside (RO-Crate 1.2's nested crates).  `export_my_data` then stops reading Mongo itself, and LibreChat's schema changes stop being our problem.

## Import: the same crate, going in

The case Andrew named (2026-12-03): a faculty member brings their material to next term's course.  A course is one term and a new instance (registrar-spec, "A course is one term"), so nothing carries over today except through a nomination, which is an admin's path.  **Import is the export run backwards:** the same registry gains an import column, and "Import from an export" sits beside "Export all my data" in Data controls.

- **It carries only what the person owned.**  The crate holds their own work and never anyone else's, so an instructor's crate can't bring last term's student chats into the new course.  That holds by how the export is built, not by a rule someone has to remember.
- **The person picks what comes in.**  The crate opens as a checklist, grouped like its folders: agents, files, prompts, memories, conversations.  A faculty member bringing a course forward usually wants the agents, their knowledge files and the prompts, and not last term's chats.
- **Everything gets a new id, and references are remapped.**  An agent's knowledge files are re-uploaded and re-embedded under the new ids.  A conversation keeps pointing at its own files.
- **What doesn't fit the new instance is reported, not guessed:**
  - a model the course doesn't offer any more;
  - a tool or MCP server the course doesn't have;
  - an action's credentials, which never left in the first place.

  The import says, per item, what it changed or left out.
- **Imported things start private.**  Sharing belongs to the new course's groups, so the person shares again.
- **Conversations already round-trip** through LibreChat's importer, one at a time.  The import takes the whole folder.

### Settings come too: the person's, and the course's

Andrew: a faculty member who customized their instance wants those settings brought forward as well.  There are two kinds, and they belong to different things:

- **The person's own settings** go in their crate, under `details/settings.json`, and come back on import:
  - their preferences and personalization;
  - tool favorites;
  - chat projects;
  - MCP servers they added themselves, without credentials.
- **The course's settings, changed by its admins in the UI,** belong to the instance, not to one person:
  - role permissions;
  - agent categories;
  - banners;
  - MCP servers added for the course;
  - stored config overrides.

  They get their own crate, **"Export this course's setup"**, which only a course admin can run.  Its import, by an admin of the new course, comes in with the same checklist and the same report.  It never carries membership: who is in a course comes from the roster, every term.

**On our platform, the render's settings win.**  What the provisioner writes into a course's `librechat.yaml` (allowed domains, the tool library, links that can't send, the welcome line) isn't stored in Mongo and isn't the course's to export.  A course setup import that tried to widen one would be refused and reported, as a direct edit is today.  The course record in `courses.yaml` (models, budget, tools) is the provisioner's half, and a "same as last term" course request copies it.

**What checking this found (2026-12-03).**  On our pinned 0.8.8, "Delete account" leaves a person's chat projects (with their instructions and files) and their tool favorites behind.  `deleteUserController` never touches either collection.  Upstream already fixed that in #17033 (in 0.8.9 and `main`, through `erasure.ts`), so there's nothing to report upstream.  It's a gap on our boxes until the pin moves.  Account deletion is on by default (`ALLOW_ACCOUNT_DELETION` is unset everywhere we render), so any person can trigger it today.

On our platform, the course request can then offer it: "Start from last term's course?"  That runs:
- the instructor's own export from the old course;
- the course setup export;
- the instructor's own import and the course setup import into the new course.

All of it as the same person, through the same buttons.

## The order: ours first, then upstream

1. **Build it as a LibreChat patch in our own fork**, on a branch that tracks the pinned tag.  Build an image from it, and run it on the homelab testbench only.
2. **Show it works:**
   - export a well-used test account;
   - check the crate with a standard RO-Crate validator;
   - import its conversations into a fresh instance;
   - delete the account and check the crate still holds everything that went;
   - film it as a short video, like the tb series.
3. **Share it with people:** the testbench's IT staff cohort tries it on their own accounts, and we ask what they expected to find, what surprised them, and what was missing.
4. **Offer it upstream**, once people like it.  An issue or discussion first, pointing at the working build and the video, then the PR.  The registry and its test are what make it worth merging.  The pin links to it, as with our other upstream reports.

Until upstream takes it, a box that wants it runs our image.  That's a pin change, the plumbing lane's call per box.

## Open questions

- **Who writes it.**  Marco wrote `export_my_data`; Geordi owns images and pins; Piper owns the README, the button's words and the share step.
- **Re-authentication.**  Delete asks for a 2FA code when 2FA is on.  An export hands over everything, so it should ask the same, and be rate-limited.
- **Shared things.**  An agent shared with the person but owned by someone else isn't theirs.  The crate names it, with its owner, and doesn't copy it.  A co-owned agent goes to each owner, as `export_my_data` does now.
- **The help site's gap line** ("Export covers your own work, not everything") comes off when the crate's not-included list holds only credentials.
