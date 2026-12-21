import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock

from pipeline.news import freshness, run
from pipeline.news_http import download
from pipeline.sources import Event, feed
from pipeline.plugins import Extract

HOST = "news.example.org"
URL = "https://" + HOST + "/"
HTML = "<article><h1>City news</h1><p>" + "New line opened. " * 10 + "</p></article>"
DATE = "1970-01-01T00:00:00Z"


class NewsTest(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(freshness(DATE, 1500, 1500), "on_time")
        self.assertEqual(freshness(DATE, 1500.1, 1500), "late")
        self.assertEqual(freshness(DATE, -1, 1500), "future")
        for value in ("", "unknown", "2020-01-01", "2020-01-01T00:00:00"):
            self.assertEqual(freshness(value, 0, 1500), "unknown")

    def test_reading_and_index(self):
        with TemporaryDirectory() as tmp:
            items = [
                Event(URL, "a", DATE, HTML),
                Event(URL, "a", DATE, HTML),
                Event(URL, "b", DATE, "<h1>Alert</h1><p>Short.</p>"),
                Event(URL, "c", "invalid", HTML),
                Event(URL, "d", DATE, "<title>Access Denied</title><p>blocked</p>"),
                Event(URL, "e", "1970-01-01T00:30:00Z", HTML),
            ]
            stats = run(items, tmp, [HOST], clock=lambda: 1500)
            self.assertEqual(stats["published"], dict(accepted=3, on_time=2, index_ready=1,
                short_body=1, unknown=1, failed=1, future=1))
            self.assertEqual(stats["input"]["reused"], 1)
            self.assertEqual(sum(len(p.read_text().splitlines()) for p in
                                 Path(tmp).rglob("reading.jsonl")), 4)
            self.assertEqual(sum(len(p.read_text().splitlines()) for p in
                                 Path(tmp).rglob("index.jsonl")), 1)
            self.assertEqual(run(items, tmp, [HOST])["input"]["reused"], 6)

    def test_deadline_order_and_early_delivery(self):
        with TemporaryDirectory() as tmp:
            items = [Event(URL, "late", DATE, HTML),
                     Event(URL, "new", "1970-01-01T00:29:00Z", HTML),
                     Event(URL, "urgent", "1970-01-01T00:06:00Z", HTML)]
            seen = []
            def extract(event):
                self.assertEqual(len(list(Path(tmp).rglob("READY.json"))), len(seen))
                seen.append(event.revision)
                return Extract()(event)
            result = run(items, tmp, [HOST], clock=lambda: 1800, extract=extract)
            self.assertEqual(seen, ["urgent", "new", "late"])
            self.assertEqual(result["published"]["index_ready"], 2)
            self.assertEqual(result["published"]["late"], 1)

    def test_feed_rules(self):
        for url in [URL, "https://127.0.0.1/rss", "http://news.example.org/rss"]:
            with self.assertRaises(ValueError):
                download(url, ["127.0.0.1"])
        with patch("pipeline.news_http.socket.getaddrinfo", return_value=[
                (2, 1, 6, "", ("8.8.8.8",443))]), \
             patch("pipeline.news_http.HTTPSConnection.request"), \
             patch("pipeline.news_http.HTTPSConnection.getresponse") as get, \
             patch("pipeline.news_http.time.sleep"):
            def response(status, data):
                r = MagicMock(status=status)
                r.read.return_value = data
                return r
            get.side_effect = [response(200, b"User-agent: *\nDisallow: /")]
            with self.assertRaises(PermissionError):
                download(URL, [HOST])
            get.side_effect = [response(404, b""), response(200,
                b"<rss><channel><item><link>https://news.example.org/</link>"
                b"<pubDate>Thu, 01 Jan 1970 00:00:00 GMT</pubDate></item></channel></rss>")]
            entry, = feed(io.BytesIO(download(URL, [HOST])))
            self.assertEqual(entry.url, URL)
            self.assertEqual(freshness(entry.updated, 60, 1500), "on_time")
