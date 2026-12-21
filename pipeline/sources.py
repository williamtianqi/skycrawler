"""Normalize local feed snapshots and webhook events, without following links."""
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def timestamp(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        dt = parsedate_to_datetime(value)
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc).timestamp()


@dataclass(frozen=True)
class Event:
    url: str
    revision: str
    updated: str = ""
    html: str | None = None

    @property
    def host(self):
        u = urlsplit(self.url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username is not None:
            raise ValueError("expected an absolute HTTP(S) URL without credentials")
        return u.hostname.rstrip(".").encode("idna").decode().lower()

    def shard(self, count):
        return int(digest(self.host), 16) % count


def events(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            event = Event(**json.loads(line))
            if not isinstance(event.revision, str) or not event.revision.strip():
                raise ValueError("provide a stable revision string")
            yield event


def feed(path, *, publication_only=False):
    """Read RSS 2, Atom or a sitemap urlset. Missing dates mean first sight only."""
    root = ET.parse(path).getroot()
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    if root.tag == "rss":
        nodes = root.findall("channel/item")
    elif root.tag == "feed":
        nodes = root.findall("entry")
    elif root.tag == "urlset":
        nodes = root.findall("url")
    else:
        raise ValueError("expected rss, feed or urlset")
    for item in nodes:
        url = item.findtext("loc") or item.findtext("link")
        if not url:
            url = next((link.get("href") for link in item.findall("link")
                        if link.get("rel", "alternate") == "alternate"), None)
        if not url or not url.strip():
            if publication_only:
                continue
            raise ValueError("entry lacks a URL")
        keys = (("news/publication_date", "pubDate", "published") if publication_only else
                ("updated", "lastmod", "pubDate", "published", "news/publication_date"))
        date = next((item.findtext(k).strip() for k in keys
                     if item.findtext(k) and item.findtext(k).strip()), "")
        yield Event(url.strip(), date or "first", date)
