<p align="center">
  <img src="skycrawler.svg" width="100%" alt="SkyCrawler — From web pages to searchable text">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/williamtianqi/skycrawler/archive/refs/heads/main.zip">Download source ZIP</a> · <a href="BUILD.md">Build from source</a> · <a href="examples/README.md">Pipeline examples</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/skycrawler/"><img alt="PyPI" src="https://img.shields.io/pypi/v/skycrawler?label=PyPI&amp;color=087f8c"></a>
  <a href="https://www.npmjs.com/package/skycrawler"><img alt="npm" src="https://img.shields.io/npm/v/skycrawler?color=cb3837"></a>
  <a href="https://github.com/williamtianqi/skycrawler/actions/workflows/test.yml"><img alt="Source tests" src="https://github.com/williamtianqi/skycrawler/actions/workflows/test.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License BSD 3-Clause" src="https://img.shields.io/badge/license-BSD--3--Clause-45658a"></a>
</p>

**SkyCrawler turns web pages into Markdown, plain text and links.** Parse saved HTML offline, fetch an article when a feed changes, or resume a long list one shard at a time. One Rust engine gives Python, Node.js, Go, Java and .NET the same document fields.

## Try it in 30 seconds

Choose one SDK. Both ship the native executable for Apple Silicon macOS and Linux x86-64 or ARM64. The example runs offline.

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

<details>
<summary><b>Use Node.js instead</b> · npm install skycrawler</summary>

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

</details>

**Output**

```text
# Field notes

First snow.
['https://example.org/day2']
```

The heading stays in Markdown. The relative link becomes an absolute URL and the fragment disappears. Parsing never requests the linked page.

## Follow one story from publication to search

| Stage | What runs | Start here |
| --- | --- | --- |
| **09:00 · First publication** | A webhook supplies a URL. Call `fetch` immediately and send the text to search. | [Event handler](examples/README.md) |
| **09:05 · Live chart updates** | Playwright waits for the article to render. Pass the DOM to `parse` for the same output fields. | [Browser example](examples/render.py) |
| **09:30 · Revised articles** | Your scheduler supplies changed URLs. Split by hostname and assign each shard to a worker. | [Window script](examples/window.py) |
| **Overnight · Backfill** | Restart interrupted workers with the same JSONL files. Export completed rows to CSV or Parquet. | [Recovery code](src/batch.rs) |

The package handles fetch, extraction, deduplication and checkpoints. The examples connect your browser, scheduler, queue and index. This lets you keep the infrastructure you already use.

## Read the source

Start with [the CLI](src/main.rs). Each command maps to a Rust function. The SDKs invoke the same executable and decode its JSON output.

| Component | Implementation |
| --- | --- |
| Rust | [fetch](src/lib.rs#L238) · [parse](src/lib.rs#L86) · [run](src/batch.rs) · [Page](src/lib.rs#L19) |
| Python | [Crawler & export](python/skycrawler/__init__.py) · [URL keys](python/skycrawler/canonical_url.py) |
| Node.js | [Crawler](node/index.cjs) · [TypeScript](node/index.d.ts) · [CLI](node/registry/cli.cjs) · [Runtime](node/registry/native.cjs) |
| Go · Java · .NET | [Go](bindings/go/skycrawler.go) · [Java](bindings/java/SkyCrawler.java) · [C#](bindings/dotnet/Crawler.cs) |
| Build and test | [Build](build.sh) · [Packaging](prepare_registry.py) · [Rust tests](tests/core.rs) · [SDK tests](tests/acceptance.py) |

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
cargo test --release --locked
```

[Python 3.10+](python/README.md) · [Node.js 18+](node/README.md) · [Go / Java / .NET / Rust](BUILD.md) · [Releases](https://github.com/williamtianqi/skycrawler/releases/latest)

<details>
<summary><b>Batch commands, recovery and output fields</b></summary>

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

</details>

Use authorized URLs. Include a minimal HTML sample with sensitive data removed when [reporting a bug](https://github.com/williamtianqi/skycrawler/issues). [BSD 3-Clause](LICENSE).
