---
title: What happens when a course is created?
description: An instructor asks for a course and an operator approves it.  The five things the platform then makes, and why each course gets its own.
audience: faculty
pillars: [classroom]
also_reaches: [builder]
status: proposed
owner: piper
hide: [toc]
tags: [tenancy, isolation, rendered-config, access-control, rbac, metering, sso]
tethered_to:
  - docs/maps/new-course.yaml
  - docs/maps.py
  - registrar/server.py
  - registrar/render.py
  - docs/registrar-spec.md
  - apex/teaching-a-course.md
---

# What happens when a course is created?

You ask for a course in the {{PLATFORM}} chat, and an operator approves it and sets its budget.  Nothing exists until the operator says yes.  The picture shows what the course service makes then.

<!-- map: new-course -->

## The five things a course gets

**A chat of its own.**  The course gets a separate copy of the chat software with a separate database.  Conversations, agents and uploaded files in your course are stored there and nowhere else.

**A sign-in of its own.**  The course gets its own entry at the platform's sign-in, with one role for staff and one for members.  Signing in with a campus account is not enough to get in.  The roster decides who holds the member role.

**A budget and a key.**  The meter is given the course's budget for the term, and a key the course's chat spends from.  Every question asked in the course is counted against that budget.

**A copy of the key in the vault.**  Every key the platform makes is also stored in a vault.  A lost key can be given back, and there is a record of who held which key and when.

**An address.**  The course gets its own name on the web, with a certificate, so the link in your syllabus goes to your course.  A second name beside it is the course's admin panel, which only its staff can open.

## What you do next

A new course has staff and no students.  [Adding students](adding-students.md) shows what happens when your class list goes in, and [Teaching a course](../teaching-a-course.md) has the checklist for the first day.
