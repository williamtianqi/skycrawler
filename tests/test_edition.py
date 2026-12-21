import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipeline.edition import assess, discoveries, publication
from pipeline.news import run
from pipeline.sources import Event

URL = 'https://press.example.org/story/123'
DATE = '2026-12-21T08:00:00Z'
HTML = ('<title>City news</title><article><meta itemprop="datePublished" '
        'content="2026-12-21T13:30:00&#x2B;05:30"><p>' + 'The railway reopened. ' * 10
        + '</p></article>')


class Editions(unittest.TestCase):
    def test_times(self):
        stamp = publication(URL, HTML)['published']
        self.assertEqual(stamp, 1797840000)
        for body in ('<time itemprop="datePublished" datetime="2026-12-21T05:00:00-03:00">',
                     '<span class="timestamp">December 21, 2026 3:00 AM EST</span>',
                     '<meta content="' + DATE + '" property="article:published_time">'):
            self.assertEqual(publication(URL, body)['published'], stamp)
        for value in ('2026-12-21', '2026-12-21T16:00:00', 'bad'):
            self.assertIsNone(publication(URL, '{"datePublished":"' + value + '"}')['published'])
        local = '<div class="infos"><div class=" item">2026年12月21日 16:00</div>'
        self.assertEqual(publication(URL, local, 'Asia/Shanghai')['published'], stamp)
        self.assertEqual(publication(URL, HTML + '{"datePublished":"2026-12-20T08:00Z"}')['evidence'],
                         'conflict')
        self.assertIsNone(publication(URL, '<article>{"dateModified":"' + DATE + '"}')['published'])

    def test_route(self):
        for path in ('/', '/advisor/report/2024', '/report/top-financial-advisors/list',
                     '/registration', '/user/logout?x=1', '/tag/business', '/stocks/a'):
            self.assertIsNone(publication('https://press.example.org' + path, HTML)['published'])
        self.assertEqual(assess(dict(url=URL, html='<p>index</p>', title='title',
                                    text='Some text. ' * 30, ok=True))['quality'], 'filtered')

    def test_stream(self):
        xml = ('<urlset xmlns:n="urn:news"><url><loc>' + URL + '</loc><lastmod>2026-12-21T08:03Z'
               '</lastmod><n:news><n:publication_date>' + DATE + '</n:publication_date></n:news>'
               '</url><url><loc>https://press.example.org/b</loc><lastmod>' + DATE + '</lastmod>'
               '</url></urlset>')
        items = discoveries(io.BytesIO(xml.encode()), clock=lambda: 1797840001)
        with TemporaryDirectory() as tmp:
            def stream():
                for item in items:
                    self.assertEqual(item.updated, DATE)
                    yield Event(item.url, item.revision, item.updated, HTML)
                    self.assertTrue(list(Path(tmp).rglob("READY.json")))
                    yield Event(item.url, item.revision, item.updated, HTML)
            stats = run(stream(), tmp, ['press.example.org'], first_edition=True,
                        clock=lambda: 1797841500)
            self.assertEqual(stats['input']['reused'], 1)
            record = json.loads(next(Path(tmp).rglob('index.jsonl')).read_text())
            self.assertEqual(record['published'], 1797840000)
