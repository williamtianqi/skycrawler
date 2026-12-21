"""Run against isolated Kafka + Postgres only. Creates dedicated topics and rows."""
from dataclasses import replace
import json
import multiprocessing as mp
import os
from pathlib import Path
import tempfile
import time
import uuid
from unittest.mock import patch

from confluent_kafka import Producer
import pyarrow.parquet as pq

from pipeline.broker import create_topic, enqueue, consume
from pipeline.distributed import Handler, kafka
from pipeline.sources import Event
from pipeline.warehouse import Postgres

HOST = "demo.example.org"
EVENT = Event("https://" + HOST + "/1", "1", html="<article><p>内容</p></article>")


def crash(topic):
    db = Postgres(os.environ["SKY_PG"], topic)
    handle = Handler(db, [HOST])

    def stop(*args):
        assert handle(*args) == "succeeded"
        os._exit(42)

    consume(kafka(), topic, topic, stop, idle=30)


def main():
    topic = "sky_check_" + uuid.uuid4().hex
    create_topic(kafka(), topic, 1, 1)
    db = Postgres(os.environ["SKY_PG"], topic)
    db.setup()
    assert enqueue(kafka(), topic, [EVENT]) == 1
    proc = mp.get_context("spawn").Process(target=crash, args=(topic,))
    proc.start()
    proc.join(60)
    assert proc.exitcode == 42 and db.stats()["succeeded"] == 1

    def unexpected(event):
        raise AssertionError("committed item was extracted twice")

    recovery = consume(kafka(), topic, topic, Handler(db, [HOST], unexpected),
                       maximum=1, idle=60)
    assert recovery == {"reused": 1}, recovery
    print("PASS crash after SQL commit, before Kafka commit", recovery)
    enqueue(kafka(), topic, [replace(EVENT, revision="2", html=""),
                             replace(EVENT, revision="3"),
                             replace(EVENT, url="https://other.example.org/1")])
    producer = Producer(kafka())
    producer.produce(topic, value=b"{", key=HOST)
    assert producer.flush(15) == 0
    stats = consume(kafka(), topic, topic, Handler(db, [HOST]), maximum=4, idle=25)
    assert stats == {"excluded": 1, "malformed": 1, "failed": 1, "succeeded": 1}, stats
    assert db.stats() == dict(unique=3, succeeded=2, failed=1, rejected=2, pending_export=2)
    print("PASS failure metadata, revisions, invalid payload, host policy", stats)

    with tempfile.TemporaryDirectory() as directory:
        with patch("pipeline.warehouse.parquet", side_effect=OSError("interrupted")):
            try:
                db.export(directory)
            except OSError:
                pass
            else:
                raise AssertionError("expected interrupted export")
        assert not list(Path(directory).rglob("READY.json"))
        path = Path(db.export(directory))
        assert pq.ParquetFile(path / "documents.parquet").metadata.num_rows == 2
        assert db.export(directory) is None
        db.db.execute("UPDATE sky_exports SET delivered=false WHERE stream=%s", (topic,))
        assert Path(db.export(directory)) == path
        assert len(list(Path(directory).rglob("READY.json"))) == 1
        assert json.loads((path / "READY.json").read_text())["batch"] == path.name
        print("PASS export interruption and post-rename replay", db.stats())
    db.close()


if __name__ == "__main__":
    main()
