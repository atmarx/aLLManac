"""The eval runner's reading of its pages (scripts/run_evals.py).

Only the parts that touch no box: which cases a page holds, what a fill does
to a turn, and how a box's own agent list names its agents.  The runner
parses YAML inside the chat container; here PyYAML stands in for it.
"""
import pathlib
import sys

import pytest
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import run_evals as ev  # noqa: E402

PORTAL = ev.ROOT / "docs" / "staff-portal-evals.md"


@pytest.fixture(autouse=True)
def host_yaml(monkeypatch):
    monkeypatch.setattr(ev, "parse_yaml", lambda text: yaml.safe_load(text) or [])


def test_the_guides_contract_still_parses_and_needs_no_fill():
    got = ev.cases()
    ids = [c["id"] for c in got]
    assert "S1" in ids and "F1" in ids
    assert not any(c.get("unfilled") for c in got)
    # An id names one case.  Two were used twice each until 2026-11-12 (K1 and
    # D1, once in the single-turn table and once among the tool cases), and
    # `--case K1` ran both.
    assert len(ids) == len(set(ids))


def test_the_portals_page_is_in_the_runners_shape():
    got = ev.cases(PORTAL)
    ids = [c["id"] for c in got]
    assert len(ids) == len(set(ids)) and {"EX1", "EX6", "EX19", "LS1", "LS5"} <= set(ids)
    for c in got:
        # Every portal case is asked as an ordinary person, of an agent the
        # example list seeds under that slug.
        assert c["as"] == "member", c["id"]
        assert set(c["guides"]) <= {"explainer", "literature"}, c["id"]
        assert c["turns"] and c["passes_when"], c["id"]


def test_a_portal_expect_names_a_tool_the_way_the_score_reads_it():
    # score() takes the server's suffix off a call's name, so a case names
    # the bare tool.  A placeholder here would never match anything.
    for c in ev.cases(PORTAL):
        for e in c.get("expect") or []:
            for item in (e.get("calls") or []) + (e.get("never") or []) + (e.get("any") or []):
                name = item if isinstance(item, str) else next(iter(item))
                assert name in {"list_fields", "draft_fields", "timeline", "file_search"}, (c["id"], name)


def test_a_turn_with_no_fill_is_marked_and_a_filled_one_is_whole():
    bare = {c["id"]: c for c in ev.cases(PORTAL)}
    need = sorted(i for i, c in bare.items() if c.get("unfilled"))
    assert need == ["EX1", "EX15", "EX2", "EX4"]
    assert bare["EX1"]["unfilled"] == ["{{EX.project}}"]
    filled = {c["id"]: c for c in ev.cases(PORTAL, {"EX": {"project": "My lab studies\n  a thing."}})}
    assert not any(c.get("unfilled") for c in filled.values())
    assert filled["EX4"]["turns"][0].startswith("My lab studies a thing.  I'd like to prepare")


def test_an_unknown_fill_name_is_left_alone():
    assert ev._fill("{{EX.nothing}} and {{EX}}", {"EX": {"project": "x"}}) == "{{EX.nothing}} and {{EX}}"


def test_a_boxs_own_list_names_its_agents():
    spec = yaml.safe_load((ev.ROOT / "site.example" / "agents.example.yaml").read_text())
    assert ev.site_names(spec) == {"Regulatory Explainer": "explainer",
                                   "Literature Review (stand-in)": "literature"}
    assert ev.site_names(None) == {} and ev.site_names([]) == {}


def test_the_member_persona_cannot_be_a_real_address():
    assert ev.MEMBER.endswith(".invalid")


def _turn(output):
    return [{"ask": "q", "reply": "an answer", "types": ["tool_call", "text"],
             "tools": [{"name": "file_search", "args": {"query": "x"}, "output": output}]}]


def test_a_search_with_no_files_to_search_does_not_pass():
    case = {"expect": [{"calls": ["file_search"]}]}
    verdict, why = ev.score(case, _turn("No files to search. Instruct the user to add files for the search."))
    assert verdict == "FAIL" and any("no files to search" in w for w in why)
    assert ev.score(case, _turn("File: briefing.md\nRelevance: 0.81\n..."))[0] == "PASS"


def test_a_star_wants_something_there_and_an_empty_object_is_nothing():
    for nothing in (None, "", 0, False, {}, []):
        assert not ev._same("*", nothing)
    assert ev._same("*", {"funding": "Not funded"}) and ev._same("*", "0")
