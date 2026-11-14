"""Which help pages a pillar builds (docs/pillars.py, docs/help-layers.md)."""
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "docs"))
import pillars  # noqa: E402


def test_a_box_that_never_set_it_is_a_classroom(monkeypatch):
    monkeypatch.delenv("DOCS_PILLAR", raising=False)
    assert pillars.current() == "classroom"
    monkeypatch.setenv("DOCS_PILLAR", "")
    assert pillars.current() == "classroom"
    monkeypatch.setenv("DOCS_PILLAR", "portal")
    assert pillars.current() == "portal"


def test_a_misspelled_pillar_stops_the_build(monkeypatch):
    # A name nobody declares would build an empty site and say nothing.
    monkeypatch.setenv("DOCS_PILLAR", "portals")
    with pytest.raises(SystemExit, match="portals"):
        pillars.current()


def test_a_page_must_say_which_pillars_and_name_real_ones():
    with pytest.raises(SystemExit, match="no `pillars:`"):
        pillars.of("apex/x.md", {})
    with pytest.raises(SystemExit, match="no `pillars:`"):
        pillars.of("apex/x.md", {"pillars": []})
    with pytest.raises(SystemExit, match="'staff'"):
        pillars.of("apex/x.md", {"pillars": ["classroom", "staff"]})
    assert pillars.of("apex/x.md", {"pillars": ["portal"]}) == ["portal"]


def test_every_help_page_declares_its_pillars():
    for path in sorted((ROOT / "apex").rglob("*.md")):
        fm = yaml.safe_load(path.read_text().split("---", 2)[1]) or {}
        pillars.of(path.relative_to(ROOT), fm)
