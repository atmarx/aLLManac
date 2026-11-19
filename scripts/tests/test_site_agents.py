"""A box's own agents (scripts/site_agents.py), read from the real page.

The instructions are taken from docs/staff-portal-agents.md as it stands, so
a change to that page that would stop a box from seeding fails here first.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import site_agents as sa  # noqa: E402

PAGE = "docs/staff-portal-agents.md"
EXPLAINER = {"page": PAGE, "section": ["The regulatory explainer and intake", "Instructions"]}
STAND_IN = {"page": PAGE, "section": ["The literature review stand-in", "Instructions"]}
RULES = {"page": PAGE, "section": ["The rules that go with the sentence"], "fences": [1, 2]}

# Words a deployment fills in, invented for the test.
SLOTS = {
    "INSTITUTION": "Example University",
    "COMPLIANCE_OFFICE": "the compliance office", "COMPLIANCE_CONTACT": "compliance@example.edu",
    "REVIEW_ENTITY": "the review committee", "REVIEW_CONTACT": "review@example.edu",
    "EXPORT_CONTROL_OFFICE": "the export desk", "EXPORT_CONTROL_CONTACT": "export@example.edu",
    "BIOSAFETY_OFFICE": "the biosafety office", "BIOSAFETY_CONTACT": "biosafety@example.edu",
    "RESPONSIBLE_OFFICIAL": "the responsible official", "RESPONSIBLE_OFFICIAL_CONTACT": "ro@example.edu",
    "SPONSOR_TERMS_OFFICE": "sponsored programs", "SPONSOR_TERMS_CONTACT": "osp@example.edu",
    "REGULATED_SUBJECT": "research with dangerous agents",
    "LIBRARY": "the library", "LIBRARY_CONTACT": "library@example.edu",
    "CHAT_RETENTION_SENTENCE": "This conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts.",
    "CHAT_RETENTION_CARD": "This conversation is deleted {{CHAT_RETENTION_PERIOD}} hours after it starts.",
    "CHAT_RETENTION_PERIOD": 8,
    "ADMIN_SENTENCE": "The few people who run this system can technically reach this conversation.",
    "USE_RECORD_SENTENCE": "The platform keeps a record that you made a call.",
    "PROVIDER_SENTENCE": "We haven't confirmed how long our model provider keeps what you type.",
    "OFFICE_AFTER_SEND": "The office reads it and replies to you.",
    "OFFICE_NO_OBLIGATION": "You don't have to send anything.",
    "ADMIN_REACH": "",
}


def spec(kb, **over):
    s = {"slots": "slots.yaml", "knowledge_dir": str(kb), "page_slots": {"CHAT_RETENTION_RULES": RULES},
         "agents": [
             {"slug": "explainer", "name": "Regulatory Explainer", "description": "Ask about the rules.",
              "instructions": EXPLAINER, "knowledge": ["briefing.md"], "server": "x-intake",
              "tools": ["timeline", "list_fields", "draft_fields"],
              "tool_slots": {"TIMELINE_TOOL": "timeline", "FIELDS_TOOL": "list_fields",
                             "DRAFT_TOOL": "draft_fields"}},
             {"slug": "literature", "name": "Literature stand-in", "description": "Paste text in.",
              "instructions": STAND_IN},
         ]}
    s.update(over)
    return s


@pytest.fixture
def kb(tmp_path):
    (tmp_path / "briefing.md").write_text("# A briefing\n")
    return tmp_path


def load(s, slots=SLOTS, env=None):
    return sa.load(s, lambda p: dict(slots), env=env if env is not None else {})


def test_both_agents_load_from_the_page_with_every_slot_filled(kb):
    ex, lit = load(spec(kb))
    assert "{{" not in ex["instructions"] and "{{" not in lit["instructions"]
    assert "Example University" in ex["instructions"]
    assert ex["mcp"] == ["timeline_mcp_x-intake", "list_fields_mcp_x-intake", "draft_fields_mcp_x-intake"]
    # The instructions name both tools as the model is shown them: the one that
    # lists and the one that saves.
    assert "list_fields_mcp_x-intake" in ex["instructions"] and "draft_fields_mcp_x-intake" in ex["instructions"]
    assert ex["knowledge"] == [kb / "briefing.md"]
    assert lit["mcp"] == [] and lit["knowledge"] == []
    assert lit["instructions"].startswith("You are a stand-in.")


def test_a_tool_slot_is_filled_with_the_name_the_model_is_shown(kb):
    ex, _ = load(spec(kb))
    assert "timeline_mcp_x-intake" in ex["instructions"]
    assert "draft_fields_mcp_x-intake" in ex["instructions"]


def test_the_platforms_rules_come_from_the_page_in_the_order_named(kb):
    _, lit = load(spec(kb))
    first = lit["instructions"].index("If they ask whether a deleted conversation")
    second = lit["instructions"].index("You cannot see when this conversation started")
    assert first < second


def test_a_slot_within_a_slot_is_filled(kb):
    _, lit = load(spec(kb))
    assert "deleted 8 hours after it starts" in lit["instructions"]


def test_an_empty_slot_an_agent_uses_refuses_the_run_and_names_it(kb):
    with pytest.raises(sa.Refused) as e:
        load(spec(kb), {**SLOTS, "REGULATED_SUBJECT": ""})
    assert any("explainer" in p and "REGULATED_SUBJECT" in p and "empty" in p for p in e.value.problems)


def test_a_missing_slot_refuses_and_every_one_is_named_at_once(kb):
    slots = {k: v for k, v in SLOTS.items() if k not in ("LIBRARY", "LIBRARY_CONTACT")}
    with pytest.raises(sa.Refused) as e:
        load(spec(kb), slots)
    named = " ".join(e.value.problems)
    assert "{{LIBRARY}}" in named and "{{LIBRARY_CONTACT}}" in named


def test_an_empty_slot_nobody_uses_is_fine(kb):
    assert SLOTS["ADMIN_REACH"] == ""
    load(spec(kb))


def test_a_section_with_two_fences_and_no_choice_refuses(kb):
    s = spec(kb, page_slots={"CHAT_RETENTION_RULES": {"page": PAGE,
                                                      "section": ["The rules that go with the sentence"]}})
    with pytest.raises(sa.Refused, match="holds 2 text fences"):
        load(s)


def test_a_heading_that_is_not_there_refuses(kb):
    s = spec(kb)
    s["agents"][1]["instructions"] = {"page": PAGE, "section": ["No such agent", "Instructions"]}
    with pytest.raises(sa.Refused, match="No such agent"):
        load(s)


def test_a_tool_slot_must_name_a_tool_the_agent_carries(kb):
    s = spec(kb)
    s["agents"][0]["tool_slots"]["DRAFT_TOOL"] = "drafts"
    with pytest.raises(sa.Refused, match="does not carry"):
        load(s)


def test_knowledge_is_a_markdown_file_in_the_directory_by_name(kb):
    s = spec(kb)
    s["agents"][0]["knowledge"] = ["missing.md", "../elsewhere.md", "notes.txt"]
    with pytest.raises(sa.Refused) as e:
        load(s)
    assert len(e.value.problems) == 3


def test_a_knowledge_dir_naming_an_unset_setting_refuses(kb):
    with pytest.raises(sa.Refused, match="NOT_SET_ANYWHERE is not set"):
        load(spec(kb, knowledge_dir="$NOT_SET_ANYWHERE"))
    assert load(spec(kb, knowledge_dir="$KB"), env={"KB": str(kb)})


def test_a_slot_in_both_the_file_and_the_page_refuses(kb):
    with pytest.raises(sa.Refused, match="one source per slot"):
        load(spec(kb), {**SLOTS, "CHAT_RETENTION_RULES": "something"})


def test_a_heading_inside_a_fence_is_not_a_heading():
    md = "## A\n\n```text\n## B\nbody\n```\n\n## B\n\n```text\nreal\n```\n"
    assert sa.fences(sa.section(md, ["B"])) == ["real"]


def test_the_example_list_loads_as_written(tmp_path):
    yaml = pytest.importorskip("yaml")
    s = yaml.safe_load((sa.ROOT / "site.example" / "agents.example.yaml").read_text())
    (tmp_path / "dgof-regulatory-briefing.md").write_text("# A briefing\n")
    # The sentences the example takes from the page leave the office's file.
    office = {k: v for k, v in SLOTS.items() if k not in s["page_slots"]}
    office["ADMIN_REACH"] = "can technically reach"
    ex, lit = sa.load(s, lambda p: dict(office), env={"INTAKE_KB": str(tmp_path)})
    assert "it is never copied into a backup" in ex["description"]
    assert "until someone removes" not in ex["description"]
    assert lit["description"].startswith("<span>") and lit["summary"]
    assert ex["mcp"] == ["timeline_mcp_almanac-intake", "list_fields_mcp_almanac-intake",
                         "draft_fields_mcp_almanac-intake"]
    assert lit["mcp"] == [] and lit["knowledge"] == []


EX_OPENING = {"page": PAGE, "section": ["The regulatory explainer and intake", "Opening message"]}
LIT_OPENING = {"page": PAGE, "section": ["The literature review stand-in", "Opening message"]}


def with_openings(kb):
    s = spec(kb)
    s["agents"][0]["opening"] = EX_OPENING
    s["agents"][1]["opening"] = LIT_OPENING
    return s


def test_an_opening_message_becomes_the_description_the_landing_view_shows(kb):
    ex, lit = load(with_openings(kb))
    # 0.8.8 renders a description as HTML only when its first tag is one it
    # allows on the landing view; <span> is, <p> is not.
    assert lit["description"].startswith("<span>This is a stand-in.") and lit["description"].endswith("</span>")
    assert "<p>" not in lit["description"] and "\n" not in lit["description"]
    # Six breaks after the last paragraph lift it clear of the message box.
    assert lit["description"].endswith("." + "<br>" * 6 + "</span>")
    body = lit["description"][len("<span>"):-len("<br>" * 6 + "</span>")]
    paras = body.split("<br><br>")
    assert len(paras) == 3 and paras[2].startswith("This conversation is deleted 8 hours")
    assert "{{" not in ex["description"] and "no record at the compliance office" in ex["description"]
    # The one-liner moves to the picker.
    assert lit["summary"] == "Paste text in."


def test_without_an_opening_the_description_is_the_one_liner_and_there_is_no_summary(kb):
    ex, _ = load(spec(kb))
    assert ex["description"] == "Ask about the rules." and "summary" not in ex


def test_the_opening_is_escaped_not_read_as_markup():
    assert sa.landing_html("a < b & c\nd\n\ne", 0) == "<span>a &lt; b &amp; c d<br><br>e</span>"


def test_a_box_can_set_its_own_padding_and_a_bad_value_refuses(kb):
    _, lit = load({**with_openings(kb), "landing_padding": 2})
    assert lit["description"].endswith(".<br><br></span>")
    with pytest.raises(sa.Refused, match="landing_padding"):
        load({**with_openings(kb), "landing_padding": "lots"})


def test_an_empty_slot_in_an_opening_refuses_like_one_in_the_instructions(kb):
    with pytest.raises(sa.Refused) as e:
        load(with_openings(kb), {**SLOTS, "PROVIDER_SENTENCE": ""})
    assert any("explainer opening" in p and "PROVIDER_SENTENCE" in p for p in e.value.problems)


def test_the_recorded_hash_is_unchanged_for_a_guide_and_covers_an_opening(kb):
    import seed_agents as s
    guide = {"instructions": "x", "description": "a guide"}
    assert s.pushed_sha(guide) == s._sha_text("x")
    _, lit = load(with_openings(kb))
    before = s.pushed_sha(lit)
    lit["description"] += "!"
    assert s.pushed_sha(lit) != before


def test_et_als_rooms_build_from_et_als_own_page_beside_the_portals_pair(tmp_path):
    """The rooms read Et Al's page from its checkout at et-al/, as on a box.
    ETAL_CHECKOUT names one on a workstation; without it this is skipped."""
    import os
    yaml = pytest.importorskip("yaml")
    etal = os.environ.get("ETAL_CHECKOUT") or str(sa.ROOT / "et-al")
    if not os.path.isfile(os.path.join(etal, "docs", "staff-portal-agents.md")):
        pytest.skip("no Et Al checkout (set ETAL_CHECKOUT)")
    (tmp_path / "docs").symlink_to(sa.ROOT / "docs")
    (tmp_path / "et-al").symlink_to(etal)
    portal = yaml.safe_load((sa.ROOT / "site.example" / "agents.example.yaml").read_text())
    rooms = yaml.safe_load((sa.ROOT / "site.example" / "agents.etal.example.yaml").read_text())
    s = {**portal, "agents": portal["agents"] + rooms["agents"]}
    (tmp_path / "dgof-regulatory-briefing.md").write_text("# A briefing\n")
    office = {k: v for k, v in SLOTS.items() if k not in s["page_slots"]}
    office.update(ADMIN_REACH="can technically reach", CONSTRUCTED_NOTICE="The people here are invented.")
    got = {a["slug"]: a for a in sa.load(s, lambda p: dict(office), root=tmp_path,
                                         env={"INTAKE_KB": str(tmp_path)})}
    room, review = got["etal"], got["etal-review"]
    # The shared rules open each room, and the room's own follow.
    assert room["instructions"].startswith("You answer from a record of three public things")
    assert review["instructions"].startswith("You answer from a record of three public things")
    assert room["instructions"] != review["instructions"]
    assert room["mcp"][0] == "person_summary_mcp_etal-read" and "decide_mcp_etal-review" in review["mcp"]
    # Each room's own retention rules, from Et Al's page, not the explainer's.
    said = " ".join(room["instructions"].split())
    assert "It goes when this conversation does, and you can ask for it again" in said
    assert "It goes when this conversation does" not in " ".join(got["explainer"]["instructions"].split())
    assert room["description"].startswith("<span>Et Al answers from a sourced record")
