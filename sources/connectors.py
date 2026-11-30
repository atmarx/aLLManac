"""The connectors: one per source, each to one fixed host.

A connector builds requests only to its own `host`, over HTTPS, and `Fetch`
refuses anything else, including a redirect to another host.  The egress proxy
in front of this container allows the same hosts and nothing more
(`HOSTS` below is the list compose gives it; a test checks they agree).

Each connector declares how its key works (`auth`):
- "budget": an open source, where a key only buys more calls.  The box's shared
  key by default; a person's own key in its place once there's somewhere to
  keep one (`key_for` in server.py).
- "identity": an access-controlled source, where a key says who is asking.  The
  person's own credential only, never a key that sees everything.  None of the
  connectors here is one yet.

Which flags each source asserts, so a reader knows what None means:
- OpenAlex: retracted (yes/no), open access (yes/no), preprint (not reviewed).
- Crossref: retracted (yes only, from its retraction notices), preprint.
- Europe PMC: retracted (yes only), open access (yes/no), preprint.
- ERIC: peer reviewed (yes/no).
- Wikipedia: not peer reviewed; open access under CC BY-SA.
- arXiv: every record a preprint, not peer reviewed, free to read.  Where the
  authors gave the journal version's DOI, the free OpenAlex lookup adds that
  version's retraction flag.  A withdrawal is only free text, so it isn't one.
"""

import asyncio
import contextlib
import copy
import re
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict
from urllib.parse import quote, urlsplit

import httpx

from records import OutOfShape, doi as as_doi, record


class SourceError(Exception):
    """A source that couldn't answer.  `kind` picks the sentence the reader
    gets: "spent" (the shared daily budget is used up), "busy" (rate limited),
    "down" (unreachable, erroring, or answering out of shape)."""

    def __init__(self, source, kind, detail=""):
        super().__init__(f"{source}: {kind} {detail}".strip())
        self.source, self.kind, self.detail = source, kind, detail


class Fetch:
    """The one way out.  GET only, to the connector's own host, JSON back (or
    what the connector's `decode` makes of the body).  A redirect is followed
    (at most three) only if it stays on that host.  A connector with a `turn`
    (arXiv) waits for it first and holds it for the whole request."""

    def __init__(self, client: httpx.AsyncClient, user_agent: str):
        self.client = client
        self.ua = user_agent
        self.last_ok: dict[str, float] = {}
        self.last_error: dict[str, str] = {}

    async def get(self, conn, path, params=None):
        async with conn.turn():
            return await self._get(conn, path, params)

    async def _get(self, conn, path, params):
        url = f"https://{conn.host}{path}"
        for _ in range(4):
            if urlsplit(url).hostname != conn.host or not url.startswith("https://"):
                self.last_error[conn.name] = "redirect-off-host"
                raise SourceError(conn.label, "down", "a redirect left the source's host")
            try:
                r = await self.client.get(url, params=params, headers={
                    "User-Agent": self.ua, "Accept": conn.accept})
            except httpx.HTTPError as e:
                self.last_error[conn.name] = type(e).__name__
                raise SourceError(conn.label, "down", type(e).__name__) from None
            if r.is_redirect and "location" in r.headers:
                url, params = str(r.url.join(r.headers["location"])), None
                continue
            break
        else:
            self.last_error[conn.name] = "redirects"
            raise SourceError(conn.label, "down", "too many redirects")
        if r.status_code == 404:
            self.last_ok[conn.name] = time.time()
            return None
        if r.status_code == 429 or r.status_code in conn.busy_codes:
            spent = r.status_code == 429 and conn.spent(r)
            self.last_error[conn.name] = "spent" if spent else "busy"
            raise SourceError(conn.label, "spent" if spent else "busy")
        if r.status_code != 200:
            self.last_error[conn.name] = f"http-{r.status_code}"
            raise SourceError(conn.label, "down", f"HTTP {r.status_code}")
        try:
            data = conn.decode(r)
        except (ValueError, ET.ParseError):
            self.last_error[conn.name] = "not-" + conn.shape
            raise SourceError(conn.label, "down", "not " + conn.shape) from None
        self.last_ok[conn.name] = time.time()
        self.last_error.pop(conn.name, None)
        return data


def _keep(build):
    """Records that fit; one out of shape is dropped, not the whole answer."""
    out = []
    for b in build:
        try:
            out.append(b())
        except (OutOfShape, KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
    return out


class Connector:
    name = ""          # the shelf name in courses.yaml
    label = ""         # what a reader sees
    host = ""
    auth = "budget"
    search_costs = False   # True: searching spends the shared budget
    accept = "application/json"
    shape = "json"         # what a body that won't decode wasn't, for /health
    busy_codes = ()        # statuses besides 429 that mean "slow down"

    def spent(self, response) -> bool:
        return False

    def decode(self, response):
        return response.json()

    def turn(self):
        """Held for the length of each request.  Most sources need none."""
        return contextlib.nullcontext()

    async def search(self, fetch, query, limit, key=None):
        raise NotImplementedError

    async def look_up(self, fetch, ident, key=None):
        """ident is (scheme, value): ("doi", "10.…"), ("pmid", "…"), …  None
        when this source doesn't take that scheme or has no such record."""
        return None


# ---------------------------------------------------------------- OpenAlex
class OpenAlex(Connector):
    name, label, host = "openalex", "OpenAlex", "api.openalex.org"
    search_costs = True   # $0.001 a search; a lookup by DOI or ID is free
    KINDS = {"article": "article", "review": "article", "preprint": "preprint",
             "book": "book", "book-chapter": "chapter", "dataset": "other",
             "dissertation": "other", "report": "other", "standard": "other",
             "reference-entry": "entry"}

    def spent(self, response):
        try:
            return response.json().get("reason") == "daily_budget"
        except Exception:
            return False

    @staticmethod
    def _abstract(inv):
        if not isinstance(inv, dict):
            return None
        at = {}
        for word, places in inv.items():
            for p in places if isinstance(places, list) else []:
                if isinstance(p, int) and 0 <= p < 5000:
                    at[p] = word
        return " ".join(at[i] for i in sorted(at)) or None

    def _record(self, w):
        kind = self.KINDS.get(w.get("type"))
        if not kind:
            raise OutOfShape("type")
        loc = w.get("primary_location") or {}
        best = w.get("best_oa_location") or {}
        oa = w.get("open_access") or {}
        d = as_doi(w.get("doi"))
        wid = str(w.get("id") or "").rsplit("/", 1)[-1]
        return record(
            kind=kind, title=w.get("display_name") or w.get("title"), source=self.label,
            url=f"https://doi.org/{d}" if d else (loc.get("landing_page_url") or f"https://openalex.org/{wid}"),
            authors=[(a.get("author") or {}).get("display_name") for a in w.get("authorships") or []],
            year=w.get("publication_year"), venue=(loc.get("source") or {}).get("display_name"),
            ids={"doi": d, "openalex": wid}, peer_reviewed=False if kind == "preprint" else None,
            retracted=w.get("is_retracted"), is_oa=oa.get("is_oa"), oa_license=best.get("license"),
            oa_url=oa.get("oa_url"), cited_by=w.get("cited_by_count"),
            abstract=self._abstract(w.get("abstract_inverted_index")))

    def _params(self, key, **kw):
        if key:
            kw["api_key"] = key
        return kw

    async def search(self, fetch, query, limit, key=None):
        data = await fetch.get(self, "/works", self._params(key, search=query, per_page=limit))
        return _keep(lambda w=w: self._record(w) for w in (data or {}).get("results", [])[:limit])

    async def look_up(self, fetch, ident, key=None):
        scheme, value = ident
        if scheme == "doi":
            path = "/works/doi:" + quote(value, safe="/:;()._-")
        elif scheme == "openalex" and re.fullmatch(r"W\d{1,12}", value):
            path = f"/works/{value}"
        else:
            return None
        w = await fetch.get(self, path, self._params(key))
        recs = _keep([lambda: self._record(w)]) if w else []
        return recs[0] if recs else None


# ---------------------------------------------------------------- Crossref
class Crossref(Connector):
    name, label, host = "crossref", "Crossref", "api.crossref.org"
    KINDS = {"journal-article": "article", "posted-content": "preprint", "book": "book",
             "monograph": "book", "edited-book": "book", "book-chapter": "chapter",
             "reference-entry": "entry", "proceedings-article": "article"}
    FILTER = ",".join(f"type:{t}" for t in KINDS)

    def __init__(self, contact=""):
        self.contact = contact

    def _record(self, it):
        kind = self.KINDS.get(it.get("type"))
        if not kind:
            raise OutOfShape("type")
        d = as_doi(it.get("DOI"))
        if not d:
            raise OutOfShape("doi")
        issued = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
        lic = None
        for l in it.get("license") or []:
            m = re.search(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)", str(l.get("URL", "")))
            if m:
                lic = "cc-" + m.group(1) if m.group(1) != "zero" else "cc0"
                break
        retracted = True if any((u.get("type") or "").lower() in ("retraction", "withdrawal")
                                for u in it.get("updated-by") or []) else None
        return record(
            kind=kind, title=(it.get("title") or [None])[0], source=self.label,
            url=f"https://doi.org/{d}",
            authors=[a.get("name") or " ".join(x for x in (a.get("given"), a.get("family")) if x)
                     for a in it.get("author") or []],
            year=issued[0] if issued else None, venue=(it.get("container-title") or [None])[0],
            ids={"doi": d}, peer_reviewed=False if kind == "preprint" else None,
            retracted=retracted, is_oa=True if lic else None, oa_license=lic,
            cited_by=it.get("is-referenced-by-count"), abstract=it.get("abstract"))

    def _params(self, **kw):
        if self.contact:
            kw["mailto"] = self.contact
        return kw

    async def search(self, fetch, query, limit, key=None):
        data = await fetch.get(self, "/works", self._params(query=query, rows=limit, filter=self.FILTER))
        items = ((data or {}).get("message") or {}).get("items", [])
        return _keep(lambda it=it: self._record(it) for it in items[:limit])

    async def look_up(self, fetch, ident, key=None):
        if ident[0] != "doi":
            return None
        data = await fetch.get(self, "/works/" + quote(ident[1], safe="/:;()._-"), self._params())
        recs = _keep([lambda: self._record(data["message"])]) if data else []
        return recs[0] if recs else None


# ---------------------------------------------------------------- Europe PMC
class EuropePMC(Connector):
    name, label, host = "europepmc", "Europe PMC", "www.ebi.ac.uk"
    PATH = "/europepmc/webservices/rest/search"

    def _record(self, r):
        types = [t.lower() for t in ((r.get("pubTypeList") or {}).get("pubType") or [])]
        if r.get("source") == "PPR" or "preprint" in types:
            kind = "preprint"
        elif r.get("source") in ("MED", "PMC", "AGR", "CBA", "CTX", "ETH", "HIR", "PAT"):
            kind = "book" if "book" in types else "article"
        else:
            kind = "other"
        oa = {"Y": True, "N": False}.get(r.get("isOpenAccess"))
        pmcid = r.get("pmcid")
        return record(
            kind=kind, title=r.get("title"), source=self.label,
            url=f"https://europepmc.org/article/{r['source']}/{r['id']}",
            authors=[a.get("fullName") for a in ((r.get("authorList") or {}).get("author") or [])]
            or [x.strip() for x in str(r.get("authorString") or "").rstrip(".").split(",") if x.strip()],
            year=r.get("pubYear"),
            venue=(((r.get("journalInfo") or {}).get("journal") or {}).get("title")),
            ids={"doi": r.get("doi"), "pmid": r.get("pmid"), "pmcid": pmcid},
            peer_reviewed=False if kind == "preprint" else None,
            retracted=True if "retracted publication" in types else None,
            is_oa=oa, oa_license=r.get("license"),
            oa_url=f"https://europepmc.org/article/PMC/{pmcid}" if oa and pmcid else None,
            cited_by=r.get("citedByCount"), abstract=r.get("abstractText"))

    async def _query(self, fetch, q, limit):
        data = await fetch.get(self, self.PATH, {"query": q, "format": "json",
                                                 "pageSize": limit, "resultType": "core"})
        rows = (((data or {}).get("resultList") or {}).get("result") or [])[:limit]
        return _keep(lambda r=r: self._record(r) for r in rows)

    async def search(self, fetch, query, limit, key=None):
        return await self._query(fetch, query, limit)

    async def look_up(self, fetch, ident, key=None):
        scheme, value = ident
        q = {"doi": f'DOI:"{value}"', "pmid": f"EXT_ID:{value} AND SRC:MED",
             "pmcid": f"PMCID:{value}"}.get(scheme)
        if not q:
            return None
        recs = await self._query(fetch, q, 1)
        return recs[0] if recs else None


# ---------------------------------------------------------------- ERIC
class ERIC(Connector):
    name, label, host = "eric", "ERIC", "api.ies.ed.gov"
    FIELDS = "id,title,author,description,publicationtype,publicationdateyear,source,peerreviewed"

    def _record(self, d):
        types = " ".join(d.get("publicationtype") or []).lower()
        kind = "article" if "journal articles" in types else "book" if "books" in types else "other"
        eid = d["id"]
        if not re.fullmatch(r"E[DJ]\d{5,9}", eid):
            raise OutOfShape("eric id")
        return record(
            kind=kind, title=d.get("title"), source=self.label, url=f"https://eric.ed.gov/?id={eid}",
            authors=d.get("author") or [], year=d.get("publicationdateyear"), venue=d.get("source"),
            ids={"eric": eid}, peer_reviewed={"T": True, "F": False}.get(d.get("peerreviewed")),
            abstract=d.get("description"))

    async def _query(self, fetch, q, limit):
        data = await fetch.get(self, "/eric/", {"search": q, "rows": limit, "format": "json",
                                                "fields": self.FIELDS})
        docs = (((data or {}).get("response") or {}).get("docs") or [])[:limit]
        return _keep(lambda d=d: self._record(d) for d in docs)

    async def search(self, fetch, query, limit, key=None):
        return await self._query(fetch, query, limit)

    async def look_up(self, fetch, ident, key=None):
        if ident[0] != "eric":
            return None
        recs = await self._query(fetch, f"id:{ident[1]}", 1)
        return recs[0] if recs else None


# ---------------------------------------------------------------- Wikipedia
class Wikipedia(Connector):
    name, label, host = "wikipedia", "Wikipedia", "en.wikipedia.org"

    def _record(self, s):
        if s.get("type") not in ("standard", None):
            raise OutOfShape("not an article")
        page = ((s.get("content_urls") or {}).get("desktop") or {}).get("page")
        desc = s.get("description")
        return record(
            kind="entry", title=s.get("title"), source=self.label, url=page,
            venue="Wikipedia", ids={"wikidata": s.get("wikibase_item")},
            peer_reviewed=False, is_oa=True, oa_license="CC BY-SA 4.0", oa_url=page,
            abstract=(f"{desc}.  " if desc else "") + (s.get("extract") or ""))

    async def _summary(self, fetch, title):
        s = await fetch.get(self, "/api/rest_v1/page/summary/" + quote(title.replace(" ", "_"), safe=""))
        recs = _keep([lambda: self._record(s)]) if s else []
        return recs[0] if recs else None

    async def search(self, fetch, query, limit, key=None):
        data = await fetch.get(self, "/w/rest.php/v1/search/page", {"q": query, "limit": limit})
        titles = [p.get("title") for p in (data or {}).get("pages", [])[:limit] if p.get("title")]
        got = await asyncio.gather(*(self._summary(fetch, t) for t in titles), return_exceptions=True)
        return [g for g in got if isinstance(g, dict)]

    async def look_up(self, fetch, ident, key=None):
        if ident[0] != "wikipedia":
            return None
        return await self._summary(fetch, ident[1])


# ---------------------------------------------------------------- arXiv
class Gate:
    """arXiv's API terms: one request every three seconds, on one connection
    at a time, from everything we run.  One gate per process, and every arXiv
    request holds it.  A request that can't get its turn within `wait` seconds
    is refused as busy, so one course's search never queues behind another's
    for long: the other sources answer and arXiv says it was busy."""

    def __init__(self, every=3.0, wait=6.0):
        self.every, self.wait = every, wait
        self._lock, self._loop = None, None
        self._next = 0.0

    def _the_lock(self):
        loop = asyncio.get_running_loop()
        if self._loop is not loop:          # a lock belongs to one event loop
            self._lock, self._loop = asyncio.Lock(), loop
        return self._lock

    @contextlib.asynccontextmanager
    async def __call__(self, source):
        lock = self._the_lock()
        deadline = time.monotonic() + self.wait
        try:
            await asyncio.wait_for(lock.acquire(), self.wait)
        except asyncio.TimeoutError:
            raise SourceError(source, "busy", "queue") from None
        try:
            delay = self._next - time.monotonic()
            if delay > 0:
                if time.monotonic() + delay > deadline:
                    raise SourceError(source, "busy", "queue")
                await asyncio.sleep(delay)
            try:
                yield
            finally:
                self._next = time.monotonic() + self.every
        finally:
            lock.release()


class Arxiv(Connector):
    name, label, host = "arxiv", "arXiv (preprints)", "export.arxiv.org"
    accept = "application/atom+xml"
    shape = "atom"
    busy_codes = (503,)        # arXiv's own "slow down"
    BODY_MAX = 2_000_000       # ten entries are about 30 kB
    CACHE_SECONDS = 600
    CACHE_MAX = 200
    NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    # The new form (2207.03638) and the old (hep-th/9711200, math.GT/0309136).
    ID = r"(\d{4}\.\d{4,5}|[a-z-]{2,20}(?:\.[A-Z]{2})?/\d{7})"
    ABS = re.compile(r"^https?://arxiv\.org/abs/" + ID + r"(?:v\d{1,3})?$")

    def __init__(self):
        self.gate = Gate()
        self._cache = OrderedDict()

    def turn(self):
        return self.gate(self.label)

    def decode(self, response):
        """Atom, parsed hardened: a body over BODY_MAX, or one that declares
        a DTD or an entity, is refused before the parser sees it.  Without a
        DTD the parser can't expand anything or reach a file or a host."""
        body = response.content
        if len(body) > self.BODY_MAX or re.search(rb"<!(?:DOCTYPE|ENTITY)", body, re.I):
            raise ValueError("not a plain Atom feed")
        root = ET.fromstring(body)
        if root.tag != "{%s}feed" % self.NS["a"]:
            raise ValueError("not an Atom feed")
        return root

    def _text(self, el, path):
        found = el.find(path, self.NS)
        return found.text if found is not None else None

    def _record(self, e):
        m = self.ABS.match((self._text(e, "a:id") or "").strip())
        if not m:                                   # arXiv's error entries land here
            raise OutOfShape("arxiv id")
        aid = m.group(1)
        published = self._text(e, "a:published") or ""
        primary = e.find("x:primary_category", self.NS)
        cat = primary.get("term") if primary is not None else None
        journal = self._text(e, "x:journal_ref")
        venue = " · ".join(x for x in (
            "arXiv", cat, f"journal version: {journal.strip()}" if journal and journal.strip() else None) if x)
        page = f"https://arxiv.org/abs/{aid}"
        return record(
            kind="preprint", title=self._text(e, "a:title"), source=self.label, url=page,
            authors=[self._text(a, "a:name") for a in e.findall("a:author", self.NS)],
            year=published[:4] if re.match(r"\d{4}-", published) else None, venue=venue,
            ids={"arxiv": aid, "doi": self._text(e, "x:doi")}, peer_reviewed=False,
            is_oa=True, oa_url=page, abstract=self._text(e, "a:summary"))

    async def _query(self, fetch, params, limit):
        key = tuple(sorted(params.items()))
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < self.CACHE_SECONDS:
            self._cache.move_to_end(key)
            return copy.deepcopy(hit[1])
        root = await fetch.get(self, "/api/query", params)
        recs = [] if root is None else _keep(
            lambda e=e: self._record(e) for e in root.findall("a:entry", self.NS)[:limit])
        self._cache[key] = (time.monotonic(), recs)
        while len(self._cache) > self.CACHE_MAX:
            self._cache.popitem(last=False)
        return copy.deepcopy(recs)

    @staticmethod
    def terms(query):
        """Plain words only, each one required: nothing a reader types can
        become arXiv's own syntax (a field, a boolean, a bracket)."""
        words = re.findall(r"[^\W_]+(?:-[^\W_]+)*", query)[:12]
        return " AND ".join(f"all:{w}" for w in words if w.upper() not in ("AND", "OR", "ANDNOT"))

    async def search(self, fetch, query, limit, key=None):
        q = self.terms(query)
        if not q:
            return []
        return await self._query(fetch, {"search_query": q, "start": 0, "max_results": limit,
                                         "sortBy": "relevance"}, limit)

    async def look_up(self, fetch, ident, key=None):
        scheme, value = ident
        if scheme == "doi" and value.startswith("10.48550/arxiv."):   # arXiv's own DOI
            value, scheme = value[len("10.48550/arxiv."):], "arxiv"
        if scheme != "arxiv" or not re.fullmatch(self.ID, value):
            return None
        recs = await self._query(fetch, {"id_list": value, "max_results": 1}, 1)
        return recs[0] if recs else None


def build(contact=""):
    return {c.name: c for c in (OpenAlex(), Crossref(contact), EuropePMC(), ERIC(), Wikipedia(),
                                Arxiv())}


HOSTS = sorted({c.host for c in build().values()})


def parse_id(text):
    """What kind of identifier a reader gave: ("doi", "10.…"), ("pmid", …),
    ("pmcid", …), ("eric", …), ("openalex", …), ("arxiv", …), ("wikipedia",
    title), or None."""
    t = (text or "").strip()
    if d := as_doi(t):
        return ("doi", d)
    if m := re.fullmatch(r"(?i)pmid:?\s*(\d{1,9})", t):
        return ("pmid", m.group(1))
    if m := re.fullmatch(r"(?i)(PMC\d{1,9})", t):
        return ("pmcid", m.group(1).upper())
    if m := re.fullmatch(r"(?i)(E[DJ]\d{5,9})", t):
        return ("eric", m.group(1).upper())
    if m := re.fullmatch(r"(?:https://openalex\.org/)?(W\d{1,12})", t):
        return ("openalex", m.group(1))
    if m := re.fullmatch(r"(?:(?i:arxiv):\s*|https?://(?:export\.)?arxiv\.org/(?:abs|pdf)/)?"
                         + Arxiv.ID + r"(?:v\d{1,3})?(?:\.pdf)?", t):
        return ("arxiv", m.group(1))
    if m := re.fullmatch(r"(?i)wikipedia:\s*(.{1,200})", t):
        return ("wikipedia", m.group(1).strip())
    if m := re.fullmatch(r"https://en\.wikipedia\.org/wiki/([^?#]{1,200})", t):
        return ("wikipedia", m.group(1).replace("_", " "))
    return None
