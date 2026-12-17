"""Fetches API documentation safely.

The URL comes from a customer, so this guards against SSRF: https only, the hostname must
resolve to public IP addresses, redirects are re-checked hop by hop, size and time are capped.
"""
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

MAX_BYTES = 3 * 1024 * 1024
MAX_CHARS = 120_000


class FetchError(Exception):
    pass


def check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise FetchError("Only https:// documentation links are allowed")
    host = parsed.hostname
    if not host:
        raise FetchError("That doesn't look like a URL")
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise FetchError(f"Couldn't find {host}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise FetchError(f"{host} points to a private address; blocked")


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return re.sub(r"\s+", " ", " ".join(parser.parts))


def fetch_docs(url: str) -> tuple[str, str]:
    """Returns (text, note). Raises FetchError for unsafe or broken URLs."""
    current = url
    with httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "IntegrationBuilder/0.1"}) as client:
        for _ in range(4):
            check_url(current)
            with client.stream("GET", current) as resp:
                if resp.is_redirect:
                    current = urljoin(current, resp.headers.get("location", ""))
                    continue
                if resp.status_code >= 400:
                    raise FetchError(f"The docs page returned HTTP {resp.status_code}")
                body = b""
                for chunk in resp.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                ctype = resp.headers.get("content-type", "")
                text = body.decode(resp.encoding or "utf-8", errors="replace")
                if "html" in ctype:
                    text = html_to_text(text)
                text = text[:MAX_CHARS]
                note = f"Fetched {len(text):,} characters"
                if len(text) < 2000:
                    note += " (very little text; the page probably renders with JavaScript)"
                return text, note
    raise FetchError("Too many redirects")
