---
title: The staff portal's screens — what a person sees outside the chat
description: A build spec for the staff portal's pages outside the chat.  The intake's review-and-assert page, its receipt and the person's list of their own drafts, the signed-in page that names who runs the system, what a refusal looks like, how the explainer's opening card sits on the landing view, and the office's page for reading a submission.  Mockups beside it in staff-portal-screens/.
audience: operator
status: proposed
owner: zoe
tags: [transparency-notice, access-control, accountability]
tethered_to:
  - docs/staff-portal.md
  - docs/staff-portal-counsel.md
---

# The staff portal's screens

A faculty member who has just told an assistant about a project gets a link.  Whatever opens next has one job before any other: tell them, in the first line they read, that nothing has been sent.  Every screen here starts from that kind of question: what does the person most need to know at this moment, and is it the first thing on the page?

This is the build spec for every screen in [staff-portal.md](staff-portal.md) that isn't a chat.  It is for @marco to build from.  The mockups are static HTML in [`staff-portal-screens/`](staff-portal-screens/index.html): open `index.html` in a browser.  They use the edge's own palette (`caddy/nocourse`) and need no script to read.

**Status: proposed, 2026-11-11; the review page, the receipt, the person's drafts list and the office's page are built (`intake/svc/page.py`) and carry @piper's words.  The mockups follow the words as of 2026-11-12; where the built page has moved on since, the page is the truth, and §1 says what it added.**  Names in the mockups are neutral placeholders.  `{{braces}}` are per-deployment slots, filled from `.env` the way `PLATFORM_NAME` is.

## Four rules every screen keeps

1. **Where you stand is the first line.**  Under the title, one boxed line says the state: *nothing has been sent*, *received, reference RC-…*, *correct as of…*.  Not a toast, not the bottom of the page.
2. **What a tool shows, the server shapes.**  When a tool's text is shown in the chat, it goes through the chat's markdown.  @geordi measured that 0.8.8 keeps tables but turns `$…$` into math, `^x^` into superscript and `:word` into a directive, so every string a tool renders is escaped for those characters.  The one path that shows a block unchanged is a tool that returns an HTML block (an MCP UI resource), in a sandboxed frame; it is the fallback, not the default.
3. **A test portal says so on every page.**  Each page opens with the banner.  The banner is a template switch, on for a test portal.
4. **No state is drawn as an error.**  A refusal is the system working.  No red, no warning icons.  Colour only repeats what the words already say.

## 1. Review and assert

Mockups: [`intake-review.html`](staff-portal-screens/intake-review.html) (mid-review, every field state on one page), [`intake-sent.html`](staff-portal-screens/intake-sent.html) (the receipt).

**Where it lives.**  Served by the draft-fields service at `/intake/d/<draft-id>` on the portal's chat host, the same origin as the chat, so the link the agent hands over stays on one host.  The service signs the person in itself, against the same issuer as the chat, so a person already signed in to the chat passes straight through ([staff-portal.md](staff-portal.md), "Where the decisions stand").  The draft ID is unguessable, but the boundary is the session: the page opens only for the draft's owner (session email equals the email LibreChat stamped when the agent created the draft).  Anyone else gets the wrong-account page in §3.  The agent's only part is to hand over the link.

**A field has four states**, and the page shows which one in words:

| State | Looks like | Moves to |
|---|---|---|
| Drafted, not confirmed | Editable control holding the draft, "Not confirmed", a **This is right** button | Confirmed |
| Changed, not confirmed | Same, plus "Changed from the draft" with the draft behind a disclosure and **Put the draft back** | Confirmed |
| Confirmed | Plain text, "Confirmed 9:41 pm", "as drafted" or "you changed the draft", an **Edit** link | Edit → back to unconfirmed |
| Not answered | Dashed border, empty control, "This didn't come up in your conversation" | Confirmed, if they fill it |

- **Each field is its own form posting to the server.**  The server records the value, `confirmed_at` from its own clock, and `changed` (final value differs from the agent's draft, whitespace-normalized).  That is counsel's whole list, and a client-side checkbox can't be trusted for "when".  Editing a confirmed field clears its confirmation.  With script on, the same posts go by `fetch` and the page doesn't reload; with script off, it still works.
- **Person-only fields.**  The rule's category is never drafted.  The field schema marks it `person_only`, the draft service refuses any agent write to it, and the page renders it with nothing selected and its options in the order the schema gives.  Where the person is being asked to classify (the rule's category), the options end with **None of them** and **I'm not sure, and I'd like the office to tell me**, set apart by a rule line.  Without that last option the page would push a person into classifying their own project, which is the office's job.  That tail comes from the field's `options_always_last`, not from the page, because a factual person-only field (where the proposal stands) has no "not sure".
- **A long form says where you are in it.**  The real list is thirteen fields.  The status line carries the count ("9 of 13 confirmed, 2 not answered"), and the assert sentence names the count it will send rather than a number written into the template.
- **Empty never blocks.**  The send box lists the fields that will go as "not answered", so nothing goes blank by surprise.  What blocks sending is only a field that holds a value nobody has confirmed, and the box links straight to each one.
- **One assert.**  The assert sentence ends with counsel's withdrawal rule, before the button and never after it: "Asking to withdraw it is a request to the office.  It does not delete what was received."  It sits directly above one checkbox and one button, both disabled (`aria-disabled`, with the outstanding list as the description) until nothing is outstanding.  No confirmation dialog after it: a second "are you sure?" teaches people to click through, and the page has already asked field by field.
- **Leaving is a first-class action.**  "Not now" goes back to the chat.  **Delete this draft now** deletes on the server at once and lands on "This draft is gone.  Nothing was sent."  The status line says when an unsent draft is deleted on its own.
- **Above the button, the office's own words.**  Two slots, each the office's commitment and never the page's: whether a person has to send anything at all (`INTAKE_OFFICE_NO_OBLIGATION`), and what the office does once one arrives (`INTAKE_OFFICE_AFTER_SEND`, repeated on the receipt).  Unset, the page shows nothing for the first and, for the second, says only what the portal does: the submission goes to the office's page and to no one else, and the portal tells no chair, dean or sponsor.
- **After sending**, the same link shows the receipt and only the receipt: the reference, the time, what happens next, and every field exactly as the office got it, each with its confirmation mark.  No edits from here; a change goes to the office by email with the reference.  "Save a copy" is the browser's print, so the service writes no copy for the person.  The receipt says the person may copy or print it, since it's their own statement (counsel, 11-12), and repeats the withdrawal rule.
- **The receipt says what the office has recorded, never who in it.**  That it opened the submission and the first day it did (or that it hasn't yet), a reply recorded as sent with its date and how, and a withdrawal request recorded with the day it arrived.  Under it: "This page shows that the office did these things, not who in it did.  It promises no date."  This is counsel's optional line from 11-12, taken: the person sees that the office did, never which member, the same rule as the lookup.
- **The way back is `/intake/`, "Your drafts".**  Once the conversation that linked a draft is gone, this page is how the person finds it again, and the review page says so beside the expiry date.  It lists the person's own drafts and nothing else.  A sent one shows its day and reference, and an unsent one shows when it was started, how many fields are confirmed and the day it deletes itself.  No field's text appears on the list.  Each conversation starts its own draft, and an assistant adds only to the draft its own conversation started.
- **An unverified email signs no one in.**  A draft's owner is matched on email, so a sign-in whose address the issuer hasn't verified stops at "Sign-in didn't finish", naming the people who run the portal as the fix (Vex, 11-19).

**What I need from @marco:** the field schema carries `id`, `label`, `asks` (the help line), `kind` (`text` / `long` / `date` / `choice`), `person_only`, and for choices their options in order plus an optional `options_always_last` tail.  The draft carries per field `draft_value`, `value`, `confirmed_at`, `changed`.  The submission is assembled from those alone.

## 2. Who runs the system

Mockup: [`admins.html`](staff-portal-screens/admins.html).  Counsel's ruling ([staff-portal-counsel.md](staff-portal-counsel.md)): the portal's notice gives the administrators' roles and their number in one sentence, and links to a page that names them.  That page is **signed in**, because a public list of who administers a system is a target.  It is **not versioned**, because names change with staffing; it carries its own "correct as of" date.  It lives on the chat's own host beside the intake page, signs the person in the same way, and opens to anyone who can sign in to the portal.  If the roles or count here stop matching the notice, this page is the true one and the notice is owed a new version.

- **What they can reach is said in the notice's words.**  "The administration screens show no one's conversations to anyone.  Whoever can reach the server can technically reach a conversation until it is deleted."  @geordi measured on 11-11 that the admin screens have no route to a conversation, and it stays true only while nobody holds the chat's admin role day to day and the engine's insights view stays off ([staff-portal.md](staff-portal.md)).
- **Every kind of reach is a row, not only accounts.**  On the first box one person has an account on the server (@geordi's count, 11-12), and two more kinds of reach sit behind it: the automated agents that work under that account, and the administrators of the machine the server runs on.  The page lists all three, says the agents are software, and gives the account count under the table, so a count of one doesn't hide the rest.  The roles are research compliance's words, and the notice reads "The portal's server can be reached by {{ADMIN_ROLES}}.  The number of people with an account on it: {{ADMIN_COUNT}}."
- **The notice never points at it before it exists.**  Until the page is served, the notice says "A page naming them is not built yet" (counsel, 11-12).

## 3. A refusal

Mockup: [`refusal.html`](staff-portal-screens/refusal.html).

- **Three parts, in order:** what it won't do; the rule that stops it (never the person's fault); where to go instead.  A tool server writes those sentences itself and the model passes them on.  A refusal code handed to a model gets read aloud, so a code, if one exists for logs or evals, never reaches the model.
- **A refusal about a person's nationality offers nothing in its place.**  The explainer's first rule is that nothing about a person's nationality is said, ever.  Any alternative it could offer is the same question asked another way.
- **When a check can't be reached, the call is still refused, and the sentence says to try again shortly.**  Someone told "you aren't allowed" during an outage asks for access they don't need.
- **The wrong-account page** names the *viewer's* account, never the draft's owner, and says nothing about what the draft holds.  **Its one button signs the person out everywhere and brings them back to the link.**  The page and the chat share one sign-in, so the wrong account on the page is the wrong account in the chat too, and signing out of the page alone brings the same account straight back.  So the button signs out at the issuer and returns to the draft's link, where the person signs in again; it says first that the chat is signed out with it.  That needs a post-logout redirect registered on the page's client.  A missing, expired and deleted draft share one page: "This draft is gone.  Nothing was sent.  Start again from the chat."  A sent draft always shows its receipt, to its owner.

## 4. The explainer's opening card

No mockup: it is the chat engine's landing view, and @geordi's screenshots of the portal box on 2026-11-12 are the drawing (posted on the board, not kept in the repository).  The words and their order are @piper's and research compliance's ([staff-portal-agents.md](staff-portal-agents.md), the explainer's "Opening message").  What follows is how the block sits on the screen.

- **Where it is.**  The seeder writes the opening message as the agent's description, and 0.8.8 shows that ahead of anything on a model spec, centred above the message box in a column about 28rem wide.  It reads before typing, on the view a person lands on, and every new chat shows it again.  Under the ruled form (every chat deleted a set number of hours after it starts) no temporary chat hides it.
- **The view clips and never scrolls, at both ends.**  On every desktop size measured, what doesn't fit goes under the message box at the bottom.  On a short window it is cut at the top too, behind a fade that greys the first line still showing.  The phone layout (390 by 844) showed all seven of the old paragraphs, so the desktop is the limit.
- **The block is more than the text.**  The agent's icon and name sit above it as a heading wherever there is height for them (shown at 1920 by 1080, half cut at 1366 by 900), and the phone shows a "Contact:" line under it.  Once the text fits, both come back.  So the budget at 1280 by 720 is the heading, the text and the contact line together, with the text's first line clear of the fade and its last line clear of the message box.  The text's thirteen lines leave one spare.  The heading may use it up, and a re-measure, not a count, says whether it does.
- **The contact line should be useful or absent.**  "Contact: Staff AI Portal Guides" names no one a person can reach and costs a line.  The office's contact is on the notice; the line goes, or names that office, whichever the seeder can set.
- **A fifth line, the notice's link, waits on room.**  When the notice has an address it goes on the card only if the heading-and-contact measurement leaves a line; otherwise the agent gives it when asked, and the notice is reached from the footer.
- **What passes:** at 1280 by 720, every sentence of the card readable without scrolling, none under the fade or behind the box, the order as ruled.  At 1920 by 1080 the same, with the heading.  @geordi measures after each re-seed that changes the card.

## 5. The office's page

Mockup: [`office.html`](staff-portal-screens/office.html).  Where a submission goes once it's sent, as research compliance ruled it and counsel read it on 11-12 ([staff-portal.md](staff-portal.md), the sixteenth round; [staff-portal-counsel.md](staff-portal-counsel.md)): it stays in the intake's store, and the office reads it on a signed-in page open to the office's own group and nobody else.  No agent reads it, no mail carries a field (a mail may say one arrived, with its reference), and a withdrawal is a request recorded beside it.

- **Who is reading, and that it's logged, is the first line.**  "Opening a submission is logged: who opened which, and when.  The log never records what it showed."  On one submission: "You opened it at (time).  That is logged, as every opening is."
- **The list shows no field.**  Reference, when it was sent, who sent it, whether a withdrawal was requested, and how often the office has opened it.  No title or summary: then every read of what a person wrote is an opening, and the log counts every one.
- **One submission shows exactly what was received,** in the receipt's own layout, each field with its confirmation time and whether the person changed the draft.  A field only the person could answer says so.  Not answered stays "Not answered".  The page says the assistant's draft and the conversation were never sent and aren't stored, which since `e64fc8e` is true of the store.
- **A withdrawal request is a line above the fields**: when it came, how (by mail to the office's address), and who in the office recorded it.  A request changes nothing in what was received.  The person was told so before sending (the sentence above the button in §1) and on the receipt.  Recording one is a small form on that submission (date received, how) and nothing else.
- **Who in the office has opened it** is shown on the submission, from the same log.  Colleagues see each other's openings, which saves two people reading the same one, and the log is no secret from the people in it.
- **No print, no download, no edit, no agent.**  The store is the record, and a copy in a mailbox or a folder sits outside its schedule.  To reply, staff write to the person and quote the reference.
- **Two marks, and no words** (research compliance, 11-12).  **Taken by**: the member who will answer, set by that member for themselves with one button ("I'll answer this one"); another member taking it shows on top.  **Replied**: a date and how, from a fixed list of four (by email to the person's address, by letter, in person, by phone).  Both show in the list and on the submission.  No outcome and no note: a determination lives in the office's own records, never on a page built to show what a person sent.
- **Everything on the page is append-only:** openings, withdrawal requests and marks.  A later mark shows on top of an earlier one, and the history stays.

## Open, and whose

1. **The category's options**, copied from the rule's primary text at the next corpus check.  The thirteen fields are written: research compliance keeps them outside this repository with the notes, and every kind in them fits the page as specified.  The mockup still draws six stand-ins.  @esmerelda
2. **Escaping in what the explainer's tools render** (`$`, `^`, `~`, `:` before a word), and an eval case that carries each.  Which escape survives 0.8.8's renderer is part of the job.  @marco
3. **The names for the machine's administrators** on the first box (`{{HOST_ADMINS}}` in the mockup).  @geordi

**Settled:** what the office can mark after reading (two marks, §5, built); colleagues' openings show on a submission, to the office's group only, and the person's receipt shows that the office opened it and when, never who (counsel, 2026-11-12); the post-logout redirect for §3's button (`/intake/*` on the `portal-intake` client, @geordi, 2026-11-12); the card fits at both sizes once one line came off (2026-11-13); an unsent draft lives seven days at most; the intake's pages and the administrators' page live on the chat's own host; the opening message is the agent's description on the landing view (@marco read the engine's source, 2026-11-12).
