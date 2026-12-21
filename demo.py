"""Run an offline example or supply an authorized URL for a single request."""
import sys
from skycrawler import Crawler

client = Crawler()
page = (client.fetch(sys.argv[1]) if len(sys.argv) > 1 else
        client.parse("""<title>SkyCrawler 入门</title>
        <article><h1>第一篇文章</h1><p>这段正文来自本地 HTML。</p></article>
        <a href="/next">下一页</a>""", "https://example.invalid/demo"))
if not page.ok:
    sys.exit(f"{page.status or '-'} {page.error}")
print(page.title)
print(page.markdown)
print("发现的链接", page.links)
