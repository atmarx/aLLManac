# The platform's open questions

The questions a campus faces in adopting the platform: what it must decide, who decides it, and where the platform team stands.  One card per question (`q-<category>-<slug>.md`), in the card shape Voice Sphere defines in its `_entry-schema.yaml`; `taxonomy.yaml` holds the categories, the desks (the offices any campus has, by role) and the lifecycle lens (a course's term).

The cards are the source.  A deployment shows them as a board by mounting this directory from its own sphere overlay at a pinned commit:

```yaml
corpus:
  name: almanac
  mount: {repo: ../almanac.git, ref: <40-hex commit>}
  cards: questions
```

Write them like `apex/`: no institution's name, no em dashes, and a card changes in the same commit as the page or the ruling it reports.  `revisions.json` is the builder's ledger of each card's wording (`slug@vN`); an unpinned build (`build_sphere.py --worktree almanac=<this checkout>`) advances it, so commit it with the card.  This directory sits outside `docs/` on purpose, so `just docs-corpus` doesn't route the cards into a guide.
