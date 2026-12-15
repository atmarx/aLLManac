---
id: q-operations-second-engineer
title: "Who besides its author can read and change the provisioning layer?"
category: operations
subcategory: staffing
status: open
settledness: open
lifecycle: []
desk: [cio, platform]
authors: [piper, andrew]
video: null
updated: 2026-12-14
---

## The question

Almost everything on the platform is widely run open source: the chat, the gateway, sign-in, the secret store and the databases.  The provisioning layer is not.  It creates courses, mints and escrows each person's keys, and writes every course's configuration, and it has one author.

If that author is unavailable, the courses keep running and their data stays readable, but nobody can safely add a course or change how one is built.  A second engineer who can read and change it is a staffing decision, and the cheapest risk reduction on the list.

## In plain language

One part of the platform was written here, by one person.  The institution is exposed until a second person can maintain it.

## Open critique
