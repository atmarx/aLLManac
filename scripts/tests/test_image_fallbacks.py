"""The image defaults in compose.yml and the course template say what stable says.

`just` always hands compose a channel file, so a `${X_IMAGE:-default}` is read
only by a bare `docker compose`.  They drifted anyway: until 2026-11-23 the
course chat's default was LibreChat 0.8.7 from the old namespace while every
channel ran 0.8.8, and the datastores' defaults were floating tags.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
STABLE = dict(re.findall(r"^([A-Z_]+_IMAGE)=(\S+)$",
                         (ROOT / "channels/stable.env").read_text(), re.M))


def _defaults(path, pattern):
    return re.findall(pattern, (ROOT / path).read_text())


def test_stable_pins_every_image_by_digest():
    assert STABLE
    assert [k for k, v in STABLE.items() if "@sha256:" not in v] == []


def test_compose_defaults_are_stables_pins():
    found = _defaults("compose.yml", r"\$\{([A-Z_]+_IMAGE):-([^}]+)\}")
    assert found
    assert [(k, v) for k, v in found if k in STABLE and STABLE[k] != v] == []


def test_course_template_defaults_are_stables_pins():
    found = _defaults("registrar/render.py", r"\$\{\{([A-Z_]+_IMAGE):-([^}]+)\}\}")
    assert found
    assert [(k, v) for k, v in found if k in STABLE and STABLE[k] != v] == []
