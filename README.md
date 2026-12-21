# SkyCrawler

**English** · [简体中文](README.zh-CN.md) · [PyPI](https://pypi.org/project/skycrawler/) · [npm](https://www.npmjs.com/package/skycrawler) · [Download binaries](https://github.com/williamtianqi/skycrawler/releases/tag/v0.1.0)

**From a breaking story to a searchable archive.** Use one Rust engine for event-driven article capture, JavaScript-rendered pages and resumable URL batches. Get text, Markdown, HTML and links in the same format across Python, Node.js, Go, Java and .NET.

[Explore the pipeline](examples/README.md) · [Playwright demo](examples/render.py) · [Split a batch by host](examples/window.py)

| Workload | How to connect it |
| --- | --- |
| News and price updates | Send urgent events to `fetch`. For a 30-minute refresh, schedule a list of new or edited URLs and give each window a separate checkpoint. |
| JavaScript applications | Let Playwright wait for the content, then pass the rendered DOM to `parse`. Static pages can use the HTTP client directly. |
| Large backfills | Split the list by hostname, dispatch one shard per worker and resume interrupted shards independently. |
| Search and RAG | Reprocess saved HTML offline, keep history by window and update documents by URL hash. Export JSONL, CSV or Parquet. |

## Try it offline

Choose one package. Both include the executable. Prebuilt packages support **macOS 11+ on Apple Silicon** and **Linux x86-64 or ARM64**.

### Python 3.10+

```sh
pip install skycrawler
```

```python
from skycrawler import Crawler

html = '<article><h1>Field notes</h1><p>First snow.</p></article><a href="/day2#map">Next</a>'
page = Crawler().parse(html, "https://example.org/day1")
print(page.markdown)
print(page.links)
```

### Node.js 18+ and TypeScript

```sh
npm install skycrawler
```

```js
const { Crawler } = require("skycrawler");
const html = '<article><h1>Field notes</h1><p>First snow.</p></article><a href="/day2#map">Next</a>';
new Crawler().parse(html, "https://example.org/day1").then(page => {
  console.log(page.markdown);
  console.log(page.links);
});
```

Both examples produce the following content. The URL supplies a base for relative links. Parsing sends no requests.

```text
# Field notes

First snow.
['https://example.org/day2']
```

## What you get

| When you need to… | How SkyCrawler helps |
| --- | --- |
| Reprocess a saved page | Pass HTML directly to `parse`. It prefers an article, then the main region, then the body. Headings and paragraphs become readable Markdown. |
| Stay within an approved list | `fetch` checks robots.txt. Extracted links are returned as data. Neither links nor redirects trigger another page fetch. |
| Reconcile a batch | Each input keeps its index and SHA-256 URL key. Duplicate rows remain visible without a second fetch. Failed rows retain the reason without the response body. |
| Continue tomorrow | Run the same command with the same files. The JSONL output doubles as a checkpoint. Append new URLs at the end. |
| Share data across tools | Parse with Node.js, inspect JSONL from the CLI and export it with Python. No second download is needed. |

## From one page to a batch

Use only URLs you have permission to fetch. Set `AUTHORIZED_URL` to one of them. For an npm installation use `npx --no-install skycrawler` in place of `skycrawler`.

```sh
printf '<main>Offline</main>' | skycrawler parse https://example.org/
skycrawler fetch "${AUTHORIZED_URL:?Set an authorized URL first}"
skycrawler run urls.txt pages.jsonl 4
```

Create `urls.txt` as UTF-8, one absolute HTTP(S) URL per line. The last argument sets concurrency from 1 to 16 (default 4). Requests to the same hostname run serially within one batch. For many URLs, `run` avoids launching a separate CLI process from your application for every row.

```python
from skycrawler import Crawler, export

stats = Crawler(concurrency=4).run("urls.txt", "pages.jsonl")
print(stats)
export("pages.jsonl", "pages.csv")
# Optional, after installing pyarrow
# export("pages.jsonl", "pages.parquet")
```

```js
const { Crawler } = require("skycrawler");
new Crawler({ concurrency: 4 }).run("urls.txt", "pages.jsonl").then(console.log);
```

**Example** — if two of three lines contain the same URL and the other URL returns 403, a successful first URL yields this summary.

```json
{"inputs":3,"unique":2,"duplicates":1,"succeeded":1,"failed":1,"resumed":0}
```

Rerunning the unchanged list gives `resumed=3` and makes no new requests. The success and failure counts include reused rows. Retry selected failures with a separate input and a fresh output file. Changes to the completed prefix stop the run. A crash can replay work that was still in flight. Keep one output per job and protect files containing HTML or sensitive URLs. CSV and Parquet exports require a new destination.

## Read results correctly

| Field | Meaning |
| --- | --- |
| `ok`, `error`, `status` | Check `ok` before consuming text. It signals nonempty extracted text. Check quality separately. Offline parsing has a null status. |
| `url`, `url_sha256` | In batches the key hashes the trimmed input URL. Query order matters. Python offers explicit `canonicalize_url` and `canonical_url_hash` helpers. |
| `title`, `text`, `markdown`, `html` | Title, readable text, simplified Markdown and decoded source HTML. Table layout and styling can be lost. |
| `links` | Up to 2,000 distinct HTTP(S) links with fragments removed. Links can point off-site. |
| `index`, `duplicate` | Batch-only, zero-based position and repeat flag. Count duplicates separately from failures. |

For one URL use `Crawler().fetch(url)` in Python or `await new Crawler().fetch(url)` in JavaScript. A fetch failure can return valid JSON with `ok=false`. Handle process errors separately, including invalid arguments and checkpoint conflicts.

## Build and contribute

[Source build, SDKs and tests](BUILD.md) · [Rust engine](src/lib.rs) · [Batch recovery](src/batch.rs) · [Python](python/skycrawler) · [Node.js](node) · [Go, Java and .NET](bindings)

Run `cargo test --locked` before submitting changes. For extraction issues, share a minimal sanitized HTML sample, expected text, version and platform. Keep private URLs, cookies and tokens out of issues.

Source is available under the [BSD 3-Clause License](LICENSE). Dependencies retain their own licenses. The original v0.1.0 release predates this source publication. Use the main branch for source and the release assets for prebuilt downloads.
