---
title: Asking about your data
description: What FERPA gives you, what it does not, and how to ask this platform for what it can currently provide.
audience: student
pillars: [classroom]
also_reaches: [faculty]
status: draft
owner: piper
tags: [ferpa, student-right, education-record, consent, gdpr, ccpa, secure-deletion]
regimes: [ferpa, gdpr, ccpa]
tethered_to:
  - usage-mcp/server.py
  - apex/your-data/how-long-we-keep-it.md
---

# Asking about your data

!!! abstract "In plain terms"
    FERPA lets you inspect your education records, ask to have one corrected, and file a complaint, and it gives you no right to deletion.  The platform treats course conversations as education records while counsel decides whether they are.  Ask the Usage Guide in the {{PLATFORM}} chat for your own usage, and ask the Student Guide to export your conversations and agents from a course, including one that has closed.  A formal records request goes to your university's Registrar's Office.

The guidance here on your data rights describes a law in general terms and what this platform can currently do.  It is not advice about your particular situation, and nothing here says the platform is compliant with anything.  Those are determinations for your institution and its counsel, not for a help site.

## What FERPA gives you

The Department of Education [lists these rights](https://studentprivacy.ed.gov/ferpa); the regulation itself is [34 CFR Part 99](https://www.ecfr.gov/current/title-34/subtitle-A/part-99).

- **You can inspect and review your education records.**
- **You can ask to have a record amended** if you believe it is inaccurate or misleading.
- **You must generally consent before the school discloses personally identifiable information** from those records.  The consent requirement has a list of exceptions, one of which covers school officials with a legitimate educational interest.
- **You can file a complaint** with the U.S. Department of Education if you believe your rights have been violated.

**There is no right to deletion in FERPA**, though nearly everybody assumes there is.  Under FERPA you can look, and you can argue that something is wrong and ask for it to be corrected.  There is no provision that makes the institution erase your records because you would prefer they were gone.

FERPA not requiring deletion does not mean nobody requires it.  State student-privacy statutes frequently *do* address retention and deletion, and there are well over a hundred of them.  The Future of Privacy Forum [counted almost 120 by 2019](https://fpf.org/press-releases/future-of-privacy-forum-releases-policymakers-guide-to-student-data-privacy/), most of them written for K-12.  Which ones apply to a given deployment is a question for the institution running it.

## Are chat conversations an education record?

Records that are directly related to a student and maintained by the institution are education records.  Course conversations tied to your identity look very much like education records.

!!! note "Under review"
    Whether these conversations are formally education records is a determination for university counsel, and it has not been made.  In the meantime, the platform treats them as though they are.

## What you can do today

**See your own usage.**  Ask the **Usage Guide** in the {{PLATFORM}} chat about your own activity and it will tell you which models you used, how many tokens, and when.  The Usage Guide reads the ledger by your email address, so it covers every course you are in.

**See your own conversations.**  Your conversations are in your account, in the course's chat, while a course is running and for {{EXPORT_DAYS}} days after it closes.  Nobody has to send them to you.

**Take a copy of your own work.**  Ask the **Student Guide** in the {{PLATFORM}} chat to export your data, naming the course.  You get a zip of every conversation you had in that course, both sides, and every agent you own, behind a link that works for 24 hours.  The export works on a course that has closed or been archived, too.  Files you uploaded are listed in the export but not included, and conversations with the guides in the {{PLATFORM}} chat are not part of it.

**Ask your instructor** what their course's own practice is.  There is no retention setting for them to change.  Retention is the institution's policy, and the institution has not set one.  Your instructor may still have said something in the syllabus about what they keep and why.

**For a formal records request, go to your university's Registrar's Office**, the campus office that handles student records.  This platform's course service keeps course rosters, but it is not a records office.  The formal FERPA process belongs to the institution and runs on paper, not through this software.

!!! warning "Not built yet"
    The Student Guide's export covers your conversations and agents.  It is not everything the platform holds about you: it leaves out your usage records, your identity record, the history of keys issued to you, and your chats with the guides in the {{PLATFORM}} chat.  There is also no per-student deletion.  A request for those is currently handled by a person, by hand.  [How long we keep it](how-long-we-keep-it.md) explains why, and what would have to change.

## In more depth

??? info "Where the expectation of a deletion right comes from"
    The instinct to expect a deletion right is learned, and reasonable.  GDPR has a right to erasure, and several state consumer privacy laws have something like one.  About twenty states have passed comprehensive consumer privacy laws ([IAPP's tracker](https://iapp.org/resources/article/us-state-privacy-legislation-tracker/) keeps the current count).  Those regimes are different: different triggers, different obligations, different people covered.  Knowing which regime grants which right is the useful skill.  If you assume you have a right, you will not ask for it correctly.

??? info "Why treat conversations as records before counsel decides"
    Treating chat conversations as education records is a working assumption, not a legal conclusion, and it errs in the conservative direction.  If we treat them as records and later learn they are not, it costs us some care we did not owe.  If we guess the other way and are wrong, it costs somebody else something they cannot get back.

??? info "If you go on to build systems like this"
    For a builder, the mistake to avoid is the one described in [What FERPA gives you](#what-ferpa-gives-you), and it is easier to make as a builder than as a student: **assuming that one privacy regime's rights apply to another regime's data.**

    Applying the wrong regime's rights produces two opposite failures, and both are expensive.  In the first, you build an erasure feature nobody required, in a system where erasure is hard, and it becomes the thing you cannot truthfully promise about your backups.  In the second, you skip an erasure feature that was required, because the regime you had in mind did not ask for it.

    The engineering version of this problem is what it takes to delete something from a system that keeps copies of itself.  [How do you protect data you can't delete?](../how-we-built-it/protecting-data-you-cant-delete.md) covers it.
