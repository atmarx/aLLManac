# The intake room's tool service

The three tools behind the portal's explainer agent ([docs/staff-portal.md](../docs/staff-portal.md), "The intake room"), and the draft store the review page is built on ([docs/staff-portal-screens.md](../docs/staff-portal-screens.md), section 1).  It holds a person's draft and reads research compliance's files, and nothing else.

**Nothing here runs on the classroom.**  No recipe in the justfile loads `compose.yml` in this directory.  A portal box layers it from its own `site/` under the `intake` profile.

## The tools

| Tool | Writes | What it does |
|---|---|---|
| `list_fields` | no | The fields, in order, with the choices of the ones only the person may fill, and the link to the draft this conversation started, if any.  It saves nothing and opens no draft. |
| `draft_fields` | yes | Drafts the fields of a submission from what the person said, in their words, and returns the link to the review page.  **An empty call is refused** with "nothing was saved and no draft was opened": the listing was its own empty call until 11-13, and a model that stopped after it told a person a draft was open (Piper's run on the box's local model, 1 of 8).  It lists a person-only field's choices in the page's order and never writes one.  It never redrafts a field the person has changed or confirmed on the page.  Its answer names what it saved, and the agent says only that. |
| `timeline` | no | The dated table of obligations.  It says what today is first, writes every date out in words with the month named, keeps each row's schedule apart from its status at the last check, and says how old that check is.  A row whose date passed after the check while it still says pending is marked as the table being behind. |

Identity is the platform's track (@xram, 11-11): the chat presents `INTAKE_MCP_TOKEN` and stamps `X-User-Email`, as with `usage-mcp`.  Only this platform's chat calls it.

**Each conversation starts its own draft** (counsel, 11-12), so the chat also stamps `X-Conversation-Id: {{LIBRECHAT_BODY_CONVERSATIONID}}`.  LibreChat 0.8.8 fills it on every tool call from the request, after the server has given a new conversation its id (read in `MCPManager.callTool` and `controllers/agents/request.js` at the tag; not yet measured on a box).  Without it a write saves nothing and says so: it could otherwise land in another conversation's draft, which is a second project filling the first one's empty fields.  A listing still works.

## The draft

Per field: the agent's draft, the value, when the person confirmed it (this server's clock), and whether the value differs from the draft, whitespace aside.  That is counsel's whole list.  `drafts.submission` assembles what the office receives from those alone: the value or "not answered", the confirmation time and the changed mark.  It never includes the draft text or anything from the conversation.  At sending, the stored draft drops the agent's text too, and any value never confirmed, so a sent draft, which is the office's record and is backed up, holds only what the office received.

The page's operations are in `svc/drafts.py` (`person_set`, `confirm`, `put_draft_back`, `delete`, `submit`).

## The review page

`svc/page.py`, served by this service at `/intake/d/<draft>` on the chat's host ([docs/staff-portal-screens.md](../docs/staff-portal-screens.md), section 1).  Plain HTML forms; nothing needs script.

- **Sign-in is its own** (Esmerelda, 11-11): an ordinary web client of the portal's issuer, authorization code with PKCE, the ID token's signature, issuer, audience and nonce checked against the issuer's keys, and the `email` claim taken as the person.  A person signed in to the chat passes straight through.  No edge header is involved.
- **The session** is a cookie this service signs (HMAC-SHA256), HttpOnly, Secure, SameSite=Lax, on `/intake`, for eight hours.  Every form also carries the session's own token.
- **The boundary is the session, not the link.**  A draft opens only for the email that made it.  Someone else's draft names the viewer and nothing about the draft; a missing, expired or deleted draft is one page; a sent draft shows only its receipt.
- **Words** are Zoe's mockup placeholders until Piper writes them, with counsel's withdrawal sentence above the button (11-12) and, after sending, what the office received, for the person to copy or print.
- **The receipt says what the office recorded** about the person's own submission (research compliance, 11-12): that it was opened and when it first was, the latest reply recorded and how it went, and a withdrawal request.  Never which member, and no date promised.
- **The way back is `/intake/`:** the person's own drafts, unsent with their expiry and sent with their reference, and no field's text.  The link the agent gives lives in a conversation that is deleted in hours; the draft lives days.  The tool's answers and the review page both name this address.  An assistant adds only to the draft its own conversation started, and never reads one back.

What a box needs (all in `compose.yml`; unset, the page says it isn't set up and the tools still work):

| Setting | What |
|---|---|
| `INTAKE_OIDC_ISSUER` | The portal realm's URL |
| `INTAKE_OIDC_CLIENT_ID`, `INTAKE_OIDC_CLIENT_SECRET` | A confidential client for the page.  Redirect URI `https://<chat host>/intake/auth/callback`; standard flow only |
| `INTAKE_SESSION_SECRET` | 32 characters or more; rotating it signs everyone out of the page |
| `INTAKE_OFFICE`, `INTAKE_OFFICE_CONTACT` | The office as a reader names it, and where a person writes about something sent |
| `INTAKE_OFFICE_AFTER_SEND`, `INTAKE_OFFICE_NO_OBLIGATION` | The office's own commitments, in its words: what it does once it receives a submission, and whether a person has to send one.  Both are shown above the send button, and the first again on the receipt.  They are the same text as the agents' `OFFICE_AFTER_SEND` and `OFFICE_NO_OBLIGATION` slots.  Unset, the page says only what the portal does (it goes to the office's page and to no one else) and makes no promise for an office |
| `INTAKE_BANNER` | A test portal's banner; empty for none |
| `INTAKE_OFFICE_GROUP` | The office's group at the issuer.  Unset, the office's page is closed to everyone |
| `INTAKE_GROUPS_CLAIM` | The ID token's claim that lists groups (default `groups`); the page's client needs a group-membership mapper that puts it in the ID token |

The client also needs a **post-logout redirect** of `https://<chat host>/intake/*`: the wrong-account page's one button signs the person out at the issuer, so out of the chat too, and brings them back to the link (screens, section 3).

## The office's page

`/intake/office`, for the office's group only ([docs/staff-portal-screens.md](../docs/staff-portal-screens.md), section 5; `svc/office.py`).  Membership is read from the ID token when a person signs in.

- **The list shows no field:** reference, when sent, who sent it, any withdrawal request, and how often the office has opened it.  So every read of what a person wrote is an opening.
- **Opening one is logged before anything of it is read:** who and when, never what it showed (counsel, 11-12).  The submission shows its own log, colleagues included.
- **A withdrawal request** is recorded beside it (the date it arrived, and how, from a fixed list) and changes nothing in what was received.  Recording one doesn't reopen the submission, so it isn't counted as a read.
- **Two marks and no words** (research compliance, 11-12): **taken by**, set by the member who will answer, for themselves only, with one button; and **replied**, a date and how, from a fixed list.  A later mark shows on top and the history stays.  No outcome and no note.
- **No print, no download, no edit, no agent.**  The store is the record.
- **The log, withdrawals and marks are append-only:** triggers refuse an update or a delete.  All three belong with the submissions in the backup.

The edge routes `/intake/*` on the chat's host to this service and nothing else of it: `/mcp` stays reachable only from the chat.

An unsent draft is deleted on its own after `INTAKE_DRAFT_DAYS`.  The number is the office's, so it has no default and the service won't start without it.  A sent draft stays as the office's record.  Where it goes from here (mail, a queue, the office's system) is not decided.

## Files it reads, kept outside this repository

`INTAKE_FIELDS` is research compliance's field list (`intake-fields.yaml`), and `INTAKE_OBLIGATIONS` its dated table (`dated-obligations.yaml`).  Both follow the rules and change when they do, so they live beside the office's notes, and the box mounts them read-only (`INTAKE_KB`).  A field whose choices are still to be copied from the primary text (`options_from`) is listed as not loaded, never guessed.

## Tests

```
python -m pytest -q tests        # 41 pass; the last checks the office's own files when they are on the machine
```
