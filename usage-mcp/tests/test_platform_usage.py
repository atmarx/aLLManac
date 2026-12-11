"""platform_usage: who may ask, what the window means, and how the rollup counts.

The SQL itself runs against Postgres and was read against a live ledger by
hand (2026-12-11); these tests feed the tool rows in the shape that SQL
returns and check what it does with them.

Run with: python -m pytest -q usage-mcp/tests  (needs requirements.txt)
"""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import server  # noqa: E402
from fastmcp.exceptions import ToolError  # noqa: E402

ADMIN = "it.admin@example.edu"
ROSTER = {
    "admins": [ADMIN],
    "courses": {
        "chem101": {"name": "Chem 101", "faculty": ["prof.vex@example.edu"],
                    "students": ["amaya@example.edu", "bram@example.edu"],
                    "aliases": {"amaya@example.edu": ["amaya-key"]},
                    "archived": False},
        "engr301": {"name": "Engr 301", "faculty": ["prof.vex@example.edu"],
                    "students": ["cato@example.edu"], "aliases": {},
                    "archived": False},
    },
}


def _row(owner, ident, reqs=1, t_in=100, t_out=10, cread=0, cwrite=0,
         reason=0, dollars=0.01):
    return {"owner": owner, "ident": ident, "reqs": reqs, "t_in": t_in,
            "t_out": t_out, "t_cread": cread, "t_cwrite": cwrite,
            "t_reason": reason, "dollars": dollars}


class _Pool:
    def __init__(self, rows, mix):
        self.rows, self.mix, self.args = rows, mix, []

    async def fetch(self, sql, *args):
        self.args.append(args)
        return self.mix if "model_group" in sql else self.rows


@pytest.fixture
def ask(monkeypatch):
    def run(rows=(), mix=(), who=ADMIN, here="", **kw):
        pool = _Pool(list(rows), list(mix))
        monkeypatch.setattr(server, "_ident", lambda: (who, "USER", here))
        monkeypatch.setattr(server, "_load_roster", lambda: ROSTER)
        monkeypatch.setitem(server._roster_cache, "error", None)

        async def db():
            return pool
        monkeypatch.setattr(server, "_db", db)
        return asyncio.run(server.platform_usage(**kw)), pool
    return run


def test_only_roster_admins(ask):
    with pytest.raises(ToolError, match="platform admins"):
        ask(who="prof.vex@example.edu")


def test_never_inside_a_course(ask):
    # A course's token can name any email, an admin's included, so the room
    # decides before the roster does.
    with pytest.raises(ToolError, match="not inside a course"):
        ask(here="chem101")


def test_people_are_folded_and_bare_keys_are_not_people(ask):
    out, _ = ask(rows=[
        _row("chem101", "amaya@example.edu", reqs=3),
        _row("chem101", "amaya-key", reqs=2),        # her key: same person
        _row("chem101", "bram@example.edu"),
        _row("chem101", None, reqs=4),               # a key with no user
    ])
    line = next(l for l in out.splitlines() if l.startswith("| chem101"))
    cells = [c.strip() for c in line.strip("|").split("|")]
    assert cells[1] == "2 of 3"      # amaya once, bram; roster is 2 + 1 faculty
    assert cells[2] == "10"          # every request counts, the bare key's too


def test_idle_unknown_and_outside_rows(ask):
    out, _ = ask(rows=[
        _row("chem101", "amaya@example.edu"),
        _row("vexlab", "prof.vex@example.edu"),      # a lab key, not a course
        _row("platform", "cato@example.edu"),
        _row("", None),
    ])
    assert "No activity: engr301." in out
    assert "| vexlab (not on the roster) | 1 |" in out
    assert f"| the {server.PLATFORM} chat | 1 |" in out
    assert "no owner" in out


def test_totals_and_cache_columns(ask):
    out, _ = ask(rows=[
        _row("chem101", "amaya@example.edu", t_in=1000, cread=600, cwrite=200,
             t_out=50, reason=20, dollars=1.5),
        _row("engr301", "amaya@example.edu", t_in=500, cread=0, cwrite=0,
             t_out=25, reason=5, dollars=0.5),
    ])
    total = next(l for l in out.splitlines() if l.startswith("**Total:**"))
    # One person across two courses counts once in the total.
    assert total.startswith("**Total:** 1 people")
    assert "1,500 in (600 of it cached)" in total
    assert "200 cache writes" in total
    assert "75 out (25 of it reasoning)" in total
    assert "$2.00" in total


def test_window_since_until(ask):
    _, pool = ask(since="2026-09-01", until="2026-09-30")
    start, end = pool.args[0]
    assert start == datetime(2026, 9, 1)
    assert end == datetime(2026, 10, 1)     # until is inclusive


@pytest.mark.parametrize("kw,msg", [
    ({"until": "2026-09-30"}, "needs a `since`"),
    ({"since": "2026-09-30", "until": "2026-09-01"}, "is before"),
    ({"since": "2026-02-30"}, "real date"),
    ({"since": "09/01/2026"}, "isn't a date"),
])
def test_window_refusals(ask, kw, msg):
    with pytest.raises(ToolError, match=msg):
        ask(**kw)


def test_future_since_refused(ask):
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")
    with pytest.raises(ToolError, match="hasn't happened"):
        ask(since=tomorrow)


def test_days_still_work(ask):
    _, pool = ask(days=365)
    start, end = pool.args[0]
    assert (end - start).days in (365, 366)
