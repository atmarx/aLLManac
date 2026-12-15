---
id: q-operations-restore-before-students
title: "What may depend on the platform before a restore has been proven?"
category: operations
subcategory: backup
status: strongly
settledness: settled
lifecycle: [open, teach]
desk: [cio, infosec, platform]
authors: [piper, andrew]
video: null
related:
  - q-adoption-staff-cohort
updated: 2026-12-14
---

## The question

The platform copies every database, the key escrow and the uploaded files off the machine every night, and keeps them for a period the deployment sets.  The recipe that brings a box back from those copies isn't built yet, and the drill that proves it, a round trip between two live instances, hasn't run.  By the platform's own rule, copies that have never been restored are not backups.

So the question for anyone signing off: what class of work may rely on the platform before that restore is proven?

## In plain language

Copies are made every night, but nobody has yet shown they can rebuild the system from them.  Until someone does, the platform shouldn't hold work that would hurt to lose.

## Our answer

Ruled 2026-12-14.  The staff pilot runs on the nightly copies as they are, because it holds no student work.  **No course with students opens until there is a full backup plan and a restore proven by the platform team's own tests.**  The approval brief asks the people signing off to hold the team to that line.

## Open critique
