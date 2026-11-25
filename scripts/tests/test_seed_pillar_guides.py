"""A guide this box's pillar builds no corpus for isn't seeded or checked.

The research pillar's corpus has no Agent Design Guide, and until 2026-11-24
the seeder (and agents-check, which asks the same function) stopped on its
missing SYSTEM-PROMPT.md, so the Labs' deploy was red with nothing to seed.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import seed_agents as sa  # noqa: E402


def _corpus(tmp_path, monkeypatch, built, readme=True):
    root = tmp_path / "corpus"
    root.mkdir()
    if readme:
        (root / "README.md").write_text("built\n")
    for slug in built:
        (root / slug).mkdir()
        (root / slug / "SYSTEM-PROMPT.md").write_text(f"You are the {slug}.\n")
    monkeypatch.setattr(sa, "CORPUS", root)
    monkeypatch.setattr(sa.site_agents, "LIST", tmp_path / "no-agents.yaml")


def test_a_guide_the_pillar_left_out_is_skipped(tmp_path, monkeypatch):
    every = [g[0] for g in sa.GUIDES]
    _corpus(tmp_path, monkeypatch, [s for s in every if s != "design-guide"])
    slugs = [a["slug"] for a in sa.agent_specs()]
    assert "design-guide" not in slugs
    assert slugs == [s for s in every if s != "design-guide"]


def test_no_corpus_at_all_still_stops(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch, [], readme=False)
    with pytest.raises(SystemExit, match="docs-corpus"):
        sa.agent_specs()


def test_a_folder_without_its_prompt_still_stops(tmp_path, monkeypatch):
    _corpus(tmp_path, monkeypatch, [g[0] for g in sa.GUIDES])
    (tmp_path / "corpus" / "welcome" / "SYSTEM-PROMPT.md").unlink()
    with pytest.raises(SystemExit, match="welcome"):
        sa.agent_specs()
