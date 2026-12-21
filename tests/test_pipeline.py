from pathlib import Path
import json
import tempfile
import unittest

from pipeline.plugins import Extract, rendered, jsonl, parquet
from pipeline.sources import Event, events, feed
from pipeline.worker import process

URL = "https://news.example.org/live"
HOST = ["news.example.org"]
DATA = Path(__file__).resolve().parents[1] / "examples/news.ndjson"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_revisions_and_warehouse(self):
        import pyarrow.parquet as pq
        a = process(events(DATA), self.root, HOST, sinks=(jsonl, parquet))
        self.assertEqual((a["assigned"], a["succeeded"], a["reused"]), (3, 2, 1))
        b = process(events(DATA), self.root, HOST, sinks=(jsonl, parquet))
        self.assertEqual(b["reused"], 3)
        files = list(self.root.rglob("documents.parquet"))
        self.assertEqual(len(files), 1)
        self.assertEqual(pq.ParquetFile(files[0]).metadata.num_rows, 2)

    def test_feeds(self):
        path = self.root / "in.xml"
        for doc in [
            '<rss><channel><item><link>URL</link><pubDate>Fri, 02 Jan 2026 00:00:00 GMT</pubDate></item></channel></rss>',
            '<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="URL"/><updated>2026-01-02T00:00:00Z</updated></entry></feed>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>URL</loc><lastmod>2026-01-02</lastmod></url></urlset>'
        ]:
            path.write_text(doc.replace("URL", URL))
            event, = feed(path)
            self.assertEqual(event.url, URL)
            self.assertTrue(event.updated)

    def test_recover_export(self):
        def fail(directory, rows):
            raise OSError("interrupted")
        with self.assertRaises(OSError):
            process(events(DATA), self.root, HOST, sinks=(jsonl, fail))
        self.assertFalse(list(self.root.rglob("READY.json")))
        self.assertEqual(process(events(DATA), self.root, HOST)["reused"], 3)
        self.assertEqual(len(list(self.root.rglob("READY.json"))), 1)

    def test_partitions(self):
        inputs = [Event(f"https://n{i}.example.org/a", "v1", html="<p>live</p>") for i in range(8)]
        hosts = [e.host for e in inputs]
        stats = [process(inputs, self.root, hosts, i, 2) for i in range(2)]
        self.assertEqual(sum(s["succeeded"] for s in stats), 8)
        with self.assertRaises(ValueError):
            process(inputs, self.root, hosts, 0, 3)

    def test_allowlist_and_failure(self):
        a = process([Event(URL, "a", html=""), Event("https://other.example.org/a", "b")],
                    self.root, HOST)
        self.assertEqual((a["excluded"], a["failed"]), (1, 1))
        row = json.loads(next(self.root.rglob("records.jsonl")).read_text())
        self.assertFalse(row["html"])

    def test_freshness(self):
        ticks = iter([100, 101, 105])
        process([Event(URL, "a", "1970-01-01T00:01:30Z", "<p>new</p>")],
                self.root, HOST, clock=lambda: next(ticks))
        row = json.loads(next(self.root.rglob("records.jsonl")).read_text())
        self.assertEqual((row["source_age_s"], row["elapsed_s"]), (15, 4))

    def test_render_adapter(self):
        class Page:
            url = URL
            def locator(self, selector):
                self.first = self
                return self
            def wait_for(self, timeout):
                self.ready = True
            def content(self):
                return "<main>Ready</main>" if self.ready else ""
        self.assertEqual(Extract()(rendered(Page(), "main", "1")).text, "Ready")
