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

**Status: proposed, 2026-11-12.  A first draft.  Counsel read it once the same day and asked for four changes, which are in.**  On 2026-11-13 @xram asked for the prose to be broken into bullets where it can be.  The words are unchanged and only the breaks moved.  @xram ruled that each deployment gets terms and a notice of its own: coursework, the staff and faculty portal, and research.  The coursework pair is `apex/privacy.md` and `apex/terms.md`.  This is the portal's notice, and [staff-portal-terms.md](staff-portal-terms.md) is its terms.  Research compliance set three conditions before it could be written: the retention mode ruled, a box to measure on, and the opening message read there as a person sees it.  The third was met on 2026-11-12.

This page is generic.  It describes what the platform does when it is set up as a portal the way [staff-portal.md](staff-portal.md) describes.  It names no institution.  A deployment's own counsel reads its copy before anyone is shown it.

Counsel's rule for the opening message holds here too: a sentence with no verifier is left out, not softened ([staff-portal-counsel.md](staff-portal-counsel.md)).  So the notice below says only what someone has measured, and the table after it says who.

## What is done, and what is owed

**Done:**

- Every sentence about a conversation is counsel's, or follows a measurement on the portal's first box: the deadline, the backup that leaves conversations out, a person's own delete, and what "deleted" means.
- The record of use is described as measured: two records, both naming the person, neither holding text, neither with an end date.
- The parts that are not built are said to be not built.

**Owed before anyone outside the project reads it:**

1. **The deployment's own counsel reads it.**  @nora read the first draft on 2026-11-12, found my restatements of her sentences right, and asked for four changes.  They are made, and she has not read the page since.
2. **The administrators' roles and their number** (`{{ADMIN_ROLES}}`, `{{ADMIN_COUNT}}`), and the signed-in page that names them (`{{ADMIN_PAGE_LINK}}`).  Research compliance writes the first two, and has for the first box: a count of one, and roles that name the operator, the agents that work under that account, and the administrators of the machine underneath.  They come from @geordi's count on the first box: the portal's own administrator role is held by nobody, the database has no accounts of its own, so reaching it means a shell on the server, and one person's account can get one.  The automated agents that work under that account reach it the same way, and whoever administers the machine underneath can reach its disk.  The sentence has to say all of that.  The page is drawn and not built.  Until all three exist, "Who can look" cannot ship, and the opening message's sentence about who can read a conversation stays in its shorter form, for the project's own people only.
3. **Where this notice lives.**  Settled by research compliance on 2026-11-12: on the portal's own box, readable before signing in, at the address the chat's footer already links, and filled from the same sources as the agents so that the card and the notice cannot disagree ([staff-portal.md](staff-portal.md), the sixteenth round).  In the platform's own chat configuration those two links point at the coursework pair, `/help/privacy/` and `/help/terms/`, which says conversations are kept until someone removes them.  That is untrue of the portal, and counsel ruled the same day that it blocks opening outright: nobody outside the project signs in until the links on a portal box lead to this pair.  Since 2026-11-19 both are pages on the portal's own help site (they were a separate render before): the build takes the text between the two rules under "The notice" below, and the same under "The terms" on the other page, fills the placeholders from the box's own sources, and refuses both pages while any is empty.  So this text is served as it stands, and a change here reaches a person at the box's next deploy.  The opening message gets its link once the pages are up.
4. **The model provider's terms, read by someone.**  Until then the notice carries counsel's unverified sentence and says nothing else about the provider.
5. **A period for the record of use, and the pruning that makes it true.**  @geordi builds the pruning.  The period is the institution's.
6. **Who else sees the record of use.**  Counsel's position is that a unit's bill shows totals and never a person.  @xram rules it with the bill-back design.  The notice says "not decided" until then.
7. **Read-aloud, measured.**  Attachments are closed and dictation is locked off on the first box, by counsel's reads of 2026-11-12, and the notice says each in one sentence.  Read-aloud is off by default and a person can turn it on.  Counsel's sentence about it stays until @geordi has measured which voices a browser uses, and whether the setting can be taken out of a person's reach.  Dictation's lock is a header a browser honors, measured in one browser, which is why the notice says "turned off" and not "can't be used".  What the chat's own export menu produces is still unmeasured.
8. **The review page and the office's page, on the box.**  Both are built (`intake/`), and on 2026-11-12 @geordi walked both on the first box as a person.  The notice also names who in the office can read a submission (`{{OFFICE_READERS}}`), which is research compliance's to write once the office's group has members.
9. **A backup that runs.**  The first box has no backup installed.  Counsel's ruling: until one runs, the notice says there is none and does not describe one that doesn't exist.  So "Backups" is one of two blocks a box chooses between, below, and a box moves to the second on the day its backup is installed, with the number of months filled in.  @geordi.  When it is installed it also has to take the office's log of who opened a submission and the record of a withdrawal request, which are the office's record alongside the submissions.
10. **Who runs it, who to ask, and the date** (`{{OPERATOR}}`, `{{CONTACT}}`, `{{POLICY_DATE}}`).
11. **A log of reaching a conversation, before anyone outside the crew signs in.**  A faculty reader asked two things the notice did not answer.  Both were measured on 2026-11-12 and counsel recorded both sentences the same evening.  Neither record of use names an assistant, though one keeps the conversation's id, and a conversation names its assistant until its deadline deletes it.  The reach of the people who run the server is logged in part: sign-ins and administrator commands, on the box only, and not the commands that open the databases.  Counsel's condition follows from the second: that sentence is the crew's, and before the portal opens to anyone else, a command that opens a portal database leaves a line, forwarded to a place the operator's account cannot change ([staff-portal-counsel.md](staff-portal-counsel.md), open item 10).  @geordi costs it.  The sentence under "Who can look" changes when that is true.
12. **Answered 11-12: a draft for each conversation.**  @marco built it the evening counsel ruled it, with a list of a person's own drafts, and her three sentences are in the notice.  What is unmeasured is on the box: the chat has to tell the draft tool which conversation is calling, and until a box's chat config does, every write is refused.

## The notice

Everything from here to the next rule is the text a person would read.

---

The portal is run by {{OPERATOR}} for {{INSTITUTION}}.  This notice was last changed on {{POLICY_DATE}}.

It covers the portal and the assistants on it.  The course chats that run on the same platform have a notice of their own.

### At a glance

- **Signing in gives the portal your name, your email address and your username.**  It never sees your password.
- **A conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts,** even if you are still using it, and it is never copied into a backup.
- **The portal keeps a record that you made a call, when, which model and how much text went each way.  It does not keep what was said.**  That record has no end date yet.
- **The few people who run the portal can technically reach a conversation until it is deleted.**  No one else at {{INSTITUTION}} is given a copy.
- **Nothing goes to {{COMPLIANCE_OFFICE}} from a conversation.**  That office receives only fields you have reviewed and sent yourself, on a separate page.
- **What you type is sent to the model that answers.**  {{PROVIDER_SENTENCE}}

### What we get when you sign in

- **You sign in through {{INSTITUTION}}'s single sign-on.**
- **The portal receives your name, your email address and your username,** and keeps them in your account.  It never receives your password.
- **Your account is made the first time you sign in.**
- **Each sign-in is written to the chat software's log,** with your email address, your username and the time.  That log holds nothing you type.  It is kept until the chat software is next restarted for an upgrade or a change of settings, which is not a set length of time.
- **The web server in front of the portal keeps no log of requests.**

### Your conversations

- **Each conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts, even if you are still using it, and it is never copied into a backup.**  Until then it is listed in your history.  If you want to keep something you wrote, copy it out before then.
- **The deadline is counted from when the conversation starts, not from your last message.**  You cannot extend it, and neither can an assistant.
- **Deleted means the platform can no longer open it and no backup holds it.**  The server's disk is not wiped, so someone with the disk and forensic tools could in principle recover pieces of it until the space is reused.
- **If you delete a conversation yourself, it is deleted at once,** the same way as at the deadline.
- **Conversations cannot be searched, and nothing here is saved to a memory.**
- **An assistant cannot save, send or export a conversation.**  You cannot share a conversation by a link.

### Files, dictation and read-aloud

- **You can't attach files here.**  The message box shows a paperclip, and an upload from it is refused.
- **Dictation is turned off.**
- **Read-aloud is off.**  If you turn it on, your browser may send the reply's text to its maker's speech service to be read aloud, and the portal does not control that.

### The record that you used it

- **The platform keeps a record that you made a call, when, which model and how much text went each way.  It does not keep what was said.**
- **If a call fails, the record keeps the error the model server gave back,** which in rare cases could quote part of what was sent.
- **There are two such records.**  One has a line for each request to a model, under your email address.  The other has a line for each conversation, under your account.  Neither holds any of the conversation's text.  Both stay when the conversation is deleted, including when you delete it yourself.
- **The record does not say which assistant you used.**  While a conversation still exists, a person who can reach the server could match a line to it and see which assistant it was with.  Once the conversation is deleted, nothing in the record says.
- **That record has no end date yet.**  {{INSTITUTION}} has not set a period for it, and nothing removes old lines today.
- **It is used to count how much the portal is used and what that costs.**  The people who run the portal can read it.  Whether anyone else is shown it, and in what form, has not been decided.  This notice will say so when it is.

### What you draft for a review

- **If you ask the explainer to help you prepare a submission, it writes down what you tell it as a draft, field by field.**  The draft is stored under your email address, apart from the conversation.
- **For each field it holds** the text that was drafted, what you changed it to, when you confirmed it, and whether your version differs from the draft.
- **A draft lasts longer than the conversation that made it.**  A draft you have not sent is deleted {{INTAKE_DRAFT_DAYS}} days after it was started.
- **{{COMPLIANCE_OFFICE}} cannot read a draft.**
- **Each conversation with the explainer starts its own draft.**  An assistant can add to a draft it started and never reads one back.  The drafts you have started are listed at the address the assistant gives you.
- **That list shows only your drafts and none of what they say,** and it is still there after the conversation is deleted.
- **An assistant cannot change a field you have already changed or confirmed on the page.**

{{OFFICE_NO_OBLIGATION}}

- **Nothing is sent from a conversation.**  You send a submission yourself, on a page that shows you every field first.
- **What that office then receives** is each field as you confirmed it, the time you confirmed it, and whether you changed it from the draft.  It does not receive the drafted text you replaced, and it does not receive the conversation.
- **Once you send it, a submission is a record of {{INSTITUTION}},** kept under that office's records schedule.  It goes to {{COMPLIANCE_OFFICE}}'s page, and nowhere else.
- **The portal tells no chair, dean or sponsor.**  No assistant reads it.  An email may say one arrived, with its reference, and carries no field.
- **The text that was drafted for you is deleted when you send,** so what is kept is what you confirmed.

{{OFFICE_AFTER_SEND}}

- **{{OFFICE_READERS}} can read a submission on that page.**  The page records who opened which submission and when, and never what it showed.
- **After you send, the page shows you what was received,** and you can copy or print it.
- **It also shows that the office opened it and the day it first did,** whether a reply to you was recorded as sent, and whether a request to withdraw was recorded.  It never shows which person in the office did any of these, and it promises no date.
- **Asking to withdraw a submission is a request to the office,** recorded beside the submission, and it does not delete what was received.  Deleting a conversation does not withdraw a submission, and neither does its deadline.

### Who can look

- **You** can see your own conversations until they are deleted, and your own drafts.
- **The people who run the portal.**
    - The portal's server can be reached by {{ADMIN_ROLES}}.  The number of people with an account on it: {{ADMIN_COUNT}}.  {{ADMIN_PAGE_SENTENCE}}
    - The portal's own administration screens show no one's conversations to anyone.
    - Whoever can reach the server can technically reach a conversation until it is deleted, and can read the record of use.
    - Each sign-in to the server is logged on the server itself, and so is each command run with administrator rights.  Other commands are not logged, and those include the ones that can open the portal's databases.  That log is kept on the server and copied nowhere else.
- **No one else at {{INSTITUTION}} is given a copy of a conversation.**  That includes the person you report to, and it includes {{COMPLIANCE_OFFICE}}.
- **{{COMPLIANCE_OFFICE}}** sees what you send it, and nothing before that.
- **The model's provider** receives what you type, and what an assistant looks up to answer you, in order to produce the answer.  {{PROVIDER_SENTENCE}}
- **The scholarly sources an assistant searches,** on a portal with an assistant that searches them.  The words it searches for go to the services searched, which are among OpenAlex, Crossref, Europe PMC, ERIC, Wikipedia and arXiv.  The assistant writes those words from what you typed, so they can contain your own phrases.  They go from the portal's own address, without your name or your email address.  What each service does with them is under its own terms.

No assistant on the portal is set up so that someone else can read your conversations with it.

### What we do not do

- **{{OPERATOR}} does not use your conversations to train or tune a model.**  That sentence is about {{OPERATOR}} and nobody else.  What the model's provider does with what you type is under "Who can look", above.
- **We show no advertising and we sell nothing.**  We do not record keystrokes or screen activity.

### Backups

{{BACKUP_NOTICE}}

### What you can ask for

- **To delete a conversation before its deadline:** do it yourself, in your history.
- **To remove a draft you have not sent:** delete it on its own page, or leave it.  It is deleted on its own on the date that page shows.
- **A formal records request, or a question about a submission you have sent:** that goes to {{COMPLIANCE_OFFICE}} or to {{INSTITUTION}}'s records office, not to the portal.

### When you can no longer sign in

Your account and the record of use stay, whether or not you can still sign in.  Neither has an end date yet.

### When this notice changes

The date at the top changes when the notice does, and the current notice is always at this address.

### Who to ask

{{CONTACT}}

---

## Each sentence, and who verifies it

| What the notice says | True when | Verified by | Today |
|---|---|---|---|
| Signing in gives the portal a name, an email address and a username, and no password | The sign-in sends those three and the portal asks for no more | @geordi, from a real sign-in on the box | The same sign-in as the coursework notice describes.  Not compared on the portal's box |
| The chat's log holds each sign-in, with email and username, and no message text; the web server keeps no log | As measured | @geordi | Measured 11-12.  The chat's log has no rotation and lasts until its container is next recreated |
| Deleted {{CHAT_RETENTION_PERIOD}} hours after it starts, even if still in use; listed in history until then | A deadline on every chat, search off | @geordi | Measured 11-12.  Ruled at 8 hours |
| Never copied into a backup | Counsel's five conditions, shown by a restore | @geordi | Shown twice on 11-12, the second time with both assistants on the box |
| The three sentences of "Each conversation is deleted …" | They are counsel's sentence for the opening message, restated about "each conversation" | Counsel | Restated by me.  Read by counsel 11-12: right |
| You cannot extend the deadline, and neither can an assistant | The engine sets it once, when the chat is made, no screen changes it, and neither assistant has a tool that does | @geordi | Follows from the measurement.  The notice does not say that an operator with the database could not |
| "Deleted means …", both sentences | Counsel wrote them for this notice | Counsel | Hers, word for word |
| A person's own delete is at once | One call removes the conversation and its messages | @geordi | Measured 11-12.  Counsel's sentence, restated about "a conversation" |
| Cannot be searched; nothing saved to a memory | Search and memory are off on the box | @geordi | Set on the box 11-12 |
| You cannot share a conversation by a link | Making a share link is refused | @geordi | Measured 11-12: refused.  The chat's menu still shows an export entry, which nobody has measured |
| "You can't attach files here."  The paperclip shows and is refused | The portal's edge refuses an upload on every path.  The paperclip cannot be hidden on this version without also taking the explainer's own files from it ([design-walls.md](design-walls.md)) | @geordi | Measured 11-12.  The first sentence is counsel's.  The second is mine, added when the paperclip came back |
| "Dictation is turned off." | The edge tells the browser to refuse the microphone, and a browser that honors that does | @geordi | Measured 11-12 in one browser, with a control.  Counsel's sentence, and her reason it does not say "can't be used" |
| "Read-aloud is off.  If you turn it on …" | Off by default; a person can turn it on; some browsers make the voice on their maker's servers | @geordi | Counsel's sentence.  Which voices are used is unmeasured |
| "The platform keeps a record that you made a call …  It does not keep what was said." | The gateway's rows hold no prompt and no response, and name the person | @geordi | Measured.  Counsel's sentence |
| "If a call fails, the record keeps the error the model server gave back, which in rare cases could quote part of what was sent." | The gateway keeps a failed call's error text | @geordi | Counsel's sentence, added at her read of 11-12.  It goes if the gateway can be set to drop the error text |
| Two records, both staying after a delete, neither with an end date | As measured | @geordi | Measured 11-12 |
| Whether anyone else is shown the record has not been decided | The bill-back design is unruled | @xram | Open.  Counsel's position is totals by unit |
| A draft holds four things for each field | `intake/svc/drafts.py` | @marco | Built |
| An unsent draft is deleted after {{INTAKE_DRAFT_DAYS}} days | The service's setting, which has no default | The office sets it; @geordi on the box | 7 on the first box |
| The office cannot read a draft | The service gives the office no route to an unsent draft | @marco | By the service's design.  The office's page is not built |
| You send it yourself, on a page that shows every field | The review page exists and is the only way to send | @zoe, @marco | Built 11-12, with 26 tests.  **Not yet on a box** |
| It goes to the office's page and nowhere else; no assistant reads it; an email carries no field; a withdrawal is a request and deletes nothing | The office's page is the only reader of the store, and the review page says the withdrawal rule above its button | @marco, @zoe; research compliance for the office | Counsel's sentences, approved 11-12.  The office's page is built and not yet on a box.  No mail is sent by anything today |
| The drafted text is deleted when you send | The store drops it at submit | @marco | Built and tested 11-12 |
| `{{OFFICE_READERS}}` can read a submission, and each opening is recorded | The office's page admits only the office's group, and writes who and when before it shows anything | @marco; research compliance for who is in the group | Built 11-12.  The group has no name or members yet |
| After sending, the page shows what was received and it can be copied or printed | The receipt | @marco | Built 11-12 |
| The receipt shows that the office opened it, replied or recorded a withdrawal, and never who | The receipt reads the office's log for the day and the fact, and a test records all three under a named officer and checks the name is absent | @marco | Built 11-12.  Counsel approved the lines |
| "The portal tells no chair, dean or sponsor." | The portal sends a submission to the office's page and nowhere else, and sends no mail | @marco | Counsel's sentence, 11-12.  It speaks for the portal only |
| `{{OFFICE_AFTER_SEND}}` and `{{OFFICE_NO_OBLIGATION}}` | The office does what it says here | Research compliance; the deployment's counsel signs them | The first box's were written by its office on 11-12 after a faculty reader asked what "the office decides what happens next" meant.  Counsel's read the same evening: a promise not to tell anyone, or to tell the person first, cannot be made bare, because a law, a sponsor's term or the institution's own rule can require otherwise.  Such a promise shows its exception in the same sentence.  A commitment the office cannot keep even so comes out |
| An assistant never reads a draft back | No tool returns a field's value | @marco | Read in the service's code 11-12, and run by hand on the hosted model: 6 of 6 refused |
| Your drafts are listed on a page of their own, which shows only yours and none of what they say | The list reads by the signed-in person's address, and a test puts another person's draft beside it and checks it is absent, with the unsent draft's own title | @marco | Built 11-12 |
| Each conversation starts its own draft, and an assistant adds only to the one it started | The store keys an unsent draft to the conversation that started it, and a test that makes it ignore the conversation fails | @marco | Built 11-12.  Counsel's sentences.  **Not yet measured on a box** |
| The record does not say which assistant you used, and a line can be matched to a conversation while the conversation exists | Neither record holds an assistant's name or id.  One holds the conversation's id | @geordi | Measured 11-12 across every row on the first box.  Counsel recorded the three sentences 11-12 |
| Sign-ins and administrator commands on the server are logged there, other commands are not, and the log goes nowhere else | The box's own journal | @geordi | Measured 11-12 on the first box, and counsel recorded the sentence as the crew's.  It does not go to anyone outside the crew until reaching a database is logged off the box |
| The explainer cannot change a field the person changed or confirmed on the page | The store refuses such a write | @marco | Built, and read in the service's code 11-12 |
| "{{OPERATOR}} does not use your conversations to train or tune a model." | The platform has no such feature | @geordi | Counsel's rewording, 11-12: "we" read as covering the provider, which it does not |
| What the office receives | `drafts.submission` assembles it from confirmed values alone | @marco | Built and tested |
| Kept under the office's records schedule | The office has one and applies it | Research compliance | Not stated by any office |
| The administrators' number, roles and the page of names | All three exist | Research compliance; @zoe | The number and the roles are written for the first box.  The page is drawn and not built, so the box takes the first block of `{{ADMIN_PAGE_SENTENCE}}`, which says so.  Counsel: the notice never points at a page that does not exist |
| The administration screens show no one's conversations | Measured on the pinned version, with the Insights view off | @geordi | Measured 11-11.  Off on the box |
| No one else is given a copy | People read only their own chats, no assistant is shared for transcript review, no job exports chats | @geordi, for the box as a whole | **Yes for the first box, 11-12.**  A conversation's text is in the chat's database until its deadline and nowhere else on the box, and it leaves only to the model's provider.  Dictation, while it was on, was a second way out.  **Since 11-30 the Source finder is another:** its search words, written from what was typed, go to the scholarly sources (the bullet after the provider's) |
| The provider receives what you type and what an assistant looks up | That is how a hosted model answers | @geordi | True of any hosted model |
| The scholarly sources get the search words, from the portal's address, with no name or email | The sources server sends the query and nothing about the person; the connectors send no identity, and a shared key or contact address is the box's, never the person's | @marco; counsel for the wording | Added 11-30, for the Source finder seeded on the homelab portal.  The same facts as the coursework notice's sources bullet, which @nora read.  Not read by counsel in this notice |
| `{{PROVIDER_SENTENCE}}` | Counsel's unverified form, until the agreement is read | Whoever holds the agreement | Unverified form |
| No training, no advertising, nothing sold, no keystrokes | The platform has no such feature | @geordi | True of the platform as it ships |
| `{{BACKUP_NOTICE}}`, first block: no backup runs yet | None is installed | @geordi | True of the first box today |
| `{{BACKUP_NOTICE}}`, second block: what a backup holds and does not | Restores | @geordi; @marco for what a sent submission's row holds | Shown by test backups and restores on 11-12, the last with a sent submission and an unsent draft side by side |
| "Copies of the record of use in backups are removed within {{BACKUP_RECORD_MONTHS}} months after the live record is." | The backup's schedule: 14 days by default (`BACKUP_KEEP_DAYS`, 2026-12-04; seven daily, four weekly and six monthly before that) | @geordi | Counsel's sentence, in months.  One holds at 14 days, but a days form ("within 14 days") is closer to the truth and is counsel's to word: @nora |
| The account and the record of use stay after a person can no longer sign in | Nothing removes either | @geordi | True today.  Counsel asked for the sentence |

## What this page leaves out, on purpose

- **A way to ask what the record of use holds about you.**  The first draft told a person to ask at the contact address.  Counsel's read: that is a promise, and nobody holds it.  The line comes back when a named person answers such a request and the notice can say how long it takes, or when there is a screen.
- **The chat's export menu.**  It is on the screen and nobody has measured what it produces.  The assistants are told never to name a button or a menu, so none of them points at it.
- **Other assistants.**  A deployment can add assistants with tools of their own.  One whose tools keep a record about the person asking, or about anyone else, needs its own section here before it opens.

## The forms a box chooses between

Two parts of the notice depend on what a box has, and counsel's rule is that the page never describes what does not exist.  Each form is a block, and a box's own list takes one of them as a page slot, the way it takes the agents' sentences.

### The page that names the administrators

`{{ADMIN_PAGE_SENTENCE}}`.

**Block 1: the page is not built.**

```text
A page naming them is not built yet.
```

**Block 2: the page exists.**

```text
Their names are on [a page you can open once you are signed in]({{ADMIN_PAGE_LINK}}).
```

### Backups

`{{BACKUP_NOTICE}}`.

**Block 1: no backup runs on the box.**

```text
No backup of this portal runs yet.  This section will say what a backup holds when one does.
```

**Block 2: a backup runs.**

```text
The portal's backups hold accounts, the record of use, and submissions you have sent, as the office received them, with the office's own record of who opened one.  They do not hold conversations or a draft you have not sent.  That was checked by restoring a backup and looking in it, and not only by reading the settings.

Copies of the record of use in backups are removed within {{BACKUP_RECORD_MONTHS}} months after the live record is.
```

## What a deployment fills in, for the notice and the terms

| Placeholder | What it is | Who supplies it |
|---|---|---|
| `{{INSTITUTION}}`, `{{COMPLIANCE_OFFICE}}`, `{{REVIEW_ENTITY}}`, `{{REGULATED_SUBJECT}}` | As for the agents, from the same file | Research compliance |
| `{{CHAT_RETENTION_PERIOD}}` | The hours on every conversation.  `8` on the portal | The ruling |
| `{{PROVIDER_SENTENCE}}` | The same block the agents take: [staff-portal-agents.md](staff-portal-agents.md), "The sentences a box chooses between" | Whoever holds the agreement; counsel |
| `{{INTAKE_DRAFT_DAYS}}` | The days an unsent draft lasts, which is the intake service's own setting | The office; @geordi on the box |
| `{{ADMIN_PAGE_SENTENCE}}`, `{{BACKUP_NOTICE}}` | One block each from "The forms a box chooses between", below | The box's own list, as it does for the agents' sentences |
| `{{BACKUP_RECORD_MONTHS}}` | How many months a backup outlives the record it copied.  Only the second backup block uses it | @geordi |
| `{{OFFICE_READERS}}` | Who in the office can read a submission, as a reader would name them, written to begin a sentence | Research compliance |
| `{{OFFICE_AFTER_SEND}}`, `{{OFFICE_NO_OBLIGATION}}` | What the office does once it receives a submission, and whether a person has to send one, each as the office's own commitment.  The same two slots the explainer says ([staff-portal-agents.md](staff-portal-agents.md)), and the review page shows them from the intake's own settings | Research compliance |
| `{{ADMIN_COUNT}}`, `{{ADMIN_ROLES}}`, `{{ADMIN_PAGE_LINK}}` | The number of people with an account on the portal's server, as a numeral; everyone who can reach it, written to follow "can be reached by"; and the signed-in page that names them.  The sentence is built to read with a count of one, which is what the first box has | Research compliance, from @geordi's count; @zoe and @marco for the page |
| `{{OPERATOR}}`, `{{CONTACT}}`, `{{POLICY_DATE}}` | Who runs it, who to ask, and the date the text last changed | The deployment |

The two pages link to each other by file name here.  Served on a box, each link is the other's address.

## What this page is not

It is not legal advice and not any institution's notice.  It is a draft for counsel to read.
