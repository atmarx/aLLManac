"""agents-check names an OAuth door whose sign-in hosts the chat would refuse.

With mcpSettings.allowedDomains set, LibreChat makes a door's sign-in link
only if the pinned authorization_url and token_url are on the list or resolve
to a public address (isOAuthUrlAllowed, then validateOAuthUrl).  Et Al's read
door on the homelab portal listed the doors and not the realm, and nobody was
asked to sign in for eleven days (2026-11-19 to 11-30).
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import agents_check as ac  # noqa: E402

ISSUER = "https://auth.portal.example.edu/realms/staff"
ENV = {"ETAL_ISSUER": ISSUER}


def _cfg(allowed, auth=ISSUER + "/protocol/openid-connect/auth",
         token="${ETAL_ISSUER}/protocol/openid-connect/token"):
    return {
        "mcpSettings": {"allowedDomains": allowed},
        "mcpServers": {
            "etal-read": {"url": "http://et-al-read:8080/mcp", "requiresOAuth": True,
                          "oauth": {"authorization_url": auth, "token_url": token}},
            "almanac-courses": {"url": "http://registrar:8080/mcp"},
        },
    }


def _gaps(cfg, public=lambda h: False):
    return ac.oauth_gaps(cfg, ENV, public=public)


def test_the_portal_as_it_stood_on_11_19_is_refused():
    gaps = _gaps(_cfg(["et-al-read", "et-al-review"]))
    assert [(n, v) for n, _, v in gaps] == [("etal-read", "refused")] * 2
    # The token URL was filled from the chat's env before it was judged.
    assert gaps[1][1].startswith(ISSUER)


def test_listing_the_realm_clears_both():
    assert _gaps(_cfg(["et-al-read", "et-al-review", "auth.portal.example.edu"])) == []


def test_a_wildcard_entry_covers_the_realm():
    assert _gaps(_cfg(["*.portal.example.edu"])) == []


def test_an_entry_with_another_protocol_or_port_does_not():
    assert len(_gaps(_cfg(["http://auth.portal.example.edu"]))) == 2
    assert len(_gaps(_cfg(["auth.portal.example.edu:8443"]))) == 2


def test_an_unlisted_public_issuer_warns_instead():
    assert {v for *_, v in _gaps(_cfg(["et-al-read"]), public=lambda h: True)} == {"public"}


def test_a_variable_the_env_lacks_is_named():
    cfg = _cfg(["auth.portal.example.edu"], token="${NOT_SET}/token")
    assert _gaps(cfg) == [("etal-read", "${NOT_SET}/token", "unfilled")]


def test_no_list_and_no_oauth_door_say_nothing():
    assert _gaps(_cfg([])) == []
    assert ac.oauth_gaps({"mcpSettings": {"allowedDomains": ["x"]},
                          "mcpServers": {"a": {"url": "http://a/mcp"}}}, ENV) == []
