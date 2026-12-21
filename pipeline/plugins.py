"""Plugin contracts use plain callables. Import optional dependencies only on use."""
import json
from skycrawler import Crawler


class Extract:
    def __init__(self):
        self.client = Crawler()

    def __call__(self, event):
        if event.html is not None:
            return self.client.parse(event.html, event.url)
        return self.client.fetch(event.url)


def rendered(page, selector, revision, updated="", timeout_ms=15000):
    """Capture an already open, approved Playwright page. No navigation here."""
    from .sources import Event
    page.locator(selector).first.wait_for(timeout=timeout_ms)
    return Event(page.url, revision, updated, page.content())


def jsonl(directory, rows):
    with (directory / "records.jsonl").open("x", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def parquet(directory, rows):
    """Write only successful documents. All outcomes remain in records.jsonl."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    schema = pa.schema([(k, pa.string()) for k in (
        "url_sha256", "url", "revision", "updated", "title", "text", "markdown"
    )] + [("finished_at", pa.float64())])
    with pq.ParquetWriter(directory / "documents.parquet", schema) as writer:
        pending = []
        for row in rows:
            if row["ok"]:
                pending.append({key: row[key] for key in schema.names})
            if len(pending) == 16:
                writer.write_table(pa.Table.from_pylist(pending, schema=schema))
                pending.clear()
        if pending:
            writer.write_table(pa.Table.from_pylist(pending, schema=schema))
