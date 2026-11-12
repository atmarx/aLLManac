#!/usr/bin/env python3
"""Render a portal box's own privacy notice and terms of use.

The staff portal's two pages are drafted generically in
docs/staff-portal-notice.md and docs/staff-portal-terms.md.  Each has one
section ("The notice", "The terms") whose text, between two horizontal rules,
is what a person reads.  This fills that text from the same sources the
box's agents take (site/agents.yaml: its slots file and page_slots, through
scripts/site_agents.py), plus the box's own names from .env (OPERATOR_NAME,
OPERATOR_CONTACT, POLICY_DATE), and writes plain HTML to
site/caddy/policy/{privacy,terms}/index.html.  The box's edge serves those
at /help/privacy/ and /help/terms/ (site/caddy/chat/*.caddy), readable
before sign-in, at the addresses the chat's footer already links.

Any placeholder missing or empty refuses BOTH pages, naming every one, and
writes nothing: a legal page with a hole in it is not served.  Run inside the
pinned mkdocs image (`just policy-render`), which carries Python-Markdown.
"""
import html
import os
import pathlib
import re
import sys

import markdown
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_agents as sa  # noqa: E402

OUT = ROOT / "site" / "caddy" / "policy"
PAGES = [
    # (source page, section heading, output dir, title, the other page's name in links)
    ("docs/staff-portal-notice.md", "The notice", "privacy", "Privacy notice"),
    ("docs/staff-portal-terms.md", "The terms", "terms", "Terms of use"),
]
LINKS = {"staff-portal-notice.md": "/help/privacy/", "staff-portal-terms.md": "/help/terms/"}
ENV_SLOTS = {"OPERATOR": "OPERATOR_NAME", "CONTACT": "OPERATOR_CONTACT", "POLICY_DATE": "POLICY_DATE"}


def slots() -> dict:
    spec = yaml.safe_load((ROOT / "site" / "agents.yaml").read_text())
    out = {}
    if spec.get("slots"):
        p = pathlib.Path(sa.VAR.sub(lambda m: os.environ.get(m.group(1), ""), str(spec["slots"])))
        out = dict(yaml.safe_load((p if p.is_absolute() else ROOT / p).read_text()) or {})
    for name, ref in (spec.get("page_slots") or {}).items():
        out.setdefault(name, sa.from_page(ROOT, ref, f"page_slots {name}"))
    for name, var in ENV_SLOTS.items():
        if not sa._word(out.get(name)):
            out[name] = os.environ.get(var, "")
    return out


def body(src: str, heading: str) -> str:
    """The text between the two rules in the section, as a person reads it."""
    sec = sa.section((ROOT / src).read_text(), [heading])
    parts = re.split(r"^---\s*$", sec, flags=re.M)
    if len(parts) < 3:
        raise sa.Refused([f"{src}: \"{heading}\" has no text between two rules"])
    return parts[1].strip()


def page(title: str, platform: str, text: str) -> str:
    for name, url in LINKS.items():
        text = re.sub(r"\]\(" + re.escape(name) + r"(#[^)]*)?\)", f"]({url})", text)
    inner = markdown.markdown(text, extensions=["tables"])
    t = html.escape(f"{title}: {platform}")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<style>
body {{ font: 17px/1.6 system-ui, sans-serif; max-width: 44rem; margin: 2rem auto; padding: 0 1.25rem; color: #1b1b1b; }}
h1 {{ font-size: 1.6rem; }} h3 {{ margin-top: 2rem; }} a {{ color: #0b57d0; }}
nav {{ font-size: .95rem; margin-bottom: 1.5rem; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #161616; color: #e8e8e8; }} a {{ color: #8ab4f8; }} }}
</style></head>
<body><nav><a href="/">{html.escape(platform)}</a> · <a href="/help/privacy/">Privacy notice</a> · <a href="/help/terms/">Terms of use</a></nav>
<h1>{t}</h1>
{inner}
</body></html>
"""


def main() -> int:
    platform = os.environ.get("PLATFORM_NAME", "")
    try:
        s = slots()
        filled, problems = [], []
        for src, heading, out, title in PAGES:
            try:
                filled.append((out, title, sa.fill(body(src, heading), s, f"{src} ({heading})")))
            except sa.Refused as e:
                problems += e.problems
        if problems:
            raise sa.Refused(problems)
    except sa.Refused as e:
        print("policy-render refused; nothing written:", *(f"  {p}" for p in e.problems), sep="\n", file=sys.stderr)
        return 1
    for out, title, text in filled:
        d = OUT / out
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(title, platform, text))
        print(f"  ok    /help/{out}/ — {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
