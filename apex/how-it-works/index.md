---
title: How does {{PLATFORM}} work?
description: One message followed from the moment you send it to the moment the answer arrives, with what each part does and what each part writes down.  Then the software each part is, and its licence.
audience: student
pillars: [classroom]
also_reaches: [faculty, builder]
status: proposed
owner: piper
hide: [toc]
tags: [sso, access-control, metering, attribution, tenancy, isolation, librechat, data-inventory]
tethered_to:
  - docs/maps/one-message.yaml
  - docs/maps.py
  - compose.yml
  - apex/privacy.md
  - apex/how-we-built-it/keeping-courses-apart.md
---

# How does {{PLATFORM}} work?

!!! abstract "In plain terms"
    A message you type in your course's chat passes a meter on its way to a model, and the answer comes back the same way.  You sign in with your campus SSO, and the platform never sees your password.  Each course has its own copy of the chat software and its own database, so nobody in another course can see your work.  For every question the meter checks the budget and writes one ledger line: who asked, which model, how many tokens and what it cost, without what you said.

Follow one message.  You type a question in your course's chat, it passes a meter on its way to a model, and the answer comes back the same way.  Three places write something down, and the picture says what.

<!-- map: one-message -->

## The path, one stop at a time

**You sign in once per visit, with your campus SSO.**  The platform never sees your password.  It learns your name and your email address, and it opens the courses whose rosters name you.  [Signing in](signing-in.md) follows that step on its own.

**Your course has a chat of its own.**  Each course gets a separate copy of the chat software, with a separate database.  Your conversation is stored there.  Another course's chat is never told that yours exists, which is why nobody in another course can see your work.  [How do you keep the courses apart?](../how-we-built-it/keeping-courses-apart.md) has the reasoning.

**Every question passes the meter.**  The meter checks that the course still has budget, sends the question to a model, and counts what was used.  It writes one line in the ledger: who asked, which model, how many tokens, and what it cost.  The line does not hold what you said.  [Understanding your usage](../understanding-your-usage/index.md) explains how to read those numbers.

**The model writes the answer.**  A model can run on the institution's own hardware or with an outside provider.  Which one your course uses, and what an outside provider keeps, is in the [privacy notice](../privacy.md).

## What it is made of

The platform is assembled from software other people publish.  Each piece is run as published, at a fixed version, and configured and not changed.

| Its job here | The software | Licence |
|---|---|---|
| The chat, one for each course | LibreChat | MIT |
| The meter and the ledger | LiteLLM | MIT |
| The platform's sign-in | Keycloak | Apache 2.0 |
| The vault that keeps a copy of every key | OpenBao | MPL 2.0 |
| The addresses and their certificates | Caddy | Apache 2.0 |

Two parts are the platform's own: the course service, which creates courses and manages rosters, and the usage tools, which answer questions about the ledger.  Both are in the same repository as these pages.

## What happens when a course is set up

Two more pictures follow the work an instructor starts and never sees.  [A new course](a-new-course.md) shows what is made when a course is approved.  [Adding students](adding-students.md) shows what each student gets when a class list goes in.
