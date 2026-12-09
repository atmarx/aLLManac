---
title: The three pillars, and what each box sets
description: Classroom, staff portal and research run the same software.  What differs is who is in a room, what greets them, which pages and policies they read, and how you add a person.  What each pillar's box must set, in order, and what still says "course" on every pillar.
audience: operator
status: draft
owner: piper
also_reaches: [builder]
tags: [deployment, pillars, rendered-config, librechat, keycloak, onboarding]
tethered_to:
  - .env.example
  - docs/pillars.py
  - scripts/seed_agents.py
  - scripts/site_agents.py
  - registrar/server.py
---

# The three pillars, and what each box sets

One platform deploys three ways, and each box is exactly one of them (@xram, 2026-10-27 and 2026-11-11):

- **Classroom:** courses, with instructors, TAs and students.
- **Portal:** staff and faculty in administrative offices, for office work such as research compliance's assistants.
- **Research:** research groups doing research, not administration.

The software is the same on all three.  What differs is who is in a room, what greets them, which help pages and policies they read, how you add a person, and the words.  **Most of that is still set by hand on each box, and some of the words are still classroom words on every pillar.**  The last section lists those.

**Why this page exists (2026-12-09).**  Someone at work asked how to add a person to their staff instance and was given a classroom's instructions.  The instructions were right about the machinery and wrong about the room.  On a box that doesn't set its pillar up, the classroom is what answers.

## At a glance

| | Classroom | Portal | Research |
|---|---|---|---|
| **Who it's for** | Instructors, TAs and students | Staff and faculty in offices | Research groups |
| **A room is** | A course: its own chat, roster, budget and sign-in client | The portal's one chat, which any signed-in member of the institution can use.  An office that needs its own room gets one from the course service, and in the machinery it is a course | A group's room from the course service, which in the machinery is a course |
| **What greets them** | The front office: the front-door chat, with the Front Desk routing to the guides (Student, Instructor, Coder, Security, Platform, Usage, Agent Design) | **No front office yet.**  The office's own agents, from `site/agents.yaml`: the Regulatory Explainer, the Literature Review stand-in, the Source finder and Et Al's rooms.  No guide to the portal itself has been written | The classroom's guides, less the Agent Design Guide.  **No guide written for researchers yet**, and the Student and Instructor Guides still talk about courses |
| **Help site** (`PILLAR`) | Every page tagged `classroom` | Only the notice and the terms.  No help pages yet | The pages tagged `research`: the teaching-AI and how-it-works pages, not the course mechanics |
| **Terms and privacy** | `apex/terms.md`, `apex/privacy.md` | `docs/staff-portal-terms.md`, `docs/staff-portal-notice.md`, filled from `site/agents.yaml` slots | **Not written yet** |
| **Conversations** | Kept until the person or an operator deletes them | Every chat has an 8-hour deadline and stays out of the backup (lab ruling, 2026-11-12) | As the box sets it |
| **Uploads** | On | Refused at the edge (`site/caddy/chat/portal.caddy`) | As the box sets it |

## Adding a person, on each pillar

This is the question that went wrong.  The answer depends on the kind of room, not just the pillar.

**A course (classroom).**  The roster.  The instructor asks the Instructor Guide to enroll the person's sign-in email (`enroll`, or `roster_stage` then `roster_apply` for a list), and adds them to the course's group in the chat's admin panel.  Enrolling creates the account and mints their key.  The instructor's own steps are in `apex/teaching-a-course.md`, "Adding a student to your class after it starts".

**The portal's own chat.**  There is no roster.
- **Getting in:** anyone the sign-in system lets in can sign in, and the account is made at first sign-in.  Adding a person means making sure they can sign in to the portal's realm.  Nothing in the platform needs to change.
- **Seeing an office's agent:** add them to that agent's share group in the chat's admin panel.  Share groups are kept by hand and never come from the sign-in system's groups (`docs/design-walls.md`, "LibreChat agent-share groups").
- **The office's page** (`/intake/office`, the research compliance queue): membership of the group named by `INTAKE_OFFICE_GROUP`, set in the sign-in system.  Keep it short; its members read what staff sent.
- **Making someone a chat administrator** is a role in the sign-in system, and on the portal it should stay with the few people who run the box (`docs/staff-portal.md`).

**An office's or a research group's own room.**  It is provisioned by the course service, so it has a roster, and a person is added the same way as to a course: `enroll`, then the room's group in the admin panel.  **The tools and guides still say "student" and "instructor" here.**  Read "instructor" as the room's owner or lead, who may change the roster, and "student" as a member, who may use the room and hold a key.  The roster records who may change it and who may hold a key, never anyone's rank.  The room's record has no `kind:` yet (`docs/registrar-spec.md`, decision 18), so nothing knows to say "member".

## What each box sets

Set these before the box's first `just up` where the table says so (`docs/customizing.md` explains which names are written into data and can't change later).

| Setting | Where | Classroom | Portal | Research |
|---|---|---|---|---|
| `PILLAR` (`DOCS_PILLAR` is its older name and still works) | `.env` | `classroom`, or leave unset | `portal` | `research` |
| The box's own agents | `site/agents.yaml`, `site/slots.yaml` | Absent: the box seeds the guides | **Required.**  Without it the portal seeds the classroom's guides, which answer questions about courses and rosters | Absent today |
| `PLATFORM_NAME`, `CHAT_MODEL`, `MODEL_PROVIDER_NAME`, `MCP_SERVER_PREFIX` | `.env`, fresh box only | The classroom's names | The portal's own names (the lab box: "Staff AI Portal", `portal-chat`, "Portal", `portal`) | The research pillar's own names |
| `KC_REALM` | `.env`, fresh box only | `classroom` | The realm stays `classroom` on the lab box.  `just realm-lock` gives a realm with no display name `PLATFORM_NAME` on every deploy, so the login heading no longer says "classroom"; set your own display name in the sign-in system and it stays | The same |
| `CRISIS_LINE`, `COUNSELING_CONTACT` | `.env` | The campus counseling center | **The employee assistance program.**  Staff aren't served by student counseling | Whichever serves the group's people |
| `OPERATOR_NAME`, `OPERATOR_CONTACT`, `POLICY_DATE`, `MODEL_NOTICE` | `.env` | The coursework set's | The portal's, for its own notice and terms | The research set's, once written |
| `DEMO_ACCOUNTS` | `.env` | As the box needs | `off` | As the box needs |
| Conversation retention | `site/librechat/librechat.yaml` (`interface.retentionMode`, `generalChatRetention`) | Not set | `all`, `8` hours | As ruled for the box |
| Uploads | `site/caddy/chat/` edge rule | Not refused | Refused | As ruled for the box |
| `BACKUP_KEEP_DAYS` | `site/backup.env` | 14 | 14 (and the portal's chats stay out of the backup) | 14, or longer if the group's work needs it |
| `HELP_LIBRARIAN` | `.env` | Either | Either | Either |
| Billing | `billing:` in `registrar/courses.yaml` | The department | The office's business unit | The group's business unit |

At work, each pillar also has its own gateway on its own Foundry resource with its own approved models (@xram, 2026-11-22).  That is outside this repository.

**After the first deploy on a portal box,** check that `just agents-check` counts the office's agents and no guide, and that `/help/` serves the notice and the terms and nothing else.

## What still says "course" on every pillar

Found on 2026-12-09.  These reach portal and research people as written:

- **The course service's server name** on tool chips (`<prefix>-courses`).
- **The course service's and usage tools' words** ("ask your instructor", "on any course's roster", "Your {course} export"), which a portal or research room's people meet whenever an agent in their room uses those tools.
- **A research box's guides**, which are the classroom's.

**Switched by `PILLAR`, with the portal's and research's words still to write** ([pillars/README.md](../pillars/README.md)):

- **The edge's page for a mistyped address** (`caddy/nocourse/<pillar>.html`) and **the upgrade page's rotating lines** (`caddy/upgrade/lines/<pillar>.txt`).  The portal's and research's files are still copies of the classroom's: "There's no course here", "Re-rostering the roster".
- **The gateway's decline**: who it names when the box sets no `COUNSELING_CONTACT`, and its last sentence, from `pillars/<pillar>.words`.  The portal's names the employee assistance program and research's names both; neither sends anyone to the Security Guide.  A box's own `COUNSELING_CONTACT` still wins.

Already fixed: the sources service words who chooses a chat's sources by room, and its tool descriptions name no course (`6bfe9cd`).  The sign-in heading is the platform's name on a realm that had none (`just realm-lock`).

**The plan** (posted 2026-12-09) is one `PILLAR` setting per box that every component that talks to people reads, as they already read `PLATFORM_NAME`: the edge's pages, the decline, the course service's server name and words, and the help site, with `DOCS_PILLAR` following it.  The switch, the edge, the decline and the help site read it now.  Plumbing wires the switch, the course service's author changes its tools, and pedagogy writes the portal's and research's words.  When rooms get `kind:`, the course service can say "member" and "owner" in an office's room, which is the one that went wrong.
