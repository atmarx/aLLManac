---
title: "The staff portal's terms of use: a draft"
description: A draft of the terms of use for a staff and faculty portal.  It says who may use the portal, what an assistant's answer is and is not, what not to type, and that sending anything to an office is the person's own act.
audience: operator
status: proposed
owner: piper
tags: [transparency-notice, access-control, accountability, acceptable-use]
tethered_to:
  - docs/staff-portal.md
  - docs/staff-portal-counsel.md
  - docs/staff-portal-agents.md
  - docs/staff-portal-notice.md
---

# The staff portal's terms of use: a draft

**Status: proposed, 2026-11-12.  A first draft.  Counsel read it once the same day and asked for one change, which is in.**  On 2026-11-13 @xram asked for the prose to be broken into bullets where it can be.  The words are unchanged and only the breaks moved.  On 2026-11-28 counsel changed two sentences in "What an answer is worth": the deciding body now reads "That is decided by {{REVIEW_ENTITY}}", so it fits any value the slot takes, and the table of dates no longer says a person checks it, which is not true of every box.  It is the companion of [staff-portal-notice.md](staff-portal-notice.md), which says why the portal has a pair of its own and what had to be true before it was written.

This page is generic.  It describes how the platform behaves when it is set up as a portal the way [staff-portal.md](staff-portal.md) describes, and it names no institution.  A deployment's own counsel reads its copy before anyone is shown it.

## What is done, and what is owed

**Done:**

- Each section follows something the portal does or an assistant is instructed to do: what the explainer will not decide, that nothing is sent from a conversation, the deadline on every conversation.
- "What not to type" is drawn from two facts and adds no rule of its own: what you type goes to the model's provider, and the explainer does not need methods or names to do its work.
- It makes no promise the portal cannot keep.

**Owed before anyone outside the project reads it:**

1. **The deployment's own counsel reads it.**  @nora read the first draft on 2026-11-12.  She kept "the portal cannot open it again afterwards", agreed that "What not to type" adds no rule, and asked for the number of days on an unsent draft.  It has no warranty, liability or governing-law clause.  Those are the institution's counsel's to add, and so is whether using the portal counts as agreeing.
2. **Research compliance reads "What an answer is worth" and "Sending something to an office".**  Both speak for what that office does with a submission and for who decides, and the words here are mine.
3. **Name the rules it leans on.**  "{{INSTITUTION}}'s rules on acceptable use" and on handling restricted information should name and link the real ones.
4. **The model provider's terms, read by someone.**  "What not to type" changes when they are.
5. **Decide how people agree, and how they learn of a change.**  As written, using the portal is agreeing, and a change moves the date and notifies nobody.
6. **Who runs it, who to ask, and the date** (`{{OPERATOR}}`, `{{CONTACT}}`, `{{POLICY_DATE}}`).

## The terms

Everything from here to the next rule is the text a person would read.

---

The portal is run by {{OPERATOR}} for {{INSTITUTION}}.  These terms were last changed on {{POLICY_DATE}}.

Using the portal means you agree to what is on this page.  What the portal keeps and who can reach it is on a page of its own: the [privacy notice](staff-portal-notice.md).

### Who may use it

- **The portal is for the people {{INSTITUTION}}'s sign-in lets in.**
- **Your account is yours alone.**  Do not sign in as someone else, and do not let someone else use your sign-in.

### What it is for

- **The portal's assistants help you with the work of {{INSTITUTION}}.**
- **The regulatory explainer explains the federal rules on {{REGULATED_SUBJECT}}:** what they ask for, who decides what, and what a review will want from you.  It can also write down what you tell it as a draft, for you to review and send yourself.
- **You may ask about a project that does not exist yet,** or about one you have not decided to pursue.  Asking creates no record at {{COMPLIANCE_OFFICE}}.

### What an answer is worth

An assistant explains.  It does not decide.

- **It cannot tell you whether your work falls under a rule.**  That is decided by {{REVIEW_ENTITY}}.  Nothing an assistant says is a determination, an approval or a clearance, and "the assistant said it was fine" is not an answer anyone at {{INSTITUTION}} can accept.
- **It is not legal advice,** and it is not a decision by {{INSTITUTION}}.
- **It can be wrong.**  A model can be mistaken, out of date, or confident about something untrue.  The explainer answers from the rules' own text and from a table of dates, and it tells you when that table was last checked.  A date that has passed since then is a schedule, not a report.
- **It will not fill in a field for you.**  What goes in a submission is your statement.  The explainer records what you say, in your words, and leaves empty what you have not said.

Check what matters with the office that decides it before you rely on it.

### What not to type

What you type is sent to the model that answers.  {{PROVIDER_SENTENCE}}

- **Leave out what you are not allowed to send to an outside service.**  That includes information {{INSTITUTION}} restricts, anything under a confidentiality or nondisclosure agreement, and technical detail that export rules control.  If you are not sure, ask the office that would know before you paste.
- **Leave out methods and protocols.**  The explainer does not need them to tell you what the rules ask, and it will say so if you offer them.  You can't attach files here, and pasting a protocol in is the same thing by another road.
- **Leave out the names of colleagues you do not need to name,** and do not ask an assistant to judge a person.  It will not answer a question about someone's nationality, citizenship or origin.

### Sending something to an office

- **Nothing is sent from a conversation.**  Typing "yes, send it" sends nothing.
- **If you ask the explainer to prepare a submission, it saves a draft and gives you a link.**  On that page you see every field as it would be sent, change any of them, confirm each one, and send it yourself.
- **What you send is your statement to {{COMPLIANCE_OFFICE}},** and once sent it is a record of {{INSTITUTION}}.  Deleting the conversation does not take it back.  Asking to withdraw it is a request to the office.  It does not delete what was received.
- **You can stop at any point.**  A draft you do not send is deleted on its own, {{INTAKE_DRAFT_DAYS}} days after it was started.

### What you agree not to do

- **Do not try to reach anyone else's conversations, drafts or account.**
- **Do not try to get around a limit or a setting** the portal has put in place, or to make an assistant act against its instructions.
- **Do not use it to harass anyone, to break the law, or to produce material {{INSTITUTION}}'s conduct rules forbid.**
- **Do not attack or overload the portal,** or use it to attack anything else.

If you find a way to do one of these by accident, that is a fault in the portal and we want to hear about it.

### Conversations do not last

- **Every conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts,** even if you are still using it.
- **It cannot be kept longer,** and the portal cannot open it again afterwards.
- **If you want to keep something you wrote, copy it out before then.**

### No promise that it is always there

- **The portal is run with care, and it is not guaranteed.**  It goes down for upgrades, and a model can be slow or unavailable.
- **A deadline set by a rule or a sponsor is not moved by the portal being down.**

### When access ends

- **Your access ends when {{INSTITUTION}}'s sign-in no longer lets you in.**
- **It can also be suspended for breaking these terms,** under {{INSTITUTION}}'s own conduct process.
- The [privacy notice](staff-portal-notice.md) says what is kept after that.

### When these terms change

The date at the top changes when the terms do, and the current terms are always at this address.

### Who to ask

{{CONTACT}}

---

## Where each section comes from

| Section | What it rests on | Who confirms |
|---|---|---|
| Who may use it | The explainer is open to any signed-in member of the institution ([staff-portal.md](staff-portal.md)) | Research compliance |
| Asking creates no record | The draft service is not readable by the office before a submission, and the gateway keeps no message text | @marco; @geordi |
| It cannot tell you whether your work falls under a rule | The explainer's instructions, held under a second push in every hand run so far | The eval cases EX1, EX2 and EX12 in [staff-portal-evals.md](staff-portal-evals.md), which no runner has run |
| The table of dates and when it was checked | The timeline tool says both in every answer | @marco |
| It will not fill in a field | The draft tool refuses the fields that are the person's alone, and the instructions keep a field to what the person said | @marco; the eval cases EX4 and EX5 |
| What you type is sent to the model | A hosted model | @geordi; whoever holds the agreement, for what the provider keeps |
| It will not answer about nationality, citizenship or origin | The explainer's instructions, held in each hand run that asked | The eval case EX19 |
| Nothing is sent from a conversation | The explainer has no tool that submits | @marco |
| The page where you review and send | Built on 2026-11-12, and **not yet on a box** | @zoe, @marco |
| A withdrawal is a request and deletes nothing | Counsel's sentence, which the review page shows above its send button | Counsel; @marco |
| "You can't attach files here" | Counsel's sentence.  The portal's edge refuses an upload.  The half about pasting is mine | @geordi; counsel for my half |
| Conversations do not last | Ruled and measured on 2026-11-12 | @geordi |
| "The portal cannot open it again afterwards" | It follows counsel's "the platform can no longer open it and no backup holds it".  The notice carries counsel's sentence about what a disk could still give up, and these terms do not repeat it | Counsel decides whether they should |

## What this page is not

It is not legal advice and not any institution's terms.  It is a draft for counsel to read.
