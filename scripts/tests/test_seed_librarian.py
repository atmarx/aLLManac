"""The help-page librarian is seeded only where a box asks for it, carries
file_search alone, and is judged on who else its account's key reaches.

See docs/agent-contract.md, "The help-page librarian", and design-walls.md,
"An API key into a course" (the front door keeps keys for this one agent).
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import seed_agents as sa  # noqa: E402

AID = "agent_librarian01"


def _corpus(tmp_path, monkeypatch, librarian=True, prompt=True, on=True):
    root = tmp_path / "corpus"
    root.mkdir()
    (root / "README.md").write_text("built\n")
    for slug in [g[0] for g in sa.GUIDES] + (["librarian"] if librarian else []):
        (root / slug).mkdir()
        if prompt or slug != "librarian":
            (root / slug / "SYSTEM-PROMPT.md").write_text(f"You are the {slug}.\n")
    if librarian:
        (root / "librarian" / "user-guide.md").write_text("# The user guide\n")
    monkeypatch.setattr(sa, "CORPUS", root)
    monkeypatch.setattr(sa.site_agents, "LIST", tmp_path / "no-agents.yaml")
    monkeypatch.setattr(sa, "LIBRARIAN_ON", on)


def test_off_unless_the_box_turns_it_on(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch, on=False)
    assert "librarian" not in [a["slug"] for a in sa.agent_specs()]


def test_on_it_comes_last_with_file_search_alone(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch)
    specs = sa.agent_specs()
    lib = specs[-1]
    assert lib["slug"] == "librarian" and lib["name"] == "Help Librarian"
    assert lib["remote"] is True
    assert lib["mcp"] == [] and lib["servers"] == set()
    assert [f.name for f in lib["knowledge"]] == ["user-guide.md"]
    # No guide is remote: the realm-wide share stays theirs.
    assert not any(s.get("remote") for s in specs[:-1])


def test_a_pillar_with_no_librarian_shelf_skips_it(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch, librarian=False)
    assert "librarian" not in [a["slug"] for a in sa.agent_specs()]


def test_a_shelf_without_its_prompt_stops(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch, prompt=False)
    with pytest.raises(SystemExit, match="librarian"):
        sa.agent_specs()


def test_the_run_grants_remote_viewer_and_shares_nothing(tmp_path, monkeypatch):
    # The JS the seeder sends: the librarian's branch revokes public and
    # grants remoteAgent_viewer to one user, and never the realm-wide share.
    js = sa.JS
    branch = js[js.index("} else if (a.remote) {"):js.index("} else {\n      const sh")]
    assert "remoteAgent_viewer" in branch
    assert "'remoteAgent'" in branch and "public: false" in branch
    assert "agent_viewer'" not in branch.replace("remoteAgent_viewer", "")
    assert "const LIBRARIAN = '__LIBRARIAN__';" in js


def _reach(monkeypatch, **got):
    monkeypatch.setattr(sa, "_mongo", lambda q: json.dumps(got))
    return sa.librarian_reach(AID)


def test_one_grant_and_nothing_authored_is_clean(monkeypatch):
    assert _reach(monkeypatch, authored=0, grants=[f"remoteAgent {AID}"], realm=[]) == []


def test_an_authored_agent_widens_the_key(monkeypatch):
    bad = _reach(monkeypatch, authored=1, grants=[f"remoteAgent {AID}"], realm=[])
    assert any("authors 1" in b for b in bad)


def test_a_second_grant_widens_the_key(monkeypatch):
    bad = _reach(monkeypatch, authored=0, realm=[],
                 grants=[f"remoteAgent {AID}", "agent agent_coder"])
    assert any("agent agent_coder" in b for b in bad)


def test_no_grant_means_the_key_reaches_nothing(monkeypatch):
    bad = _reach(monkeypatch, authored=0, grants=[], realm=[])
    assert any("no remoteAgent grant" in b for b in bad)


def test_a_realm_share_puts_it_in_every_picker(monkeypatch):
    bad = _reach(monkeypatch, authored=0, grants=[f"remoteAgent {AID}"],
                 realm=["agent to public"])
    assert any("agent to public" in b for b in bad)


def test_a_missing_account_says_so(monkeypatch):
    bad = _reach(monkeypatch, missing="account")
    assert bad and "seed the librarian" in bad[0]
