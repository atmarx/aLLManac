"""A record: what one source says about one work, in one shape for every source.

Records, never pages.  Each connector builds its records through `record()`,
which checks every field and refuses a record that's out of shape rather than
passing on something a source sent that we didn't expect.  Text that came from
outside (a title, an abstract) is cleaned of markup and capped, and an abstract
is carried as quoted text with the source it was quoted from.

`peer_reviewed` and `retracted` are three-valued.  True and False mean the
source said so; None means it didn't, and a reader must never take None for
False.  Only some sources assert each one (see each connector).

Reserved for a later digital asset manager, and empty today: the kinds `image`
and `video`, `rights` and `thumbnail`.
"""

import html
import re
from urllib.parse import urlsplit

KINDS = ("article", "preprint", "book", "chapter", "entry", "other")
RESERVED_KINDS = ("image", "video")
ABSTRACT_MAX = 1500
TITLE_MAX = 500
AUTHORS_MAX = 12
VENUE_MAX = 300
ID_KEYS = ("doi", "pmid", "pmcid", "eric", "openalex", "wikidata", "arxiv")

# A tag opens with a name (or / ! ?) right after the "<", so "x < y and z > w"
# in an abstract is text, not a tag.
_TAG = re.compile(r"<[/!?]?[A-Za-z][^<>]{0,200}>|<!--.{0,2000}?-->", re.S)
_SPACE = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩]")
_DOI = re.compile(r"^10\.\d{4,9}/\S{1,300}$")


class OutOfShape(ValueError):
    """A record a connector built doesn't fit the schema; it's dropped."""


def clean(text, limit):
    """Outside text, made plain: tags and entities out, control and
    direction-override characters out, whitespace collapsed, capped.  A
    markdown image opener is broken up, so an abstract can't carry a picture
    the chat would fetch.  Returns (text, cut)."""
    if text is None:
        return None, False
    if not isinstance(text, str):
        raise OutOfShape("text field isn't text")
    # Unescape, then strip, until neither changes anything: stripping first
    # let "&lt;img src=…&gt;" through as a live tag (Vex, 2026-11-30), and an
    # entity encoded twice takes two rounds.
    t = text
    for _ in range(5):
        u = _TAG.sub(" ", html.unescape(t))
        if u == t:
            break
        t = u
    else:
        t = _TAG.sub(" ", t)
    t = _CONTROL.sub("", t)
    t = _SPACE.sub(" ", t).strip().replace("![", "! [")
    if not t:
        return None, False
    if len(t) > limit:
        return t[:limit].rstrip() + "…", True
    return t, False


def doi(value):
    """A bare DOI, lower-cased, from any of the forms sources write; None if
    it isn't one."""
    if not value or not isinstance(value, str):
        return None
    v = value.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "doi:"):
        if v.lower().startswith(prefix):
            v = v[len(prefix):]
    v = v.lower()
    return v if _DOI.match(v) else None


def _url(value):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 2000:
        raise OutOfShape("url isn't a string")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        raise OutOfShape("url isn't https")
    return value


def _tri(value):
    if value is None or isinstance(value, bool):
        return value
    raise OutOfShape("a yes/no/unknown field isn't one")


def _count(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OutOfShape("a count isn't a count")
    return value


def record(*, kind, title, source, url, authors=(), year=None, venue=None, ids=None,
           peer_reviewed=None, retracted=None, is_oa=None, oa_license=None, oa_url=None,
           cited_by=None, abstract=None):
    """One checked record, as a plain dict.  Raises OutOfShape."""
    if kind not in KINDS:
        raise OutOfShape(f"kind {kind!r}")
    t, _ = clean(title, TITLE_MAX)
    if not t:
        raise OutOfShape("no title")
    names = []
    for a in list(authors)[:AUTHORS_MAX]:
        n, _ = clean(a, 200)
        if n:
            names.append(n)
    if year is not None:
        if isinstance(year, str) and year.isdigit():
            year = int(year)
        if not isinstance(year, int) or isinstance(year, bool) or not 0 < year < 3000:
            raise OutOfShape("year")
    v, _ = clean(venue, VENUE_MAX)
    clean_ids = {}
    for k, val in (ids or {}).items():
        if k not in ID_KEYS:
            raise OutOfShape(f"id {k!r}")
        if val is None or val == "":
            continue
        if k == "doi":
            val = doi(val)
            if not val:
                continue
        elif not isinstance(val, str) or len(val) > 100 or not re.fullmatch(r"[\w.:/-]+", val):
            raise OutOfShape(f"id {k}")
        clean_ids[k] = val
    lic, _ = clean(oa_license, 60)
    text, cut = clean(abstract, ABSTRACT_MAX)
    return {
        "kind": kind,
        "title": t,
        "authors": names,
        "authors_cut": len(list(authors)) > AUTHORS_MAX,
        "year": year,
        "venue": v,
        "ids": clean_ids,
        "url": _url(url),
        "source": source,
        "peer_reviewed": _tri(peer_reviewed),
        "retracted": _tri(retracted),
        # Who said so: a flag folded in from another source's lookup names it.
        "retracted_from": source if retracted is not None else None,
        "open_access": {"is_oa": _tri(is_oa), "license": lic, "url": _url(oa_url)},
        "cited_by": _count(cited_by),
        "abstract": {"text": text, "cut": cut, "quoted_from": source} if text else None,
        # Reserved for a digital asset manager; nothing fills them yet.
        "rights": None,
        "thumbnail": None,
    }


def merge_flags(rec, flags, source=None):
    """Fold another source's flags into a record: retraction and open access
    from a DOI lookup.  A source that says yes wins over one that doesn't
    know; a known value is never overwritten with unknown.  `source` is
    whose lookup it was, so the record can say who reported the flag."""
    if flags.get("retracted") is not None and rec["retracted"] is not True:
        rec["retracted"] = flags["retracted"]
        rec["retracted_from"] = source
    oa = rec["open_access"]
    if flags.get("is_oa") is not None and oa["is_oa"] is not True:
        oa["is_oa"] = flags["is_oa"]
    for k in ("license", "url"):
        if not oa[k] and flags.get(k):
            oa[k] = flags[k]
    if rec["cited_by"] is None and flags.get("cited_by") is not None:
        rec["cited_by"] = flags["cited_by"]
    return rec
