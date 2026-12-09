---
title: Help layers — one tree, three pillars, an institution's own pages
description: How each deployed pillar (classroom, portal, research) gets its own help site and guide corpus from one tree, and how an institution replaces a page without cloning the rest.
audience: operator
also_reaches: [builder]
status: draft
owner: piper
tags: [rendered-config, deployment, doc-drift, transparency-notice]
tethered_to:
  - docs/audience-projection.md
  - docs/customizing.md
  - docs/corpus.py
  - mkdocs.yml
  - justfile
---

# Help layers — one tree, three pillars, an institution's own pages

**Status: proposed, 2026-11-13.  Step 1 is built (2026-11-14).  Step 2 is built (2026-11-19), and the first four shared pages are written.  Step 3 is built on the platform's side (2026-11-19): the three institution layers, the stale-override warning, counsel's name on a replaced notice or terms, and the build record.  A dated sitemap and CI building all three pillars are owed.**  xram asked for it on 2026-11-13: each pillar gets help pages that are true on its own boxes, an institution can replace a page (its own terms and privacy notice above all) without cloning the docs, and each pillar can wear its own branding.  His words for the result: *"same content, emitted deterministically 3 ways."*

This is the second axis of [audience-projection.md](audience-projection.md).  That page made a guide a query over front matter rather than a directory, so that no sentence has two copies to drift.  The same argument holds here.  Three copies of the help tree, one per pillar, is the drift that page was written to prevent.

---

## Why now

A portal box builds the classroom's help site, because there was no way to build anything else.  It serves only two pages of its own: `just policy-render` writes the portal's privacy notice and terms into `site/caddy/policy/`, and the box's edge serves those at `/help/privacy/` and `/help/terms/` and answers 404 for every other `/help/` path, `/help/` itself included (@geordi measured it on 2026-11-14).

So no staff member reads the classroom's pages there today, and only a hand-written edge rule stops one.  Among the pages built on that box, `your-data/how-long-we-keep-it` says there is "no expiry for ordinary conversations" and that a deleted conversation stays in backups for about six months.  The portal's notice says every conversation is deleted eight hours after it starts and that no backup of the portal runs yet.  The day the portal gets a help page of its own and that edge rule comes off, the two would be one link apart.

## The rule

**A page is a path, and the last layer to define it wins.**  The layers, first to last:

| # | Layer | Where | Tracked in | What goes here |
|---|---|---|---|---|
| 1 | Base | `apex/`, filtered by each page's `pillars:` | this repo | Pages that teach an idea, true on every pillar, and today's classroom pages |
| 2 | Pillar | `help/<pillar>.yaml` and `help/<pillar>/` | this repo | The pillar's own pages, generic, with slots.  The portal's notice and terms |
| 3 | Institution | `help/` (and an optional `help.yaml`) in the institution's identity repo | the identity repo, pinned by tag | Pages the institution wants the same on all three pillars: who to call, its acceptable-use rules |
| 4 | Institution, this pillar | `help/` and `help.yaml` in the pillar's overlay repo, cloned at `site/branding` | the overlay repo | The institution's own terms and privacy notice for this pillar |
| 5 | This box | `site/help/` and an optional `site/help.yaml` | nothing; it is `site/` | Rare.  Something true of one box only |

Layers 3 and 4 already exist as repositories.  A pillar's overlay (its login theme, chat logo and footer) is cloned at `site/branding` and pins the institution's identity repo as a submodule at a tag.  So the institution's shared pages live in the identity repo, and each pillar's pages live in that pillar's overlay.  A pillar with branding of its own is a pillar with an overlay of its own.  Nothing new is asked of an institution except a `help/` directory in repos it already keeps, and one line in the overlay's `help.yaml` saying which directory inside it is the identity repo (`identity: <directory>`).  The platform never guesses at a submodule.

**What sorts a page into layer 1 or layer 2.**  A page that states a fact about what the box does belongs to one pillar: what is kept and for how long, who can see what, backups, keys, budgets, how you get in.  A page that teaches an idea is shared: what a token is, what context is, verifying sources, supervising an agent, how it was built.  "Your data" is the clearest case.  It has the same title and opposite answers on the classroom and the portal, so it is two pages, never one page with conditionals.

**Writing a shared page.**  A page that names more than one pillar has no course, no instructor, no syllabus and no guide to send its reader to, because some of its readers have none of them.  It says "the chat" and "the people who run it", and "an assistant" where the classroom's pages say an agent or a guide.  Its "try it yourself" is something a reader can do wherever they are signed in.  It links only to pages every one of its pillars builds, and the strict build holds it to that.  When a page teaches an idea and also tells one pillar's readers what to do about it, it is two pages: `checking-sources.md` has the checks for whoever is checking, and the classroom's `teaching-with-ai/verifying-sources.md` is how to assign and grade them.  *First four, 2026-11-19:* `understanding-your-usage/tokens.md`, `context-is-the-conversation.md` and `what-actually-costs.md`, and `checking-sources.md`, tagged for the classroom and research.  The portal builds with them too (tried with `portal` added to each and four lines in the manifest's menu), and what its site carries is its designer's call and its counsel's read, so the tag waits for both.

**The pillar's legal pages are written for it.**  xram ruled on 2026-11-11 that each pillar gets its own terms and privacy notice, aimed at its own sign-in and addresses, rather than one set made to fit all three.  Layer 2 is where those live.

## What each layer may do

- **Replace a page**, by putting a page at the same path.
- **Add a page**, at a new path, with a nav entry in its manifest.
- **Hide a page**, by naming it under `hide:` in its manifest.  An institution that does not want the build story on its site drops it without deleting anything of ours.
- **Fill a slot.**  `{{PLATFORM}}`, `{{OPERATOR}}`, a portal page's `{{OFFICE_AFTER_SEND}}`: every layer's pages are filled from the same sources, and the build refuses, writing nothing, if any page keeps an empty or unfilled placeholder.  That was the retired `policy_render`'s rule, applied to every page.
- **Never patch inside a page.**  An overlay replaces a whole page or fills a slot.  It never matches a sentence of ours and rewrites it, because that breaks silently the first time we reword the line it matched.

A layer's manifest is `help.yaml` beside its `help/` (the pillar's own is `help/<pillar>.yaml`).  Every key is optional, and a key the build does not read stops it, so a misspelled `hide` cannot leave a page up in silence.

```yaml
identity: campus            # the overlay's manifest only: the identity repo's directory inside it
nav:                        # the whole menu.  The last layer to set one wins
  - index.md
add_nav:                    # added to the end of whatever menu is in force
  - Who to call: who-to-call.md
hide:                       # paths this box does not serve, site and guides alike
  - how-we-built-it/index.md
sections:                   # a page cut from a working page, as the portal's notice is
  terms.md: {page: legal/terms-working.md, section: The terms, title: Terms of use, read_by: "..."}
```

An institution's page needs a `title:` and a `description:`.  It is served because it is there, so it defaults to `status: published`; it reaches a guide only if it says who it is for (`audience:`, `also_reaches:`).  A page in the identity repo can keep to some pillars with `pillars:`.  The platform holds these pages to none of its own voice checks.  They are the institution's words.

A layer-2 manifest can point a path at the section of a working page rather than hold a copy.  The portal's `privacy.md` is the text between the two rules of [staff-portal-notice.md](staff-portal-notice.md), which is the page counsel reads and edits.  That is how the retired `policy_render` found it.

## Knowing when an override has gone stale

An override records the page it replaces and that page's content hash:

```yaml
overrides: privacy.md@3f2a9c1e
```

The hash is the first eight characters of the SHA-256 of the file underneath (of the cut text, for a page cut from a working page).  Nobody works it out by hand: a replacement with no `overrides:` gets a warning that prints the line to add.

When the page underneath changes, the build names both files: this override replaces a page that has changed since it was written.  It warns and does not fail.  The institution's counsel decides whether our change matters to their text, and an unrelated deploy should not go red over it.  A missing `overrides:` on a page that does replace one is the same warning, so a quiet replacement can't go unnoticed.  The warnings go to the build's output and into the build record.  They are printed, not logged, because the site builds strict and a logged warning would fail it.

**The notice and the terms ask for one thing more.**  An institution's own `privacy.md` or `terms.md`, from layer 3, 4 or 5, names the counsel who read it in its front matter (`read_by:`), and the build refuses without it.  A hash says which text was replaced.  It does not say that anyone answerable read the replacement (counsel's condition, 2026-11-19).  The name goes into the build record and is not printed on the page.  The pillar's own notice and terms, in this repo, are the platform's generic drafts and carry no such line; each deployment's counsel verifies its copy.

## The same output every time

*Deterministically* means a given platform commit, pillar, overlay commit (with its pinned identity tag) and box `.env` produce the same site, byte for byte.

- **The resolver refuses ambiguity.**  Two files at the same path in the same layer is an error, not a coin toss on directory order.
- **mkdocs is given `SOURCE_DATE_EPOCH`** from the platform commit, so the sitemap's dates stop being the build's clock.
- **The build writes its own record**: every page it served, the layer and file it came from, and that file's hash, next to the site as `help-layers.json`.  Two boxes on the same pillar are the same site exactly when their records match.  It also lists what was hidden and by which manifest, what each replacement replaced, who read a replaced notice or terms, and every warning.  It holds no time and no host, so the same inputs write the same bytes.  It sits at the checkout's root, beside `site-dist/` and not inside it: it names an institution's counsel, and the edge serves nothing from there.
- **CI builds all three pillars on every push**, with no institution, from the example values.  A change that breaks the portal's site is caught on a push that was about the classroom.

## One resolver for the site and the guides

`just docs-build` and `just docs-corpus` both ask `docs/help_layers.py` what this box serves.  If they didn't, a box's guides would quote the generic terms while its site showed the institution's.  There is no staging tree: the site's hooks hand mkdocs the winning pages, and the corpus drops every tracked page a later layer replaced or hid (the working page a replaced notice was cut from included) and files an institution's page under the path it is served at.

The pillar is `PILLAR` in a box's `.env` (`classroom`, `portal`, `research`; `DOCS_PILLAR` is its older name and still works), defaulting to `classroom` so a box that never sets it builds what it builds today.  Each `apex/` page gets `pillars:` in its front matter, defaulting to `[classroom]`.  That is a new field in [pedagogy-authoring.md](pedagogy-authoring.md)'s front matter and needs adding there when this is built.

The audience values stay as they are.  On the classroom, `student` and `faculty` are the right words.  On the portal the people who use it are staff and faculty, and the people who run the room are an office; in research they are lab members and a PI.  Each pillar's manifest maps its own names onto the four roles, so its guides are named for its readers without the enum changing under every page in `apex/`.

## What it retires

- `site/caddy/policy/` and the snippet in the portal box's `site/` that serves it over `/help/privacy/` and `/help/terms/`.
- The separate HTML `policy_render` writes.  Its slot filling and refusal move into the resolver, and the policy pages become ordinary pages on the pillar's site, with its theme, search and nav.

## In what order

1. **The filter alone.**  `DOCS_PILLAR` and `pillars:`, with every current `apex/` page tagged.  The portal box stops building the classroom's facts.  No new layer is needed yet.  *Built 2026-11-14:* `docs/pillars.py` says which pages a pillar builds, and the site's hooks and `docs/corpus.py` both ask it.  Every `apex/` page says `pillars: [classroom]` for now.  A classroom build is byte for byte what it was before, site and corpora, and a portal or research build has no pages yet.  A name outside the three stops both builds.  The checks for hard-coded names, banned words and "registrar" still read every page, whatever its pillar.  A page that links to another pillar's page fails that pillar's build, since mkdocs builds strict and the link's target is missing, which is the failure wanted: a shared page must not send a reader to a fact that isn't theirs.
2. **The resolver and layer 2**, with the portal's notice and terms folded in.  `policy_render`'s separate route retires here.  *Built 2026-11-19:* `docs/help_layers.py` reads `help/<pillar>.yaml` and `help/<pillar>/`.  Every markdown file there is a page at its path, and the manifest's `sections:` cut a page from a working page's text between two rules, which is how the portal's privacy notice and terms arrive without a second copy.  The manifest's `nav:` is the pillar's whole menu.  On the box that builds the pillar, every page is filled from the box's agent slots (`site/agents.yaml`) and its `.env`, and the build refuses, writing nothing and naming every hole, while any placeholder is missing or empty.  The site's hooks add the pages; `docs/corpus.py` reads `help/` beside `apex/`, holds it to the same voice checks on every pillar's build, and lets a page reach only its own pillar's guides.  A classroom build is byte for byte what it was, site and corpora; only the corpus README now lists the portal's page under "Another pillar's".  Without a staging tree the resolver needed no change to `docs-build` or `docs-corpus`.  *Finished 2026-11-19:* the portal box's edge rule that served `site/caddy/policy/` at `/help/privacy/` and `/help/terms/`, and answered 404 for the rest of `/help/`, came off, and `just policy-render` and `scripts/policy_render.py` retired.  On the first portal box the help site now serves the home page, the notice and the terms signed out, and every classroom path there answers 404.
3. **Layers 3 to 5, the drift warning, the build record, and CI building all three pillars.**  *Built 2026-11-19, on the platform's side:* `docs/help_layers.py` resolves all five layers, and `scripts/tests/test_help_layers.py` holds it to the rules on this page.  A box with no overlay and no `site/help/` builds what it built before, plus the record.  *Owed, @geordi:* `SOURCE_DATE_EPOCH` from the platform commit in `docs-build`, and CI building the three pillars on every push.  The portal's build fills its pages from a slots file, and the repo tracks no example of one, so CI needs a `site.example/` slots file with example values before it can build the portal (the names are @esmerelda's).

## Who does what

| Part | Who |
|---|---|
| The resolver, the `pillars:` tags, this page | @piper |
| `docs-build`, the edge, CI, retiring the portal box's snippet | @geordi |
| `docs/corpus.py` reading the staging tree | @marco, with @piper |
| The portal's pages | @esmerelda's design, counsel's words (@nora) |
| An institution's `help/` in its identity and overlay repos | whoever runs that institution's branding |

## What is open

1. **Research has no pages of its own yet.**  Its site is the shared base: four idea pages, no facts, and no home page until research gets an `index.md` in a layer of its own.  It gets no classroom facts by default.
2. **Who reviews an institution's override.**  It is their counsel's text, published under their name.  The platform checks that it fills and builds, and that a replaced notice or terms names who read it, and nothing about what it says.
3. **Each pillar's names for the four roles.**  The manifest was to map `student`, `faculty`, `builder` and `operator` onto the pillar's own readers so its guides are named for them.  Not built: no pillar but the classroom has guides fed from these corpora yet.
