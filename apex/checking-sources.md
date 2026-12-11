---
title: Checking a source
description: How to check that a source an assistant gave you exists, is cited correctly, and says what the claim says it does.  The published failure rates, the three ways a citation fails, and the fastest check for each.
audience: student
pillars: [classroom, research]
also_reaches: [faculty, builder]
status: draft
owner: piper
tags: [accountability, source-verification, critical-evaluation, hallucination, ai-literacy]
---

# Checking a source

!!! abstract "In plain terms"
    Check any source an assistant gives you before you put your name on it.  Published studies found models fabricating anywhere from about one citation in five to nine in ten, and in one study 45.4% of citations to real papers had errors, so confirming a paper exists is only the first check.  Search the title in quotes, resolve the DOI and confirm the title matches, then find the claim in the source itself and not the abstract.  Keep a note of the link and the supporting sentence for each source.

## The principle this rests on

**You are fully responsible for what you put your name on.  A model cannot accept blame; only a person can.**

Whatever helped you produce a piece of work, whether a language model, a search engine, a colleague, or a tutor, the claims in it are yours the moment your name is on it.  "The AI said so" is not a defense in a course, and it will not be one in a lab, a courtroom, a clinic, a newsroom, or a grant report.

If you are accountable for every claim you make, then checking those claims is part of the work.  The checks on this page are quick, and most take less time than writing the sentence they protect.

## How often this bites

The case for checking does not depend on how often citations fail.  The principle holds whether the rates are large or small.  The published rates are large.

- In one study of LLM-generated mental health literature reviews, **19.9% of all citations were entirely fabricated** ([Linardon et al., *JMIR Mental Health*, 2025](https://mental.jmir.org/2025/1/e80371)).  Another found **55%** of GPT-3.5's citations and **18%** of GPT-4's fabricated ([Walters & Wilder, *Scientific Reports*, 2023](https://www.nature.com/articles/s41598-023-41032-5)).
- Comparative work on systematic reviews found hallucination rates around **28.6% for GPT-4**, **39.6% for GPT-3.5**, and **91.4% for Bard** ([Chelli et al., *JMIR*, 2024](https://www.jmir.org/2024/1/e53164)).
- In the Linardon study, among citations that pointed at **real** publications, **45.4% contained bibliographic errors**, most often a wrong or invalid DOI.

The 45.4% figure shapes how to check.  **In the Linardon study, most bad citations were not inventions.**  They are real papers with the wrong metadata, or real papers that do not support the claim attached to them.  Checking only whether a source exists catches the smaller half of the problem.

## Experts miss it too

After NeurIPS 2025, [an audit of accepted papers](https://gptzero.me/news/neurips/) reported **more than 50 with fabricated citations that had passed peer review.**  (The audit was run by a detector vendor, so weigh the source.  The papers can be checked, though, and the finding was widely reported and not disputed.)

Professional researchers and a top venue's review process missed this failure at scale.  Reading down a reference list does not catch it.  A fabricated citation has a real journal, plausible authors and correct formatting, and nothing about it looks wrong.  Only checking catches it.

## Three failure modes, in order of how fast they are to catch

**1. The publication does not exist.**  Fabricated title, plausible authors, real-sounding journal.  Nonexistent publications are usually the *easiest* to catch and the rarest of the three.

*Check:* search the title in quotation marks.  Nothing, or nothing matching, in about fifteen seconds.

**2. The publication exists, but the citation is wrong.**  Right paper, wrong year, wrong volume, wrong page range, or, most often, a DOI that is correctly formatted and resolves to something else, or to nothing.

*Check:* resolve the DOI and confirm the title that comes back is the title cited.  Resolving the DOI is the highest-yield check available, and it takes seconds.  A correctly formatted DOI is not necessarily a working DOI.  In the Linardon study, the DOI was the field models got wrong most often.

**3. The publication exists, is cited correctly, and does not say that.**  This failure is the hardest to catch, the most common in practice, and the only one that requires reading.

*Check:* find the specific claim in the source.  Do not rely on the abstract.  Abstracts routinely overstate relative to the paper's own results.  One study of trials with null primary results found spin in the conclusions of 58% of their abstracts ([Boutron et al., *JAMA*, 2010](https://doi.org/10.1001/jama.2010.651)).  Ask whether the sample, scope, and conditions match what the citing text implies.

## When the source is not a paper

The same three questions apply to anything an assistant hands you with a source attached: a quoted rule, a policy section, a statistic, a date, a court case.

- **Does it exist?**  Find the document, the section number, or the case yourself, somewhere other than the conversation.
- **Is the reference right?**  A real regulation with the wrong section number sends the next reader to the wrong text.  A real policy in a superseded version is the same failure.
- **Does it say that?**  Read the passage.  A quotation an assistant gives you is a claim about the text, and it is checked against the text.

An assistant that answers from documents it was given is checked the same way.  It can still quote the right document and draw the wrong conclusion from it, and it cannot tell you whether the document has changed since it was loaded.

## By field

The three failure modes are the same in every field.  What changes is which check finds them fastest, and most fields already have a tool for it.

- **Sciences and medicine.**  Resolve the DOI first, then check that the study's sample and population match the claim it is cited for.  Systematic reviews are the riskiest genre.  Their citation density is enormous, so a few bad entries are easy to miss.
- **Humanities.**  Check quotations against the primary text.  Editions and translations matter, and page numbers are the tell: a quotation with no page, or a page that doesn't exist in the edition cited, is where to start.
- **Law.**  Citators such as Shepard's and KeyCite exist for exactly this reason, and they predate the problem by more than a century.  Use the field's own machinery.
- **Computer science.**  An arXiv ID resolves or it doesn't.  Preprints change between versions, so note the version you read.
- **Quantitative fields.**  The reasoning can be sound and the number wrong.  Recompute the figure instead of rereading it.
- **Rules and policy.**  Go to the issuing body's own copy, check the date on it, and read the section and not a summary of it.

## How much to check

Check everything you are going to rest an argument on, and everything a reader is likely to follow up.  For a reference list you will sign, resolving every DOI takes minutes and catches the most common failure.  Reading for the third failure mode takes real time, so spend it where a wrong claim would cost the most: the central claim, the surprising number, the source you had never heard of.

Keep what you checked.  A note beside each source with the link that resolved and the sentence that supports your claim is quick to write while you are looking at it, and it is what you will want when someone asks.

## In more depth

??? info "Do newer models fabricate less?"
    The rates fall as models improve.  In the Walters and Wilder study, GPT-4 fabricated a third as often as GPT-3.5.  A third as often is still about one citation in five.

??? info "The telephone-game chain"
    Failure mode three is also where the interesting human failures occur.  One example is the telephone-game chain: a paper cites another paper for a claim that the second paper attributed to a third, which never said it at all.
