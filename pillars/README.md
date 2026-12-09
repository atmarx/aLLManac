# Pillars: one switch for the words a box says

A box is one pillar: `classroom`, `portal` or `research`.  What that means for who uses it, what greets them and what each box sets is [docs/pillars.md](../docs/pillars.md).  This folder is the switch's mechanics.

**The setting.**  `PILLAR` in `.env`.  Unset is `classroom`.  `DOCS_PILLAR`, its older name, still works on a box that sets only it; set both to different pillars and every `just` recipe stops with an error.  `just` exports the one value as both names, so the help site, the guides' corpora and compose all read the same pillar.

**What reads it:**

| What a person sees | Where the words are | How it picks |
|---|---|---|
| The edge's page for an address that matches nothing | `caddy/nocourse/<pillar>.html` | The edge's `PILLAR` (compose.yml), in the Caddyfile's `:443` block |
| The upgrade page's rotating lines | `caddy/upgrade/lines/<pillar>.txt` | The upgrade page's template inlines the pillar's file |
| The gateway's decline: who it names when the box sets no `COUNSELING_CONTACT`, and its last sentence | `pillars/<pillar>.words` (`DECLINE_CONTACT_DEFAULT`, `DECLINE_CLOSING`) | `just` passes the file to compose as an env file |
| The sign-in page's heading | `PLATFORM_NAME` | `just realm-lock`, on every deploy, gives a realm with no display name the platform's name.  A heading a box or its branding set stays |
| The help site and the guides' pages | `apex/`, each page's `pillars:` | `docs/pillars.py` |

**The words files.**  `pillars/<pillar>.words` is a compose env file for sentences a service says, the ones too short to be a page.  `just` gives it to compose first, ahead of `channels/<channel>.env` and `.env`, so a box can still override any one sentence in its own `.env`.  They're named `.words`, not `.env`, because they hold no secret and the agents' guard won't print a `.env`.  Every pillar's file sets the same keys and none is empty, and `scripts/tests/test_pillars.py` holds that.  A compose run without `just` gets the classroom's sentences from the fallbacks in `compose.yml`.

**Adding a sentence:** add the key to all three files, then read it in `compose.yml` with the classroom's words as its fallback (`${KEY:-…}`).  A service that talks to people and is in this repository reads `PILLAR` itself, from the environment compose gives it.

**Adding a page or a line list:** one file per pillar, beside the classroom's.  A missing one is a 404 body or a failed template on that pillar's boxes, so the test checks all three exist.  `just docs-corpus` holds every pillar's lines and pages to the banned-word and brand rules, not only this box's.

**The words are the pedagogy lane's.**  On 2026-12-09 the portal's and research's pages and line lists started as copies of the classroom's, and their decline sentences as interim words from the plumbing lane.  They're rewritten there.
