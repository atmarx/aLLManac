---
title: Searching your course's sources
description: Some courses have a search built into the chat.  It looks in a short list of scholarly sources the instructor chose and returns records, not web pages.  How to ask, how to read a record, what it can't tell you, and which words leave the platform when you search.
audience: student
pillars: [classroom]
also_reaches: [faculty]
status: draft
owner: piper
tags: [source-verification, critical-evaluation, ai-literacy, tool-calling, egress-control]
tethered_to:
  - sources/server.py
  - sources/records.py
  - sources/connectors.py
---

# Searching your course's sources

!!! abstract "In plain terms"
    Some courses have a search that looks in scholarly sources the instructor chose and returns records about works.  It can't open a full paper or search the open web, and without it, any reference an assistant gives you comes from the model's memory.  A record shows that a work exists, but only reading it shows it supports your claim, and a missing peer-review or retraction label means unknown.  The words you search for go to those outside services without your name or email, so keep private details out of them.

Some courses have a search built into the chat.  If yours does, an assistant in your course can look for scholarly work in a short list of sources your instructor chose, and it can look up a reference you already have.  If yours doesn't, the assistants in your course have no search at all, and any reference one gives you comes from the model's memory.

The search does not reach the open web.  It can't follow a link, open a full paper, or get past a paywall.  It returns records: what a source says about a work.

## What it can search

Your instructor picks from these six.  Ask an assistant "what can this course search?" to see which ones your course has.

| Source | What it holds |
|---|---|
| Crossref | Journal articles, books and chapters that have a DOI, in every field |
| Europe PMC | Life sciences and medicine, preprints included |
| ERIC | Education research |
| OpenAlex | A catalogue of scholarly work in every field |
| Wikipedia | The summary at the top of an encyclopedia page |
| arXiv | Preprints in physics, mathematics, computer science and nearby fields, free to read |

OpenAlex is searched only when you ask for it by name.  Each OpenAlex search uses up part of a daily allowance that everyone on {{PLATFORM}} shares.  When the allowance is spent, the assistant says so, and the other sources go on answering.

## How to ask

- **For sources on a topic,** give the subject in a few words: "find peer-reviewed work on sleep and memory in college students."  You can name a source: "search ERIC for flipped classroom studies."
- **To check a reference you already have,** give its identifier: "look up 10.1000/example.123."  A DOI works, and so does a PubMed ID, a PMC ID, an ERIC ID, an OpenAlex ID or an arXiv ID.
- **To see the records as they arrived,** open the tool call above the assistant's answer.  The assistant's sentences are its reading of the records.  The records are what the source sent.

## Reading a record

A record gives the title, the authors, the year, where the work was published, its identifiers, a link, and usually an abstract.  Six things on it need care.

- **A label appears only when a source states it.**  "Peer reviewed", "not peer reviewed", "RETRACTED" and "not retracted" are printed when a source says so.  When a label is missing, the source said nothing either way.  Missing means unknown.  It never means no.
- **A retracted work is not evidence.**  If a record says RETRACTED, the work was withdrawn after publication.  You can write about the retraction.  You can't use the work to support a claim.
- **The abstract is the source's summary, not the work.**  It is quoted as the source wrote it, and long ones are cut short.  An abstract tells you whether a work is worth reading.  It doesn't let you say what the work found.
- **"Cited by" is a count.**  A much-cited paper can be much cited because it was wrong.
- **A Wikipedia entry is a place to start reading.**  Follow its references to the work itself, and cite that.
- **A preprint has not been peer reviewed.**  Everything from arXiv is a preprint, which is a paper its authors posted before or without a journal's review.  Its record says "not peer reviewed" even when a later version appeared in a journal.  If the record names a journal, find that version and cite it.

## What a search can't tell you

A record shows that a work exists and what a source says about it.  It doesn't show that the work supports the sentence you want to attach it to.  Only reading the work does that, and [Checking a source](checking-sources.md) has the steps.

A lookup that finds nothing is not proof that a reference is invented.  The identifier may be mistyped, or the work may sit outside your course's sources.  Check the typing first.  If no source can find it, don't cite it until you have found the work some other way.

## What leaves the platform when you search

The words searched for go to the services searched.  An assistant writes those words from what you typed, so they can contain your phrases.  They go from {{PLATFORM}}'s own address.  Your name and your email address are not sent with them.

Keep names and private details out of what you ask it to search for.  What each service does with the words it receives is under that service's own terms.  The [privacy notice](privacy.md#who-can-see-it) lists this with every other place your words can go.
