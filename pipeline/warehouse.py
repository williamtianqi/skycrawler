"""PostgreSQL revision ledger and transactional Parquet outbox."""
from contextlib import contextmanager
from datetime import timezone
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import uuid

import psycopg
from psycopg.types.json import Jsonb

from .plugins import parquet


class Postgres:
    def __init__(self, dsn, stream):
        self.stream = stream
        self.db = psycopg.connect(dsn, autocommit=True, connect_timeout=10)

    def close(self):
        self.db.close()

    def setup(self):
        with self.db.transaction():
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS sky_results (
                    stream text NOT NULL, task char(64) NOT NULL,
                    url_sha256 char(64) NOT NULL, revision text NOT NULL,
                    ok boolean NOT NULL, outcome jsonb NOT NULL,
                    partition_id int NOT NULL, message_offset bigint NOT NULL,
                    received_at timestamptz NOT NULL DEFAULT now(),
                    export_id uuid, PRIMARY KEY (stream,task)
                )""")
            self.db.execute("""CREATE INDEX IF NOT EXISTS sky_outbox
                ON sky_results (stream,received_at) WHERE export_id IS NULL""")
            self.db.execute("""CREATE INDEX IF NOT EXISTS sky_selected
                ON sky_results (stream,export_id,task) WHERE export_id IS NOT NULL""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS sky_rejected (
                stream text, partition_id int, message_offset bigint,
                reason text NOT NULL, payload_sha256 char(64) NOT NULL,
                PRIMARY KEY(stream,partition_id,message_offset))""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS sky_exports (
            id uuid PRIMARY KEY, stream text, destination text,
            created_at timestamptz DEFAULT now(), delivered boolean DEFAULT false)""")
            self.db.execute("""CREATE OR REPLACE VIEW sky_documents AS
                SELECT stream,url_sha256,revision,received_at,
                    outcome->>'title' AS title, outcome->>'text' AS body,
                    outcome->>'markdown' AS markdown, outcome->>'url' AS url
                FROM sky_results WHERE ok""")

    def reject(self, partition, offset, reason, raw):
        self.db.execute("""INSERT INTO sky_rejected VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING""", (self.stream, partition, offset,
                                         reason, hashlib.sha256(raw).hexdigest()))

    @contextmanager
    def claim(self, key):
        # Concurrent deliveries of one revision serialize before extraction.
        with self.db.transaction():
            self.db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                            (self.stream + ":" + key,))
            stored = self.db.execute(
                "SELECT 1 FROM sky_results WHERE stream=%s AND task=%s",
                (self.stream, key)).fetchone()
            yield not stored

    def put(self, key, record, partition, offset):
        self.db.execute("""INSERT INTO sky_results
            (stream,task,url_sha256,revision,ok,outcome,partition_id,message_offset)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (self.stream, key, record["url_sha256"], record["revision"], record["ok"],
             Jsonb(record), partition, offset))

    def stats(self):
        total, ok, pending = self.db.execute("""SELECT count(*),
            count(*) FILTER (WHERE ok), count(*) FILTER (WHERE ok AND NOT coalesce(e.delivered,false))
            FROM sky_results r LEFT JOIN sky_exports e ON r.export_id=e.id WHERE r.stream=%s""", (self.stream,)).fetchone()
        rejected, = self.db.execute("SELECT count(*) FROM sky_rejected WHERE stream=%s",
                                    (self.stream,)).fetchone()
        return dict(unique=total, succeeded=ok, failed=total-ok,
                    rejected=rejected, pending_export=pending)

    def export(self, root, limit=256):
        """Freeze membership before writing. Retries reuse the original batch ID."""
        if not 1 <= limit <= 4096:
            raise ValueError("limit must be 1..4096")
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        # Session lock spans the SQL transaction and the filesystem rename.
        name = "sky-export:" + self.stream
        if not self.db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0))",
                               (name,)).fetchone()[0]:
            raise RuntimeError("another exporter owns this stream")
        try:
            with self.db.transaction():
                batch = self.db.execute("""SELECT id,created_at,destination FROM sky_exports
                    WHERE stream=%s AND NOT delivered ORDER BY created_at LIMIT 1""",
                    (self.stream,)).fetchone()
                if not batch:
                    uid = uuid.uuid4()
                    selected = self.db.execute("""UPDATE sky_results SET export_id=%s
                        WHERE stream=%s AND task IN (SELECT task FROM sky_results
                        WHERE stream=%s AND ok AND export_id IS NULL
                        ORDER BY received_at,task LIMIT %s)""",
                        (uid, self.stream, self.stream, limit)).rowcount
                    if not selected:
                        return None
                    batch = self.db.execute("""INSERT INTO sky_exports(id,stream,destination)
                        VALUES (%s,%s,%s) RETURNING id,created_at,destination""",
                        (uid, self.stream, str(root))).fetchone()
            uid, created, destination = batch
            if str(root) != destination:
                raise ValueError("resume with the same export destination")
            base = root / ("stream=" + hashlib.sha256(self.stream.encode()).hexdigest()[:24])
            base /= created.astimezone(timezone.utc).strftime("dt=%Y-%m-%d/hour=%H")
            base.mkdir(parents=True, exist_ok=True)
            target = base / str(uid)
            if not target.exists():
                stage = Path(tempfile.mkdtemp(dir=base, prefix=".pending-"))
                try:
                    with self.db.transaction(), self.db.cursor(name="export_rows") as cur:
                        cur.itersize = 8
                        cur.execute("""SELECT outcome FROM sky_results
                            WHERE stream=%s AND export_id=%s ORDER BY task""", (self.stream, uid))
                        parquet(stage, (r[0] for r in cur))
                    manifest = dict(batch=str(uid), stream=self.stream,
                                    sha256=file_hash(stage / "documents.parquet"))
                    (stage / "READY.json").write_text(json.dumps(manifest))
                    stage.rename(target)
                finally:
                    if stage.exists():
                        shutil.rmtree(stage)
            info = json.loads((target / "READY.json").read_text())
            if info != dict(batch=str(uid), stream=self.stream,
                            sha256=file_hash(target / "documents.parquet")):
                raise RuntimeError("invalid partition manifest")
            self.db.execute("UPDATE sky_exports SET delivered=true WHERE id=%s", (uid,))
            return str(target)
        finally:
            self.db.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (name,))


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()
