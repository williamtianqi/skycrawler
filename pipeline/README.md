# From a feed update to a document batch

[Live news · 实时新闻与 25 分钟时效目标](NEWS.md)

[简体中文](README.zh-CN.md) · [Home](../README.md) · [Tests](../tests/test_pipeline.py)

Run from the source checkout with Python 3.10+ and SkyCrawler installed.

## Architecture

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


```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
pip install skycrawler
python -m pipeline examples/news.ndjson demo --host news.example.org
```

Three events produce two versions of one article. Run it again and all three are reused. The demo reads embedded HTML offline.

<a id="freshness"></a>

## Freshness and revisions

Trigger a run when an event arrives, or poll a local snapshot that your feed collector replaces atomically. RSS uses pubDate, Atom uses updated or published, and sitemap URL entries use lastmod. Undated entries run once per URL. Supply an explicit revision for edits without a timestamp change.

```mermaid
sequenceDiagram
  participant Source
  participant Worker
  participant Ledger
  participant Output
  Source->>Worker: 09:00 /live · revision 1
  Worker->>Ledger: Save first edition
  Source->>Worker: 09:05 /live · revision 1
  Ledger-->>Worker: Already processed
  Source->>Worker: 09:30 /live · revision 2
  Worker->>Ledger: Save revision
  Ledger->>Output: Two documents + checksums
```

```sh
python -m pipeline examples/news.ndjson replay --host news.example.org --every 1 --cycles 2
python -m pipeline feed.xml feed-state --format feed --host news.example.org --every 1800
```

The first command runs twice. The second watches your feed file until stopped. A slow cycle delays the next one.

| Cycle | Assigned | New successes | Reused | Failed |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3 | 2 | 1 | 0 |
| 2 | 3 | 0 | 3 | 0 |

Each line carries a URL, a stable revision string and optional updated time and HTML. Without HTML, the worker fetches only approved hosts. Repeat --host for each exact hostname. The deduplication key pairs the URL hash with the revision. Both successes and failures are terminal for this pair.

`source_age_s` measures time from the source timestamp to extraction completion, or null if unknown. `elapsed_s` measures extraction time. Measure search availability in your indexer. Older unseen revisions still enter history. Use source time or publisher sequence to choose the current document.

<a id="workers"></a>

## Sharding and recovery

```mermaid
flowchart TD
  A[Snapshot] --> B{Host allowed?}
  B -->|No| X[Exclude]
  B -->|Yes| C[Route by hostname]
  C --> D{URL + revision stored?}
  D -->|Yes| R[Reuse outcome]
  D -->|No| E{HTML available?}
  E -->|Yes| P[Parse]
  E -->|No| F[Fetch]
  F --> S[Commit to SQLite]
  P --> S
  S --> M{More events?}
  X --> M
  R --> M
  M -->|Yes| B
  M -->|No| T[Export pending batches]
  T --> U{All sinks finished?}
  U -->|Yes| V[Publish directory with READY.json]
  U -->|No| W[Next run retries export]
  W -.-> T
```

```sh
python -m pipeline articles.ndjson state --host a.example.org --host b.example.org --shards 2 --index 0
python -m pipeline articles.ndjson state --host a.example.org --host b.example.org --shards 2 --index 1
```

Give every worker the same frozen input and host list. A hash of the normalized hostname selects the worker. Each scans the snapshot and opens only its own SQLite ledger. Use durable local disks on separate machines. Restore the same shard directory when replacing a worker. Keep one writer per shard and a stable shard count.

A crash before commit can repeat a request. Once committed, interrupted exports can recover from SQLite. Read only completed batch directories containing READY.json with SHA-256 checksums. For very large URL lists, [split once](../examples/window.py) before distribution to avoid every worker scanning every row.

<a id="plugins"></a>

## Plugins

| Extension | Input → output | Implementation |
| --- | --- | --- |
| Webhook snapshots | NDJSON → Event | [events](sources.py) |
| RSS, Atom, Sitemap | Local XML → Event | [feed](sources.py) |
| Browser | Open Playwright page → HTML event | [rendered](plugins.py) |
| HTTP and offline parsing | Event → Page | [Extract](plugins.py) |
| JSONL | All new outcomes → records.jsonl | [jsonl](plugins.py) |
| Parquet | Successful documents → documents.parquet | [parquet](plugins.py) |

Pass an already open Playwright page. The adapter waits for the selector and passes the DOM through the pipeline. [Standalone JS demo](../examples/render.py).

```python
from pipeline.plugins import rendered
from pipeline.worker import process

def on_rendered(page, revision):
    event = rendered(page, "article p", revision)
    return process([event], "browser-state", ["news.example.org"])
```

```sh
pip install pyarrow
python -m pipeline examples/news.ndjson analytics --host news.example.org --parquet
```

Add a sink with a function accepting a staging directory and a record iterator. Write only inside that directory. Consumers can upload completed partitions to their own object store. Choose sinks before starting a state directory. Delivered batches stay immutable.

```python
from pathlib import Path
from pipeline.sources import events
from pipeline.plugins import jsonl
from pipeline.worker import process

def titles(folder, rows):
    with (folder / "titles.txt").open("w", encoding="utf-8") as out:
        for row in rows:
            if row["ok"]:
                print(row["title"], file=out)

process(events(Path("examples/news.ndjson")), "title-state",
        ["news.example.org"], sinks=(jsonl, titles))
```
