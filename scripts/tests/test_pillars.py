"""A box's pillar (pillars/README.md): which help pages it builds
(docs/pillars.py, docs/help-layers.md) and the words the stack says on it."""
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "docs"))
import pillars  # noqa: E402


@pytest.fixture(autouse=True)
def _no_pillar(monkeypatch):
    # `just` exports both, so a test run under it starts with them set.
    monkeypatch.delenv("PILLAR", raising=False)
    monkeypatch.delenv("DOCS_PILLAR", raising=False)


def test_a_box_that_never_set_it_is_a_classroom(monkeypatch):
    assert pillars.current() == "classroom"
    monkeypatch.setenv("DOCS_PILLAR", "")
    assert pillars.current() == "classroom"
    monkeypatch.setenv("DOCS_PILLAR", "portal")
    assert pillars.current() == "portal"


def test_pillar_is_the_name_and_docs_pillar_still_works(monkeypatch):
    monkeypatch.setenv("PILLAR", "research")
    assert pillars.current() == "research"
    monkeypatch.setenv("DOCS_PILLAR", "research")
    assert pillars.current() == "research"
    # Two names for one box that disagree is a box nobody can read.
    monkeypatch.setenv("DOCS_PILLAR", "portal")
    with pytest.raises(SystemExit, match="drop DOCS_PILLAR"):
        pillars.current()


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


def _words(pillar):
    keys = {}
    for ln in (ROOT / "pillars" / f"{pillar}.words").read_text().splitlines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            k, _, v = ln.partition("=")
            keys[k.strip()] = v.strip().strip('"')
    return keys


def test_every_pillar_has_its_words_and_pages():
    # `just` fails on a pillar with no words file, and the edge serves a 404
    # body for one with no catch-all page, so each ships all three.
    for p in pillars.PILLARS:
        assert (ROOT / "caddy" / "nocourse" / f"{p}.html").is_file(), p
        assert (ROOT / "caddy" / "upgrade" / "lines" / f"{p}.txt").is_file(), p
    want = set(_words("classroom"))
    assert want, "pillars/classroom.words sets nothing"
    for p in pillars.PILLARS:
        got = _words(p)
        assert set(got) == want, f"pillars/{p}.words sets {sorted(got)}, not {sorted(want)}"
        assert all(got.values()), f"pillars/{p}.words leaves a sentence empty"


def test_the_decline_reads_its_words_from_the_pillar():
    compose = (ROOT / "compose.yml").read_text()
    for key in _words("classroom"):
        if key.startswith("DECLINE_"):
            assert "${" + key in compose, f"compose.yml's decline never reads {key}"
