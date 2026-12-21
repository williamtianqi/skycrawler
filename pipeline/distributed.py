"""Distributed runner for the same sources, extractors and Parquet sink."""
import argparse
from dataclasses import asdict
import json
import os
import time

from .broker import consume, create_topic, enqueue
from .plugins import Extract
from .sources import Event, digest, events, feed, timestamp
from .warehouse import Postgres


def kafka():
    options = json.loads(os.getenv("SKY_KAFKA_OPTIONS", "{}"))
    return {**options, "bootstrap.servers": os.environ["SKY_KAFKA"],
            "allow.auto.create.topics": False}


class Handler:
    def __init__(self, warehouse, hosts, extract=None):
        self.db = warehouse
        self.allowed = {h.rstrip(".").encode("idna").decode().lower() for h in hosts}
        if not self.allowed:
            raise ValueError("host allowlist is required")
        self.extract = extract or Extract()

    def __call__(self, raw, host_key, partition, offset):
        try:
            event = Event(**json.loads(raw))
            if not isinstance(event.revision, str) or not event.revision.strip():
                raise ValueError("missing revision")
            if not isinstance(event.url, str) or not isinstance(event.updated, str):
                raise ValueError("invalid URL or timestamp")
            if event.html is not None and not isinstance(event.html, str):
                raise ValueError("invalid HTML")
            if any("\0" in field for field in (event.url, event.updated, event.revision, event.html or "")):
                raise ValueError("invalid NUL")
            (event.html or "").encode()
            host = event.host
            updated = timestamp(event.updated)
            key = digest(json.dumps([event.url, event.revision], ensure_ascii=False))
        except (ValueError, TypeError, UnicodeError, OverflowError, OSError):
            self.db.reject(partition, offset, "malformed", raw or b"")
            return "malformed"
        if host not in self.allowed or host.encode() != host_key:
            self.db.reject(partition, offset, "policy", raw)
            return "excluded"
        with self.db.claim(key) as new:
            if not new:
                return "reused"
            start = time.time()
            page = self.extract(event)
            end = time.time()
            if page.url != event.url or page.url_sha256 != digest(event.url):
                raise ValueError("extractor changed event identity")
            record = dict(asdict(page), revision=event.revision, updated=event.updated,
                          started_at=start, finished_at=end, elapsed_s=end-start,
                          source_age_s=None if updated is None else end-updated)
            if not page.ok:
                record.update(html="", title="", text="", markdown="", links=[])
            self.db.put(key, record, partition, offset)
        return "succeeded" if page.ok else "failed"


def main():
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init")
    init.add_argument("--partitions", type=int, default=4)
    init.add_argument("--replicas", type=int, required=True)
    submit = commands.add_parser("submit")
    submit.add_argument("path", type=Path)
    submit.add_argument("--format", choices=["events", "feed"], default="events")
    submit.add_argument("--every", type=int)
    worker = commands.add_parser("worker")
    worker.add_argument("--host", action="append", required=True)
    worker.add_argument("--idle", type=float)
    worker.add_argument("--maximum", type=int)
    worker.add_argument("--commit-every", type=int, default=32)
    export = commands.add_parser("export")
    export.add_argument("directory", type=Path)
    export.add_argument("--limit", type=int, default=256)
    commands.add_parser("status")
    commands.add_parser("report").add_argument("path", type=Path)
    args = cli.parse_args()
    topic = os.environ["SKY_TOPIC"]
    if args.action == "submit":
        if args.every is not None and args.every < 1:
            cli.error("positive interval required")
        source = events if args.format == "events" else feed
        while True:
            start = time.monotonic()
            print(json.dumps({"published": enqueue(kafka(), topic, source(args.path))}), flush=True)
            if not args.every:
                return
            time.sleep(max(0, args.every - (time.monotonic() - start)))
    db = Postgres(os.environ["SKY_PG"], topic)
    try:
        if args.action == "init":
            create_topic(kafka(), topic, args.partitions, args.replicas)
            db.setup()
        elif args.action == "worker":
            print(json.dumps(consume(kafka(), topic, os.environ["SKY_GROUP"],
                                     Handler(db, args.host), batch=args.commit_every,
                                     idle=args.idle, maximum=args.maximum)))
        elif args.action == "report":
            from .report import write_report
            write_report(db, args.path)
        elif args.action == "export":
            while path := db.export(args.directory, args.limit):
                print(path, flush=True)
        print(json.dumps(db.stats()))
    finally:
        db.close()


if __name__ == "__main__":
    main()
