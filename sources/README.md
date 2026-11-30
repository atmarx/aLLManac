# The sources service

Scholarly records for a course, from named sources only.  A course's agent searches the services its instructor chose (its *shelves*) and gets back records: title, authors, year, venue, DOI or other ID, a link, whether it's peer reviewed or retracted when the source says, open access and its license, citation count, and the abstract as quoted text.  Records, never pages.  There is no open web search here, and nothing in it acts: every tool only reads.

It came from xram's steer of 2026-11-28 for classes: "search tools that go to trusted locations and pull from richly annotated data sources".

## The tools

| Tool | What it does |
|---|---|
| `search_sources(intent, query, shelves?, limit?)` | Searches the course's shelves, or the ones named, `limit` records each (at most 10) |
| `look_up_work(intent, identifier)` | One work by DOI, PubMed ID, PMC ID, ERIC ID, OpenAlex ID, arXiv ID or `wikipedia:` title: to check a citation exists and whether it's retracted |
| `list_shelves(intent)` | What this course can search |

`intent` comes first in each, so the chat labels the call with it.  The descriptions and the refusals (`DESCRIPTIONS` and `SAY` in `server.py`) are stubs for the pedagogy lead to rewrite.

## The shelves

| Shelf | Source | Host | Searching costs | Flags it asserts |
|---|---|---|---|---|
| `crossref` | Crossref | `api.crossref.org` | nothing | retracted (yes only), preprint |
| `europepmc` | Europe PMC | `www.ebi.ac.uk` | nothing | retracted (yes only), open access, preprint |
| `eric` | ERIC | `api.ies.ed.gov` | nothing | peer reviewed (yes or no) |
| `wikipedia` | Wikipedia (English) | `en.wikipedia.org` | nothing | not peer reviewed; CC BY-SA |
| `openalex` | OpenAlex | `api.openalex.org` | $0.001 a search; lookups free | retracted (yes or no), open access, preprint |
| `arxiv` | arXiv (preprints) | `export.arxiv.org` | nothing, but one request at a time (below) | every record a preprint, not peer reviewed; free to read |

`peer_reviewed` and `retracted` are three-valued: yes, no, or the source doesn't say.  Unknown never reads as no.  A retraction flag folded in from another source's lookup names that source on the record line (`not retracted (OpenAlex) · from Crossref`), so a source is never credited with a flag it doesn't give.

**A search's text stays under 24,000 characters** (`SOURCES_RESULT_CHARS`).  LibreChat cuts a longer tool result out of its middle (below), so the service makes it fit first.  Records come shelf by shelf in turn (each shelf's best, then each one's second), abstracts are shortened to 600 characters, then cut further or left out, and only then are the last records dropped.  The text says which of those happened, and `look_up_work` always gives the whole abstract.

**OpenAlex is searched only when it's named,** because each search spends a shared daily budget (keyless: $0.10 a day, about 100 searches).  A course with `openalex` on its shelves still gets its free lookups: every record with a DOI from another source is looked up there, which adds the retraction and open-access flags Crossref doesn't assert.  A spent budget comes back as a sentence the model can pass on, and the other shelves still answer.

**arXiv takes one request every three seconds, on one connection,** from everything a box runs ([its API terms](https://info.arxiv.org/help/api/tou.html)).  The service keeps one queue for it (`Gate` in `connectors.py`): every arXiv request holds the queue for its whole length, and the next waits three seconds after it.  A request that can't get its turn within six seconds is dropped, and the reader gets the "busy" sentence while the other shelves answer, so one class's search never waits long on another's.  Answers are cached ten minutes, so the same search asked twice costs arXiv one request.  The feed is Atom, not JSON: a body that declares a DTD or an entity, or runs over 2 MB, is refused before the parser sees it, and every field goes through the same `clean()` and caps as the other sources.  Every arXiv record is a preprint and not peer reviewed, even when a journal version exists; the venue names that version, and where the authors gave its DOI, the free OpenAlex lookup adds that version's retraction flag.  A withdrawal shows only in the authors' free-text comment, so it isn't a flag.

## Who's asking, and what they may search

A course's chat proves itself the way it does to usage-mcp and the course service (decision 32): `X-Course` plus that course's own token, derived from `COURSE_MCP_SECRET` for `sources|<slug>`.  A chat that isn't a course can have one door (below); without it, only courses search.

Which shelves a course has comes from `shelves.yaml`, which the provisioner renders from the course record's `sources:` list on every fleet render.  The service reads nothing else for it, so a shelf can't be granted from the chat or by the model, and an archived course is refused.

```yaml
# registrar/courses.yaml
courses:
  bio101-2027spring:
    sources: [crossref, europepmc, wikipedia, openalex]
```

Then `just render`.  The course's `librechat.yaml` gets a `{prefix}-sources` server and its chat joins the `sources` network.  Staff attach the server to an agent, as with the other two.  A course without `sources:` gets none of this.

## The door: a chat that isn't a course

One chat that isn't a course, such as the testbench, can search too.  It sends no `X-Course`, its bearer is `SOURCES_DOOR_TOKEN`, and it searches only `SOURCES_DOOR_SHELVES` (comma-separated), both in the box's `.env`.  Empty, or a token under 32 characters, and there's no door: a call without `X-Course` is refused, as before.  A course's token never opens the door, and the door's token never opens a course.  `/health` says whether the door is open and with which shelves, never the token.

The chat that holds it declares the server with the token and the person, and joins the `sources` network:

```yaml
mcpServers:
  sources:
    type: streamable-http
    url: http://sources:8080/mcp
    headers:
      Authorization: "Bearer ${SOURCES_DOOR_TOKEN}"
      X-User-Email: "{{LIBRECHAT_USER_EMAIL}}"
```

Everything else is the same as a course's: the person rides `X-User-Email`, nothing that leaves names them, and no search is logged.

## Keys: whose, and for what

Each connector declares one of two kinds (`auth` in `connectors.py`), and `key_for(source, email)` in `server.py` is the only place a key is chosen:

- **budget**: an open source, where a key only buys more calls.  The box's shared key (`SOURCES_KEY_<SHELF>` in `.env`; empty is keyless).  A person's own key will go in its place once there's a home for one; where that is (the escrow, or elsewhere) isn't decided, so `customUserVars` isn't wired.
- **identity**: an access-controlled source, where a key says who is asking.  The person's own credential only.  The box's key is never used for one, so no service account sees everything.  None of today's connectors is one.

## Egress: two walls

1. **Each connector reaches one fixed host,** over HTTPS.  `Fetch` refuses any other host, including a redirect to one; a redirect on the same host is followed, at most three times.
2. **The container has no route out.**  It's on the internal `sources` network only.  Its one way out is `sources-egress` (`egress.py`, same image), a CONNECT proxy that tunnels to port 443 of exactly the connectors' hosts, resolves the name itself, and refuses an address that isn't public.  It logs host and bytes per tunnel, never a path or a query.  A test checks its `EGRESS_ALLOW` in `compose.yml` equals the connectors' hosts.

Adding a connector means its class, its host in `EGRESS_ALLOW`, its name in `KNOWN_SOURCES` (`registrar/planes/config.py`), and recorded fixtures.

## What isn't walled

- **An abstract is a stranger's text.**  It's cleaned of markup, capped at 1,500 characters and named as the source's own words, but the model still reads it.  So a room with these tools gets no tool that acts.  The service can't see what else an agent holds; that rule is the agent's builder's to keep.
- **A search string leaves the box** for the named services, from the box's address, with no name attached.  A test checks it (counsel's verifier, 2026-11-28): no request carries the person's email in a URL, a parameter or a header, and no logger at any level writes the search string or the person.  httpx would log every request URL at INFO, so the server turns it down to warnings.  The User-Agent carries the box's contact (`SOURCES_CONTACT`), which names whoever runs the box, never the person asking.

## Running it

```bash
# .env: add `sources` to COMPOSE_PROFILES; SOURCES_CONTACT and SOURCES_KEY_OPENALEX are optional
just up
just sources-check      # each source answers, and the wall holds
```

`/health` lists each connector: on or off, its kind, whether a box key is present (never the key), its last good call and its last error.

Tests run on recorded answers (`tests/fixtures/`), so they never reach the network:

    python -m pytest sources/tests
