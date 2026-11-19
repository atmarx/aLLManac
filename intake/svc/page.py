"""The review page: where a person reads what the agent drafted, changes it,
confirms each field and sends it (docs/staff-portal-screens.md, section 1).

Served by this service under /intake/ on the chat's host.  Only /intake/
is meant to cross the edge; the tool endpoint (/mcp) stays inside.

Sign-in.  The page is an ordinary web client of the portal's issuer: the
authorization code flow with PKCE, the ID token's signature, issuer,
audience and nonce checked against the issuer's own keys, and the email
claim taken as the person.  A person already signed in to the chat passes
straight through.  The session is a cookie this service signs itself
(HMAC-SHA256), HttpOnly, Secure, SameSite=Lax, scoped to /intake/, for
eight hours.  Every form carries the session's own token as well.

The boundary is the session, not the link: a draft opens only for the
email that made it.  A missing, expired or deleted draft is one page; a
draft that belongs to someone else names the viewer and nothing about the
draft; a sent draft shows its receipt to its owner, and only that.

Plain HTML forms, no script needed (the receipt's print button is the one
line of script, and the browser's own print does the same).  The words are
placeholders from Zoe's mockups until Piper writes them, with counsel's
sentence on withdrawal before the button (2026-11-12).

Configuration, from the environment, all required for the page to serve:
  INTAKE_PUBLIC_URL         the chat's address as a person reaches it
  INTAKE_OIDC_ISSUER        the portal's issuer (the realm's URL)
  INTAKE_OIDC_CLIENT_ID     this page's client at the issuer
  INTAKE_OIDC_CLIENT_SECRET its secret (empty for a public client)
  INTAKE_SESSION_SECRET     signs the session cookie; 32 bytes or more
  INTAKE_OFFICE             the office a submission goes to, as a reader names it
  INTAKE_OFFICE_CONTACT     where a person writes about something they sent
and optional:
  INTAKE_OFFICE_AFTER_SEND     what the office does once it receives one, as its own
                               commitments; shown above the send button and on the
                               receipt.  Unset, the page says only what the portal does
  INTAKE_OFFICE_NO_OBLIGATION  whether a person has to send anything, in the office's
                               words; shown above the send button.  Unset, not shown
  INTAKE_BANNER             a test portal's banner text; empty means none
  INTAKE_EMAIL_CLAIM        the claim that names the person (default email)
  INTAKE_OFFICE_GROUP       the office's group at the issuer; unset, the office's
                            page (/intake/office) is closed to everyone
  INTAKE_GROUPS_CLAIM       the ID token's claim listing groups (default groups)
Unset, the page answers that it isn't set up here, and the tools still work.
"""

import base64
import datetime as dt
import hashlib
import hmac
import html
import json
import os
import secrets
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
import jwt

from . import drafts, fields as F, office as O, words

SESSION, HANDSHAKE = "intake_session", "intake_signin"
SESSION_SECONDS, HANDSHAKE_SECONDS = 8 * 3600, 600
CSS = (Path(__file__).with_name("portal.css")).read_text()
REQUIRED = ("INTAKE_PUBLIC_URL", "INTAKE_OIDC_ISSUER", "INTAKE_OIDC_CLIENT_ID", "INTAKE_SESSION_SECRET",
            "INTAKE_OFFICE", "INTAKE_OFFICE_CONTACT")


def e(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


# ---- the signed cookie ----------------------------------------------------------------

def sign(secret: bytes, payload: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    return body + "." + hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()


def unsign(secret: bytes, value: str | None, now: float | None = None) -> dict | None:
    if not value or "." not in value:
        return None
    body, mac = value.rsplit(".", 1)
    if not hmac.compare_digest(mac, hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    return data if isinstance(data, dict) and data.get("exp", 0) > (now or time.time()) else None


# ---- the issuer ----------------------------------------------------------------------

class Issuer:
    """The portal's issuer, as this page's client.  `transport` is for tests."""

    def __init__(self, issuer: str, client_id: str, client_secret: str, redirect_uri: str, transport=None):
        self.issuer, self.client_id, self.secret = issuer.rstrip("/"), client_id, client_secret
        self.redirect_uri, self.transport = redirect_uri, transport
        self._meta = self._keys = None

    def _client(self):
        return httpx.AsyncClient(transport=self.transport, timeout=10)

    async def meta(self) -> dict:
        if self._meta is None:
            async with self._client() as c:
                r = await c.get(f"{self.issuer}/.well-known/openid-configuration")
                r.raise_for_status()
                self._meta = r.json()
        return self._meta

    async def authorize_url(self, state: str, nonce: str, verifier: str) -> str:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        q = {"response_type": "code", "client_id": self.client_id, "redirect_uri": self.redirect_uri,
             "scope": "openid email", "state": state, "nonce": nonce, "code_challenge": challenge,
             "code_challenge_method": "S256"}
        return (await self.meta())["authorization_endpoint"] + "?" + urlencode(q)

    async def claims(self, code: str, verifier: str, nonce: str) -> dict:
        """Trade the code for tokens and return the ID token's claims, checked."""
        m = await self.meta()
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri,
                "client_id": self.client_id, "code_verifier": verifier}
        if self.secret:
            form["client_secret"] = self.secret
        async with self._client() as c:
            r = await c.post(m["token_endpoint"], data=form)
            r.raise_for_status()
            token = r.json()["id_token"]
            if self._keys is None:
                k = await c.get(m["jwks_uri"])
                k.raise_for_status()
                self._keys = jwt.PyJWKSet.from_dict(k.json())
        kid = jwt.get_unverified_header(token).get("kid")
        key = next((k for k in self._keys.keys if k.key_id == kid), None)
        if key is None:
            raise jwt.InvalidTokenError("no key at the issuer matches the token")
        got = jwt.decode(token, key.key, algorithms=["RS256", "ES256", "PS256"], audience=self.client_id,
                         issuer=self.issuer)
        if not hmac.compare_digest(str(got.get("nonce", "")), nonce):
            raise jwt.InvalidTokenError("the token's nonce is not this sign-in's")
        return got


# ---- the page ------------------------------------------------------------------------

class Page:
    def __init__(self, svc, env: dict | None = None, transport=None):
        env = os.environ if env is None else env
        self.svc = svc
        self.missing = [k for k in REQUIRED if not env.get(k)]
        if len(env.get("INTAKE_SESSION_SECRET", "")) < 32 and "INTAKE_SESSION_SECRET" not in self.missing:
            self.missing.append("INTAKE_SESSION_SECRET (32 characters or more)")
        self.public = env.get("INTAKE_PUBLIC_URL", "").rstrip("/")
        self.secret = env.get("INTAKE_SESSION_SECRET", "").encode()
        self.office, self.contact = env.get("INTAKE_OFFICE", ""), env.get("INTAKE_OFFICE_CONTACT", "")
        self.banner = env.get("INTAKE_BANNER", "")
        # The office's own commitments.  The page never writes one for an office:
        # unset, it says what the portal does with a submission and stops there.
        self.after_send = " ".join(env.get("INTAKE_OFFICE_AFTER_SEND", "").split())
        self.no_obligation = " ".join(env.get("INTAKE_OFFICE_NO_OBLIGATION", "").split())
        self.claim = env.get("INTAKE_EMAIL_CLAIM") or "email"
        self.group = env.get("INTAKE_OFFICE_GROUP", "").strip().strip("/")
        self.groups_claim = env.get("INTAKE_GROUPS_CLAIM") or "groups"
        self.tz = ZoneInfo(svc.tz or "UTC")
        self.issuer = Issuer(env.get("INTAKE_OIDC_ISSUER", ""), env.get("INTAKE_OIDC_CLIENT_ID", ""),
                             env.get("INTAKE_OIDC_CLIENT_SECRET", ""), f"{self.public}/intake/auth/callback",
                             transport)

    # -- frame --

    def frame(self, title: str, body: str, status: int = 200, cookies=()):
        from starlette.responses import HTMLResponse
        banner = f'<div class="invented" role="note">{e(self.banner)}</div>' if self.banner else ""
        doc = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
               f'<meta name="viewport" content="width=device-width, initial-scale=1">'
               f'<meta name="robots" content="noindex"><title>{e(title)}</title><style>{CSS}</style></head>'
               f'<body>{banner}<main>{body}</main></body></html>')
        r = HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store",
                                                             "Referrer-Policy": "no-referrer"})
        for set_cookie in cookies:
            set_cookie(r)
        return r

    def note(self, title: str, *paras: str, status: int = 200):
        return self.frame(title, f"<h1>{e(title)}</h1>" + "".join(f"<p>{p}</p>" for p in paras), status)

    def unset(self):
        return self.note("This page isn't set up here",
                         "The review page isn't set up on this portal yet, so nothing can be reviewed or "
                         "sent from here.  Nothing you drafted is lost: it stays until its date.  The people "
                         "who run the portal can set it up; nothing you did caused this.", status=503)

    def gone(self):
        return self.note("This draft is gone", "Nothing was sent.  Start again from the chat.",
                         f'<a href="{e(self.public or "/")}/">Back to the chat</a>', status=404)

    def wrong_account(self, viewer: str, back: str):
        return self.note("This link isn't for your account",
                         "Drafts can only be opened by the person who made them, signed in as themselves.  "
                         f"You're signed in as <strong>{e(viewer)}</strong>.",
                         "If someone sent you this link, nothing in it was shown to you.",
                         "If this is your draft, sign in with the account you used in the chat.  This signs you "
                         "out of the chat as well.",
                         f'<a class="button" href="/intake/signout?{urlencode({"next": back})}">Sign out and sign '
                         f'in as someone else</a>', status=403)

    # -- session --

    def session(self, request) -> dict | None:
        return unsign(self.secret, request.cookies.get(SESSION))

    def _cookie(self, name, value, max_age):
        def set_cookie(r):
            r.set_cookie(name, value, max_age=max_age, path="/intake", secure=True, httponly=True, samesite="lax")
        return set_cookie

    def to_signin(self, request):
        from starlette.responses import RedirectResponse
        return RedirectResponse("/intake/login?" + urlencode({"next": request.url.path}), status_code=303)

    @staticmethod
    def here(nxt: str) -> str:
        """A path on this page to come back to, or "": never an open redirect."""
        ok = (nxt == "/intake/" or nxt.startswith(("/intake/d/", "/intake/office"))) and "//" not in nxt \
            and "\\" not in nxt
        return nxt if ok and all(ch.isalnum() or ch in "/-_" for ch in nxt) else ""

    async def login(self, request):
        from starlette.responses import RedirectResponse
        if self.missing:
            return self.unset()
        nxt = self.here(request.query_params.get("next", "")) or f"{self.public}/"
        state, nonce = (secrets.token_urlsafe(24) for _ in range(2))
        # RFC 7636: a PKCE verifier is 43 to 128 characters.  Keycloak refuses
        # a shorter one at the token endpoint ("invalid_code_verifier"), and
        # token_urlsafe(24) is 32.  48 bytes is 64 characters.
        verifier = secrets.token_urlsafe(48)
        try:
            url = await self.issuer.authorize_url(state, nonce, verifier)
        except httpx.HTTPError:
            return self.note("Sign-in can't be reached", "The sign-in service didn't answer, so this page "
                             "can't check who you are.  Try again shortly.", status=503)
        r = RedirectResponse(url, status_code=303)
        self._cookie(HANDSHAKE, sign(self.secret, {"state": state, "nonce": nonce, "verifier": verifier,
                                                   "next": nxt, "exp": time.time() + HANDSHAKE_SECONDS}),
                     HANDSHAKE_SECONDS)(r)
        return r

    async def callback(self, request):
        from starlette.responses import RedirectResponse
        if self.missing:
            return self.unset()
        hs = unsign(self.secret, request.cookies.get(HANDSHAKE))
        q = request.query_params
        if not hs or not q.get("code") or not hmac.compare_digest(q.get("state", ""), hs["state"]):
            return self.note("Sign-in didn't finish", "This sign-in started somewhere else or took too long.  "
                             '<a href="/intake/login">Sign in again</a>.', status=400)
        try:
            claims = await self.issuer.claims(q["code"], hs["verifier"], hs["nonce"])
        except (httpx.HTTPError, jwt.InvalidTokenError, KeyError, ValueError):
            return self.note("Sign-in didn't finish", "The sign-in service's answer couldn't be checked, so "
                             'you aren\'t signed in here.  <a href="/intake/login">Sign in again</a>.', status=400)
        email = str(claims.get(self.claim) or "").strip().lower()
        # A draft's privacy is keyed on this string, so an address the issuer
        # hasn't verified is no identity (Vex, 2026-11-19).  Today the realm
        # lock stops a person editing their own email; this stops the page
        # depending on that, the day a second IdP or another flow arrives.
        if self.claim == "email" and claims.get("email_verified") is not True:
            return self.note("Sign-in didn't finish", "Your account's email address hasn't been verified, so "
                             "this page can't match it to a draft.  The people who run the portal can fix "
                             "that.", status=400)
        if not email:
            return self.note("Sign-in didn't finish", "Your account didn't say which email it is, so this page "
                             "can't match it to a draft.  The people who run the portal can fix that.",
                             status=400)
        r = RedirectResponse(hs["next"], status_code=303)
        groups = claims.get(self.groups_claim) or []
        groups = [groups] if isinstance(groups, str) else groups
        member = bool(self.group) and self.group in {str(g).strip().strip("/") for g in groups}
        name = str(claims.get("name") or claims.get("preferred_username") or email)
        self._cookie(SESSION, sign(self.secret, {"email": email, "name": name, "office": member,
                                                 "csrf": secrets.token_urlsafe(24),
                                                 "exp": time.time() + SESSION_SECONDS}), SESSION_SECONDS)(r)
        r.delete_cookie(HANDSHAKE, path="/intake")
        return r

    async def signout(self, request):
        """Out of the page and out at the issuer, so the chat's sign-in ends too,
        then back to the link (screens, section 3)."""
        from starlette.responses import RedirectResponse
        back = self.public + (self.here(request.query_params.get("next", "")) or "/")
        try:
            end = (await self.issuer.meta()).get("end_session_endpoint") if not self.missing else None
        except httpx.HTTPError:
            end = None
        if end:
            r = RedirectResponse(end + "?" + urlencode({"client_id": self.issuer.client_id,
                                                        "post_logout_redirect_uri": back}), status_code=303)
        else:
            r = self.note("Signed out of this page",
                          "Your sign-in to this page has ended, but the sign-in service couldn't be reached to "
                          "end the chat's.  Sign out of the chat as well, then open the link again.")
        r.delete_cookie(SESSION, path="/intake")
        return r

    # -- the draft --

    def _open(self, c, draft_id: str, who: str):
        """(draft, None) for its owner, else (None, the page to show)."""
        drafts.sweep(c)
        d = c.execute("SELECT * FROM draft WHERE id=?", (draft_id,)).fetchone()
        if d is None:
            return None, self.gone()
        if d["owner"] != who:
            return None, self.wrong_account(who, f"/intake/d/{draft_id}")
        return d, None

    async def mine(self, request):
        """The person's own drafts and what they sent: the way back to a draft
        once the conversation that linked it is gone (counsel and research
        compliance, 2026-11-12).  Theirs only, and no field's text."""
        if self.missing:
            return self.unset()
        s = self.session(request)
        if not s:
            return self.to_signin(request)
        with closing(drafts.connect(self.svc.db_path)) as c:
            drafts.sweep(c)
            fl = F.load(self.svc.fields_path)
            rows = c.execute("SELECT * FROM draft WHERE owner=? ORDER BY COALESCE(sent_at, created_at) DESC",
                             (s["email"],)).fetchall()
            items = []
            for d in rows:
                if d["sent_at"]:
                    items.append(f'<li><a href="/intake/d/{e(d["id"])}">Sent {e(self.short(d["sent_at"]))}, '
                                 f'reference {e(d["reference"])}</a></li>')
                else:
                    st = drafts.rows(c, d["id"], fl)
                    done = sum(r["state"] == "confirmed" for r in st)
                    items.append(f'<li><a href="/intake/d/{e(d["id"])}">Not sent: started '
                                 f'{e(self._day(d["created_at"]))}, {done} of {len(st)} confirmed</a>.  '
                                 f'Deleted on its own on {e(self._day(d["expires_at"]))} unless you send it.</li>')
        body = (f'<h1>Your drafts</h1><div class="where" role="status"><strong>Only your account can open '
                f'these.</strong>  This list is how to get back to a draft after the conversation that made it '
                f'is gone.</div>'
                + (f'<ul>{"".join(items)}</ul>' if items else "<p>You have no drafts, sent or unsent.</p>")
                + f'<p class="fine">Signed in as {e(s["email"])}.  Each conversation with the assistant starts '
                  f'its own draft.  An assistant adds only to the draft its own conversation started, and never '
                  f'shows you what one holds: that is this page.</p>'
                  f'<p><a href="{e(self.public or "")}/">Back to the chat</a></p>')
        return self.frame(f"Your drafts · {self.office}", body)

    async def view(self, request):
        if self.missing:
            return self.unset()
        s = self.session(request)
        if not s:
            return self.to_signin(request)
        with closing(drafts.connect(self.svc.db_path)) as c:
            d, page = self._open(c, request.path_params["draft"], s["email"])
            if page:
                return page
            fl = F.load(self.svc.fields_path)
            return self.receipt(c, d, fl) if d["sent_at"] else self.review(c, d, fl, s)

    async def act(self, request):
        """Every post: one field's op, send, or discard.  Each is the person's own act."""
        from starlette.responses import RedirectResponse
        if self.missing:
            return self.unset()
        s = self.session(request)
        if not s:
            return self.to_signin(request)
        form = await request.form()
        if not hmac.compare_digest(str(form.get("csrf", "")), s["csrf"]):
            return self.note("That didn't go through", "This page was open too long, or came from somewhere "
                             "else.  Reload it and try again; nothing was changed.", status=403)
        did, what = request.path_params["draft"], request.path_params["what"]
        here = f"/intake/d/{did}"
        with closing(drafts.connect(self.svc.db_path)) as c:
            d, page = self._open(c, did, s["email"])
            if page:
                return page
            if d["sent_at"]:
                return RedirectResponse(here, status_code=303)
            fl = F.load(self.svc.fields_path)
            by = {f["id"]: f for f in fl}
            who = s["email"]
            try:
                if what == "discard":
                    drafts.delete(c, did, who)
                    return self.note("This draft is gone", "Nothing was sent.  It was deleted just now, at "
                                     "your word.", f'<a href="{e(self.public or "/")}/">Back to the chat</a>')
                if what == "send":
                    drafts.submit(c, did, who, fl, asserted=form.get("assert") == "yes")
                    return RedirectResponse(here, status_code=303)
                f = by.get(what.removeprefix("field/")) if what.startswith("field/") else None
                if f is None:
                    return self.gone()
                op = form.get("op", "")
                if op == "restore":
                    drafts.put_draft_back(c, did, who, f)
                elif op == "edit":
                    cur = next(r for r in drafts.rows(c, did, fl) if r["id"] == f["id"])
                    drafts.person_set(c, did, who, f, cur["value"] or "")
                elif op == "confirm":
                    value = str(form.get("value") or "")
                    drafts.person_set(c, did, who, f, value)
                    if drafts._norm(value):
                        drafts.confirm(c, did, who, f)
                else:
                    return self.gone()
            except drafts.Blocked as b:
                return self.review(c, d, fl, s, notice=str(b))
            except drafts.Gone:
                return self.gone()
            return RedirectResponse(f"{here}#f-{what.removeprefix('field/')}", status_code=303)

    # -- what the person reads --

    def _at(self, iso: str | None) -> str:
        if not iso:
            return ""
        t = dt.datetime.fromisoformat(iso).astimezone(self.tz)
        return f"{t.hour % 12 or 12}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}"

    def _day(self, iso: str) -> str:
        return words.day(dt.datetime.fromisoformat(iso).astimezone(self.tz).date())

    def _text(self, v) -> str:
        return "<br>".join(e(line) for line in str(v or "").splitlines())

    def _control(self, f, value, fid) -> str:
        v = value or ""
        if f["kind"] == "long":
            return f'<textarea id="{fid}" name="value">{e(v)}</textarea>'
        if f["kind"] == "date":
            return f'<input type="date" id="{fid}" name="value" value="{e(v)}">'
        if f["kind"] == "choice":
            def li(o):
                on = " checked" if o == v else ""
                return f'<li><label><input type="radio" name="value" value="{e(o)}"{on}> {e(o)}</label></li>'
            items = "".join(li(o) for o in f["options"])
            if f["options_from"] and not f["options"]:
                items += '<li class="fine">The rule\'s own choices aren\'t loaded here yet.</li>'
            if f["always_last"]:
                items += '<li role="separator"><hr></li>' + "".join(li(o) for o in f["always_last"])
            return f'<ul class="choices" id="{fid}">{items}</ul>'
        return f'<input type="text" id="{fid}" name="value" value="{e(v)}">'

    def _field(self, did, r, csrf) -> str:
        fid = f"f-{r['id']}"
        head = f'<form method="post" action="/intake/d/{e(did)}/field/{e(r["id"])}">' \
               f'<input type="hidden" name="csrf" value="{e(csrf)}">'
        state = r["state"]
        asks = f'<p class="asks">{e(r["asks"])}</p>' if r["asks"] else ""
        if r["person_only"]:
            asks += ('<p class="asks">Only you can answer this one.  The assistant does not fill it in or '
                     'suggest an answer.</p>')
        if state == "confirmed":
            how = "you changed the draft" if r["changed"] else "as drafted" if r["draft_value"] else "your answer"
            return (f'{head}<fieldset class="field" id="{fid}"><legend>{e(r["label"])}</legend>'
                    f'<p>{self._text(r["value"])}</p><div class="meta">'
                    f'<span class="chip ok">Confirmed {e(self._at(r["confirmed_at"]))}</span><span>{e(how)}</span>'
                    f'<button type="submit" name="op" value="edit" class="quiet">Edit</button></div>'
                    f'</fieldset></form>')
        if state == "not answered":
            return (f'{head}<fieldset class="field unanswered"><legend><label for="{fid}">{e(r["label"])}'
                    f'</label></legend>{asks}<p class="asks">Nothing was drafted for this one.  Fill '
                    f'it in if you know it, or leave it.  A blank field is sent as "not answered".</p>'
                    f'{self._control(r, "", fid)}<div class="meta"><span class="chip plain">Not answered</span>'
                    f'<button type="submit" name="op" value="confirm">Save this answer</button></div>'
                    f'</fieldset></form>')
        draft = ""
        if state == "changed" and r["draft_value"]:
            draft = (f'<details class="draft"><summary>Changed from the draft.  Show the draft</summary>'
                     f'<blockquote>{self._text(r["draft_value"])}</blockquote>'
                     f'<button type="submit" name="op" value="restore" class="quiet">Put the draft back</button>'
                     f'</details>')
        same = "" if state == "changed" else "<span>As drafted</span>"
        return (f'{head}<fieldset class="field"><legend><label for="{fid}">{e(r["label"])}</label></legend>'
                f'{asks}{self._control(r, r["value"], fid)}{draft}<div class="meta">'
                f'<span class="chip wait">Not confirmed</span>{same}'
                f'<button type="submit" name="op" value="confirm">This is right</button></div></fieldset></form>')

    def review(self, c, d, fl, s, notice: str = ""):
        did, csrf = d["id"], s["csrf"]
        rows = drafts.rows(c, did, fl)
        done = sum(r["state"] == "confirmed" for r in rows)
        blank = [r for r in rows if r["state"] == "not answered"]
        left = [r for r in rows if r["state"] in ("drafted", "changed")]
        sending = len(rows) - len(blank)
        office = e(self.office)
        where = (f'<div class="where" role="status"><strong>Nothing has been sent.</strong>  This is a draft, '
                 f'and only your account can open it.  You can close this page, or the chat, and nothing goes '
                 f'anywhere.  The draft is deleted on {e(self._day(d["expires_at"]))} if you don\'t send it.  To '
                 f'come back to it after the chat is gone, <a href="/intake/">your drafts</a> are listed at '
                 f'{e(self.public)}/intake/.  '
                 f'{done} of {len(rows)} confirmed, {len(blank)} not answered.</div>')
        told = f'<p class="where" role="alert">{e(notice)}</p>' if notice else ""
        lede = ("<p class=\"lede\">The assistant drafted some of these fields from what you told it.  Check "
                "each one, and change anything that isn't how you would put it.  The office receives only "
                "these fields, as you confirm them.  It never receives the conversation, or a draft you "
                "replaced.</p>")
        body = "".join(self._field(did, r, csrf) for r in rows)
        before = ""
        if left:
            before += ("Before you can send: confirm " + ", ".join(
                f'<a href="#f-{e(r["id"])}">{e(r["label"])}</a>' for r in left) + ".<br>")
        if blank:
            before += 'Will go as "not answered": ' + ", ".join(e(r["label"]) for r in blank) + "."
        off = ' disabled aria-disabled="true" aria-describedby="outstanding"' if left else ""
        free = f'<p class="sentence">{e(self.no_obligation)}</p>' if self.no_obligation else ""
        after = f'<p class="sentence">{e(self.after_send)}</p>' if self.after_send else ""
        send = (f'<form method="post" action="/intake/d/{e(did)}/send" class="assert">'
                f'<input type="hidden" name="csrf" value="{e(csrf)}"><h2 style="margin-top:0">Send it</h2>{free}'
                f'<p class="sentence">When you send this, these {sending} field{"s" if sending != 1 else ""} '
                f'become a record at {office}, under your email address.  This goes to {office}\'s page '
                f'and to no one else.  The portal tells no chair, dean or sponsor.  What the office does with '
                f'it is under the institution\'s records rules.</p>{after}'
                f'<p class="sentence">Closing the chat afterwards does not withdraw it.  Asking to withdraw it '
                f'is a request to the office.  It does not delete what was received.</p>'
                f'<div class="outstanding" id="outstanding" role="status">{before}</div>'
                f'<label style="display:flex;gap:0.6rem;align-items:baseline;margin:1rem 0">'
                f'<input type="checkbox" name="assert" value="yes"{off}><span>I have read every field above.  '
                f'They say what I mean, and I am sending them to {office}.</span></label>'
                f'<div class="actions"><button type="submit" class="primary"{off}>Send to {office}</button>'
                f'<a href="{e(self.public or "")}/">Not now: back to the chat</a>'
                f'<button type="submit" formaction="/intake/d/{e(did)}/discard" class="quiet">'
                f'Delete this draft now</button></div></form>')
        return self.frame(f"Review before you send · {self.office}",
                          f"<h1>Review what you would send to {office}</h1>{where}{told}{lede}{body}{send}")

    def _received(self, c, did, fl, office: bool) -> str:
        """What the office received, field by field, in the receipt's layout."""
        drafted = {r["id"]: r["had_draft"] for r in drafts.rows(c, did, fl)}
        only = {f["id"] for f in fl if f["person_only"]}
        items = ""
        for r in drafts.submission(c, did, fl):
            if not r["answered"]:
                items += f'<dt>{e(r["label"])}</dt><dd><em>Not answered</em></dd>'
                continue
            if r["id"] in only:
                how = ("the person's own answer; the assistant can't fill this one" if office
                       else "only you can answer this one")
            elif r["changed"]:
                how = "changed from the draft by the person" if office else "you changed the draft"
            elif drafted[r["id"]]:
                how = "as drafted"
            else:
                how = "the person's own answer" if office else "your answer"
            items += (f'<dt>{e(r["label"])}</dt><dd>{self._text(r["value"])}<span class="fine">  Confirmed '
                      f'{e(self._at(r["confirmed_at"]))} · {e(how)}</span></dd>')
        return f'<dl class="record">{items}</dl>'

    def _recorded(self, c, did) -> str:
        """What the office recorded about this submission, never which member."""
        r = O.for_the_person(c, did)
        opened = (f"The office opened it.  It first did on {e(self._day(r['first_opened']))}."
                  if r["first_opened"] else "The office hasn't opened it yet.")
        lines = [opened]
        if r["replied_on"]:
            lines.append(f"A reply to you was recorded as sent on {e(words.day(words.parse(r['replied_on'])))}, "
                         f"{e(r['replied_how'])}.  If it hasn't reached you, write to {e(self.contact)} and quote "
                         f"the reference.")
        if r["withdrawal"]:
            lines.append(f"Your request to withdraw it was recorded, as received on "
                         f"{e(words.day(words.parse(r['withdrawal'])))}.  It changes nothing in what the office "
                         f"received.")
        return ('<h2>What the office has recorded</h2>' + "".join(f"<p>{x}</p>" for x in lines)
                + '<p class="fine">This page shows that the office did these things, not who in it did.  It '
                  'promises no date.</p>')

    def receipt(self, c, d, fl):
        office = e(self.office)
        after = f"<p>{e(self.after_send)}</p>" if self.after_send else ""
        body = (f'<h1>Sent to {office}</h1><div class="where done" role="status"><strong>Received '
                f'{e(self._day(d["sent_at"]))}, {e(self._at(d["sent_at"]))}.  Reference {e(d["reference"])}.'
                f'</strong>  Keep the reference.  Nothing else is needed from you now.</div>'
                f'<h2>What happens next</h2><p>It is with {office} now, and it went to no one else.  The '
                f'portal has told no chair, dean or sponsor.  To ask about it, write to {e(self.contact)} '
                f'and quote the reference.</p>{after}<p>Your '
                f'conversation with the assistant was not sent and is not part of this record.  Neither is '
                f'any draft text you replaced.  If you want to change something you sent, write to '
                f'{e(self.contact)} and quote the reference.  Asking to withdraw it is a request to the '
                f'office.  It does not delete what was received.  This page can\'t be edited now.</p>'
                f'{self._recorded(c, d["id"])}'
                f'<h2>What the office received</h2><p class="fine">This is yours to keep: select it and copy it, '
                f'or print it.</p>{self._received(c, d["id"], fl, office=False)}<div class="actions">'
                f'<button type="button" onclick="window.print()">Print or save a copy</button>'
                f'<a href="{e(self.public or "")}/">Back to the chat</a></div>')
        return self.frame(f"Sent · {self.office}", body)


    # ---- the office's page (svc/office.py; screens, section 5) -----------------------

    def office_session(self, request):
        """(session, None) for a member of the office's group, else (None, the page)."""
        if self.missing:
            return None, self.unset()
        s = self.session(request)
        if not s:
            return None, self.to_signin(request)
        if not self.group or not s.get("office"):
            return None, self.note(
                "This page is for the office",
                f"It shows what people sent to {e(self.office)}, so only that office's group can open it.  "
                f"You're signed in as <strong>{e(s['email'])}</strong>.",
                "If you are in that group and still see this, sign out and in again: membership is read when "
                "you sign in.", status=403)
        return s, None

    def short(self, iso: str) -> str:
        t = dt.datetime.fromisoformat(iso).astimezone(self.tz)
        return f"{words.day(t.date())}, {self._at(iso)}"

    async def office_list(self, request):
        s, page = self.office_session(request)
        if page:
            return page
        with closing(drafts.connect(self.svc.db_path)) as c:
            rows = O.sent(c)
        trs = "".join(
            f'<tr><td><a href="/intake/office/s/{e(r["reference"])}">{e(r["reference"])}</a></td>'
            f'<td>{e(self.short(r["sent_at"]))}</td><td>{e(r["owner"])}</td><td>{e(r["taken_by"] or "")}</td>'
            f'<td>{e(words.day(words.parse(r["replied_on"]))) if r["replied_on"] else ""}</td>'
            f'<td>{"Requested " + e(words.day(words.parse(r["withdrawal"]))) if r["withdrawal"] else ""}</td>'
            f'<td>{"Not yet" if not r["opened"] else e(str(r["opened"]) + (" time, " if r["opened"] == 1 else " times, last ") + words.day(dt.datetime.fromisoformat(r["last_opened"]).astimezone(self.tz).date()))}</td></tr>'
            for r in rows) or '<tr><td colspan="7">Nothing has been sent yet.</td></tr>'
        body = (f'<h1>Submissions received</h1><div class="where"><strong>Signed in as {e(s["name"])}, in '
                f'{e(self.office)}\'s group.</strong>  Opening a submission is logged: who opened which, and '
                f'when.  The log never records what it showed.</div><table><thead><tr><th>Reference</th>'
                f'<th>Sent</th><th>From</th><th>Taken by</th><th>Replied</th><th>Withdrawal</th>'
                f'<th>Opened by the office</th></tr></thead>'
                f'<tbody>{trs}</tbody></table><p class="fine">This list shows no field from any submission.  '
                f'To read one, open it.</p>')
        return self.frame(f"Submissions received · {self.office}", body)

    async def office_one(self, request):
        s, page = self.office_session(request)
        if page:
            return page
        ref = request.path_params["ref"]
        with closing(drafts.connect(self.svc.db_path)) as c:
            d = O.by_reference(c, ref)
            if d is None:
                return self.note("No submission has that reference",
                                 '<a href="/intake/office">Submissions received</a>', status=404)
            at = O.opened(c, d["id"], s["email"], s["name"])     # logged before anything of it is read
            fl = F.load(self.svc.fields_path)
            received = self._received(c, d["id"], fl, office=True)
            ws = O.withdrawals(c, d["id"])
            log = O.openings(c, d["id"])
            taken, replied = O.latest(c, d["id"])
        wl = "".join(f'<p><span class="chip wait">Requested</span> {e(words.day(words.parse(w["received_on"])))}, '
                     f'{e(w["how"])}, recorded by {e(w["recorded_by_name"])}.</p>' for w in ws) \
            or "<p>No withdrawal has been requested.</p>"
        how = "".join(f'<option value="{e(h)}">{e(h[0].upper() + h[1:])}</option>' for h in O.HOW)
        form = (f'<form method="post" action="/intake/office/s/{e(ref)}/withdrawal"><input type="hidden" '
                f'name="csrf" value="{e(s["csrf"])}"><fieldset class="field"><legend>Record a withdrawal '
                f'request</legend><label>The date it reached the office <input type="date" name="received_on">'
                f'</label> <label>How it came <select name="how">{how}</select></label><div class="meta">'
                f'<button type="submit">Record it</button></div></fieldset></form>')
        tk = (f'{e(taken["by_name"])}, since {e(self.short(taken["at"]))}<span class="fine">  Set by '
              f'{e(taken["by_name"])}.  Only the member who will answer sets it, for themselves.</span>'
              if taken else "No one yet")
        rp = (f'{e(words.day(words.parse(replied["on_date"])))}, {e(replied["how"])}<span class="fine">  Recorded '
              f'by {e(replied["by_name"])}</span>' if replied else "Not yet")
        reply_how = "".join(f'<option value="{e(h)}">{e(h[0].upper() + h[1:])}</option>' for h in O.REPLY_HOW)
        marks = (f'<h2>The office\'s marks</h2><dl class="record"><dt>Taken by</dt><dd>{tk}</dd><dt>Replied</dt>'
                 f'<dd>{rp}</dd></dl><form method="post" action="/intake/office/s/{e(ref)}/mark">'
                 f'<input type="hidden" name="csrf" value="{e(s["csrf"])}"><fieldset class="field"><legend>Mark it'
                 f'</legend><div class="actions" style="margin-top:0"><button type="submit" name="op" value="take">'
                 f'I\'ll answer this one</button></div><p style="margin:1rem 0 0.4rem">Record a reply: <label>the '
                 f'date <input type="date" name="replied_on"></label> <label>how <select name="how">{reply_how}'
                 f'</select></label> <button type="submit" name="op" value="replied">Record it</button></p>'
                 f'</fieldset></form><p class="fine">Two marks and no words: who will answer, and when a reply '
                 f'went.  No outcome and no note.  A determination lives in the office\'s own records, never on a '
                 f'page built to show what a person sent.  Every mark stays; a later one shows on top of an '
                 f'earlier one, and the history is kept.</p>')
        opens = "".join(f'<tr><td>{e(self.short(o["at"]))}</td><td>{e(o["reader_name"])}'
                        f'{" (you)" if o["reader"] == s["email"] and o["at"] == at else ""}</td></tr>' for o in log)
        body = (f'<p class="fine" style="margin:0 0 0.4rem"><a href="/intake/office">Submissions received</a> ›'
                f'</p><h1>{e(ref)}</h1><div class="where"><strong>Sent by {e(d["owner"])}, '
                f'{e(self.short(d["sent_at"]))}.</strong>  You opened it at {e(self._at(at))}.  That is logged, '
                f'as every opening is.</div>{marks}<h2>Withdrawal</h2>{wl}<p class="fine">A withdrawal request is '
                f'recorded beside the submission and changes nothing in it.  What the office does with the '
                f'request is the office\'s decision, and the person was told so before sending.</p>{form}'
                f'<h2>What the person sent</h2><p class="fine">Exactly what they confirmed, field by field.  The '
                f'assistant\'s draft text was deleted when they sent, and the conversation was never sent.  '
                f'This page can show neither.</p>{received}'
                f'<h2>Who in the office has opened it</h2><table><thead><tr><th>When</th><th>Who</th></tr>'
                f'</thead><tbody>{opens}</tbody></table><p>To reply, write to the person at the address above '
                f'and quote the reference.  Leave what they wrote out of the mail: the reference tells '
                f'them which one you mean.</p>')
        return self.frame(f"{ref} · {self.office}", body)

    async def office_mark(self, request):
        """One of the office's two marks.  "Taken" is always the session's own member."""
        s, page = self.office_session(request)
        if page:
            return page
        form = await request.form()
        if not hmac.compare_digest(str(form.get("csrf", "")), s["csrf"]):
            return self.note("That didn't go through", "This page was open too long, or came from somewhere "
                             "else.  Reload it and try again; nothing was recorded.", status=403)
        ref = request.path_params["ref"]
        back = f'<a href="/intake/office/s/{e(ref)}">Back to {e(ref)}</a>'
        with closing(drafts.connect(self.svc.db_path)) as c:
            d = O.by_reference(c, ref)
            if d is None:
                return self.note("No submission has that reference", status=404)
            try:
                op = form.get("op")
                if op == "take":
                    O.take(c, d["id"], s["email"], s["name"])
                    done = "You're marked as the one who will answer it."
                elif op == "replied":
                    O.replied(c, d["id"], str(form.get("replied_on", "")), str(form.get("how", "")),
                              s["email"], s["name"])
                    done = "The reply is recorded."
                else:
                    return self.note("Nothing was recorded", back, status=400)
            except drafts.Blocked as b:
                return self.note("Nothing was recorded", e(str(b)), back, status=400)
        # As with a withdrawal: no redirect to the submission, which would be another opening.
        return self.note(done, "It sits beside the submission and changes nothing in what was received.", back)

    async def office_withdrawal(self, request):
        s, page = self.office_session(request)
        if page:
            return page
        form = await request.form()
        if not hmac.compare_digest(str(form.get("csrf", "")), s["csrf"]):
            return self.note("That didn't go through", "This page was open too long, or came from somewhere "
                             "else.  Reload it and try again; nothing was recorded.", status=403)
        ref = request.path_params["ref"]
        back = f'<a href="/intake/office/s/{e(ref)}">Back to {e(ref)}</a>'
        with closing(drafts.connect(self.svc.db_path)) as c:
            d = O.by_reference(c, ref)
            if d is None:
                return self.note("No submission has that reference", status=404)
            try:
                O.record_withdrawal(c, d["id"], str(form.get("received_on", "")), str(form.get("how", "")),
                                    s["email"], s["name"])
            except drafts.Blocked as b:
                return self.note("Nothing was recorded", e(str(b)), back, status=400)
        # No redirect to the submission: that would be another opening the log counts.
        return self.note("The withdrawal request is recorded", "It sits beside the submission and changes "
                         "nothing in what was received.", back)


def register(mcp, page: Page) -> None:
    """The page's routes on the service's own app."""
    mcp.custom_route("/intake/", methods=["GET"])(page.mine)
    mcp.custom_route("/intake/login", methods=["GET"])(page.login)
    mcp.custom_route("/intake/auth/callback", methods=["GET"])(page.callback)
    mcp.custom_route("/intake/signout", methods=["GET"])(page.signout)
    mcp.custom_route("/intake/d/{draft}", methods=["GET"])(page.view)
    mcp.custom_route("/intake/d/{draft}/{what:path}", methods=["POST"])(page.act)
    mcp.custom_route("/intake/office", methods=["GET"])(page.office_list)
    mcp.custom_route("/intake/office/s/{ref}", methods=["GET"])(page.office_one)
    mcp.custom_route("/intake/office/s/{ref}/withdrawal", methods=["POST"])(page.office_withdrawal)
    mcp.custom_route("/intake/office/s/{ref}/mark", methods=["POST"])(page.office_mark)
