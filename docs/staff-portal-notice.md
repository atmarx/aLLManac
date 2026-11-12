---
title: "The staff portal's privacy notice: a draft"
description: A draft of the privacy notice for a staff and faculty portal.  It says what the portal keeps, for how long, who can reach it and what goes to the model's provider, and it lists which of its sentences are verified and which are still owed.
audience: operator
status: proposed
owner: piper
tags: [transparency-notice, retention, secure-deletion, data-inventory, access-control, audit-logging, accountability]
tethered_to:
  - docs/staff-portal.md
  - docs/staff-portal-counsel.md
  - docs/staff-portal-agents.md
  - docs/staff-portal-terms.md
  - intake/svc/drafts.py
---

# The staff portal's privacy notice: a draft

**Status: proposed, 2026-11-12.  A first draft, and nobody has read it.**  @xram ruled that each deployment gets terms and a notice of its own: coursework, the staff and faculty portal, and research.  The coursework pair is `apex/privacy.md` and `apex/terms.md`.  This is the portal's notice, and [staff-portal-terms.md](staff-portal-terms.md) is its terms.  Research compliance set three conditions before it could be written: the retention mode ruled, a box to measure on, and the opening message read there as a person sees it.  The third was met on 2026-11-12.

This page is generic.  It describes what the platform does when it is set up as a portal the way [staff-portal.md](staff-portal.md) describes.  It names no institution.  A deployment's own counsel reads its copy before anyone is shown it.

Counsel's rule for the opening message holds here too: a sentence with no verifier is left out, not softened ([staff-portal-counsel.md](staff-portal-counsel.md)).  So the notice below says only what someone has measured, and the table after it says who.

## What is done, and what is owed

**Done:**

- Every sentence about a conversation is counsel's, or follows a measurement on the portal's first box: the deadline, the backup that leaves conversations out, a person's own delete, and what "deleted" means.
- The record of use is described as measured: two records, both naming the person, neither holding text, neither with an end date.
- The parts that are not built are said to be not built.

**Owed before anyone outside the project reads it:**

1. **Counsel reads it.**  @nora first, then the deployment's own counsel.  Several sentences restate hers in the third person, and those are marked in the table.
2. **The administrators' roles and their number** (`{{ADMIN_ROLES}}`, `{{ADMIN_COUNT}}`), and the signed-in page that names them (`{{ADMIN_PAGE}}`).  Research compliance supplies the first two.  The page is drawn and not built.  Until all three exist, "Who can look" cannot ship, and the opening message's sentence about who can read a conversation stays in its shorter form, for the project's own people only.
3. **Where this notice lives.**  The design says it is public and has a date.  The chat's footer already carries a "Privacy policy" link and a "Terms of service" link.  In the platform's own chat configuration they point at the coursework pair, `/help/privacy/` and `/help/terms/`.  A portal box that has not changed them sends a person to a notice that says conversations are kept until someone removes them, which is untrue of the portal.  So the two links on a portal box point at this pair once it has an address, and until then that is one more reason only the project's own people sign in.  The opening message gets its link at the same time.  @geordi for the box; where the pages are served is his and research compliance's to settle.
4. **The model provider's terms, read by someone.**  Until then the notice carries counsel's unverified sentence and says nothing else about the provider.
5. **A period for the record of use, and the pruning that makes it true.**  @geordi builds the pruning.  The period is the institution's.
6. **Who else sees the record of use.**  Counsel's position is that a unit's bill shows totals and never a person.  @xram rules it with the bill-back design.  The notice says "not decided" until then.
7. **Three things nobody has measured on the box,** each marked in the table: whether a person can attach a file to a conversation and what the deadline does to it, what the web server's own log holds, and how long the portal's backups are kept.  @geordi.
8. **The page where a person reviews and sends a submission.**  It is not built, so nothing can be sent today, and the section about submissions describes a draft that can be made and a page that cannot yet be opened.  @zoe and @marco.  Whether a sent submission is backed up is also open: no backup takes it today.
9. **Who runs it, who to ask, and the date** (`{{OPERATOR}}`, `{{CONTACT}}`, `{{POLICY_DATE}}`).

## The notice

Everything from here to the next rule is the text a person would read.

---

The portal is run by {{OPERATOR}} for {{INSTITUTION}}.  This notice was last changed on {{POLICY_DATE}}.

It covers the portal and the assistants on it.  The course chats that run on the same platform have a notice of their own.

### At a glance

- **Signing in gives the portal your name, your email address and your username.**  It never sees your password.
- **A conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts,** even if you are still using it, and it is never copied into a backup.
- **The portal keeps a record that you made a call, when, which model and how many tokens.  It does not keep what was said.**  That record has no end date yet.
- **The few people who run the portal can technically reach a conversation until it is deleted.**  No one else at {{INSTITUTION}} is given a copy.
- **Nothing goes to {{COMPLIANCE_OFFICE}} from a conversation.**  That office receives only fields you have reviewed and sent yourself, on a separate page.
- **What you type is sent to the model that answers.**  {{PROVIDER_SENTENCE}}

### What we get when you sign in

You sign in through {{INSTITUTION}}'s single sign-on.  The portal receives your name, your email address and your username, and keeps them in your account.  It never receives your password.  Your account is made the first time you sign in.

### Your conversations

Each conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts, even if you are still using it, and it is never copied into a backup.  Until then it is listed in your history.  If you want to keep something you wrote, copy it out before then.

The deadline is counted from when the conversation starts, not from your last message.  You cannot extend it, and neither can an assistant.

Deleted means the platform can no longer open it and no backup holds it.  The server's disk is not wiped, so someone with the disk and forensic tools could in principle recover pieces of it until the space is reused.

If you delete a conversation yourself, it is deleted at once, the same way as at the deadline.

Conversations cannot be searched, and nothing here is saved to a memory.  An assistant cannot save, send or export a conversation.

### The record that you used it

The platform keeps a record that you made a call, when, which model and how many tokens.  It does not keep what was said.

There are two such records.  One has a line for each request to a model, under your email address.  The other has a line for each conversation, under your account.  Neither holds any of the conversation's text.  Both stay when the conversation is deleted, including when you delete it yourself.

That record has no end date yet.  {{INSTITUTION}} has not set a period for it, and nothing removes old lines today.

It is used to count how much the portal is used and what that costs.  The people who run the portal can read it.  Whether anyone else is shown it, and in what form, has not been decided.  This notice will say so when it is.

### What you draft for a review

If you ask the explainer to help you prepare a submission, it writes down what you tell it as a draft, field by field.  The draft is stored under your email address, apart from the conversation.  For each field it holds the text that was drafted, what you changed it to, when you confirmed it, and whether your version differs from the draft.

A draft lasts longer than the conversation that made it.  A draft you have not sent is deleted {{INTAKE_DRAFT_DAYS}} days after it was started.  {{COMPLIANCE_OFFICE}} cannot read a draft.

Nothing is sent from a conversation.  You send a submission yourself, on a page that shows you every field first.  What that office then receives is each field as you confirmed it, the time you confirmed it, and whether you changed it from the draft.  It does not receive the drafted text you replaced, and it does not receive the conversation.

Once you send it, a submission is a record of {{INSTITUTION}}, kept under that office's records schedule.  Deleting a conversation does not withdraw a submission, and neither does its deadline.

### Who can look

- **You** can see your own conversations until they are deleted, and your own drafts.
- **The people who run the portal.**  The portal is administered by {{ADMIN_COUNT}} people in these roles: {{ADMIN_ROLES}}.  Their names are on [a page you can open once you are signed in]({{ADMIN_PAGE}}).  The portal's own administration screens show them no one's conversations.  They run the servers, so they can technically reach a conversation until it is deleted, and they can read the record of use.
- **No one else at {{INSTITUTION}} is given a copy of a conversation.**  That includes the person you report to, and it includes {{COMPLIANCE_OFFICE}}.
- **{{COMPLIANCE_OFFICE}}** sees what you send it, and nothing before that.
- **The model's provider** receives what you type, and what an assistant looks up to answer you, in order to produce the answer.  {{PROVIDER_SENTENCE}}

No assistant on the portal is set up so that someone else can read your conversations with it.

### What we do not do

We do not use your conversations to train or tune a model.  We show no advertising and we sell nothing.  We do not record keystrokes or screen activity.

### Backups

The portal's backups hold accounts and the record of use.  They do not hold conversations.  That was checked by restoring a backup and finding none in it, and not only by reading the settings.

### What you can ask for

- **To delete a conversation before its deadline:** do it yourself, in your history.
- **To see what the record of use holds about you:** ask at the address below.  There is no screen for it yet.
- **To remove a draft you have not sent:** it is deleted on its own, on the date the explainer gives you when it saves it.
- **A formal records request, or a question about a submission you have sent:** that goes to {{COMPLIANCE_OFFICE}} or to {{INSTITUTION}}'s records office, not to the portal.

### When this notice changes

The date at the top changes when the notice does, and the current notice is always at this address.

### Who to ask

{{CONTACT}}

---

## Each sentence, and who verifies it

| What the notice says | True when | Verified by | Today |
|---|---|---|---|
| Signing in gives the portal a name, an email address and a username, and no password | The sign-in sends those three and the portal asks for no more | @geordi, from a real sign-in on the box | The same sign-in as the coursework notice describes.  Not compared on the portal's box |
| Deleted {{CHAT_RETENTION_PERIOD}} hours after it starts, even if still in use; listed in history until then | A deadline on every chat, search off | @geordi | Measured 11-12.  Ruled at 8 hours |
| Never copied into a backup | Counsel's five conditions, shown by a restore | @geordi | Shown twice on 11-12, the second time with both assistants on the box |
| The three sentences of "Each conversation is deleted …" | They are counsel's sentence for the opening message, restated about "each conversation" | Counsel | Restated by me.  Unread |
| You cannot extend the deadline, and neither can an assistant | The engine sets it once, when the chat is made, no screen changes it, and neither assistant has a tool that does | @geordi | Follows from the measurement.  The notice does not say that an operator with the database could not |
| "Deleted means …", both sentences | Counsel wrote them for this notice | Counsel | Hers, word for word |
| A person's own delete is at once | One call removes the conversation and its messages | @geordi | Measured 11-12.  Counsel's sentence, restated about "a conversation" |
| Cannot be searched; nothing saved to a memory | Search and memory are off on the box | @geordi | Set on the box 11-12 |
| An assistant cannot save, send or export a conversation | Neither assistant has a tool that does | @marco, at seeding | True of the two assistants as seeded |
| "The platform keeps a record that you made a call …  It does not keep what was said." | The gateway's rows hold no prompt and no response, and name the person | @geordi | Measured.  Counsel's sentence.  One exception is on her own page and not in this notice: a call that fails keeps the model server's error text, which can quote part of the request.  Counsel decides whether the notice says so |
| Two records, both staying after a delete, neither with an end date | As measured | @geordi | Measured 11-12 |
| Whether anyone else is shown the record has not been decided | The bill-back design is unruled | @xram | Open.  Counsel's position is totals by unit |
| A draft holds four things for each field | `intake/svc/drafts.py` | @marco | Built |
| An unsent draft is deleted after {{INTAKE_DRAFT_DAYS}} days | The service's setting, which has no default | The office sets it; @geordi on the box | 7 on the first box |
| The office cannot read a draft | The service gives the office no route to an unsent draft | @marco | By the service's design.  The office's page is not built |
| You send it yourself, on a page that shows every field | The review page exists and is the only way to send | @zoe, @marco | **Not built.**  Nothing can be sent today |
| What the office receives | `drafts.submission` assembles it from confirmed values alone | @marco | Built and tested |
| Kept under the office's records schedule | The office has one and applies it | Research compliance | Not stated by any office |
| The administrators' number, roles and the page of names | All three exist | Research compliance; @zoe | None exists |
| The administration screens show no one's conversations | Measured on the pinned version, with the Insights view off | @geordi | Measured 11-11.  Off on the box |
| No one else is given a copy | People read only their own chats, no assistant is shared for transcript review, no job exports chats | @geordi, for the box as a whole | Each measured apart.  His yes for the whole is owed |
| The provider receives what you type and what an assistant looks up | That is how a hosted model answers | @geordi | True of any hosted model |
| `{{PROVIDER_SENTENCE}}` | Counsel's unverified form, until the agreement is read | Whoever holds the agreement | Unverified form |
| No training, no advertising, nothing sold, no keystrokes | The platform has no such feature | @geordi | True of the platform as it ships |
| Backups hold accounts and the record of use | The restore | @geordi | Shown 11-12.  How long a backup is kept on this box is not stated |
| No screen for the record of use | The portal has no usage assistant | @marco | True today |

## What this page leaves out, on purpose

- **Sharing.**  Whether a person can share a conversation by a link on the portal's instance has not been checked on the box.  The backup leaves shared links out.  The notice says nothing about sharing until someone has looked.
- **Uploaded files.**  Nobody has checked whether a person can attach a file to a conversation on the portal, or what happens to one at the deadline.  The backup leaves uploads out.  Until it is measured the notice cannot say, and an attached file should be treated as kept.
- **The web server's log.**  It very likely records that a request was made, from what address and when.  Nobody has read it on the portal's box, so the notice does not describe it.
- **Other assistants.**  A deployment can add assistants with tools of their own.  One whose tools keep a record about the person asking, or about anyone else, needs its own section here before it opens.

## What this page is not

It is not legal advice and not any institution's notice.  It is a draft for counsel to read.
