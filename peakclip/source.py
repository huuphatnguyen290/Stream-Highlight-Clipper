import http.client
import ipaddress
import socket
from collections.abc import Callable
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from .hls import Segment, parse_playlist

Fetch = Callable[[str, int], bytes]


def local_fetch(root: Path) -> Fetch:
    root = root.resolve()

    def fetch(url: str, limit: int) -> bytes:
        parsed = urlsplit(url)
        if parsed.scheme != "file" or parsed.netloc:
            raise ValueError("Local playlist must resolve to local media")
        path = Path(url2pathname(parsed.path)).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Playlist resource escapes the source directory")
        with path.open("rb") as stream:
            return bounded(stream.read, limit)

    return fetch


def bounded(read: Callable[[int], bytes], limit: int) -> bytes:
    body = read(limit + 1)
    if len(body) > limit:
        raise ValueError("HLS resource exceeds the download limit")
    return body


def approved_url(url: str, hosts: frozenset[str]) -> tuple[str, str]:
    parsed = urlsplit(url)
    host = parsed.hostname
    if (parsed.scheme != "https" or host not in hosts or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment or "\\" in unquote(parsed.path)):
        raise ValueError("HLS URL must use HTTPS on an approved host")
    assert host is not None
    return host, (parsed.path or "/") + (f"?{parsed.query}" if parsed.query else "")


def https_fetch(hosts: frozenset[str]) -> Fetch:
    def fetch(url: str, limit: int) -> bytes:
        host, target = approved_url(url, hosts)
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ips = [entry[4][0] for entry in addresses]
        if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
            raise ValueError("HLS host must resolve to public addresses")
        conn = http.client.HTTPSConnection(host, timeout=8)
        # Connect to an address from the validated lookup while retaining TLS SNI and host verification.
        conn._create_connection = lambda _address, timeout, source: socket.create_connection(
            (ips[0], 443), timeout, source
        )
        try:
            conn.request("GET", target, headers={"Accept-Encoding": "identity"})
            response = conn.getresponse()
            if response.status != 200:
                raise OSError(f"HLS source returned HTTP {response.status}")
            if int(response.getheader("Content-Length", "0")) > limit:
                raise ValueError("HLS resource exceeds the download limit")
            return bounded(response.read, limit)
        finally:
            conn.close()

    return fetch


def resolve_media(url: str, fetch: Fetch, max_bandwidth: int = 8_000_000) -> tuple[Segment, ...]:
    playlist = parse_playlist(fetch(url, 512 * 1024).decode("utf-8-sig"), url)
    if playlist.variants:
        candidates = [variant for variant in playlist.variants if variant[0] <= max_bandwidth]
        if not candidates:
            raise ValueError("No HLS variant fits the configured bandwidth")
        _, selected = candidates[-1]
        playlist = parse_playlist(fetch(selected, 512 * 1024).decode("utf-8-sig"), selected)
    if not playlist.segments:
        raise ValueError("Expected a media playlist")
    return playlist.segments
