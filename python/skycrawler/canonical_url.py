from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit


class CanonicalUrlError(ValueError):
    """Raised when a URL cannot be represented by the canonical URL contract."""


@dataclass(frozen=True)
class CanonicalUrl:
    original_url: str
    canonical_url: str
    url_hash: str

    @property
    def dedupe_key(self) -> str:
        return self.url_hash


def canonicalize_url(
    url: str,
    *,
    site_overrides: dict[str, dict[str, Any]] | None = None,
) -> str:
    raw_url = (url or "").strip()
    if not raw_url:
        raise CanonicalUrlError("url is required")

    parsed = urlsplit(raw_url)
    if not parsed.scheme or not parsed.netloc:
        raise CanonicalUrlError(f"absolute URL is required: {url}")

    scheme = parsed.scheme.lower()
    hostname = _canonical_hostname(parsed.hostname or "", original_url=url)
    try:
        port = parsed.port
    except ValueError as exc:
        raise CanonicalUrlError(f"invalid URL port: {url}") from exc

    netloc = _canonical_netloc(hostname, port, scheme)
    path = _canonical_path(
        parsed.path,
        trailing_slash=_trailing_slash_policy(hostname, site_overrides),
    )
    query = _canonical_query(parse_qsl(parsed.query, keep_blank_values=True))

    return urlunsplit((scheme, netloc, path, query, ""))


def canonical_url_hash(
    url: str,
    *,
    site_overrides: dict[str, dict[str, Any]] | None = None,
) -> str:
    canonical = canonicalize_url(url, site_overrides=site_overrides)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_canonical_url(
    url: str,
    *,
    site_overrides: dict[str, dict[str, Any]] | None = None,
) -> CanonicalUrl:
    canonical = canonicalize_url(url, site_overrides=site_overrides)
    return CanonicalUrl(
        original_url=url,
        canonical_url=canonical,
        url_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )


def _canonical_hostname(hostname: str, *, original_url: str) -> str:
    host = hostname.strip().rstrip(".").lower()
    if not host:
        raise CanonicalUrlError(f"URL host is required: {original_url}")
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise CanonicalUrlError(f"invalid URL host: {original_url}") from exc


def _canonical_netloc(hostname: str, port: int | None, scheme: str) -> str:
    if port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        return hostname
    return f"{hostname}:{port}"


def _canonical_path(path: str, *, trailing_slash: str) -> str:
    if not path:
        return "/"

    had_trailing_slash = path.endswith("/")
    segments: list[str] = []
    for raw_segment in path.split("/"):
        if raw_segment == "":
            continue
        decoded = unquote(raw_segment)
        if decoded == ".":
            continue
        if decoded == "..":
            if segments:
                segments.pop()
            continue
        segments.append(_quote_path_segment(decoded))

    if not segments:
        return "/"

    normalized = "/" + "/".join(segments)
    if trailing_slash == "preserve" and had_trailing_slash:
        return normalized + "/"
    return normalized.rstrip("/") or "/"


def _quote_path_segment(segment: str) -> str:
    return quote(segment, safe="-._~!$&'()*+,;=:@")


def _canonical_query(pairs: list[tuple[str, str]]) -> str:
    sorted_pairs = sorted((key, value) for key, value in pairs)
    return urlencode(sorted_pairs, doseq=True)


def _trailing_slash_policy(
    hostname: str,
    site_overrides: dict[str, dict[str, Any]] | None,
) -> str:
    if not site_overrides:
        return "remove"

    override = site_overrides.get(hostname)
    if override is None:
        for pattern, candidate in site_overrides.items():
            if pattern.startswith("*.") and hostname.endswith(pattern[1:]):
                override = candidate
                break
    if not override:
        return "remove"

    policy = override.get("trailing_slash")
    nested = override.get("url_normalization")
    if policy is None and isinstance(nested, dict):
        policy = nested.get("trailing_slash")
    return "preserve" if policy == "preserve" else "remove"
