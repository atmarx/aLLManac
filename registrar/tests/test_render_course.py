"""A course's rendered librechat.yaml keeps its walls, whatever else the
course record turns on.

The agents block is hand-written in a template string, and a block dropped
from one silently falls back to LibreChat's default.  Two of those defaults
are open doors: no `remoteApi` switch means every instructor and TA can mint
an API key that runs their agents, course tools included, with no sign-in
(design-walls.md, "An API key into a course"); no `includedTools` means the
whole Tool Library, most of which calls out around the gateway.  Nothing
else fails when either goes missing, so this does (@vex, 2026-11-30).

Run with: python -m pytest -q registrar/tests
"""
import pathlib
import sys

import pytest
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import render  # noqa: E402

# Each shape of course record that changes what the template writes around
# the agents block: the plain default, one with Actions and domains (adds a
# top-level block after it), one with shelves (adds a tool server), and one
# with no capabilities at all.
COURSES = {
    "plain": {"name": "Chem 101"},
    "actions": {"name": "Engr 301", "capabilities": ["tools", "actions"],
                "allowed_domains": ["api.example.edu"]},
    "shelves": {"name": "Hist 210", "sources": ["openalex", "arxiv"]},
    "bare": {"name": "Seminar", "capabilities": []},
}


def _render(tmp_path, monkeypatch, course):
    monkeypatch.setattr(render, "OUT_FLEET", str(tmp_path))
    render.render_course_librechat("c1", course, ["almanac-chat"])
    return yaml.safe_load((tmp_path / "conf" / "c1" / "librechat.yaml").read_text())


@pytest.mark.parametrize("kind", sorted(COURSES))
def test_no_api_key_runs_a_course(tmp_path, monkeypatch, kind):
    conf = _render(tmp_path, monkeypatch, COURSES[kind])
    agents = conf["endpoints"]["agents"]
    assert agents["remoteApi"]["auth"]["apiKey"]["enabled"] is False


@pytest.mark.parametrize("kind", sorted(COURSES))
def test_the_tool_library_is_one_tool(tmp_path, monkeypatch, kind):
    conf = _render(tmp_path, monkeypatch, COURSES[kind])
    assert conf["includedTools"] == ["calculator"]


@pytest.mark.parametrize("caps", [None, ["file_search", "tools", "artifacts"]])
def test_no_course_gets_artifacts(tmp_path, monkeypatch, caps):
    # A record from before 2026-12-10 carries `artifacts` from the old default;
    # the render drops it, because artifacts draw from codesandbox.io.
    course = {"name": "Chem 101"}
    if caps is not None:
        course["capabilities"] = caps
    conf = _render(tmp_path, monkeypatch, course)
    got = conf["endpoints"]["agents"]["capabilities"]
    assert "artifacts" not in got
    assert "file_search" in got and "tools" in got
