# `just sources-check`: run inside the sources container (stdin), against the
# live services, through the egress proxy the service itself uses.
#
# Per connector this box runs: one small call that must come back as records.
# OpenAlex gets its free DOI lookup, never a search, so the check spends none of
# its daily budget.  Then the wall: a direct connection from this container to
# the internet must fail, and the proxy must refuse a host that isn't a
# connector's.  Prints no key.  Exits 1 on any red.
import asyncio
import socket
import sys


sys.path.insert(0, "/app")
import connectors  # noqa: E402
import server  # noqa: E402

CALLS = {
    "openalex": lambda c, f: c.look_up(f, ("doi", "10.1038/nature00870"), server.key_for("openalex", "")),
    "crossref": lambda c, f: c.search(f, "photosynthesis", 1),
    "europepmc": lambda c, f: c.search(f, "photosynthesis", 1),
    "eric": lambda c, f: c.search(f, "reading comprehension", 1),
    "wikipedia": lambda c, f: c.search(f, "photosynthesis", 1),
    "arxiv": lambda c, f: c.search(f, "photosynthesis", 1),
}
red = 0


def say(ok, what):
    global red
    red += not ok
    print(("  ok    " if ok else "  FAIL  ") + what)


async def main():
    f = server.fetch()
    for name in server.ENABLED:
        try:
            got = await CALLS[name](server.CONNECTORS[name], f)
            say(bool(got), f"{name}: {'records' if got else 'nothing came back'}")
        except connectors.SourceError as e:
            say(False, f"{name}: {e.kind} {e.detail}")
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=4).close()
        say(False, "wall: this container reached the internet directly")
    except OSError:
        say(True, "wall: no direct route out")
    host, port = (server.PROXY or "http://sources-egress:3128").split("//")[1].split(":")
    s = socket.create_connection((host, int(port)), timeout=4)
    s.sendall(b"CONNECT example.com:443 HTTP/1.1\r\n\r\n")
    say(b" 403 " in s.recv(100), "wall: the proxy refuses a host that isn't a connector's")
    sys.exit(1 if red else 0)

asyncio.run(main())
