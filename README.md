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

**SkyCrawler turns HTML into searchable documents.** Start with a local Rust extractor. Add feed updates, Kafka workers and PostgreSQL delivery when you need a shared crawl history.

| Choose a starting point | Run it | What you get |
| --- | --- | --- |
| [Live news](pipeline/NEWS.md) | Poll every minute, configurable 25-minute target | Revision history, reading feed and live index candidates |
| [One page](#try-it-in-30-seconds) | Python or Node.js | Markdown, plain text, links and HTML |
| [Recurring feeds](pipeline/README.md) | Source checkout | RSS, Atom, sitemap and Playwright adapters with revision history |
| [Distributed ingestion](pipeline/DISTRIBUTED.md) | Kafka + PostgreSQL | Host partitioning, consumer handoff, durable outcomes and Parquet |
| [Run report](pipeline/report.py) | Offline HTML | Partition counts, extraction P95, rejected messages and pending exports |

[Measured performance](pipeline/PERFORMANCE.md) · [Recovery tests](tests/distributed_check.py) · [Source map](#read-the-source)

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

## A breaking alert and its follow-up

Keep the one-line alert in the reading feed. When the full article arrives, check the headline, body length, repetition and freshness before sending it to search. Each revision ships independently.

[Fetch new stories immediately](pipeline/NEWS.md#first-editions--首发新闻) · [Run the news demo](pipeline/NEWS.md) · [Connect RSS and Atom](pipeline/news_http.py) · [Inspect deadline logic](pipeline/news.py)

## From a feed to a warehouse

Workers share a durable revision ledger. If a worker exits between database commit and Kafka acknowledgement, the next consumer can reuse the stored result.

[Kafka](pipeline/broker.py) → [Workers](pipeline/distributed.py) → [PostgreSQL](pipeline/warehouse.py) → [Parquet](pipeline/plugins.py) · [Runbook / 运行指南](pipeline/DISTRIBUTED.md)

[![SkyCrawler performance on ARM64](pipeline/results.svg)](pipeline/PERFORMANCE.md)

On this CPU budget, the second worker split the load evenly but increased P95 latency. These numbers cover embedded HTML. [Measurements and reproduction steps](pipeline/PERFORMANCE.md).

## Local pipeline


An incoming article and a scheduled refresh share the same history. Each worker owns one shard. Solid arrows show the code in this repository. Dotted arrows show where your indexer and warehouse connect.

```mermaid
flowchart LR
  A["RSS · Atom · Sitemap"] --> B["Events"]
  C["Playwright DOM"] --> B
  N["HTML · URL"] --> B
  B --> D["Host shards"]
  D --> E["Rust · fetch / parse"]
  E --> F[("SQLite")]
  F --> G["JSONL"]
  F --> H["Parquet"]
  G -.-> I["Search · RAG"]
  H -.-> J["Warehouse"]
  classDef src fill:#143450,color:#fff,stroke:#6594bd
  classDef core fill:#076960,color:#fff,stroke:#38cfbb
  classDef dest fill:#49387a,color:#fff,stroke:#b099ed
  class A,C,N src
  class B,D,E core
  class F,G,H dest
```

| Goal | Start here |
| --- | --- |
| Handle news immediately or refresh every 30 minutes | [Sources and timing](pipeline/README.md#freshness) |
| Extract a JavaScript article after it renders | [Browser adapter](pipeline/plugins.py) · [Demo](examples/render.py) |
| Spread a backfill across workers | [Sharding and recovery](pipeline/README.md#workers) |
| Connect your search index or analytics store | [Plugin directory](pipeline/README.md#plugins) |

**Run a revision replay** · The Python package supplies the engine. Clone the source for the scheduler and plugins.

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
pip install skycrawler
python -m pipeline examples/news.ndjson demo --host news.example.org
```

Three events produce two versions of one article. Run it again and all three are reused. The demo reads embedded HTML offline.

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
