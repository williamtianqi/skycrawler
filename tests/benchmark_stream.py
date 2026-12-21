"""Isolated benchmark. No external web requests. Use disposable Kafka and PostgreSQL."""
import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path
import statistics
import tempfile
from time import monotonic, sleep, perf_counter
import uuid

from confluent_kafka.admin import AdminClient
from pipeline.broker import consume, create_topic, enqueue
from pipeline.distributed import Handler, kafka
from pipeline.plugins import Extract
from pipeline.sources import Event
from pipeline.warehouse import Postgres

HOSTS = [f"n{i}.example.org" for i in range(32)]
HTML = "<article><h1>Market update</h1>" + "<p>Daily report 中文数据</p>" * 32 + "</article>"


def rows(n):
    for i in range(n):
        yield Event(f"https://{HOSTS[i % len(HOSTS)]}/articles/{i}", "1", html=HTML)


def worker(topic, finish, stats):
    db = Postgres(os.environ["SKY_PG"], topic)
    handler = Handler(db, HOSTS)
    count = 0
    durations = []

    def timed(*args):
        nonlocal count
        start = perf_counter()
        outcome = handler(*args)
        durations.append(1000 * (perf_counter() - start))
        count += 1
        return outcome

    consume(kafka(), topic, topic, timed, idle=60, stop=finish.is_set)
    stats.put((count, durations))
    db.close()


def cpu():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if path.exists():
        return int(dict(line.split() for line in path.read_text().splitlines())["usage_usec"]) / 1e6
    return 0


def memory_mib():
    path = Path("/sys/fs/cgroup/memory.current")
    return int(path.read_text()) / 1048576 if path.exists() else None


def run(n, workers):
    topic = "sky_bench_" + uuid.uuid4().hex
    db = Postgres(os.environ["SKY_PG"], topic)
    db.setup()
    create_topic(kafka(), topic, 8, 1)
    ctx = mp.get_context("spawn")
    finish, stats = ctx.Event(), ctx.Queue()
    group = [ctx.Process(target=worker, args=(topic, finish, stats)) for _ in range(workers)]
    for p in group:
        p.start()
    try:
        admin = AdminClient(kafka())
        limit = monotonic() + 50
        while monotonic() < limit:
            try:
                info = admin.describe_consumer_groups([topic])[topic].result(timeout=5)
                if len(info.members) == workers and all(m.assignment.topic_partitions for m in info.members):
                    break
            except Exception:
                pass
            sleep(.25)
        else:
            raise TimeoutError("worker assignment")
        start_cpu = cpu()
        start = monotonic()
        sent = enqueue(kafka(), topic, rows(n))
        if sent != n:
            raise RuntimeError("incomplete publish")
        published = monotonic()
        peak = memory_mib()
        while db.stats()["succeeded"] < n:
            if monotonic() - start > 180 or not all(p.is_alive() for p in group):
                raise TimeoutError(db.stats())
            if peak is not None:
                peak = max(peak, memory_mib())
            sleep(.05)
        complete = monotonic()
        cost = cpu() - start_cpu
        finish.set()
        results = [stats.get(timeout=30) for _ in group]
        latencies = [x for _, items in results for x in items]
        assert len(latencies) == n
        import pyarrow.parquet as pq
        with tempfile.TemporaryDirectory() as root:
            begin = monotonic()
            exported = []
            while path := db.export(root):
                exported.append(path)
            elapsed = monotonic() - begin
            assert sum(pq.ParquetFile(Path(p)/"documents.parquet").metadata.num_rows
                       for p in exported) == n
        print(json.dumps(dict(workers=workers, inputs=n, bytes_per_html=len(HTML.encode()),
              worker_rows=[r[0] for r in results], publish_s=round(published-start,3),
              durable_s=round(complete-start,3), rows_s=round(n/(complete-start),1),
              handler_p50_ms=round(statistics.median(latencies),2),
              handler_p95_ms=round(statistics.quantiles(latencies,n=100)[94],2),
              sampled_mib=round(peak,1) if peak else None, cpu_seconds=round(cost,2), parquet_s=round(elapsed,3))), flush=True)
    finally:
        finish.set()
        for p in group:
            p.join(5)
            if p.is_alive():
                p.terminate()
                p.join()
        db.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rows", type=int, default=400)
    cli.add_argument("--workers", type=int, nargs="+", default=[1, 2])
    args = cli.parse_args()
    extract = Extract()
    start = monotonic()
    for event in rows(args.rows):
        if not extract(event).ok:
            raise ValueError("empty page")
    print("SDK parse/s", round(args.rows/(monotonic()-start),1), flush=True)
    for workers in args.workers:
        run(args.rows, workers)
