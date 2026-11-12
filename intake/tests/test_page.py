"""The review page (svc/page.py), through the service's own app, signed in
against a fake issuer that signs real ID tokens."""

import json
import re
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
       "INTAKE_BANNER": "This is a test portal."}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeIssuer:
    """Discovery, the token endpoint and the keys.  `claims` is what the next token says."""

    def __init__(self):
        self.claims, self.key, self.posts = {}, KEY, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={"authorization_endpoint": f"{ISS}/auth", "token_endpoint": f"{ISS}/token",
                                             "jwks_uri": f"{ISS}/certs"})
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


def sign_in(c, page, email=ME):
    from svc.page import SESSION, sign
    s = {"email": email, "csrf": "tok", "exp": time.time() + 600}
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
    idp.claims = {"email": ME, "nonce": q["nonce"][0], **claims}
    return c.get(f"/intake/auth/callback?code=abc&state={q['state'][0]}")


def test_a_good_sign_in_lands_on_the_draft(rig):
    c, page, idp, svc = rig
    did = draft(svc)
    r = _through_the_issuer(c, idp, did)
    assert r.status_code == 303 and r.headers["location"] == f"/intake/d/{did}"
    assert "secure" in r.headers["set-cookie"].lower() and "httponly" in r.headers["set-cookie"].lower()
    assert idp.posts[0]["code_verifier"] and idp.posts[0]["client_secret"] == ["s3cret"]
    page_ = c.get(f"/intake/d/{did}")
    assert page_.status_code == 200 and "Nothing has been sent." in page_.text


@pytest.mark.parametrize("bad", [{"nonce": "not-this-one"}, {"aud": "another-client"},
                                 {"iss": "https://elsewhere.example.edu"}, {"email": ""}])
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
        idp.claims = {"email": ME, "nonce": q["nonce"][0]}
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
    assert "Sending needs your assertion" in no.text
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
