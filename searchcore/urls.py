"""URL canonicalisation and safety checks shared by the crawler and the indexer."""

from __future__ import annotations

import ipaddress
import re
from typing import Optional
from urllib.parse import parse_qsl, urldefrag, urlencode, urljoin, urlsplit, urlunsplit

# Tracking parameters: removing them collapses duplicate URLs.
DROP_QUERY_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "yclid", "mc_cid", "mc_eid",
}

# Parameters that typically generate endless URL variations (crawler traps).
BAD_QUERY_KEYS = {
    "session", "sid", "phpsessid", "sort", "filter", "price",
}

MAX_URL_LENGTH = 2048
MAX_QUERY_PARAMS = 8
MAX_PATH_SEGMENTS = 12
MAX_REPEATED_SEGMENT = 3

OFFICIAL_SUFFIXES = (".gov.uz", ".edu.uz", ".gov.kz", ".edu.kz", ".gov.kg", ".gov.tr", ".gov.az", ".gov.tm")


def hostname_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def is_private_ip(address: str) -> bool:
    """True for loopback, private, link-local, reserved and multicast addresses."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_reserved or ip.is_multicast or ip.is_unspecified
    )


def is_private_or_local_host(host: str) -> bool:
    if not host:
        return True
    host = host.strip("[]")
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".localhost", ".internal")):
        return True
    return is_private_ip(host)


def canonicalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    """
    Normalise a URL, or return None if it must not be crawled or indexed.

    Rejects non-HTTP schemes, credentials in the URL, private/local hosts and
    over-long URLs; lower-cases scheme and host, drops default ports,
    fragments and tracking parameters, collapses duplicate slashes, removes a
    trailing slash and sorts the remaining query parameters.
    """
    if not url:
        return None
    try:
        if base_url:
            url = urljoin(base_url, url)
        url, _ = urldefrag(url.strip())
        if not url or len(url) > MAX_URL_LENGTH:
            return None
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or parts.username or parts.password:
        return None

    host = (parts.hostname or "").lower().rstrip(".")
    if not host or is_private_or_local_host(host):
        return None

    netloc = f"[{host}]" if ":" in host else host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{netloc}:{port}"

    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    query_items = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in DROP_QUERY_PARAMS and key.lower() not in BAD_QUERY_KEYS
    )
    return urlunsplit((scheme, netloc, path, urlencode(query_items, doseq=True), ""))


def looks_like_trap(url: str) -> bool:
    """Heuristics for infinite URL spaces: deep paths, repeated segments, many parameters."""
    parts = urlsplit(url)
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) > MAX_PATH_SEGMENTS:
        return True
    if any(segments.count(s) > MAX_REPEATED_SEGMENT for s in set(segments)):
        return True
    return len(parse_qsl(parts.query, keep_blank_values=True)) > MAX_QUERY_PARAMS


def url_extension(url: str) -> str:
    last = urlsplit(url).path.lower().rsplit("/", 1)[-1]
    return "." + last.rsplit(".", 1)[-1] if "." in last else ""


def is_official_host(host: str) -> bool:
    """Government / education registry zones (a fact about the TLD, not a ranking signal)."""
    host = host.lower()
    return host.endswith(OFFICIAL_SUFFIXES) or host in {s.lstrip(".") for s in OFFICIAL_SUFFIXES}
