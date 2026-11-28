"""The sources service's only way out: a CONNECT proxy that allows a list of hosts.

The sources container sits on an internal network with no route out.  This
proxy is on that network and on the box's default one, and it opens a tunnel
only for `CONNECT <host>:443` where <host> is exactly one of EGRESS_ALLOW.  It
resolves the name itself and refuses an address that isn't public, so a DNS
answer can't point an allowed name back inside.  It never sees the traffic:
TLS runs end to end between the sources service and the source.

Nothing but the standard library, one line of log per tunnel (host, allowed or
refused, bytes, seconds), and never a URL path or a query.
"""

import asyncio
import ipaddress
import os
import socket
import sys
import time

ALLOW = {h.strip().lower() for h in os.environ.get("EGRESS_ALLOW", "").split(",") if h.strip()}
PORT = int(os.environ.get("EGRESS_PORT", "3128"))
UPSTREAM_PORT = 443     # a constant, so a test can point a tunnel at a local server
IDLE = 60.0
HEAD_MAX = 4096
TUNNELS_MAX = int(os.environ.get("EGRESS_TUNNELS_MAX", "64"))
_open = 0


def log(*parts):
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")
    sys.stdout.flush()


def public(addr):
    ip = ipaddress.ip_address(addr)
    return ip.is_global and not ip.is_multicast


async def resolve(host):
    infos = await asyncio.get_running_loop().getaddrinfo(host, UPSTREAM_PORT, type=socket.SOCK_STREAM)
    addrs = [i[4][0] for i in infos]
    if not addrs or not all(public(a) for a in addrs):
        raise PermissionError("not a public address")
    return addrs[0]


async def pipe(src, dst, count):
    try:
        while True:
            data = await asyncio.wait_for(src.read(65536), IDLE)
            if not data:
                break
            count[0] += len(data)
            dst.write(data)
            await dst.drain()
    except (asyncio.TimeoutError, ConnectionError, OSError):
        pass
    finally:
        try:
            dst.close()
        except Exception:
            pass


async def refuse(writer, code, why, host="-"):
    log("refused", host, why)
    writer.write(f"HTTP/1.1 {code}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
    try:
        await writer.drain()
    finally:
        writer.close()


async def handle(reader, writer):
    global _open
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        writer.close()
        return
    line = head.split(b"\r\n", 1)[0].decode("latin-1")
    parts = line.split()
    if len(parts) != 3 or parts[0] != "CONNECT":
        return await refuse(writer, "405 Method Not Allowed", "not CONNECT")
    host, _, port = parts[1].rpartition(":")
    host = host.strip("[]").lower()
    if port != "443":
        return await refuse(writer, "403 Forbidden", "port", host)
    if host not in ALLOW:
        return await refuse(writer, "403 Forbidden", "host", host)
    if _open >= TUNNELS_MAX:
        return await refuse(writer, "503 Service Unavailable", "busy", host)
    try:
        addr = await resolve(host)
        up_r, up_w = await asyncio.wait_for(asyncio.open_connection(addr, UPSTREAM_PORT), 10)
    except PermissionError:
        return await refuse(writer, "403 Forbidden", "address", host)
    except (OSError, asyncio.TimeoutError):
        return await refuse(writer, "502 Bad Gateway", "unreachable", host)
    _open += 1
    t0, sent, got = time.monotonic(), [0], [0]
    try:
        writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(pipe(reader, up_w, sent), pipe(up_r, writer, got))
    finally:
        _open -= 1
        log("tunnel", host, f"out={sent[0]}", f"in={got[0]}", f"{time.monotonic() - t0:.1f}s")


async def main():
    if not ALLOW:
        log("egress: EGRESS_ALLOW is empty; every tunnel is refused")
    server = await asyncio.start_server(handle, "0.0.0.0", PORT, limit=HEAD_MAX)
    log("egress: allowing", ",".join(sorted(ALLOW)) or "nothing", "on", PORT)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
