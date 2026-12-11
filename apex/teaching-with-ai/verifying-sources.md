---
title: Teaching source verification
description: Source verification, the practice that replaced AI detection, checks that cited publications exist and that they say what the citation claims.  Why it works where detection fails, how to assign and grade it, and what it costs you.
audience: faculty
pillars: [classroom]
also_reaches: [student, builder]
status: draft
owner: piper
tags: [accountability, source-verification, academic-integrity, critical-evaluation, hallucination, assessment-design, ai-literacy, disclosure, faculty-duty]
---

# Teaching source verification

!!! abstract "In plain terms"
    Source verification checks that cited work exists and says what the citation claims, and it has replaced AI detection.  It evaluates the work and makes no guess about the author, and a student who did the reading passes it easily.  Assign it as a skill: grade the source list with a resolving link for each entry, ask for the quotation that supports each claim, and spot-check two or three citations per submission without announcing which.  Save full verification of every citation for capstones, theses and similar work.

## The principle this rests on

**You are fully responsible for what you submit.  A model cannot accept blame; only a person can.**

The accountability principle is the whole policy.  Whatever helped you produce a piece of work, whether a language model, a search engine, a colleague, or a tutor, the claims in it are yours the moment you put your name on it.  "The AI said so" is not a defense in a course, and it will not be one in a lab, a courtroom, a clinic, or a newsroom.  [Teaching with AI](index.md#the-principle-underneath-all-of-it) makes the case for the principle.

## Why verification is the practice that follows

If you are accountable for every claim you make, then checking those claims is part of the work.

Verification also does something detection cannot: it evaluates **the work** and makes no guess about **the author**.

- Verification requires no assumption about how the text was produced.
- It cannot be biased against a student's writing style, first language, or sentence rhythm.
- It catches human citation failures too: misrepresented sources, citation padding, and citing an abstract as though it were the paper.
- A student who did the reading passes it easily.
- It is not an accusation.  Asking someone to support a claim is the ordinary business of scholarship.

"Walk me through this source" is a conversation any scholar can have with any other.  "A detector says you cheated" is not.

## The checks themselves

[Checking a source](../checking-sources.md) is the page to hand a student.  It is written to whoever is doing the checking, and it has:

- [the published failure rates](../checking-sources.md#how-often-this-bites), from about one citation in five fabricated to nine in ten depending on model and task, and the finding that most bad citations point at real papers
- [the three failure modes](../checking-sources.md#three-failure-modes-in-order-of-how-fast-they-are-to-catch), with the check that catches each: search the title, resolve the DOI, find the claim in the text
- [the fastest check in each field](../checking-sources.md#by-field)

The rest of this page is about putting those checks into a course.

## This is not a student problem

After NeurIPS 2025, an audit of accepted papers reported more than 50 with fabricated citations that had passed peer review.  [Checking a source](../checking-sources.md#experts-miss-it-too) has the audit and what to make of who ran it.

Tell your class about the NeurIPS audit.  Students are being asked to catch a failure that professional researchers and a top venue's review process missed at scale.  Everyone now needs the discipline of verification, researchers included.

## Teaching it

Verification is a skill, so it can be assigned, practiced, and graded.

- **Grade the citations as their own artifact.**  Ask for a source list where each entry has a resolving DOI or link and one sentence on what that source specifically supports.  Wrong sources become visible without anyone being accused of anything.
- **Assign a verification exercise.**  Hand out a short passage with five citations, two of them broken in different ways, and have students find them.  The exercise teaches faster than any warning about hallucination.
- **Ask for the quotation as well as the reference.**  Requiring the actual sentence that supports a claim nearly eliminates the third failure mode, a real source that does not say what it is cited for, and it improves human writing regardless of AI.
- **Trace one telephone-game chain in class.**  A paper cites another paper for a claim that the second paper attributed to a third, which never said it at all.  Once students see one of those chains traced, they understand the point for good.
- **Spot-check.**  Verify two or three citations per submission, chosen by you and not announced in advance.  The deterrent comes from students knowing the checks happen.  The checks do not need to cover every citation.
- **Let them use AI, and hold them to the citations.**  Holding students to their citations is the simplest form of a permissive policy: use whatever you like, and every claim you make is yours to support.

## What it costs

Verification takes more time than running a detector, and less time than an integrity hearing.

Be realistic about scope.  Full verification of every citation in every submission is out of reach in a large course, and pretending otherwise produces a policy nobody follows.  Unpredictable spot-checking does most of the work.

For the assignments where verification matters most, such as capstones, theses, and anything that will be cited by someone else, full verification justifies its cost.

## For students

The student-facing version of the argument is in [Using AI well in your coursework](for-students.md).  The student page makes the same point from the student's side: every claim you make is yours to support, whatever helped you write it.

## In more depth

??? info "Why verification transfers beyond citations"
    The reason to teach verification goes beyond citations.  "Someone is answerable for this output" is a habit, and habits formed under low stakes are the ones people keep when the stakes rise.

    Automated systems already make consequential decisions about people, and the accountability question there is considerably less settled than it is in scholarship.  Facial recognition misidentification has produced documented wrongful arrests, in which people were held on the strength of a machine's output that nobody was required to verify ([Williams v. City of Detroit](https://www.aclu.org/cases/williams-v-city-of-detroit-face-recognition-false-arrest)).  We ask a sophomore to confirm that a cited paper says what they claim it says, while systems that can take someone's liberty ran for years under no comparable obligation.  Only a settlement and a few state laws have started to impose one.

    Students who internalize *I own what I put my name on* are the ones who might build automated systems that close that accountability gap, or refuse to ship the ones that widen it.  Building that habit is a better reason to run verification exercises than catching anyone.
