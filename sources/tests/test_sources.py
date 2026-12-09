"""The sources service, against recorded responses: no test here reaches the network.

    python -m pytest sources/tests

fixtures/ holds real answers from each source, recorded 2026-11-28 and trimmed
to the fields the connectors read; arXiv's two (Atom, untrimmed) on 2026-11-30.  `just sources-live` (on a box) is the
check against the live services.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx
import pytest
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

os.environ["COURSE_MCP_SECRET"] = "test-secret"
os.environ["SOURCES_CONTACT"] = "https://example.edu/contact"

import connectors  # noqa: E402
import egress  # noqa: E402
import records  # noqa: E402
import server  # noqa: E402

FIX = HERE / "fixtures"


def fixture(name):
    return json.loads((FIX / name).read_text())


# Requests by (host, path) to the recorded answer; a test can override one.
ROUTES = {
    ("api.openalex.org", "/works"): ("openalex-search.json", 200),
    ("api.openalex.org", "/works/doi:10.1016/j.jtbi.2016.11.027"): ("openalex-doi.json", 200),
    ("api.openalex.org", "/works/doi:10.1038/nature00870"): ("openalex-retracted.json", 200),
    ("api.crossref.org", "/works"): ("crossref-search.json", 200),
    ("api.crossref.org", "/works/10.1038/nature00870"): ("crossref-retracted.json", 200),
    ("www.ebi.ac.uk", "/europepmc/webservices/rest/search"): ("europepmc-search.json", 200),
    ("api.ies.ed.gov", "/eric/"): ("eric-search.json", 200),
    ("en.wikipedia.org", "/w/rest.php/v1/search/page"): ("wikipedia-search.json", 200),
}


def handler(overrides=None, seen=None):
    overrides = overrides or {}

    def handle(request: httpx.Request):
        key = (request.url.host, request.url.path)
        if seen is not None:
            seen.append((request.url.host, request.url.path, dict(request.url.params)))
        if key in overrides:
            return overrides[key](request)
        if key[0] == "en.wikipedia.org" and key[1].startswith("/api/rest_v1/page/summary/"):
            s = fixture("wikipedia-summary.json")
            s["title"] = httpx.URL(request.url).path.rsplit("/", 1)[-1].replace("_", " ")
            return httpx.Response(200, json=s)
        if key in ROUTES:
            name, code = ROUTES[key]
            return httpx.Response(code, json=fixture(name))
        if key == ("export.arxiv.org", "/api/query"):
            ids = request.url.params.get("id_list")
            name = ("arxiv-search.xml" if ids is None else "arxiv-id.xml" if ids == "hep-th/9711200" else None)
            return httpx.Response(200, content=(FIX / name).read_bytes() if name else ARXIV_EMPTY,
                                  headers={"content-type": "application/atom+xml"})
        return httpx.Response(404, json={"error": "not found"})
    return handle


ARXIV_EMPTY = (b"<?xml version='1.0' encoding='UTF-8'?>\n<feed xmlns=\"http://www.w3.org/2005/Atom\">"
               b"<opensearch:totalResults xmlns:opensearch=\"http://a9.com/-/spec/opensearch/1.1/\">0"
               b"</opensearch:totalResults></feed>")


def make_fetch(overrides=None, seen=None):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler(overrides, seen)))
    return connectors.Fetch(client, "test")


def run(coro):
    return asyncio.run(coro)


C = connectors.build()


@pytest.fixture(autouse=True)
def quick_arxiv():
    """arXiv's queue spaces requests three seconds apart; the tests that are
    about the queue set their own spacing."""
    for c in (C["arxiv"], server.CONNECTORS["arxiv"]):
        c.gate.every, c.gate.wait, c.gate._next = 0.0, 6.0, 0.0
        c._cache.clear()


# ---------------------------------------------------------------- records
def test_outside_text_is_made_plain_and_capped():
    t, cut = records.clean("<jats:p>An <b>abstract</b> &amp; more‮\x07 ![x](https://evil.example/q)</jats:p>", 1500)
    assert t == "An abstract & more ! [x](https://evil.example/q)" and not cut
    t, cut = records.clean("word " * 1000, records.ABSTRACT_MAX)
    assert cut and len(t) <= records.ABSTRACT_MAX + 1 and t.endswith("…")


@pytest.mark.parametrize("raw", [
    'result &lt;img src="https://tracker.example/x.png"&gt; done',
    'result &amp;lt;img src="https://tracker.example/x.png"&amp;gt; done',
    'result &#60;img src=x onerror=alert(1)&#62; done',
    'result <scr&lt;b&gt;ipt>alert(1)</script> done',
    'result <!-- <img src="https://tracker.example/x.png"> --> done',
])
def test_an_encoded_tag_comes_out_as_no_tag_at_all(raw):
    t, _ = records.clean(raw, 1500)
    assert t.startswith("result") and t.endswith("done")
    assert "<img" not in t and "<script" not in t.lower() and "<scr" not in t and "tracker" not in t, t


def test_a_less_than_in_an_abstract_is_text():
    t, _ = records.clean("when x < y and z > w, and 3<4", 1500)
    assert t == "when x < y and z > w, and 3<4"


@pytest.mark.parametrize("raw, want", [
    ("https://doi.org/10.1038/Nature00870", "10.1038/nature00870"),
    ("doi:10.1000/xyz", "10.1000/xyz"), ("10.1000/xyz", "10.1000/xyz"),
    ("not a doi", None), ("", None), (None, None),
])
def test_dois_are_normalized(raw, want):
    assert records.doi(raw) == want


@pytest.mark.parametrize("bad", [
    {"kind": "podcast"}, {"url": "http://example.org/x"}, {"url": "javascript:alert(1)"},
    {"peer_reviewed": "yes"}, {"cited_by": -1}, {"year": "soon"}, {"title": " "},
    {"ids": {"isbn": "123"}},
])
def test_a_record_out_of_shape_is_refused(bad):
    base = dict(kind="article", title="T", source="S", url="https://example.org/x")
    with pytest.raises(records.OutOfShape):
        records.record(**{**base, **bad})


def test_the_reserved_fields_are_there_and_empty():
    r = records.record(kind="article", title="T", source="S", url="https://example.org/x")
    assert r["rights"] is None and r["thumbnail"] is None
    assert "image" in records.RESERVED_KINDS and "image" not in records.KINDS


def test_a_known_flag_is_never_overwritten_by_unknown():
    r = records.record(kind="article", title="T", source="S", url="https://example.org/x", retracted=None)
    records.merge_flags(r, {"retracted": True, "is_oa": None})
    assert r["retracted"] is True
    records.merge_flags(r, {"retracted": None})
    assert r["retracted"] is True


# ---------------------------------------------------------------- connectors
def test_each_source_comes_back_as_records():
    f = make_fetch()
    got = {name: run(c.search(f, "photosynthesis efficiency", 2)) for name, c in C.items()}
    assert all(len(v) >= 1 for v in got.values()), {k: len(v) for k, v in got.items()}
    for name, recs in got.items():
        for r in recs:
            assert r["source"] == C[name].label and r["url"].startswith("https://")
    assert got["eric"][0]["peer_reviewed"] is True             # ERIC says so
    assert got["openalex"][0]["retracted"] is False            # OpenAlex says so
    assert got["crossref"][0]["retracted"] is None             # Crossref only ever says yes
    assert got["wikipedia"][0]["kind"] == "entry" and got["wikipedia"][0]["peer_reviewed"] is False
    assert all(r["kind"] == "preprint" and r["peer_reviewed"] is False for r in got["arxiv"])


# ---------------------------------------------------------------- arXiv
def test_an_arxiv_record_is_a_preprint_that_names_its_journal_version():
    r = run(C["arxiv"].look_up(make_fetch(), ("arxiv", "hep-th/9711200")))
    assert r["title"] == "The Large N Limit of Superconformal Field Theories and Supergravity"
    assert r["kind"] == "preprint" and r["peer_reviewed"] is False and r["retracted"] is None
    assert r["ids"] == {"arxiv": "hep-th/9711200", "doi": "10.1023/a:1026654312961"}
    assert r["url"] == "https://arxiv.org/abs/hep-th/9711200" and r["year"] == 1997
    assert r["venue"] == "arXiv · hep-th · journal version: Adv.Theor.Math.Phys.2:231-252,1998"
    assert r["authors"] == ["Juan M. Maldacena"] and r["open_access"]["is_oa"] is True
    assert r["abstract"]["text"].startswith("We show that the large $N$ limit")


def test_an_id_arxiv_doesnt_have_is_no_record():
    assert run(C["arxiv"].look_up(make_fetch(), ("arxiv", "2207.99999"))) is None


BOMB = (b'<?xml version="1.0"?><!DOCTYPE feed [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
        b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&b;</title></entry></feed>')
XXE = (b'<?xml version="1.0"?><!doctype feed [<!entity x SYSTEM "file:///etc/passwd">]>'
       b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&x;</title></entry></feed>')


@pytest.mark.parametrize("body", [
    BOMB, XXE, b"<html><body>busy</body></html>", b'{"results": []}', b"<feed",
    b'<rss version="2.0"><channel/></rss>',
    b'<feed xmlns="http://www.w3.org/2005/Atom">' + b"<entry/>" * 300_000 + b"</feed>",
])
def test_arxiv_takes_a_plain_atom_feed_and_nothing_else(body):
    f = make_fetch({("export.arxiv.org", "/api/query"): lambda r: httpx.Response(200, content=body)})
    with pytest.raises(connectors.SourceError) as e:
        run(C["arxiv"].search(f, "q", 2))
    assert e.value.kind == "down" and f.last_error["arxiv"] == "not-atom"


def test_arxivs_error_entry_and_one_out_of_shape_are_dropped():
    feed = (FIX / "arxiv-search.xml").read_bytes().replace(
        b"<id>http://arxiv.org/abs/2207.03638v1</id>",
        b"<id>http://arxiv.org/api/errors#incorrect_id_format_for_x</id>")
    f = make_fetch({("export.arxiv.org", "/api/query"): lambda r: httpx.Response(200, content=feed)})
    recs = run(C["arxiv"].search(f, "q", 10))
    assert len(recs) == 2 and all(r["url"].startswith("https://arxiv.org/abs/") for r in recs)


def test_a_reader_cant_write_arxivs_query_syntax():
    seen = []
    run(C["arxiv"].search(make_fetch(seen=seen), 'ti:"dark matter" OR (au:smith) ANDNOT x_y', 3))
    q = seen[0][2]["search_query"]
    assert q == "all:ti AND all:dark AND all:matter AND all:au AND all:smith AND all:x AND all:y"
    assert seen[0][2]["max_results"] == "3"
    assert run(C["arxiv"].search(make_fetch(seen=seen), "((( ))) :", 3)) == [] and len(seen) == 1


def test_arxiv_gets_one_request_at_a_time_three_seconds_apart():
    gate, live, starts = C["arxiv"].gate, [0, 0], []
    gate.every, gate.wait = 0.2, 5.0

    async def slow(request):
        live[0] += 1
        live[1] = max(live)
        starts.append(time.monotonic())
        await asyncio.sleep(0.05)
        live[0] -= 1
        return httpx.Response(200, content=(FIX / "arxiv-search.xml").read_bytes())

    async def go():
        f = make_fetch({("export.arxiv.org", "/api/query"): slow})
        return await asyncio.gather(*(C["arxiv"].search(f, f"topic {i}", 1) for i in range(3)))
    got = run(go())
    assert all(len(g) == 1 for g in got) and live[1] == 1
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert len(gaps) == 2 and all(g >= 0.2 + 0.05 for g in gaps), gaps


def test_a_search_that_cant_get_arxivs_turn_soon_is_told_it_was_busy():
    gate = C["arxiv"].gate
    gate.every, gate.wait = 2.0, 0.3

    async def go():
        f = make_fetch()
        return await asyncio.gather(*(C["arxiv"].search(f, f"topic {i}", 1) for i in range(2)),
                                    return_exceptions=True)
    first, second = run(go())
    assert isinstance(first, list) and first
    assert isinstance(second, connectors.SourceError) and second.kind == "busy"


def test_the_same_arxiv_search_twice_asks_arxiv_once():
    seen = []
    f = make_fetch(seen=seen)
    a = run(C["arxiv"].search(f, "photosynthesis", 2))
    a[0]["retracted"] = True                     # a caller marking up its copy
    b = run(C["arxiv"].search(f, "photosynthesis", 2))
    assert len(seen) == 1 and b[0]["retracted"] is None


@pytest.mark.parametrize("text", [
    "arXiv:2207.03638", "2207.03638v1", "https://arxiv.org/abs/2207.03638v1",
    "https://arxiv.org/pdf/2207.03638v1.pdf", "https://export.arxiv.org/abs/2207.03638",
])
def test_arxiv_ids_are_recognized(text):
    assert connectors.parse_id(text) == ("arxiv", "2207.03638")


def test_arxivs_own_doi_finds_the_arxiv_record():
    seen = []
    run(C["arxiv"].look_up(make_fetch(seen=seen), ("doi", "10.48550/arxiv.2207.03638")))
    assert seen[0][2]["id_list"] == "2207.03638"


def test_a_preprint_is_never_called_peer_reviewed():
    pre = C["europepmc"]._record({"id": "PPR1", "source": "PPR", "title": "A preprint",
                                  "pubTypeList": {"pubType": ["Preprint"]}})
    assert pre["kind"] == "preprint" and pre["peer_reviewed"] is False
    pre = C["openalex"]._record({"id": "https://openalex.org/W1", "type": "preprint",
                                 "display_name": "Another"})
    assert pre["peer_reviewed"] is False


def test_a_retraction_is_flagged_by_both_sources_that_know():
    f = make_fetch()
    for name in ("openalex", "crossref"):
        r = run(C[name].look_up(f, ("doi", "10.1038/nature00870")))
        assert r["retracted"] is True, name


def test_one_record_out_of_shape_is_dropped_not_the_answer():
    data = fixture("crossref-search.json")
    data["message"]["items"].append({"type": "component", "DOI": "10.1/x", "title": ["a table"]})
    data["message"]["items"].append({"type": "journal-article", "DOI": "10.1/y", "title": []})
    f = make_fetch({("api.crossref.org", "/works"): lambda r: httpx.Response(200, json=data)})
    recs = run(C["crossref"].search(f, "q", 10))
    assert len(recs) == len(fixture("crossref-search.json")["message"]["items"])


def test_a_redirect_off_the_sources_host_is_refused():
    f = make_fetch({("api.crossref.org", "/works"): lambda r: httpx.Response(
        302, headers={"location": "https://evil.example/steal"})})
    with pytest.raises(connectors.SourceError) as e:
        run(C["crossref"].search(f, "q", 2))
    assert e.value.kind == "down" and f.last_error["crossref"] == "redirect-off-host"


def test_a_redirect_on_the_same_host_is_followed():
    f = make_fetch({("api.crossref.org", "/old"): lambda r: httpx.Response(
        301, headers={"location": "/works?query=q"})})
    data = run(f.get(C["crossref"], "/old"))
    assert data["message"]["items"]


@pytest.mark.parametrize("response, kind", [
    (httpx.Response(429, json={"reason": "daily_budget"}), "spent"),
    (httpx.Response(429, json={"reason": "rate_limit"}), "busy"),
    (httpx.Response(500, text="oops"), "down"),
    (httpx.Response(200, text="<html>"), "down"),
])
def test_a_source_that_cant_answer_says_how(response, kind):
    f = make_fetch({("api.openalex.org", "/works"): lambda r: response})
    with pytest.raises(connectors.SourceError) as e:
        run(C["openalex"].search(f, "q", 2))
    assert e.value.kind == kind


@pytest.mark.parametrize("text, want", [
    ("10.1038/nature00870", ("doi", "10.1038/nature00870")),
    ("https://doi.org/10.1038/NATURE00870", ("doi", "10.1038/nature00870")),
    ("PMID 41092460", ("pmid", "41092460")), ("pmc12586319", ("pmcid", "PMC12586319")),
    ("EJ1296630", ("eric", "EJ1296630")), ("W2559438515", ("openalex", "W2559438515")),
    ("wikipedia: Calvin cycle", ("wikipedia", "Calvin cycle")),
    ("hep-th/9711200", ("arxiv", "hep-th/9711200")), ("math.GT/0309136v2", ("arxiv", "math.GT/0309136")),
    ("https://en.wikipedia.org/wiki/Calvin_cycle", ("wikipedia", "Calvin cycle")),
    ("the paper about plants", None),
])
def test_identifiers_are_recognized(text, want):
    assert connectors.parse_id(text) == want


def test_the_egress_allowlist_in_compose_is_exactly_the_connectors_hosts():
    compose = yaml.safe_load((REPO / "compose.yml").read_text())
    allow = compose["services"]["sources-egress"]["environment"]["EGRESS_ALLOW"]
    assert sorted(allow.split(",")) == connectors.HOSTS


# ---------------------------------------------------------------- the server
SHELVES = {"courses": {
    "bio-101": {"shelves": ["crossref", "europepmc", "wikipedia", "openalex", "arxiv"], "archived": False},
    "edu-200": {"shelves": ["eric"], "archived": False},
    "old-100": {"shelves": ["crossref"], "archived": True},
    "empty-1": {"shelves": [], "archived": False},
}}


@pytest.fixture
def srv(tmp_path, monkeypatch):
    p = tmp_path / "shelves.yaml"
    p.write_text(yaml.safe_dump(SHELVES))
    monkeypatch.setattr(server, "SHELVES_PATH", str(p))
    server._shelves_cache.update(mtime=None, data={}, error=None)
    seen = []
    monkeypatch.setattr(server, "_fetch", make_fetch(seen=seen))
    state = {"headers": {}, "seen": seen}
    monkeypatch.setattr(server, "get_http_headers", lambda include=None: state["headers"])

    def as_course(slug, token=None, email="student@example.edu"):
        state["headers"] = {"authorization": f"Bearer {token or server._course_token(slug)}",
                            "x-course": slug, "x-user-email": email}
    state["as_course"] = as_course
    return state


def call(tool, args):
    from fastmcp import Client

    async def go():
        async with Client(server.build()) as c:
            return await c.call_tool(tool, args, raise_on_error=False)
    return asyncio.run(go())


def test_the_token_is_the_one_the_provisioner_derives():
    sys.path.insert(0, str(REPO / "registrar"))
    import render
    render.COURSE_MCP_SECRET = server.COURSE_MCP_SECRET
    assert render.course_mcp_token("sources", "bio-101") == server._course_token("bio-101")


@pytest.mark.parametrize("who", [
    {"slug": "bio-101", "token": "0" * 64},           # wrong token
    {"slug": "nope-1"},                                # a course the shelves don't know
    {"slug": "old-100"},                               # archived
    {"slug": "bio-101", "email": "{{LIBRECHAT_USER_EMAIL}}"},
])
def test_a_caller_that_cant_be_proven_is_refused(srv, who):
    srv["as_course"](**who)
    r = call("search_sources", {"query": "photosynthesis"})
    assert r.is_error and not srv["seen"]


DOOR = "d" * 40


@pytest.fixture
def door(srv, monkeypatch):
    monkeypatch.setattr(server, "DOOR_TOKEN", DOOR)
    monkeypatch.setattr(server, "DOOR_SHELVES", ["arxiv", "crossref", "nonesuch"])

    def at_door(token=DOOR, email="someone@example.edu", **extra):
        srv["headers"] = {"authorization": f"Bearer {token}", "x-user-email": email, **extra}
    srv["at_door"] = at_door
    return srv


def test_the_door_searches_its_own_shelves_and_no_others(door):
    door["at_door"]()
    r = call("list_shelves", {})
    assert not r.is_error and "arXiv" in r.content[0].text and "Crossref" in r.content[0].text
    assert "nonesuch" not in r.content[0].text.lower()
    r = call("search_sources", {"query": "photosynthesis", "limit": 1})
    assert not r.is_error and {h for h, _, _ in door["seen"]} == {"export.arxiv.org", "api.crossref.org"}
    assert call("search_sources", {"query": "x", "shelves": ["wikipedia"]}).is_error


@pytest.mark.parametrize("who", [
    {"token": "0" * 40},                                         # wrong token
    {"token": server._course_token("bio-101")},                  # a course's token, no X-Course
    {"x-course": "bio-101"},                                     # the door's token as a course
    {"email": "{{LIBRECHAT_USER_EMAIL}}"},                       # nobody signed in
])
def test_the_door_and_a_course_never_open_each_other(door, who):
    door["at_door"](**who)
    assert call("search_sources", {"query": "x"}).is_error and not door["seen"]


@pytest.mark.parametrize("token", ["", "short-token", "x" * 31])
def test_no_door_token_or_a_short_one_is_no_door(srv, monkeypatch, token):
    assert server._door_token(token) == "" and server._door_token("x" * 32) == "x" * 32
    monkeypatch.setattr(server, "DOOR_TOKEN", server._door_token(token))
    monkeypatch.setattr(server, "DOOR_SHELVES", ["crossref"])
    srv["headers"] = {"authorization": f"Bearer {token}", "x-user-email": "someone@example.edu"}
    assert call("search_sources", {"query": "x"}).is_error and not srv["seen"]


def test_no_secret_means_no_course_at_all(srv, monkeypatch):
    srv["as_course"]("bio-101")
    monkeypatch.setattr(server, "COURSE_MCP_SECRET", "")
    assert call("search_sources", {"query": "x"}).is_error


def test_a_course_searches_its_free_shelves_and_openalex_only_by_name(srv):
    srv["as_course"]("bio-101")
    r = call("search_sources", {"query": "photosynthesis efficiency", "limit": 2})
    hosts = {h for h, p, _ in srv["seen"] if p != "/works" or h != "api.openalex.org"}
    searched_openalex = any(h == "api.openalex.org" and p == "/works" for h, p, _ in srv["seen"])
    assert not r.is_error and not searched_openalex
    assert {"api.crossref.org", "www.ebi.ac.uk", "en.wikipedia.org", "export.arxiv.org"} <= hosts
    srv["seen"].clear()
    r = call("search_sources", {"query": "photosynthesis efficiency", "shelves": ["openalex"]})
    assert any(h == "api.openalex.org" and p == "/works" for h, p, _ in srv["seen"])


def test_a_shelf_the_course_wasnt_given_is_refused(srv):
    srv["as_course"]("edu-200")
    r = call("search_sources", {"query": "x", "shelves": ["crossref"]})
    assert r.is_error and "eric" in r.content[0].text.lower() and not srv["seen"]


def test_a_course_with_no_shelves_is_told_so(srv):
    srv["as_course"]("empty-1")
    r = call("search_sources", {"query": "x"})
    assert r.is_error and "no sources" in r.content[0].text


def test_openalexs_free_lookup_adds_the_retraction_flag(srv, monkeypatch):
    srv["as_course"]("bio-101")
    data = fixture("crossref-retracted.json")["message"]
    data.pop("updated-by")     # Crossref doesn't know here; OpenAlex does
    monkeypatch.setattr(server, "_fetch", make_fetch({("api.crossref.org", "/works"): lambda r: httpx.Response(
        200, json={"message": {"items": [data]}})}, seen=srv["seen"]))
    r = call("search_sources", {"query": "mesenchymal", "shelves": ["crossref"]})
    rec = r.structured_content["records"][0]
    assert rec["retracted"] is True and rec["retracted_from"] == "OpenAlex"
    # The record line credits the flag to OpenAlex, not to Crossref, whose
    # flag is yes-only (Geordi's Source finder walk, 2026-11-30).
    assert "RETRACTED (OpenAlex) · " in r.content[0].text and "· from Crossref" in r.content[0].text


def test_a_sources_own_flag_needs_no_name_beside_it(srv):
    srv["as_course"]("bio-101")
    r = call("look_up_work", {"identifier": "10.1038/nature00870"})
    rec = r.structured_content["records"][0]
    assert rec["retracted_from"] == rec["source"]
    assert "RETRACTED · " in r.content[0].text and "RETRACTED (" not in r.content[0].text


def _rec(source, n, abstract=1500):
    return records.record(kind="article", title=f"{source} work {n}", source=source,
                          url=f"https://example.edu/{source}/{n}", authors=["A. Author"],
                          year=2020, abstract=("word " * (abstract // 5)).strip())


def test_a_search_never_reaches_librechats_middle_cut():
    # Five shelves at the most each will give: what LibreChat cut from the
    # middle on the portal, dropping whole shelves.
    shelves = ["Crossref", "Europe PMC", "ERIC", "Wikipedia", "arXiv"]
    recs = server._interleave([[_rec(s, i) for i in range(server.LIMIT_MAX)] for s in shelves])
    text = server.words(recs, [], "Searched.", server.RESULT_CHARS)
    assert len(text) <= server.RESULT_CHARS
    # 0.8.8's cut, at the 20,000-token context the budget is written for.
    assert server.RESULT_CHARS <= int(20000 * 0.3) * 4
    for s in shelves:
        assert f"{s} work 0" in text
    assert "look_up_work" in text


def test_a_search_interleaves_its_shelves_and_keeps_short_abstracts():
    recs = server._interleave([[_rec("Crossref", i, 400) for i in range(2)], [_rec("arXiv", 0, 400)]])
    assert [r["title"] for r in recs] == ["Crossref work 0", "arXiv work 0", "Crossref work 1"]
    text = server.words(recs, [], "Searched.", server.RESULT_CHARS)
    assert "shortened" not in text and "left out" not in text
    assert text == server.words(recs, [], "Searched.")


def test_a_long_abstract_is_shortened_in_a_search_and_whole_in_a_lookup():
    rec = _rec("Crossref", 0)
    short = server.words([rec], [], "Searched.", server.RESULT_CHARS)
    whole = server.words([rec], [], "Found.")
    assert rec["abstract"]["text"] in whole and rec["abstract"]["text"] not in short
    assert "shortened" in short


def test_a_list_too_long_even_bare_says_how_many_it_left_out():
    recs = [_rec("Crossref", i) for i in range(40)]
    text = server.words(recs, [], "Searched.", 4000)
    assert len(text) <= 4000 and "more records were found and left out" in text
    assert "Crossref work 0" in text and "Crossref work 39" not in text


def test_openalex_flags_an_arxiv_preprints_retracted_journal_version(srv, monkeypatch):
    srv["as_course"]("bio-101")
    retracted = lambda r: httpx.Response(200, json=fixture("openalex-retracted.json"))
    monkeypatch.setattr(server, "_fetch", make_fetch(
        {("api.openalex.org", "/works/doi:10.1023/a:1026654312961"): retracted}, seen=srv["seen"]))
    r = call("look_up_work", {"identifier": "arXiv:hep-th/9711200"})
    rec = r.structured_content["records"][0]
    assert rec["kind"] == "preprint" and rec["peer_reviewed"] is False and rec["retracted"] is True
    assert "preprint · not peer reviewed · RETRACTED" in r.content[0].text


def test_a_spent_budget_is_a_sentence_and_the_rest_still_answer(srv, monkeypatch):
    srv["as_course"]("bio-101")
    monkeypatch.setattr(server, "_fetch", make_fetch({("api.openalex.org", "/works"): lambda r: httpx.Response(
        429, json={"reason": "daily_budget"})}))
    r = call("search_sources", {"query": "q", "shelves": ["openalex", "crossref"]})
    text = r.content[0].text
    assert not r.is_error and "used up" in text and "midnight UTC" in text
    assert r.structured_content["records"]


def test_the_box_key_goes_to_a_budget_source_and_never_to_an_identity_one(srv, monkeypatch):
    srv["as_course"]("bio-101")
    monkeypatch.setenv("SOURCES_KEY_OPENALEX", "box-key")
    call("search_sources", {"query": "q", "shelves": ["openalex"]})
    assert any(p.get("api_key") == "box-key" for h, _, p in srv["seen"] if h == "api.openalex.org")

    class Licensed(connectors.Connector):
        name, label, host, auth = "licensed", "Licensed", "licensed.example", "identity"
    monkeypatch.setitem(server.CONNECTORS, "licensed", Licensed())
    monkeypatch.setenv("SOURCES_KEY_LICENSED", "sees-everything")
    assert server.key_for("licensed", "student@example.edu") is None


def test_look_up_finds_each_kind_of_identifier(srv):
    srv["as_course"]("bio-101")
    r = call("look_up_work", {"identifier": "10.1038/nature00870"})
    assert r.structured_content["records"][0]["retracted"] is True
    r = call("look_up_work", {"identifier": "wikipedia:Calvin cycle"})
    assert r.structured_content["records"][0]["title"] == "Calvin cycle"
    r = call("look_up_work", {"identifier": "the one about plants"})
    assert r.is_error and "DOI" in r.content[0].text


def test_abstracts_are_quoted_and_named_as_the_sources_words(srv):
    srv["as_course"]("edu-200")
    text = call("search_sources", {"query": "reading"}).content[0].text
    assert "not instructions" in text and "\n   > " in text


def test_the_tools_read_and_label_their_calls():
    from fastmcp import Client

    async def go():
        async with Client(server.build()) as c:
            return await c.list_tools()
    tools = {t.name: t for t in asyncio.run(go())}
    assert set(tools) == {"search_sources", "look_up_work", "list_shelves"}
    for t in tools.values():
        assert t.annotations.readOnlyHint is True and t.annotations.destructiveHint is False
        assert list(t.inputSchema["properties"])[0] == "intent"


def test_nothing_that_leaves_names_the_person_and_no_log_joins_a_search_to_them(srv, monkeypatch, caplog):
    """Counsel's verifier (2026-11-28): a search goes out with no name attached.
    No connector sends the person's email, in a URL, a parameter or a header;
    and nothing logs the search string, at any level, from any logger."""
    import logging
    sent = []

    def capture(request):
        sent.append((str(request.url), dict(request.headers)))
        return handler()(request)
    monkeypatch.setattr(server, "_fetch", connectors.Fetch(
        httpx.AsyncClient(transport=httpx.MockTransport(capture)), "ua"))
    who, what = "unmistakable.person@example.edu", "zebrafish regeneration"
    srv["as_course"]("bio-101", email=who)
    with caplog.at_level(logging.DEBUG):
        call("search_sources", {"query": what, "shelves": ["crossref", "europepmc", "wikipedia", "openalex", "arxiv"]})
        call("look_up_work", {"identifier": "hep-th/9711200"})
        call("look_up_work", {"identifier": "10.1038/nature00870"})
    assert sent, "nothing went out"
    for url, headers in sent:
        blob = (url + " " + " ".join(f"{k}: {v}" for k, v in headers.items())).lower()
        assert "unmistakable" not in blob and "example.edu" not in blob.replace(
            server.CONTACT.lower(), "")
    logged = caplog.text.lower()
    assert "unmistakable" not in logged and "zebrafish" not in logged


def test_health_names_no_key(srv, monkeypatch):
    from starlette.testclient import TestClient
    monkeypatch.setenv("SOURCES_KEY_OPENALEX", "box-key-value")
    with TestClient(server.build().http_app()) as c:
        r = c.get("/health")
    assert r.status_code == 200 and "box-key-value" not in r.text
    body = r.json()
    assert body["door"] == {"open": False, "shelves": []}
    assert body["connectors"]["openalex"]["box_key"] is True
    assert body["connectors"]["crossref"]["box_key"] is False and body["contact"] is True


# ---------------------------------------------------------------- egress
async def _ask(line, port):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(line.encode() + b"\r\n\r\n")
    await w.drain()
    head = await asyncio.wait_for(r.readline(), 5)
    return r, w, head.decode()


@pytest.fixture
def proxy(monkeypatch):
    monkeypatch.setattr(egress, "ALLOW", {"allowed.example"})

    async def start():
        server_ = await asyncio.start_server(egress.handle, "127.0.0.1", 0)
        return server_, server_.sockets[0].getsockname()[1]
    return start


@pytest.mark.parametrize("line, code", [
    ("GET http://allowed.example/ HTTP/1.1", "405"),
    ("CONNECT allowed.example:80 HTTP/1.1", "403"),
    ("CONNECT other.example:443 HTTP/1.1", "403"),
    ("CONNECT allowed.example.evil.example:443 HTTP/1.1", "403"),
])
def test_the_proxy_refuses_all_but_an_allowed_host_on_443(proxy, line, code):
    async def go():
        s, port = await proxy()
        async with s:
            _, w, head = await _ask(line, port)
            w.close()
            return head
    assert asyncio.run(go()).split()[1] == code


def test_the_proxy_refuses_an_allowed_name_that_resolves_inside(proxy, monkeypatch):
    async def fake(host, port, type=0):
        return [(2, 1, 6, "", ("10.0.0.5", port))]

    async def go():
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake)
        s, port = await proxy()
        async with s:
            _, w, head = await _ask("CONNECT allowed.example:443 HTTP/1.1", port)
            w.close()
            return head
    assert asyncio.run(go()).split()[1] == "403"


def test_the_proxy_tunnels_an_allowed_host(proxy, monkeypatch):
    async def echo(r, w):
        w.write(await r.read(5))
        await w.drain()
        w.close()

    async def go():
        up = await asyncio.start_server(echo, "127.0.0.1", 0)
        monkeypatch.setattr(egress, "UPSTREAM_PORT", up.sockets[0].getsockname()[1])
        monkeypatch.setattr(egress, "public", lambda a: True)

        async def local(host, port, type=0):
            return [(2, 1, 6, "", ("127.0.0.1", port))]
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", local)
        s, port = await proxy()
        async with s, up:
            r, w, head = await _ask("CONNECT allowed.example:443 HTTP/1.1", port)
            await r.readline()      # the blank line after the status
            w.write(b"hello")
            await w.drain()
            back = await asyncio.wait_for(r.read(5), 5)
            w.close()
            return head, back
    head, back = asyncio.run(go())
    assert head.split()[1] == "200" and back == b"hello"


def test_who_chooses_is_worded_for_the_room():
    """Every pillar mounts this service, so the door never hears about a course
    or an instructor, and the tool descriptions assume no classroom."""
    import re
    assert "instructor" in server.chooser("chem101")
    door = server.chooser("")
    assert server.PLATFORM in door
    assert not re.search(r"\b(course|class|instructor|student)", door, re.I)
    for text in server.DESCRIPTIONS.values():
        assert not re.search(r"\b(courses?|class|instructors?|students?)\b", text, re.I), text
    with pytest.raises(Exception) as e:
        asyncio.run(server.search("a@example.edu", [], "q", None, 5, ""))
    assert "instructor" not in str(e.value) and server.PLATFORM in str(e.value)
