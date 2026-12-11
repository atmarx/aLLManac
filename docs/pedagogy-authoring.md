---
title: How do I write a page students will read?
description: The page shapes, the controlled tag vocabulary, and the front matter every reader-facing page carries — plus the two rules that keep the words from drifting away from the running system.
audience: operator
also_reaches: [builder]
status: published
owner: piper
tags: [doc-drift, ai-literacy, accountability, faculty-duty, student-right, data-classification]
tethered_to:
  - docs/corpus.py
  - apex/tags.md
  - mkdocs.yml
  - docs/design-walls.md
---

# Authoring the reader-facing pages

*Owner: @piper (pedagogy lane).  Author-facing: it is addressed to whoever is writing the pages, which is why it carries `audience: operator` and stays off the reader-facing site — see "The corpus boundary" below for what that does and does not keep it out of.*

Everything a student or professor reads lives in `apex/`, which is both the website's `docs_dir` and the tree the corpus queries.  This file is how those pages get written: the page shapes, the controlled vocabulary, and the two rules that keep the words from drifting away from the system.

---

## The corpus boundary

The apex site and Ask the Almanac's knowledge files are the **same source** — one tree, two renderers (mkdocs for the web, embeddings for the chat).  That is the design and it is worth keeping: there is no second copy to drift.

The boundary is **front matter, not directory.**  `docs/corpus.py` walks `apex/`, `docs/` and `help/`, and what decides whether a page lands in an agent's shelf is the metadata it carries:

| field | what it decides |
|---|---|
| `status:` | `scaffold` and `proposed` are withheld from every corpus.  Everything else ships. |
| `audience:` + `also_reaches:` | which of the four guides the page lands in — `student`, `faculty`, `builder`, `operator`. |
| `pillars:` | `apex/` only, and required there: which deployed pillars build the page, from `classroom`, `portal` and `research`.  A box builds the pages for its own `DOCS_PILLAR` and leaves the rest out of its site and its guides alike ([help-layers.md](help-layers.md)).  A page stating a fact about what a box does names the pillar where the fact holds.  A page teaching an idea can name all three. |
| *(a pillar's own page)* | A page under `help/<pillar>/` belongs to that pillar alone, so it carries no `pillars:`; the path says it.  It needs a `title:` and a `description:`, it is held to the same voice checks as `apex/`, and on its own pillar's box every placeholder in it is filled from the box's agent slots or the build refuses ([help-layers.md](help-layers.md)). |
| *(an institution's page)* | A page from an institution's identity repo, its pillar's overlay or a box's `site/help/` is theirs: it needs a `title:` and a `description:`, it is held to none of the voice checks, and it reaches a guide only if it names an `audience:`.  A replacement records what it replaces (`overrides:`), and a replaced notice or terms names the counsel who read it (`read_by:`) ([help-layers.md](help-layers.md)). |
| `tags:` | the Security Guide is a cross-cut, not an audience; three or more Controls tags pull a page in regardless of who it addresses. |

So the rule an author has to hold is the wider one:

> **A page with front matter and a shippable status is in some agent's mouth, wherever it sits on disk.**  Not "unless we leave it out of `nav:`" — nav curates the website, the corpus queries the tree.  `docs/admin-guide.md` is in the Operator Guide's shelf and the Security Guide's today, and it never moved directories to get there.

There is exactly one file the render excludes by name: [agent-contract.md](agent-contract.md), because an agent is *told* its instructions and does not look them up.

**The status field is the gate, so use it as one.**  A page that should not be quoted yet is `scaffold` if it is unfinished and `proposed` if it is finished but unruled — filing it in `docs/` hides it from nobody.  That cuts the other way too: marking a page `published` to tidy up the front matter puts it in front of students, and `docs/registrar-spec.md` reaching three corpora through `also_reaches: [builder]` was a front-matter decision, not a filing accident.  If we want the spec quoted only through `how-we-built-it/`, the fix is its metadata.

**Write `{{PLATFORM}}`, never the platform's name.**  Every institution names its own deployment — ours says aLLManac, another might say AI Classroom — and `PLATFORM_NAME` in `.env` fills the token on the site, in the guides' knowledge, in their prompts and in the eval cases.  Write it where a product name reads without an article: *"Teaching a course on {{PLATFORM}}"*, *"Your data in {{PLATFORM}}"*, and *"the {{PLATFORM}} half"* where the name is an adjective.  `docs/corpus.py` refuses to render if anything in `apex/`, the contract, or the guides' scope lines names the platform outright, so a slip fails the build here rather than reaching another institution's students.  The chat model's name is the same kind of choice: write `{{MODEL}}`, which `CHAT_MODEL` fills, wherever a page tells a reader what to pick or type.  Operator identifiers — `almanac/courses/…`, `almanac.invalid` — stay.  Everything a deployment can rename is in [customizing.md](customizing.md).  `docs/` is the operators' shelf and names the software it documents.

**Write the provisioner or the course service, never "registrar".**  Every campus has a Registrar's Office, and a reader, or a model, takes the word to mean it (ruled 2026-11-13; [agent-contract.md](agent-contract.md#the-borrowed-word-observed-2026-09-12) has the guide that sent an instructor there).  Our service is *the provisioner* to builders and operators and *the course service* to students and faculty.  The directory `registrar/`, its file paths and its `REGISTRAR_*` variables are identifiers and keep their name, in a code span.  `docs-corpus` fails on a bare "registrar" in `apex/` or in a tool's strings.

Curation is still the work.  The show-the-work pages are *written from* the spec rather than being the spec relocated, and that is what lets the boundary stay strict without hiding anything we meant to teach.

---

## Who is actually reading

The stated audience for most of `apex/` is students.  The audience we are most trying to reach is **faculty**, who carry duties students do not: they decide what goes into a course instance, who can see it, whether agent `actions` are on, and what happens to the class's work at term end.

Lecturing faculty about compliance does not land.  So most pages use the same technique:

> **Write the system's behavior and the student's rights.  The faculty duty falls out as the mirror.**

A page that tells a student "your instructor can see the conversations in this course, and here is what they are expected to do with them" teaches the professor their obligation while they are reading something addressed to someone else.  They are overhearing, not being corrected.

`your-data/for-instructors.md` is the exception and addresses faculty directly.  Get them in the door with the overheard pages; give them one page they can be pointed at.

Front matter carries both: `audience:` is who the page speaks to, `also_reaches:` is who we mean to teach.

---

## Front matter schema

Every reader-facing page opens with:

```yaml
---
title: Why is there a vault?
description: One sentence — used by mkdocs, the tag index, and the RAG chunker.
audience: student          # student | faculty | builder | operator
pillars: [classroom]       # apex/ only: classroom | portal | research
also_reaches: [faculty]    # the overhearing audience; omit if none
status: scaffold           # scaffold | draft | proposed | published
owner: piper
tags: [secrets-management, escrow, openbao, encryption-at-rest]
regimes: [ferpa]           # data pages only; omit elsewhere
tethered_to:               # claims this page makes about the running system
  - registrar/reconcile.py
  - docs/design-walls.md#the-classroom-posture-is-opt-in
---
```

`description` earns its keep twice: mkdocs uses it for meta tags and the corpus uses it as chunk context.  Write it as a sentence, not a keyword pile.

`tethered_to` is the machine-readable half of the drift rule.  It lists the files whose behavior this page describes, so a future check can flag pages whose sources moved.

**Build note:** the tag index uses mkdocs-material's `tags` plugin and the
`<!-- material/tags -->` listing directive in `apex/tags.md`. Custom keys
(`audience`, `regimes`, `tethered_to`) are inert metadata and need no plugin.

---

## The seven beats — show-the-work pages

A normal ADR is written for a maintainer who already shares your vocabulary.  These are written for a reader who does not, and who is being taught on purpose.

1. **The question a student would actually ask.**  The title.  "Why is there a vault?" — not "ADR-003: Secret Management Strategy."
2. **The obvious answer, taken seriously.**  Readers arrive holding it.  Skip it and they conclude we never considered it.  Steelman it.
3. **What broke.**  Named error, real symptom, real date where we have one.  Scar tissue goes here.
4. **What we did, and the bill.**  Every decision costs something.  Showing the cost is what separates a teaching document from a brochure.
5. **What is still wrong with it.**  The open edge, stated plainly.
6. **How this looks on other stacks.**  The same decision on Azure, AWS, and Kubernetes.  This is the beat that transfers — most readers will never run our stack, and the shape of the problem outlives our particular answer.
7. **Try it yourself.**  Something the reader can run on the platform they are already signed into.  This beat is what makes the page coursework rather than a blog post.

Beat 6 is why the pages carry backend tags (`azure`, `aws`, `kubernetes`).  A reader who arrives from a k8s background should be able to pull every page that discusses the k8s equivalent.

---

## The two rules

**1.  Beat 5 is tethered.**  "What is still wrong with it" is a claim about the running system, which makes it drift-shaped.  It inherits the walls rule, pointed the other way:

> **When the plumbing closes an open edge, the teaching page changes in the same commit.**

A "what is still wrong" section describing a problem fixed six weeks ago teaches a falsehood with total confidence, and it does it in the help agent's voice as well as on the web.

**2.  Name the gaps.**  Data-protection pages state what we do *not* have.  A page implying scheduled offsite backups we do not run is a liability rather than documentation.  The gaps are also the better curriculum: a reader who sees "we have no per-student deletion path, here is why FERPA does not compel one, and here is why we might build it anyway" learns more than one reading a page that claims we are covered.

**3.  Write for no institution in particular.**  These docs ship with the platform, and another institution can run it.  The repo already works this way — `classroom` is a generic realm, not a customer — and `front-door.md` is deployment config precisely so a different deployment rewrites text rather than software.  The reader-facing pages inherit that.

So: **no institution's name, no institution's tier numbers, no institution's policy quoted as the authority.**  Say "your institution's register"; let the local operator fill it in.

*The posture the docs take:* **treat FERPA-protected coursework as high-risk data, and explain what that means.**  High risk is the conservative default and it is not a problem — it means doing the work deliberately.  The valuable part for the reader is never the label, it is the handling that attaches to it: encryption at rest and in transit, backups on a defined schedule with tested restores, access reviewed on a cadence, documented retention and disposal.  Write those, and a reader at any institution can map them onto whatever their own register says.

*The mechanism is portable; the entry is not.*  Risk classification is a **register** — a tier is an entry someone makes about a *system*, not a property the data has, and the entry is what carries the obligations.  That much is worth teaching everywhere.  What varies is scope and outcome: the same data type registers differently depending on what the system is for, so FERPA-protected data inside a research project and the same records inside an operational teaching platform are separate entries with separate arguments, and a given institution may land them a tier apart.  Teach the mechanism, name no outcome.

*Background, and the reason this rule exists* (operator-facing — it reaches the Operator Guide and no further, and it names no institution and no tier on purpose): an earlier draft imported one institution's specifics, including a live and unfinished registration conversation.  Publishing a predicted tier gives faculty something to plan against that the register may contradict, and it front-runs a determination that belongs to a compliance officer rather than a docs page.

A consequence for the plumbing side: **whatever tier a given deployment registers at hands its operator a requirements list.**  Backup cadence, encryption posture, and access review stop being good practice and become the entry's terms.  Several items on the gap lists in `your-data/` are likely to arrive as obligations rather than improvements.

---

## Controlled vocabulary

Tags are an index, so they only work if the same idea always gets the same word.  Add new tags here first, then use them.  Reader-facing tag index lives at `apex/tags.md`.

**Regimes and legal frameworks** `ferpa` · `gdpr` · `ccpa` · `hipaa` · `pci-dss` · `fisma` · `nist-800-53` · `nist-800-171` · `nist-ai-rmf` · `cui` · `state-privacy-law` · `ppra` · `coppa` · `data-processing-agreement`

**Data concepts** `data-classification` · `high-risk-data` · `education-record` · `eligible-student` · `school-official-exception` · `directory-information` · `pii` · `data-inventory` · `data-residency` · `data-minimization` · `consent` · `transparency-notice` · `automated-decision-making` · `privacy-impact-assessment`

**Controls** `access-control` · `rbac` · `sso` · `oidc` · `identity-broker` · `least-privilege` · `secrets-management` · `escrow` · `key-rotation` · `encryption-at-rest` · `encryption-in-transit` · `audit-logging` · `egress-control` · `allowlist`

**Lifecycle** `backup` · `restore` · `retention` · `archival` · `secure-deletion` · `disaster-recovery` · `rpo-rto` · `course-rollover` · `deployment` · `supply-chain`

**Architecture** `tenancy` · `isolation` · `multi-tenant` · `gateway` · `chokepoint` · `attribution` · `metering` · `rendered-config` · `doc-drift`

**Usage and cost** `context-window` · `token-economy` · `cost-intuition` — the Usage Guide cross-cut, alongside `metering` and `attribution` from Architecture.  Three or more of those five pull a page into that guide regardless of who it addresses, on the same principle as the Controls group and the Security Guide.

**Code and harnesses** `api-key` · `openai-compatible` · `harness` · `agentic-coding` · `tool-calling` — the Coder Guide cross-cut.  **Two** or more pull a page into that guide regardless of audience — one fewer than the other cross-cuts, because none of the five new ones is a tag a page carries in passing.  The cross-cut also borrows `key-rotation` from Controls, because using a key and replacing one are the same page; `secrets-management` stays out, because a page about custody is a security page first and reaches the Coder Guide only if it is also about using a key.

**Building agents** `agent-design` · `knowledge-files` — the Agent Design Guide cross-cut (2026-11-09).  **One** is enough to pull a page into that guide.  Both tags are narrow, so tag a page only when it teaches some part of building an agent: its instructions, its knowledge files, or what to keep out of them.  A page that mentions agents in passing doesn't get either one.

**Engineering practice** `version-control` · `automated-testing` · `ci-cd` — what has to be under an agent before the agent, and in the build track how this platform is run.  Not a cross-cut; `deployment` stays in Lifecycle.

**Stack and backends** `openbao` · `keycloak` · `litellm` · `librechat` · `mongodb` · `caddy` · `docker-compose` · `kubernetes` · `azure` · `aws` · `globus` · `vllm`

**Computing beyond the platform** `research-computing` · `allocation` · `national-cyberinfrastructure` · `national-lab` · `testbed` · `bare-metal` · `high-throughput-computing` · `hands-on-training` — the outside-resources library in `apex/free-computing/`: free programs run by others that a guide points people to.  Not a cross-cut.  These pages state facts about services we don't run, so each carries `checked:` with the date its facts were last read on the service's own site, and no `tethered_to:`.

**Teaching and learning** `assessment-design` · `academic-integrity` · `syllabus-policy` · `detection` · `disclosure` · `ai-literacy` · `critical-evaluation` · `hallucination` · `equity` · `accountability` · `source-verification`

`accountability` is the section's spine — *a model cannot accept blame, only a person can*.  Tag anything that turns on who answers for an output, including the build-track pages where it is a design principle rather than a course policy.

**Duty** `faculty-duty` · `operator-duty` · `student-right`

The `faculty-duty` tag is important.  It is how a professor pulls everything they are responsible for out of pages written for their students.

---

## Voice

Straightforward and explanatory, never clever (@xram, 2026-11-08).  Double spaces after periods, and a concrete opening instead of a thesis statement.  Technical terms are fine when they are the right word; jargon used as a gate is not.

**No em dashes** in `apex/` or in the guide prompts.  Readers took them as the clearest sign of machine writing, and `just docs-corpus` now fails on one outside code.  Write two sentences, or use a comma, colon or parentheses.  Operator docs in `docs/` are not held to this yet.

Early readers' main complaint about these pages was that they sound machine-written.  The tells are habits, and most of them were ours.  Counted across `apex/` on 2026-10-02, before the first cleanup:

| Tell | Count | Instead |
|---|---|---|
| A reason bolted on — "X, because Y", "which is why", "that is why" | 161 | Keep a reason the reader needs, as its own sentence.  Cut the rest. |
| Defining by contrast — "rather than", a sentence ending ", not X.", "not a X — a Y" | 168 | State the thing.  Keep a contrast only when readers really do confuse the two. |
| Vouching words — actually, genuinely, deliberately, on purpose, plainly, quietly | 144 | Delete them.  The sentence either holds up without them or needs a fact. |
| Throat-clearing — "worth knowing", "worth being clear", "the short version" | 84 | Start with the thing that was worth knowing. |
| Physical metaphors for software — doors, carries, reaches, holds, lands, posture | 216 | Say what the software does.  Name places by what the reader sees on screen. |
| Countdown openers — "Two things happen:", "One more:" | 29 | Write the two things. |
| Bold opening sentences | 168 paragraphs | Bold the one thing a skimmer must not miss — about one per section. |
| Aphorisms — "a backup nobody has restored from is a rumor" | — | One per page at most.  It should still say something specific. |
| The page describing itself — "this page", "an earlier draft of this page" | — | Talk about the subject, not about the page. |

**Banned outright** — `just docs-corpus` fails on these in `apex/` and in the guide prompts (the preamble, the front desk, and each guide's scope line), the same way it fails on a hard-coded platform name: *load-bearing*, *honest*/*honestly* (announcing candor makes readers doubt it), *door*/*doors*, *worth knowing*/*worth noting*/*worth saying*/*worth being clear*, *the short version*.

**Naming the two places.**  Readers see two kinds of chat, and each is titled on screen: the platform's own (titled {{PLATFORM}}, where the guides live) and a course's (titled with the course name).  Write "the {{PLATFORM}} chat" and "your course's chat".  Better still, name who to ask — "ask the **Coder Guide** for your key" says where and who in one go.

**The guides hear this too.**  A model writes in the register of its prompt, so a habit in the preamble comes back out of seven agents in front of students.  The preamble's VOICE section names the soft tells as a list the guides keep out of their own replies — written without the banned words, so the guard can hold the prompt to the same rule as the pages.

Also avoid:

- Ending a section by restating what the section just said.

Land sections on something concrete — an example, a number, a consequence.

## The "In plain terms" callout

Every reader-facing page opens with one, directly under its H1 (@xram, 2026-12-11: "a busy faculty member wants to know what's on the page first before they spend time reading").

```
!!! abstract "In plain terms"
    One paragraph, on one line, about 50 to 90 words.
```

- **The answer first**, then the one or two things the reader must do or must not miss, and who the page is for if that isn't obvious.  It is a lede, not a table of contents.
- **About the subject, never about the page.**  No "this page", "below" or "read on".  The callout is a chunk of its own in the guides' search, so it has to stand alone.
- **Only what the page says.**  When the page changes, the callout changes in the same commit.  A callout that contradicts its own page is the worst drift we can ship, because it is the part everyone reads.
- Same voice rules as the page, and no bold inside it.  Keep a page's other admonitions and markers (`<!-- until-adopted -->`) below it.

The label is "In plain terms", not "TL;DR", which readers took as condescending on a sister site's pass.  `apex/tags.md` is a generated index and has none.

## In more depth

The other end of the page (@xram, 2026-12-11: "I want to make people feel a little less overwhelmed (even though the content is SO good!)").  What most readers can skip folds shut at the foot of the page, under one last heading:

```
## In more depth

??? info "Sizing the course pool, and each key's fuse"
    The paragraph, moved here whole, indented four spaces.

    A second paragraph in the same fold, blank line between.
```

**What stays open** is what the reader acts on or would be hurt by missing: the steps, the rule that applies to them, the default and how to change it, and every caveat that goes with an open claim.  A reader who stops at the last open section should have done the task right.

**What folds** is what a reader reaches for once they're curious or stuck:

- the mechanism behind a behavior (why the fuse counts dollars, how the chunker splits);
- edge cases and the rare path (a section of 300, a student with two addresses);
- tool names, settings and numbers a guide uses but a reader never types;
- history, comparisons, upstream issue numbers, and "how this looks on other stacks";
- long tables and worked examples that back up a claim already made above.

The rules:

- **Move, don't rewrite.**  A fold holds the original paragraphs.  Where a move leaves an open paragraph pointing at something that's gone, fix the pointer ("under [In more depth](#in-more-depth)"), not the claim.
- **A fold's title says what's inside**, as a noun phrase or a question a reader would ask, never "Details" or "More".
- **Nothing but folds** under `## In more depth`, and it is the last section.  No `???+` (open by default): if it should be open, it belongs above.
- **Mind the links.**  A heading moved into a fold loses its anchor, and `mkdocs build --strict` fails on any link to it (`validation: anchors`).  Point the link at `#in-more-depth` or keep the content open.
- **The terms and the privacy notice never fold.**  A term folded shut reads as one hidden on purpose.
- **The guides still read everything.**  A fold is markup; the chunker sees the indented paragraphs like any others, so the chunker rules above still apply inside one.
- **A show-the-work page keeps its beats open**, except beat 6 ("how this looks on other stacks"), which folds, along with long evidence under any beat.

`just docs-corpus` fails on a fold outside `## In more depth`, loose text under it, a section after it, an open-by-default fold, or any fold on the terms or the privacy notice.

## Writing for the chunker

The guides don't read pages whole.  `rag_api` cuts every page into 1,500-character chunks with 100 characters of overlap, splitting on blank lines first, then newlines, then spaces.  A `file_search` call returns the 10 best chunks across all of a guide's files, and each chunk arrives alone (`docs/agent-contract.md`, "The correction nobody could cite").  So a paragraph is the unit a guide quotes from, and it has to stand on its own:

- **Name the subject.**  A paragraph that opens with "This", "It" or "These" pointing back at the last paragraph means nothing in a chunk by itself.  One noun fixes it.
- **Stay under about 1,200 characters per paragraph.**  Pages are one line per paragraph, so a longer one is split mid-sentence, at a space.
- **Keep a caveat with its claim.**  A limit or correction in a later paragraph is a different chunk, and the guide may never see it.
- **No "as above" or "see below".**  Link the heading, or say the thing again briefly.
- **Lists and tables say what they're about.**  A table split across chunks loses its header row, so keep tables short and let the first column name the subject.

These rules change where words sit, not how many there are.

## Maps: a picture drawn from a data file

A page can carry an animated picture of how something works.  The page says `<!-- map: one-message -->` on a line of its own, and the build puts a figure there, drawn by `docs/maps.py` from `docs/maps/one-message.yaml`.  The picture is SVG and CSS made at build time.  No script runs in the reader's browser and nothing is loaded from outside, which the privacy notice promises.

**There are two layouts, and they are fixed.**  `line` is one thing travelling along a row of stops and coming back, such as a message.  `fan` is one request reaching a stop that makes several things, each appearing as it is made, such as a new course.  A data file supplies the words and nothing else.  Positions, spacing and timing are the layout's, which is why every picture lines up and they look like one family.  A third layout is a change to `docs/maps.py`, not to a data file.

**A filled stop keeps a record and a hollow one passes things along.**  The yellow is only ever the thing in transit.  Plain names are large and the software's name is small beside them.  Keep a picture to about seven things; past that, it is two pictures.

**A guide cannot see a picture.**  Each data file has a `describe:` paragraph, and the corpus gets that paragraph where the marker was.  Write it as a paragraph that stands alone, and write the page's own text so it is complete without the picture.

**A map wants the page's full width.**  Give the page `hide: [toc]` in its front matter.

**Every map is drawn twice from the same data file.**  A screen at least 760 pixels wide gets the wide drawing.  A narrower one gets a tall drawing, where the line runs down the page and each stop's words sit beside it.  The data file breaks its lines for the wide drawing; the tall one joins them and breaks them again, so a line break in a data file never carries meaning.  A new layout needs both drawings.

**The dark colours are there for a deployment that turns on a dark palette.**  The site as shipped has none.  Both drawings were checked against Material's `slate` scheme on 2026-11-12.

