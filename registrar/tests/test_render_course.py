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


# ---- errands in a course (xram, 2026-12-11) ------------------------------------
import planes.config as config  # noqa: E402

SECTIONS = {
    "clock.txt": "# THE TIME\nThe time where [INSTITUTION_NAME] is.",
    "with-python.txt": "# PROGRAMS\nYou also have run_python.\n\n[RUN_PYTHON]",
    "run-python.txt": "# THE TOOL\nIt runs [WHERE_THE_PROGRAM_RUNS].",
    "show.txt": "# INTERACTIVE PAGES\nshow draws a page.",
    "draw.txt": "# PICTURES\nSay \"Image generated with [ASSISTANT_NAME]\".",
}
ALL = {"errands-clock", "errands-compute", "errands-show", "errands-web"}
DRAWS = ALL | {"errands-images"}


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A box with the errands' prompts at hand; returns a setter for its profiles."""
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for name, text in SECTIONS.items():
        (prompts / name).write_text(text + "\n")
    monkeypatch.setattr(config, "ERRANDS_PROMPTS", str(prompts))
    monkeypatch.setattr(render, "ERRANDS_PROMPTS", str(prompts))
    monkeypatch.setattr(config, "BOX_PROFILES", set(ALL))
    return lambda profiles: monkeypatch.setattr(config, "BOX_PROFILES", set(profiles))


def _spec(conf):
    return conf["modelSpecs"]["list"][0]


def test_a_course_carries_the_default_errands_on_its_spec(tmp_path, monkeypatch, box):
    conf = _render(tmp_path, monkeypatch, {"name": "Chem 101"})
    spec = _spec(conf)
    assert spec["mcpServers"] == ["almanac-clock", "almanac-python", "almanac-show"]
    prompt = spec["preset"]["promptPrefix"]
    assert prompt.index("# THE TIME") < prompt.index("# PROGRAMS") < prompt.index("# INTERACTIVE")
    assert "# THE TOOL" in prompt and "[" not in prompt          # every placeholder filled
    assert prompt.endswith("Today's date is {{current_date}}.")  # the date last, for the cache
    # A spec's servers need MCP use, or their tools drop out of the turn.
    assert conf["interface"]["mcpServers"]["use"] is True
    for host in ("errands-clock", "errands-compute", "errands-show"):
        assert f"{host}:8080" in conf["mcpSettings"]["allowedAddresses"]
        assert host in conf["mcpSettings"]["allowedDomains"]


def test_a_course_call_carries_no_person(tmp_path, monkeypatch, box):
    # The errands take an email only with the door token, and a course gets
    # neither: a hand-added server that types one gets no further than this.
    conf = _render(tmp_path, monkeypatch, {"name": "Chem 101"})
    for name in ("almanac-clock", "almanac-python", "almanac-show"):
        # X-Course proves nothing; it's for sharing compute's workers.
        assert conf["mcpServers"][name]["headers"] == {"X-Course": "c1"}


def test_a_course_pays_for_its_pictures(tmp_path, monkeypatch, box):
    # xram, 12-11: drawing is recorded against the person and the course, so
    # the picture is paid with the course's own key, as its chat is.
    box(DRAWS)
    conf = _render(tmp_path, monkeypatch, {"name": "Chem 101", "errands": ["images"]})
    assert _spec(conf)["mcpServers"] == ["almanac-images"]
    h = conf["mcpServers"]["almanac-images"]["headers"]
    assert h["X-Gateway-Key"] == "${COURSE_SERVICE_KEY}"
    assert h["X-User-Email"] == "{{LIBRECHAT_USER_EMAIL}}"
    assert "PLATFORM" not in _spec(conf)["preset"]["promptPrefix"]
    assert conf["endpoints"]["custom"][0]["models"]["default"] == ["almanac-chat"]  # not in the picker


@pytest.mark.parametrize("errands,profiles,drawn", [
    (["clock", "images"], ALL | {"errands-images"}, True),
    (["clock", "images"], ALL, False),           # the box doesn't draw
    (None, ALL | {"errands-images"}, False),     # not a default: pictures cost money
])
def test_the_team_may_draw_only_where_the_course_does(box, errands, profiles, drawn):
    from planes import courses as planes_courses
    box(profiles)
    course = {"name": "Chem 101", "models": ["almanac-chat"]}
    if errands is not None:
        course["errands"] = errands
    team = planes_courses.gateway_models(course, {"courses": {}})
    assert (config.IMAGES_MODEL in team) == drawn
    assert planes_courses.course_models(course, {"courses": {}}) == ["almanac-chat"]  # students' keys


@pytest.mark.parametrize("listed,profiles,want", [
    ([], ALL, None),                                     # the record says none
    (None, set(), None),                                 # the box runs none
    (["web", "compute"], ALL, ["almanac-python"]),       # web isn't offered to courses
    (["images"], ALL, None),                             # nor drawing where the box doesn't draw
    (["show", "clock"], ALL, ["almanac-clock", "almanac-show"]),  # order is the render's
    (None, {"errands-clock"}, ["almanac-clock"]),        # only what the box runs
])
def test_which_errands_a_course_gets(tmp_path, monkeypatch, box, listed, profiles, want):
    box(profiles)
    course = {"name": "Chem 101"}
    if listed is not None:
        course["errands"] = listed
    spec = _spec(_render(tmp_path, monkeypatch, course))
    assert spec.get("mcpServers") == want
    assert ("promptPrefix" in spec["preset"]) == bool(want)
    conf = _render(tmp_path, monkeypatch, course)
    assert ("mcpServers" in conf["interface"]) == bool(want)   # as before, without errands


def test_no_prompt_sections_no_errands(tmp_path, monkeypatch, box):
    monkeypatch.setattr(config, "ERRANDS_PROMPTS", str(tmp_path / "nowhere"))
    got, why = config.errands_on_box(["clock"])
    assert got == [] and "prompt sections" in why["clock"]


def test_a_course_joins_only_its_errands_networks(tmp_path, monkeypatch, box):
    for k in ("OUT_FLEET", "OUT_USAGE", "OUT_SOURCES"):
        monkeypatch.setattr(render, k, str(tmp_path))
    courses = {"courses": {"c1": {"name": "Chem 101", "errands": ["clock"]},
                           "c2": {"name": "Engr 301", "errands": []}}}
    for slug in courses["courses"]:
        (tmp_path / f"{slug}.env").write_text("")
    render.render_fleet(courses)
    fleet = yaml.safe_load((tmp_path / "fleet.yml").read_text())
    assert fleet["services"]["chat-c1"]["networks"] == ["default", "errands-clock"]
    assert "networks" not in fleet["services"]["chat-c2"]
    assert fleet["networks"] == {"errands-clock": {"internal": True}}
