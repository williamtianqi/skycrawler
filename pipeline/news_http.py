"""Bounded HTTPS feed loader for explicitly configured publishers."""
from http.client import HTTPSConnection
from ipaddress import ip_address
import socket
import ssl
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

AGENT = "SkyCrawler/0.1"


def download(url, hosts):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.port not in (None, 443) or parsed.fragment):
        raise ValueError("use a direct HTTPS feed URL on port 443")
    name = parsed.hostname.rstrip(".").encode("idna").decode().lower()
    if name not in {h.rstrip(".").encode("idna").decode().lower() for h in hosts}:
        raise ValueError("feed hostname must be approved explicitly")
    addresses = socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)
    for *_, addr in addresses:
        ip = ip_address(addr[0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError("feed host must have public addresses only")
    if not addresses:
        raise ValueError("no address for feed")
    address = addresses[0][4][0]
    context = ssl.create_default_context()

    class Pinned(HTTPSConnection):
        def connect(self):
            raw = socket.create_connection((address, 443), timeout=15)
            self.sock = context.wrap_socket(raw, server_hostname=name)

    def read(path, limit):
        conn = Pinned(name, context=context, timeout=15)
        try:
            conn.request("GET", path, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
            response = conn.getresponse()
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("feed or robots exceeds size limit")
            return response.status, data
        finally:
            conn.close()

    status, raw = read("/robots.txt", 512000)
    delay = 1
    if status == 200:
        rules = RobotFileParser()
        rules.parse(raw.decode("utf-8", "replace").splitlines())
        if not rules.can_fetch(AGENT, url):
            raise PermissionError("feed disallowed by robots.txt")
        delay = max(delay, rules.crawl_delay(AGENT) or 0)
    elif status not in (404, 410):
        raise PermissionError("robots unavailable")
    if delay > 30:
        raise PermissionError("feed crawl delay exceeds supported budget")
    time.sleep(delay)
    path = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
    status, data = read(path, 4 * 1024 * 1024)
    if status != 200:
        raise ValueError(f"feed HTTP status {status}")
    return data
