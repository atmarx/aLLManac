"""The office's page: where research compliance reads what was sent
(docs/staff-portal-screens.md, section 5; research compliance and counsel,
2026-11-12).

A submission stays in this store.  The office reads it on a signed-in page
open to the office's own group and nobody else.  No agent reads it, no mail
carries a field, and nothing here edits one.  Every opening of a submission
is logged, who and when, never what it showed (counsel's line, the same as
Et Al's faculty door), and the log is shown to the office on the submission.
A withdrawal is a request recorded beside the submission; it changes nothing
in what was received.  The office marks two things and no words (research
compliance, 2026-11-12): who will answer, set by that member for themselves,
and when a reply went and how.  No outcome and no note: a determination lives
in the office's own records.  A later mark shows on top; the history stays.  The list shows no field, so every read of what a
person wrote is an opening the log counts.
"""

from . import drafts, words

# How a withdrawal request reached the office.  A fixed list, so a record
# never holds anyone's words.
HOW = ("by email to the office's address", "by letter", "in person", "by phone")
# How a reply went to the person.
REPLY_HOW = ("by email to the person's address", "by letter", "in person", "by phone")


def sent(c) -> list[dict]:
    """Every submission, newest first, with no field: reference, when, who,
    any withdrawal request, and how often the office has opened it."""
    out = []
    for d in c.execute("SELECT id, owner, sent_at, reference FROM draft WHERE sent_at IS NOT NULL "
                       "ORDER BY sent_at DESC, id"):
        opens = c.execute("SELECT count(*), max(at) FROM office_open WHERE draft_id=?", (d["id"],)).fetchone()
        w = c.execute("SELECT min(received_on) FROM withdrawal WHERE draft_id=?", (d["id"],)).fetchone()[0]
        taken, replied = latest(c, d["id"])
        out.append({"id": d["id"], "owner": d["owner"], "sent_at": d["sent_at"], "reference": d["reference"],
                    "opened": opens[0], "last_opened": opens[1], "withdrawal": w,
                    "taken_by": taken["by_name"] if taken else None,
                    "replied_on": replied["on_date"] if replied else None})
    return out


def by_reference(c, ref: str):
    return c.execute("SELECT * FROM draft WHERE reference=? AND sent_at IS NOT NULL", (ref,)).fetchone()


def opened(c, draft_id: str, reader: str, name: str) -> str:
    """Log one opening, before anything of the submission is read.  Returns its time."""
    at = drafts.now()
    c.execute("INSERT INTO office_open (at, reader, reader_name, draft_id) VALUES (?,?,?,?)",
              (at, reader, name, draft_id))
    return at


def openings(c, draft_id: str) -> list:
    return c.execute("SELECT at, reader, reader_name FROM office_open WHERE draft_id=? ORDER BY at, id",
                     (draft_id,)).fetchall()


def withdrawals(c, draft_id: str) -> list:
    return c.execute("SELECT * FROM withdrawal WHERE draft_id=? ORDER BY id", (draft_id,)).fetchall()


def record_withdrawal(c, draft_id: str, received_on: str, how: str, by: str, name: str) -> None:
    d = words.parse(received_on)
    if d is None:
        raise drafts.Blocked("The date the request reached the office is a full date.")
    if d > words.today():
        raise drafts.Blocked("The date the request reached the office can't be later than today.")
    if how not in HOW:
        raise drafts.Blocked("Say how the request came, from the list.")
    c.execute("INSERT INTO withdrawal (draft_id, received_on, how, recorded_by, recorded_by_name, recorded_at) "
              "VALUES (?,?,?,?,?,?)", (draft_id, d.isoformat(), how, by, name, drafts.now()))


def marks(c, draft_id: str) -> list:
    """Every mark on a submission, newest first."""
    return c.execute("SELECT * FROM office_mark WHERE draft_id=? ORDER BY id DESC", (draft_id,)).fetchall()


def latest(c, draft_id: str):
    """(the latest "taken", the latest "replied"), either None."""
    q = "SELECT * FROM office_mark WHERE draft_id=? AND kind=? ORDER BY id DESC LIMIT 1"
    return (c.execute(q, (draft_id, "taken")).fetchone(), c.execute(q, (draft_id, "replied")).fetchone())


def take(c, draft_id: str, by: str, name: str) -> None:
    """The member who will answer, for themselves only: `by` is always the session's own."""
    c.execute("INSERT INTO office_mark (draft_id, kind, at, by, by_name) VALUES (?,?,?,?,?)",
              (draft_id, "taken", drafts.now(), by, name))


def replied(c, draft_id: str, on: str, how: str, by: str, name: str) -> None:
    d = words.parse(on)
    if d is None:
        raise drafts.Blocked("The date the reply went is a full date.")
    if d > words.today():
        raise drafts.Blocked("The date the reply went can't be later than today.")
    if how not in REPLY_HOW:
        raise drafts.Blocked("Say how the reply went, from the list.")
    c.execute("INSERT INTO office_mark (draft_id, kind, at, by, by_name, on_date, how) VALUES (?,?,?,?,?,?,?)",
              (draft_id, "replied", drafts.now(), by, name, d.isoformat(), how))


# How a reply went, as the person reads it on their own receipt.
REPLY_HOW_TO_THEM = dict(zip(REPLY_HOW, ("by email to your address", "by letter", "in person", "by phone")))


def for_the_person(c, draft_id: str) -> dict:
    """What the office recorded about a person's own submission, for their
    receipt (research compliance, 2026-11-12, from counsel's offer): that it
    was opened and when it first was, the latest reply recorded and how it
    went, and any request to withdraw it.  Never which member: the person is
    shown that the office did, not who in it."""
    first = c.execute("SELECT min(at) FROM office_open WHERE draft_id=?", (draft_id,)).fetchone()[0]
    _, replied = latest(c, draft_id)
    w = c.execute("SELECT min(received_on) FROM withdrawal WHERE draft_id=?", (draft_id,)).fetchone()[0]
    return {"first_opened": first,
            "replied_on": replied["on_date"] if replied else None,
            "replied_how": REPLY_HOW_TO_THEM.get(replied["how"]) if replied else None,
            "withdrawal": w}
