"""A box's help pages above the base (docs/help_layers.py, docs/help-layers.md)."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "docs"))
import help_layers as H  # noqa: E402


def page(title="A page", body="Words.\n", **front):
    fm = {"title": title, "description": "What it is.", **front}
    lines = "".join(f"{k}: {json.dumps(v)}\n" for k, v in fm.items())
    return f"---\n{lines}---\n\n# {title}\n\n{body}"


def write(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


@pytest.fixture
def box(tmp_path):
    """A classroom's base: a notice, a terms page and one idea page."""
    write(tmp_path, {
        "apex/privacy.md": page("Privacy", pillars=["classroom"]),
        "apex/terms.md": page("Terms", pillars=["classroom"]),
        "apex/ideas/tokens.md": page("Tokens", pillars=["classroom", "portal", "research"]),
    })
    return tmp_path


def test_a_box_with_no_layers_serves_the_base_and_keeps_its_menu(box):
    r = H.resolve("classroom", box)
    assert r.pages == {} and r.nav is None and r.warnings == []
    rec = r.record("classroom")
    assert [(x["path"], x["layer"]) for x in rec["pages"]] == [
        ("ideas/tokens.md", 1), ("privacy.md", 1), ("terms.md", 1)]
    # Another pillar gets the idea and none of the classroom's facts.
    assert list(H.resolve("research", box).base) == ["ideas/tokens.md"]


def test_the_pillars_own_pages_and_a_page_cut_from_a_working_page(box):
    write(box, {
        "help/portal.yaml": "nav: [index.md]\nsections:\n  privacy.md:\n    page: docs/notice.md\n"
                            "    section: The notice\n    title: Privacy notice\n",
        "help/portal/index.md": page("Start here"),
        "docs/notice.md": "# Working page\n\n## The notice\n\nNotes.\n\n---\n\nWe keep {{DAYS}} days.  See [terms](terms.md).\n\n---\n\nMore notes.\n",
    })
    r = H.resolve("portal", box)
    assert list(r.pages) == ["index.md", "privacy.md"]
    assert r.pages["privacy.md"].body == "# Privacy notice\n\nWe keep {{DAYS}} days.  See [terms](terms.md).\n"
    assert r.pages["privacy.md"].file == "docs/notice.md" and r.nav == ["index.md"]
    # The same path twice in one layer is refused, not a coin toss.
    write(box, {"help/portal/privacy.md": page("Also the notice")})
    with pytest.raises(SystemExit, match="both a file under help/portal/ and a section"):
        H.resolve("portal", box)


def test_a_manifest_key_nobody_reads_is_refused(box):
    write(box, {"site/help.yaml": "hidden: [terms.md]\n"})
    with pytest.raises(SystemExit, match="does not know hidden"):
        H.resolve("classroom", box)


def test_the_last_layer_to_define_a_path_wins(box):
    write(box, {
        "site/branding/help.yaml": "identity: campus\nadd_nav:\n  - Who to call: who-to-call.md\n",
        "site/branding/campus/help/who-to-call.md": page("Who to call", body="The identity's.\n"),
        "site/branding/campus/help/rules.md": page("Acceptable use"),
        "site/branding/help/who-to-call.md": page("Who to call", body="The overlay's.\n"),
        "site/help/who-to-call.md": page("Who to call", body="This box's.\n"),
    })
    r = H.resolve("classroom", box)
    assert {k: (p.layer, p.source) for k, p in r.pages.items()} == {
        "rules.md": (3, "site/branding/campus/help/rules.md"),
        "who-to-call.md": (5, "site/help/who-to-call.md")}
    assert r.add_nav == [{"Who to call": "who-to-call.md"}]
    assert r.replaced["who-to-call.md"] == ["site/branding/campus/help/who-to-call.md",
                                            "site/branding/help/who-to-call.md"]
    # An institution's page is published by being there.
    assert r.pages["rules.md"].meta["status"] == "published"


def test_an_identity_that_is_not_checked_out_stops_the_build(box):
    write(box, {"site/branding/help.yaml": "identity: campus\n"})
    with pytest.raises(SystemExit, match="identity names 'campus'"):
        H.resolve("classroom", box)


def test_an_institutions_page_can_keep_to_some_pillars(box):
    write(box, {
        "site/branding/help.yaml": "identity: campus\n",
        "site/branding/campus/help/grading.md": page("Grading", pillars=["classroom"]),
        "site/branding/campus/help/typo.md": page("Typo", pillars=["staff"]),
    })
    with pytest.raises(SystemExit, match="'staff'"):
        H.resolve("classroom", box)
    (box / "site/branding/campus/help/typo.md").unlink()
    assert list(H.resolve("classroom", box).pages) == ["grading.md"]
    assert list(H.resolve("research", box).pages) == []


def test_a_replacement_says_what_it_replaces_and_the_build_says_when_that_changed(box):
    write(box, {"site/branding/help/ideas/tokens.md": page("Our tokens page")})
    r = H.resolve("classroom", box)
    sha = r.base["ideas/tokens.md"]["sha"]
    assert len(r.warnings) == 1 and f"add `overrides: ideas/tokens.md@{sha[:8]}`" in r.warnings[0]
    assert r.gone == {"apex/ideas/tokens.md"}

    write(box, {"site/branding/help/ideas/tokens.md": page("Our tokens page", overrides=f"ideas/tokens.md@{sha[:8]}")})
    assert H.resolve("classroom", box).warnings == []

    # The page underneath is reworded: a warning naming both, never a failure.
    write(box, {"apex/ideas/tokens.md": page("Tokens", body="Reworded.\n", pillars=["classroom"])})
    r = H.resolve("classroom", box)
    assert len(r.warnings) == 1 and "has changed since it was written" in r.warnings[0]
    assert "site/branding/help/ideas/tokens.md" in r.warnings[0] and "apex/ideas/tokens.md" in r.warnings[0]
    assert r.pages["ideas/tokens.md"].layer == 4

    # And an override of nothing is said too.
    write(box, {"site/help/new.md": page("New", overrides="new.md@deadbeef")})
    assert any("no page is underneath" in w for w in H.resolve("classroom", box).warnings)


def test_an_institutions_notice_or_terms_names_the_counsel_who_read_it(box):
    sha = H.resolve("classroom", box).base["privacy.md"]["sha"][:8]
    write(box, {"site/help/privacy.md": page("Our notice", overrides=f"privacy.md@{sha}")})
    with pytest.raises(SystemExit, match="names the counsel who read it"):
        H.resolve("classroom", box)
    write(box, {"site/help/privacy.md": page("Our notice", overrides=f"privacy.md@{sha}", read_by="A. Counsel, General Counsel")})
    r = H.resolve("classroom", box)
    assert r.warnings == []
    row = next(x for x in r.record("classroom")["pages"] if x["path"] == "privacy.md")
    assert row["layer"] == 5 and row["read_by"] == "A. Counsel, General Counsel" and row["replaces"] == ["apex/privacy.md"]
    # The pillar's own notice is the platform's draft, and answers to this repo's counsel.
    write(box, {"help/portal.yaml": "nav: [privacy.md]\n", "help/portal/privacy.md": page("The portal's notice")})
    assert list(H.resolve("portal", box).pages) == ["privacy.md"]


def test_a_layer_can_hide_a_page(box):
    write(box, {"site/branding/help.yaml": "hide: [terms.md, nothing.md]\n"})
    r = H.resolve("classroom", box)
    assert r.hidden == {"terms.md": "site/branding/help.yaml"} and r.gone == {"apex/terms.md"}
    assert any("hides nothing.md" in w for w in r.warnings)
    rec = r.record("classroom")
    assert "terms.md" not in [x["path"] for x in rec["pages"]]
    assert rec["hidden"] == [{"path": "terms.md", "by": "site/branding/help.yaml"}]
    # A later layer can put a page back at the path.
    write(box, {"site/help/terms.md": page("Our terms", read_by="A. Counsel")})
    r = H.resolve("classroom", box)
    assert r.hidden == {} and r.pages["terms.md"].layer == 5


def test_the_last_whole_menu_wins_and_additions_follow_it(box):
    write(box, {
        "help/portal.yaml": "nav: [index.md]\nadd_nav: [a.md]\n",
        "help/portal/index.md": page("Start here"),
        "site/branding/help.yaml": "add_nav: [b.md]\n",
        "site/help.yaml": "nav: [index.md, c.md]\nadd_nav: [d.md]\n",
    })
    r = H.resolve("portal", box)
    assert r.nav == ["index.md", "c.md"] and r.add_nav == ["d.md"]
    (box / "site/help.yaml").unlink()
    r = H.resolve("portal", box)
    assert r.nav == ["index.md"] and r.add_nav == ["a.md", "b.md"]


def test_every_hole_in_every_page_is_named_at_once(box, monkeypatch):
    for var in H.ENV_SLOTS.values():
        monkeypatch.delenv(var, raising=False)
    write(box, {
        "site/help/a.md": page("A", body="Ask {{CONTACT}} at {{OPERATOR}}.\n"),
        "site/help/b.md": page("B", body="Kept {{DAYS}} days.\n"),
    })
    with pytest.raises(SystemExit) as e:
        H.filled("classroom", box)
    said = str(e.value)
    assert "{{CONTACT}} is empty" in said and "{{OPERATOR}} is empty" in said and "{{DAYS}} is not in the slots" in said
    assert "site/agents.yaml is missing" in said

    monkeypatch.setenv("OPERATOR_NAME", "Example University")
    monkeypatch.setenv("OPERATOR_CONTACT", "help@example.edu")
    write(box, {"site/agents.yaml": "slots: site/slots.yaml\n", "site/slots.yaml": "DAYS: 30\n"})
    got = {p.path: p.body for p in H.filled("classroom", box)}
    assert "Ask help@example.edu at Example University." in got["a.md"] and "Kept 30 days." in got["b.md"]


def test_the_lower_layers_can_be_left_unfilled(box, monkeypatch):
    # The guides' corpus fills the institution's pages on a box, and leaves
    # the pillar's own as CI finds them, with no slots to fill them from.
    write(box, {
        "help/portal.yaml": "nav: [index.md]\n",
        "help/portal/index.md": page("Start here", body="Run by {{REVIEW_ENTITY}}.\n"),
        "site/help/who.md": page("Who", body="Plain.\n"),
    })
    assert [p.path for p in H.filled("portal", box, min_layer=3)] == ["who.md"]
    with pytest.raises(SystemExit, match="REVIEW_ENTITY"):
        H.filled("portal", box)


def test_the_same_tree_gives_the_same_record(box):
    write(box, {
        "site/branding/help.yaml": "hide: [terms.md]\n",
        "site/branding/help/z.md": page("Z"), "site/branding/help/a.md": page("A"),
    })
    one = json.dumps(H.resolve("classroom", box).record("classroom"))
    two = json.dumps(H.resolve("classroom", box).record("classroom"))
    assert one == two
    assert [x["path"] for x in json.loads(one)["pages"]] == ["a.md", "ideas/tokens.md", "privacy.md", "z.md"]


def test_this_repo_resolves_for_every_pillar():
    # No site/ in a checkout, so this is the base and the pillar's own pages.
    portal = H.resolve("portal")
    assert {"index.md", "privacy.md", "terms.md"} <= set(portal.pages)
    assert portal.nav and not [w for w in portal.warnings if "help/portal" in w]
    assert "understanding-your-usage/tokens.md" in H.base("research")
    assert "privacy.md" not in H.base("research")
    assert len(H.base("classroom")) > 40
