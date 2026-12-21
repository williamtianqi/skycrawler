"""News feed polling, deadline accounting and separate reading/index outputs."""
import argparse
from collections import Counter
from datetime import datetime
from email.utils import parsedate_to_datetime
import io
import json
from pathlib import Path
import time

from .plugins import jsonl
from .sources import Event, events, feed
from .worker import process


def source_epoch(value):
    """A day or a local clock without an offset cannot establish minute-level age."""
    if not value or not isinstance(value, str) or ":" not in value:
        return None
    try:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            dt = parsedate_to_datetime(value)
        return dt.timestamp() if dt.utcoffset() is not None else None
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def freshness(updated, finished, budget):
    stamp = source_epoch(updated)
    if stamp is None:
        return "unknown"
    age = finished - stamp
    if age < 0:
        return "future"
    return "on_time" if age <= budget else "late"


def review(row, minimum):
    """Conservative, language-independent routing rules, not a semantic score."""
    if not row["ok"]:
        return "failed"
    if not row["title"].strip():
        return "missing_title"
    body = row["text"].strip()
    if body.startswith(row["title"]):
        body = body[len(row["title"]):].strip()
    if len(body) < minimum:
        return "short_body"
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if len(lines) >= 4 and len(set(lines)) * 2 <= len(lines):
        return "repetition"
    return "accepted"


class Bulletin:
    def __init__(self, minutes=25, minimum=120, first_edition=False, zone=None):
        self.first_edition = first_edition
        self.zone = zone
        if minutes <= 0 or minimum < 1:
            raise ValueError("positive target and minimum required")
        self.budget = minutes * 60
        self.minimum = minimum
        self.totals = Counter()

    def __call__(self, directory, rows):
        counts = Counter()
        with (directory / "reading.jsonl").open("x", encoding="utf-8") as read, \
             (directory / "index.jsonl").open("x", encoding="utf-8") as index:
            for row in rows:
                details = {}
                if self.first_edition:
                    from .edition import assess
                    details = assess(row, self.minimum, self.zone)
                    verdict = details.pop("quality")
                else:
                    verdict = review(row, self.minimum)
                counts[verdict] += 1
                if verdict in ("failed", "filtered"):
                    continue
                stamp = row["updated"]
                if self.first_edition:
                    from datetime import timezone
                    published = details["published"]
                    stamp = (datetime.fromtimestamp(published, timezone.utc).isoformat()
                             if published is not None else "")
                    counts[details["evidence"]] += 1
                timing = freshness(stamp, row["finished_at"], self.budget)
                counts[timing] += 1
                entry = {key: row[key] for key in ("url", "url_sha256", "revision",
                         "updated", "title", "text", "markdown", "links", "finished_at")}
                entry.update(**details, freshness=timing, quality=verdict, target_s=self.budget)
                line = json.dumps(entry, ensure_ascii=False) + "\n"
                read.write(line)
                if verdict == "accepted" and timing == "on_time":
                    index.write(line)
                    counts["index_ready"] += 1
        (directory / "news.json").write_text(json.dumps({
            "target_s": self.budget, "min_chars": self.minimum, **counts
        }), encoding="utf-8")
        self.totals.update(counts)


def run(items, state, hosts, minutes=25, minimum=120, clock=time.time, extract=None,
        *, first_edition=False, zone=None):
    """Order the current snapshot by deadline. Never discard a late article."""
    bulletin = Bulletin(minutes, minimum, first_edition, zone)
    now = clock()
    def priority(event):
        stamp = source_epoch(event.updated)
        if stamp is None or stamp > now:
            return 2, 0
        if now - stamp > bulletin.budget:
            return 1, -stamp
        return 0, stamp

    # A malformed date should not prevent unrelated articles from being processed.
    def normalized():
        for item in (items if first_edition else sorted(items, key=priority)):
            if source_epoch(item.updated) is None:
                yield Event(item.url, item.revision, "", item.html)
            else:
                yield item

    stats = process(normalized(), state, hosts, extract=extract, sinks=(jsonl, bulletin),
                    clock=clock, publish_each=True)
    return dict(input=stats, published=dict(bulletin.totals), target_s=bulletin.budget)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", help="HTTPS feed URL, local XML or local event file")
    cli.add_argument("state", type=Path)
    cli.add_argument("--host", required=True, action="append")
    cli.add_argument("--format", choices=("feed", "events"), default="feed")
    cli.add_argument("--target-minutes", type=int, default=25)
    cli.add_argument("--min-chars", type=int, default=120)
    cli.add_argument("--every", type=int, help="seconds between poll starts")
    cli.add_argument("--cycles", type=int)
    cli.add_argument("--first-edition", action="store_true",
                     help="dispatch dated feed entries immediately and index by page publication")
    cli.add_argument("--publisher-zone", help="IANA time zone for undated offsets on one publisher")
    cli.add_argument("--exclude-url", action="append", default=[],
                     help="skip a known section or tool URL before first-edition fetch (repeatable)")
    args = cli.parse_args()
    if args.exclude_url and not args.first_edition:
        cli.error("--exclude-url requires --first-edition")
    if args.first_edition and args.format != "feed":
        cli.error("--first-edition requires a news sitemap, RSS or Atom feed")
    if args.publisher_zone:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        if not args.first_edition or len(args.host) != 1:
            cli.error("--publisher-zone requires --first-edition and exactly one host")
        try:
            ZoneInfo(args.publisher_zone)
        except (ZoneInfoNotFoundError, ValueError):
            cli.error("unknown time zone")
    from .edition import discoveries
    remote = args.source.startswith("https://")
    if remote and args.format != "feed":
        cli.error("remote inputs must be XML feeds")
    if args.every is not None and args.every < (30 if remote else 1):
        cli.error("minimum poll interval is 30 seconds for HTTPS or 1 for local files")
    if args.cycles is not None and (not args.every or args.cycles < 1):
        cli.error("--cycles requires --every and a positive count")
    if args.target_minutes < 1 or args.min_chars < 1:
        cli.error("positive target and minimum required")
    rounds = 0
    while True:
        start = time.monotonic()
        if remote:
            from .news_http import download
            source = io.BytesIO(download(args.source, args.host))
        else:
            source = Path(args.source)
        reader = events if args.format == "events" else feed
        items = (discoveries(source, since=time.time() - args.target_minutes * 60,
                             exclude_urls=set(args.exclude_url))
                 if args.first_edition else reader(source))
        print(json.dumps(run(items, args.state, args.host, args.target_minutes,
                             args.min_chars, first_edition=args.first_edition,
                             zone=args.publisher_zone)), flush=True)
        rounds += 1
        if not args.every or rounds == args.cycles:
            return
        time.sleep(max(0, args.every - (time.monotonic() - start)))


if __name__ == "__main__":
    main()
