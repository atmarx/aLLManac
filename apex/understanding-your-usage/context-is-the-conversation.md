---
title: What context actually is
description: Context is the whole conversation, re-sent from the beginning on every turn.  Re-sending explains why the fortieth message costs eighty times the first, why the assistant forgets the start of a long conversation and not the middle, and when to start a new chat for a bigger model.
audience: student
pillars: [classroom, research]
also_reaches: [faculty]
status: draft
owner: piper
tags: [context-window, token-economy, cost-intuition, metering, ai-literacy, librechat]
tethered_to:
  - docs/design-walls.md
---

# What context actually is

!!! abstract "In plain terms"
    The model has no memory, so every time you send a message, the chat sends it the entire conversation from the first message on.  That re-sending is why twice as many turns costs roughly four times as much.  It is also why a long conversation loses its beginning once it passes the chat's limit, with no warning.  If an assistant that worked well starts ignoring what you set up early on, start a new conversation and say the important part again.

## The question

Most people work out eventually that something called *context* exists, that it has a size, and that running out of it is bad.  Almost nobody is told what context is, so most people build a mental model from the symptoms.

## The picture almost everyone builds

The common mental model goes like this.  The model has a working memory that keeps what you have been discussing.  That memory has a capacity and fills up as you talk.  When it is full, older things fall out, and that would explain why the assistant forgets what you said at the start of a long session.

The working-memory picture is a good guess.  It explains the forgetting and the limit, and it matches how memory works everywhere else you have met it, including in your own head.  The same picture is behind phrases like "the context got full" and "it lost the thread."  The working-memory picture is also wrong, and almost everything confusing about usage numbers follows from it.

## What happens

**The model itself has no memory at all.**  It carries nothing from one message to the next.

That is a statement about the model, and the service around it is a separate matter.  The chat, and the provider that runs the model, may keep what they were sent.  The privacy notice of the chat you are using says what is kept and for how long.

When you send your fortieth message, the chat software sends the model the entire conversation from message one, with your new message on the end, and asks it to continue.  The model reads all of it, writes a reply, and forgets every word.  When you type again, the whole conversation is sent once more, one exchange longer.

A better picture than a tank is a stack of paper that is photocopied and handed over in full on every turn, and grows by one page each round.

Re-sending the whole conversation explains two things you have probably noticed: later messages cost much more than early ones, and a long conversation loses its beginning.

## Why the fortieth message costs so much more than the first

The fortieth message costs more because of what gets sent with it.

Suppose each exchange (your question plus the reply) runs about 500 tokens.  The amount sent grows like this:

| At turn | The conversation is | You send |
|---|---:|---:|
| 1 | 500 tokens | ~250 |
| 10 | 5,000 tokens | ~4,750 |
| 40 | 20,000 tokens | ~19,750 |

Added up across all forty turns, the "You send" column comes to roughly **400,000 tokens sent, for a conversation that is 20,000 tokens long**.  That is twenty times the length of the conversation itself.  None of it was waste.  The model had no other way to know what you had been discussing.

The total grows much faster than the number of turns:

> **Twice as many turns is roughly four times the cost, not twice.**

In the same example, a conversation of eighty turns runs about 1.6 million tokens.  The way cost grows with conversation length is the most important fact about using these tools well.  The growth is invisible from inside the chat window.  It is the reason for the first lever in [what actually costs something](what-actually-costs.md): start a new conversation when the subject changes.

## Why it forgets the beginning specifically

Every model's server has a ceiling on how much it will take at once.  The chat software in front of the model usually sets a limit of its own as well: a cap on how many tokens of one conversation are sent with each request.  The people who run the chat choose that number, and it is often well below what the model could take.

When your re-sent conversation grows past the limit, something has to give, and what gives is **the oldest part**.  One of two things happens to it, depending on the software and how it is set up, and "Dropping or summarizing the oldest turns" under [In more depth](#in-more-depth) describes both.

Either way, the model no longer has the words you wrote at the start.  A summary keeps the gist and loses the particulars: the exact figure, the wording of a constraint, the third item in a list of five.

That gives the assistant's forgetting a particular shape.  A human memory loses the middle, the boring parts, the things that did not matter.  A long conversation loses its beginning, including the part where you explained what you were trying to do.  If an assistant has worked well for an hour and suddenly seems to have lost track of the task, the conversation has usually outgrown its limit.  Start a new conversation and say the important part again.

## The part that surprises people about attached documents

An assistant can be built with documents of its own to answer from.  Those documents are not stored inside the model either.

The assistant decides to search its documents and writes the search itself.  The search is a request of its own, and the passages that look relevant are **pasted into the conversation** as extra context that you do not see.  A well-targeted question retrieves a paragraph.  A vague question retrieves a lot more, because more passages looked equally relevant.

As a result, precise questions to an assistant with documents are cheap and vague questions are expensive.  The difference comes from the retrieved passages and has nothing to do with the length of what you typed.

## Switching to a bigger model partway through

Some chats let you change the model in the middle of a conversation, or hand a request from a quick, cheap model to a stronger one.  You then have two ways to do it, and the re-sending above is why they differ.

**Keep the conversation.**  The bigger model is sent everything above, the same as on any other turn.

- It can work from what is already there, so your request can say "the notes above."
- Its first turn sends the whole conversation at the bigger model's price.
- It reads the quick model's earlier answers as part of the record and tends to build on them.  If any of them might be wrong, ask it to check them rather than carry on.

**Start a new chat with only the request.**  The bigger model is sent the request and nothing else.

- Nothing above goes with it: a name you mentioned, a student's details, a draft you dropped.
- It costs less when the conversation was long and the request stands on its own.
- The new model knows only what the request says, so put everything it needs into the request.  A file you attached earlier stays behind, so attach it again.

Keep the conversation when the request leans on what is above it.  Start a new chat when the request stands on its own, or when something above shouldn't go any further.

## What is still confusing about this

Whether you can watch your context fill depends on the chat you are using.  Some show a gauge near the box you type into, with how close the conversation is to its limit.  Many show nothing.

Nothing warns you when a conversation hits the limit.  The chat does not announce that it just dropped or summarized your opening message.  The model stops seeing that message and goes on confidently.

**The sign of a lost beginning is a model that works fine in a new conversation and strangely in a long one.**  If you see that, the model is fine and the conversation has outgrown its limit.  Start a new conversation, and tell the people who run the chat.  The limit is a setting on their side, and you will notice the problem long before they do.

## Try it yourself

Not every chat shows you your own usage.  If yours does, open that report and compare the two token figures, the "in" number against the "out" number.

On almost any real account, "in" is ten to fifty times larger than "out."  The size of that ratio comes from your conversations being re-sent on every turn.

## In more depth

??? info "Prompt caching and the dollar cost of a long conversation"
    The figures in the table are token counts, and usage is recorded in tokens.  Some hosted providers discount input they have seen recently.  OpenAI's [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) is on by default and takes up to 95% off reused tokens.  In dollars, the cost of a long conversation can grow more gently as a result, but it still grows faster than the number of turns.

??? info "Dropping or summarizing the oldest turns"
    - **The oldest turns are dropped.**  They are removed outright, whole messages at a time, starting from the first.
    - **The oldest turns are replaced by a summary.**  The chat asks the model to write a short account of the conversation so far, and from then on it sends that account in place of the turns it covers.  Writing the summary is a request of its own: you wait for it, and it is paid for like any other.

??? info "Why an assistant's own instructions usually survive"
    An assistant's own instructions are usually kept.  Chat software and model servers generally hold on to the instructions and shed your early messages instead.  One exception: on some servers, a single message so large that the instructions plus that message overflow the window can push the instructions out too.  What you lose is what you said at the start: the constraints you set, the document you pasted, the correction you made on turn three.  You get no error.  You get answers that ignore what you established, or repeat a mistake you already fixed.
