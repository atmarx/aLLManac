---
id: q-operations-capacity-per-course
title: "How many courses can one server hold, and what happens past that?"
category: operations
subcategory: capacity
status: recommended
settledness: exploring
lifecycle: [request, open]
desk: [cio, platform]
authors: [piper, andrew]
video: null
updated: 2026-12-14
---

## The question

Capacity is counted per course, not per person.  Each course runs its own five containers (its chat, search, admin panel, document service and vector store), and the isolation that makes the security argument work also sets the ceiling.  Every security fix in the chat software is rolled out once per course.

## In plain language

Each course is a small separate system, which keeps courses apart but means one server fills up after a couple of dozen of them.

## Our answer

Growth past a couple of dozen courses on one server is an orchestration project, already scoped and not yet started.  Until then, capacity is planned with every course counted as running.

## Open critique
