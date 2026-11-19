"""The review page (svc/page.py), through the service's own app, signed in
against a fake issuer that signs real ID tokens."""

import html
import json
import re
from contextlib import closing as _closing
import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from conftest import H

ISS, CLIENT, PUBLIC = "https://sso.example.edu/realms/portal", "intake-page", "https://chat.example.edu"
ME, OTHER = "pi@example.edu", "someone@example.edu"
ENV = {"INTAKE_PUBLIC_URL": PUBLIC, "INTAKE_OIDC_ISSUER": ISS, "INTAKE_OIDC_CLIENT_ID": CLIENT,
       "INTAKE_OIDC_CLIENT_SECRET": "s3cret", "INTAKE_SESSION_SECRET": "x" * 40,
       "INTAKE_OFFICE": "the compliance office", "INTAKE_OFFICE_CONTACT": "compliance@example.edu",
       "INTAKE_BANNER": "This is a test portal.", "INTAKE_OFFICE_GROUP": "research-compliance"}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeIssuer:
    """Discovery, the token endpoint and the keys.  `claims` is what the next token says."""

    def __init__(self):
        self.claims, self.key, self.posts = {}, KEY, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={"authorization_endpoint": f"{ISS}/auth", "token_endpoint": f"{ISS}/token",
                                             "jwks_uri": f"{ISS}/certs", "end_session_endpoint": f"{ISS}/logout"})
        if u.endswith("/certs"):
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "use": "sig", "alg": "RS256"}]})
        if u.endswith("/token"):
            self.posts.append(parse_qs(request.content.decode()))
            now = int(time.time())
            tok = jwt.encode({"iss": ISS, "aud": CLIENT, "iat": now, "exp": now + 300, **self.claims},
                             self.key, algorithm="RS256", headers={"kid": "k1"})
            return httpx.Response(200, json={"id_token": tok, "access_token": "unused"})
        return httpx.Response(404)


@pytest.fixture
def rig(svc):
    from svc.page import Page
    from svc.server import build_mcp
    idp = FakeIssuer()
    page = Page(svc, ENV, httpx.MockTransport(idp))
    app = build_mcp(svc, page).http_app(path="/mcp")
    with TestClient(app, base_url=PUBLIC, follow_redirects=False) as c:
        yield c, page, idp, svc


def draft(svc, **values) -> str:
    return re.search(r"/intake/d/([\w-]+)", svc.draft_fields(H(ME), values or {"title": "A", "work": "B"})).group(1)


def sign_in(c, page, email=ME, office=False, name=None):
    from svc.page import SESSION, sign
    s = {"email": email, "name": name or email, "office": office, "csrf": "tok", "exp": time.time() + 600}
    c.cookies.set(SESSION, sign(page.secret, s), domain="chat.example.edu", path="/intake")
    return s["csrf"]


def test_no_session_goes_to_sign_in_and_the_issuer_is_asked_with_pkce(rig):
    c, page, idp, svc = rig
    did = draft(svc)
    r = c.get(f"/intake/d/{did}")
    assert r.status_code == 303 and r.headers["location"] == f"/intake/login?next=%2Fintake%2Fd%2F{did}"
    r = c.get(r.headers["location"])
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert r.headers["location"].startswith(f"{ISS}/auth?")
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == [CLIENT]
    assert q["redirect_uri"] == [f"{PUBLIC}/intake/auth/callback"] and q["scope"] == ["openid email"]


def _through_the_issuer(c, idp, did, **claims):
    r = c.get(f"/intake/login?next=/intake/d/{did}")
    q = parse_qs(urlparse(r.headers["location"]).query)
    idp.claims = {"email": ME, "email_verified": True, "nonce": q["nonce"][0], **claims}
    return c.get(f"/intake/auth/callback?code=abc&state={q['state'][0]}")


def test_a_good_sign_in_lands_on_the_draft(rig):
    c, page, idp, svc = rig
    did = draft(svc)
    r = _through_the_issuer(c, idp, did)
    assert r.status_code == 303 and r.headers["location"] == f"/intake/d/{did}"
    assert "secure" in r.headers["set-cookie"].lower() and "httponly" in r.headers["set-cookie"].lower()
    assert idp.posts[0]["code_verifier"] and idp.posts[0]["client_secret"] == ["s3cret"]
    # RFC 7636: 43 to 128 characters, or a real issuer refuses the exchange.
    assert 43 <= len(idp.posts[0]["code_verifier"][0]) <= 128
    page_ = c.get(f"/intake/d/{did}")
    assert page_.status_code == 200 and "Nothing has been sent." in page_.text


@pytest.mark.parametrize("bad", [{"nonce": "not-this-one"}, {"aud": "another-client"},
                                 {"iss": "https://elsewhere.example.edu"}, {"email": ""},
                                 {"email_verified": False}, {"email_verified": "true"}])
def test_a_token_that_doesnt_check_out_signs_no_one_in(rig, bad):
    c, page, idp, svc = rig
    did = draft(svc)
    r = _through_the_issuer(c, idp, did, **bad)
    assert r.status_code == 400 and "intake_session" not in r.headers.get("set-cookie", "")


def test_a_token_signed_by_another_key_signs_no_one_in(rig):
    c, page, idp, svc = rig
    idp.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    r = _through_the_issuer(c, idp, draft(svc))
    assert r.status_code == 400


def test_a_state_that_isnt_this_sign_ins_is_refused(rig):
    c, page, idp, svc = rig
    c.get("/intake/login")
    r = c.get("/intake/auth/callback?code=abc&state=forged")
    assert r.status_code == 400


def test_sign_in_returns_only_to_a_draft_on_this_host(rig):
    c, page, idp, svc = rig
    for nxt in ("https://evil.example.com/", "//evil.example.com/intake/d/x", "/intake/d//evil"):
        r = c.get("/intake/login?" + "next=" + nxt)
        q = parse_qs(urlparse(r.headers["location"]).query)
        idp.claims = {"email": ME, "email_verified": True, "nonce": q["nonce"][0]}
        back = c.get(f"/intake/auth/callback?code=abc&state={q['state'][0]}")
        assert back.headers["location"] == f"{PUBLIC}/", nxt


def test_someone_elses_draft_names_the_viewer_and_nothing_of_the_draft(rig):
    c, page, idp, svc = rig
    did = draft(svc, title="A secret project title")
    sign_in(c, page, OTHER)
    r = c.get(f"/intake/d/{did}")
    assert r.status_code == 403 and OTHER in r.text
    assert ME not in r.text and "secret project" not in r.text


def test_missing_and_deleted_drafts_are_one_page(rig):
    c, page, idp, svc = rig
    csrf = sign_in(c, page)
    did = draft(svc)
    gone = c.get("/intake/d/no-such-draft")
    assert gone.status_code == 404 and "Nothing was sent" in gone.text
    r = c.post(f"/intake/d/{did}/discard", data={"csrf": csrf})
    assert "Nothing was sent" in r.text
    assert c.get(f"/intake/d/{did}").text == gone.text


def test_the_review_shows_each_state_in_words_and_escapes_what_was_drafted(rig):
    c, page, idp, svc = rig
    sign_in(c, page)
    did = draft(svc, title="<script>alert(1)</script>", work="B")
    t = c.get(f"/intake/d/{did}").text
    assert "<script>alert" not in t and "&lt;script&gt;" in t
    assert t.index("Nothing has been sent.") < t.index("Review what you would send") + 400
    assert "This is a test portal." in t
    assert "0 of 5 confirmed, 3 not answered" in t
    assert "Only you can answer this one." in t and "aren't loaded here yet" in t
    assert 'disabled aria-disabled="true"' in t           # two drafted fields still unconfirmed


def test_confirming_changing_and_sending(rig):
    c, page, idp, svc = rig
    csrf = sign_in(c, page)
    did = draft(svc)
    r = c.post(f"/intake/d/{did}/field/title", data={"csrf": csrf, "op": "confirm", "value": "A"})
    assert r.status_code == 303
    c.post(f"/intake/d/{did}/field/work", data={"csrf": csrf, "op": "confirm", "value": "B, said better"})
    t = c.get(f"/intake/d/{did}").text
    assert "2 of 5 confirmed" in t and "you changed the draft" in t and "disabled" not in t.split("Send it")[1]
    # Counsel's withdrawal sentence sits above the button.
    send = t.split("Send it")[1]
    assert send.index("does not delete what was received") < send.index("Send to the compliance office")
    no = c.post(f"/intake/d/{did}/send", data={"csrf": csrf})
    assert "Tick the box above the button" in no.text
    r = c.post(f"/intake/d/{did}/send", data={"csrf": csrf, "assert": "yes"})
    assert r.status_code == 303
    receipt = c.get(f"/intake/d/{did}").text
    assert "Sent to the compliance office" in receipt and re.search(r"Reference IN-[0-9A-F]{8}", receipt)
    assert "B, said better" in receipt and "Not answered" in receipt and "compliance@example.edu" in receipt
    assert "B</" not in receipt.replace("B, said better", "")       # the agent's draft isn't shown
    # Sent is final: a later post changes nothing.
    c.post(f"/intake/d/{did}/field/title", data={"csrf": csrf, "op": "confirm", "value": "late"})
    assert "late" not in c.get(f"/intake/d/{did}").text


def test_a_post_without_the_sessions_token_changes_nothing(rig):
    c, page, idp, svc = rig
    sign_in(c, page)
    did = draft(svc)
    r = c.post(f"/intake/d/{did}/field/title", data={"op": "confirm", "value": "A"})
    assert r.status_code == 403
    assert "0 of 5 confirmed" in c.get(f"/intake/d/{did}").text


def test_a_box_without_the_settings_says_so_and_the_tools_still_work(svc):
    from svc.page import Page
    from svc.server import build_mcp
    app = build_mcp(svc, Page(svc, {})).http_app(path="/mcp")
    with TestClient(app, base_url=PUBLIC) as c:
        r = c.get("/intake/d/anything")
    assert r.status_code == 503 and "isn't set up" in r.text
    assert "/intake/d/" in svc.draft_fields(H(ME), {"title": "A"})


# ---- signing out, everywhere ---------------------------------------------------------

def test_the_wrong_account_page_signs_out_at_the_issuer_and_comes_back_to_the_link(rig):
    c, page, idp, svc = rig
    did = draft(svc)
    sign_in(c, page, OTHER)
    t = c.get(f"/intake/d/{did}").text
    assert "signs you out of the chat as well" in t and f"/intake/signout?next=%2Fintake%2Fd%2F{did}" in t
    r = c.get(f"/intake/signout?next=/intake/d/{did}")
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert r.headers["location"].startswith(f"{ISS}/logout?")
    assert q["post_logout_redirect_uri"] == [f"{PUBLIC}/intake/d/{did}"] and q["client_id"] == [CLIENT]
    assert 'intake_session=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]
    r = c.get("/intake/signout?next=https://evil.example.com/")
    assert parse_qs(urlparse(r.headers["location"]).query)["post_logout_redirect_uri"] == [f"{PUBLIC}/"]


# ---- the office's page ---------------------------------------------------------------

def _sent(c, page, svc, **values):
    csrf = sign_in(c, page)
    did = draft(svc, **(values or {"title": "A", "work": "B"}))
    for fid, v in (values or {"title": "A", "work": "B, said better"}).items():
        c.post(f"/intake/d/{did}/field/{fid}", data={"csrf": csrf, "op": "confirm", "value": v})
    c.post(f"/intake/d/{did}/field/stands", data={"csrf": csrf, "op": "confirm", "value": "Funded"})
    c.post(f"/intake/d/{did}/send", data={"csrf": csrf, "assert": "yes"})
    return did, re.search(r"IN-[0-9A-F]{8}", c.get(f"/intake/d/{did}").text).group(0)


def test_membership_comes_from_the_groups_claim_at_sign_in(rig):
    c, page, idp, svc = rig
    from svc.page import SESSION, unsign
    _through_the_issuer(c, idp, draft(svc), groups=["/research-compliance"])
    assert unsign(page.secret, c.cookies.get(SESSION))["office"] is True
    c.cookies.clear()
    _through_the_issuer(c, idp, draft(svc), groups=["/someone-else"])
    assert unsign(page.secret, c.cookies.get(SESSION))["office"] is False


def test_only_the_offices_group_opens_the_page(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc)
    sign_in(c, page, OTHER)
    assert c.get("/intake/office").status_code == 403
    r = c.get(f"/intake/office/s/{ref}")
    assert r.status_code == 403 and "B, said better" not in r.text
    with closing(svc) as conn:
        assert conn.execute("SELECT count(*) FROM office_open").fetchone()[0] == 0


def test_the_list_shows_no_field_and_opening_one_is_logged_first(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc, title="A secret title", work="B")
    sign_in(c, page, "officer@example.edu", office=True, name="Casey Officer")
    t = c.get("/intake/office").text
    assert ref in t and ME in t and "Not yet" in t and "secret title" not in t
    one = html.unescape(c.get(f"/intake/office/s/{ref}").text)
    assert "A secret title" in one and "That is logged, as every opening is." in one
    assert "Casey Officer (you)" in one and "as drafted" in one
    assert "the person's own answer; the assistant can't fill this one" in one      # stands, person-only
    with closing(svc) as conn:
        rows = conn.execute("SELECT reader, draft_id FROM office_open").fetchall()
        assert [tuple(r) for r in rows] == [("officer@example.edu", did)]
        # The log keeps who and which, and nothing of what it showed.
        assert "secret" not in str([tuple(r) for r in conn.execute("SELECT * FROM office_open")])
    assert "1 time" in c.get("/intake/office").text


def test_the_log_and_a_withdrawal_request_are_kept_as_written(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc)
    sign_in(c, page, "officer@example.edu", office=True, name="Casey Officer")
    c.get(f"/intake/office/s/{ref}")
    bad = c.post(f"/intake/office/s/{ref}/withdrawal", data={"csrf": "tok", "received_on": "soon",
                                                             "how": "by letter"})
    assert bad.status_code == 400
    ok = c.post(f"/intake/office/s/{ref}/withdrawal", data={"csrf": "tok", "received_on": "2026-11-12",
                                                            "how": "by letter"})
    assert "is recorded" in ok.text and "B, said better" not in ok.text       # no second read
    t = c.get(f"/intake/office/s/{ref}").text
    assert "Requested</span> 12 November 2026, by letter, recorded by Casey Officer" in t
    assert "B, said better" in t                                              # nothing in it changed
    assert "Requested 12 November 2026" in c.get("/intake/office").text
    import sqlite3
    with closing(svc) as conn:
        for sql in ("DELETE FROM office_open", "UPDATE withdrawal SET how='x'", "DELETE FROM withdrawal"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(sql)


def test_the_persons_receipt_tells_their_own_answer_from_the_draft(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc)
    csrf = sign_in(c, page)
    t = c.get(f"/intake/d/{did}").text
    assert "as drafted" in t and "you changed the draft" in t and "only you can answer this one" in t


def closing(svc):
    from svc import drafts
    return _closing(drafts.connect(svc.db_path))


def test_the_offices_two_marks_are_who_will_answer_and_when_a_reply_went(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc)
    sign_in(c, page, "casey@example.edu", office=True, name="Casey Officer")
    ok = c.post(f"/intake/office/s/{ref}/mark", data={"csrf": "tok", "op": "take", "by": "someone@example.edu"})
    assert "You're marked" in html.unescape(ok.text)
    sign_in(c, page, "riley@example.edu", office=True, name="Riley Officer")
    c.post(f"/intake/office/s/{ref}/mark", data={"csrf": "tok", "op": "take"})
    bad = c.post(f"/intake/office/s/{ref}/mark", data={"csrf": "tok", "op": "replied", "replied_on": "2026-11-12",
                                                       "how": "a note under the door"})
    assert bad.status_code == 400
    c.post(f"/intake/office/s/{ref}/mark", data={"csrf": "tok", "op": "replied", "replied_on": "2026-11-12",
                                                 "how": "by letter"})
    lst = c.get("/intake/office").text
    assert "<td>Riley Officer</td><td>12 November 2026</td>" in lst            # the later one on top
    one = html.unescape(c.get(f"/intake/office/s/{ref}").text)
    assert "Riley Officer, since" in one and "12 November 2026, by letter" in one
    with closing(svc) as conn:
        rows = [tuple(r) for r in conn.execute("SELECT kind, by FROM office_mark ORDER BY id")]
        # "Taken" is always the session's own member, whatever the form says; the history stays.
        assert rows == [("taken", "casey@example.edu"), ("taken", "riley@example.edu"),
                        ("replied", "riley@example.edu")]
        import sqlite3
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM office_mark")


def test_the_receipt_shows_what_the_office_recorded_and_never_who(rig):
    c, page, idp, svc = rig
    did, ref = _sent(c, page, svc)
    sign_in(c, page)
    t = html.unescape(c.get(f"/intake/d/{did}").text)
    assert "The office hasn't opened it yet." in t and "A reply to you" not in t
    sign_in(c, page, "casey@example.edu", office=True, name="Casey Officer")
    c.get(f"/intake/office/s/{ref}")
    c.post(f"/intake/office/s/{ref}/mark", data={"csrf": "tok", "op": "replied", "replied_on": "2026-11-12",
                                                 "how": "by email to the person's address"})
    c.post(f"/intake/office/s/{ref}/withdrawal", data={"csrf": "tok", "received_on": "2026-11-12",
                                                       "how": "by letter"})
    sign_in(c, page)
    t = html.unescape(c.get(f"/intake/d/{did}").text)
    assert "The office opened it.  It first did on" in t
    assert "recorded as sent on 12 November 2026, by email to your address" in t
    assert "Your request to withdraw it was recorded, as received on 12 November 2026" in t
    assert "Casey" not in t and "casey@" not in t


def test_the_way_back_lists_a_persons_own_drafts_and_nothing_of_anyone_elses(rig):
    c, page, idp, svc = rig
    r = c.get("/intake/")
    assert r.status_code == 303 and r.headers["location"] == "/intake/login?next=%2Fintake%2F"
    sent, ref = _sent(c, page, svc)
    unsent = draft(svc, title="An unsent title", work="B")                 # the same person's open draft
    svc.draft_fields(H(OTHER), {"title": "Someone else's"})
    sign_in(c, page)
    t = html.unescape(c.get("/intake/").text)
    assert f"/intake/d/{sent}" in t and ref in t and f"/intake/d/{unsent}" in t and "0 of 5 confirmed" in t
    assert "An unsent title" not in t and "Someone else's" not in t
    assert f"{PUBLIC}/intake/" in html.unescape(c.get(f"/intake/d/{unsent}").text)


def test_the_tool_points_at_the_way_back_and_never_reads_a_draft_back(svc):
    wrote = svc.draft_fields(H(ME), {"title": "A secret title"})
    assert "https://chat.example.edu/intake/," in wrote and "works after it is gone" in wrote
    listed = svc.list_fields(H(ME))
    assert "never returns what a draft holds" in listed and "A secret title" not in listed

def test_the_offices_commitments_are_the_boxs_words_and_absent_when_unset(rig, svc):
    from svc.page import Page
    c, page, idp, _ = rig
    did = draft(svc)
    sign_in(c, page)
    bare = html.unescape(c.get(f"/intake/d/{did}").text)
    # What the portal does is said on every box.  What an office does is said
    # only in that office's words, so a box that has none says nothing of it.
    assert "page and to no one else.  The portal tells no chair, dean or sponsor." in bare
    assert "decides what happens next" not in bare and "replies to you" not in bare
    said = Page(svc, {**ENV, "INTAKE_OFFICE_AFTER_SEND": "The office reads it and\n  replies to you <soon>.",
                      "INTAKE_OFFICE_NO_OBLIGATION": "You don't have to send anything."})
    from svc import drafts, fields
    with _closing(drafts.connect(svc.db_path)) as k:
        body = said.review(k, drafts.get(k, did, ME), fields.load(svc.fields_path), {"csrf": "tok"}).body.decode()
    assert "The office reads it and replies to you &lt;soon&gt;." in body                  # one line, escaped
    assert body.index("You don&#x27;t have to send anything.") < body.index("become a record at")
