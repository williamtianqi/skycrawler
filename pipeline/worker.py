"""One persistent ledger per host shard. Single-writer process lock on Unix."""
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

from .plugins import Extract, jsonl
from .sources import digest, timestamp


def process(items, root, hosts, index=0, count=1, extract=None,
            sinks=(jsonl,), clock=time.time, publish_each=False):
    if not 0 <= index < count <= 256:
        raise ValueError("expected 0 <= index < count <= 256")
    allowed = {h.lower().rstrip(".").encode("idna").decode() for h in hosts}
    if not allowed:
        raise ValueError("provide at least one approved hostname")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    config = root / "shards"
    with (root / ".config.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if not config.exists():
            config.write_text(str(count))
        if config.read_text() != str(count):
            raise ValueError("changing shard count requires a new state directory")
    folder = root / f"shard={index:03}"
    folder.mkdir(exist_ok=True)
    with (folder / ".lock").open("a") as lock, closing(
            sqlite3.connect(folder / "history.sqlite")) as db:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db.execute("""CREATE TABLE IF NOT EXISTS ledger (
            url_key TEXT, revision TEXT, window TEXT, record TEXT,
            PRIMARY KEY (url_key, revision))""")
        db.execute("CREATE INDEX IF NOT EXISTS by_window ON ledger(window)")
        stats = dict(assigned=0, reused=0, succeeded=0, failed=0, excluded=0)
        extractor = extract or Extract()
        window = datetime.fromtimestamp(clock(), timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        if db.execute("SELECT 1 FROM ledger WHERE window=?", (window,)).fetchone():
            from uuid import uuid4
            window += "-" + uuid4().hex
        if publish_each:
            publish(db, folder, sinks)
        for event in items:
            if event.host not in allowed:
                stats["excluded"] += 1
                continue
            if event.shard(count) != index:
                continue
            stats["assigned"] += 1
            key = digest(event.url)
            if db.execute("SELECT 1 FROM ledger WHERE url_key=? AND revision=?",
                          (key, event.revision)).fetchone():
                stats["reused"] += 1
                continue
            source_time = timestamp(event.updated)
            start = clock()
            result = extractor(event)
            end = clock()
            if result.url != event.url or result.url_sha256 != key:
                raise ValueError("extractor returned the wrong URL")
            record = dict(asdict(result), revision=event.revision, updated=event.updated,
                          started_at=start, finished_at=end,
                          source_age_s=None if source_time is None else end - source_time,
                          elapsed_s=end - start)
            with db:
                db.execute("INSERT INTO ledger VALUES(?,?,?,?)",
                           (key, event.revision, window, json.dumps(record, ensure_ascii=False)))
            stats["succeeded" if result.ok else "failed"] += 1
            if publish_each:
                publish(db, folder, sinks)
                from uuid import uuid4
                window = uuid4().hex
        publish(db, folder, sinks)
        return stats


def publish(db, folder, sinks):
    """Retry interrupted exports from the ledger, without re-fetching documents."""
    db.execute("CREATE TABLE IF NOT EXISTS delivered (window TEXT PRIMARY KEY)")
    for (window,) in db.execute(
            "SELECT DISTINCT window FROM ledger WHERE window NOT IN (SELECT window FROM delivered)"):
        target = folder / ("batch=" + window)
        def records():
            for (row,) in db.execute("SELECT record FROM ledger WHERE window=? ORDER BY rowid", (window,)):
                yield json.loads(row)
        if not target.exists():
            staging = Path(tempfile.mkdtemp(dir=folder, prefix=".pending-"))
            try:
                for sink in sinks:
                    sink(staging, records())
                manifest = {}
                for path in staging.iterdir():
                    h = hashlib.sha256()
                    with path.open("rb") as f:
                        for block in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(block)
                    manifest[path.name] = h.hexdigest()
                (staging / "READY.json").write_text(json.dumps(manifest))
                staging.rename(target)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
        if not (target / "READY.json").is_file():
            raise RuntimeError("incomplete output")
        with db:
            db.execute("INSERT INTO delivered VALUES(?)", (window,))
