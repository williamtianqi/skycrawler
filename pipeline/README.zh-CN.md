# 从一条快讯到一批可入库的文档

[Live news · 实时新闻与 25 分钟时效目标](NEWS.md)

[English](README.md) · [首页](../README.zh-CN.md) · [测试](../tests/test_pipeline.py)

在源码仓库根目录运行，使用 Python 3.10 及以上版本并安装 SkyCrawler。

## 系统架构

首发推送和定时更新共用版本记录。每个工作进程独立处理一个分片。实线表示仓库已有的处理流程，虚线标出搜索和数仓的外部接入点。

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

3 条事件包含一次重复推送和一次修订，最终保存 2 个版本。再跑一遍会复用全部 3 条记录。示例使用内嵌 HTML，全程离线。

<a id="freshness"></a>

## 时效性与版本识别

应用收到推送即可触发一次执行。定时模式读取本地快照，由采集端先写临时文件，再原子替换。RSS 读取 pubDate，Atom 读取 updated 或 published，Sitemap 的 urlset 读取 lastmod。没有日期的条目按网址处理一次。修订时间不可靠时，改用事件里的显式版本号。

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

第一条命令连续执行两轮，从空目录启动会得到下表结果。第二条命令持续读取你提供的 feed.xml，每 1800 秒启动一轮。同一进程内串行调度，上一轮超时会推迟下一轮。

| 轮次 | 分配事件 | 新成功版本 | 已复用 | 失败 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3 | 2 | 1 | 0 |
| 2 | 3 | 0 | 3 | 0 |

每行一个 JSON 对象，必填完整网址 url 和稳定字符串 revision，可选更新时间 updated 和页面 html。未提供 HTML 时仅抓取明确允许的主机，多个主机可重复指定 --host。去重键由网址 SHA-256 和独立的 revision 组成，成功和失败均记为该版本已处理。

`source_age_s` 从来源更新时间算到提取完成，包含发现和排队时间，来源时间缺失时为空。`elapsed_s` 是本次抓取或解析耗时。搜索可查时间由下游索引端单独记录。晚到的历史版本也会保存，更新当前索引时应按来源时间或发布序号判断新旧。

<a id="workers"></a>

## 分片与恢复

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

所有进程读取同一份冻结输入和主机名单。主机名通过哈希分配给固定分片。每个进程扫描快照，只打开自己分片的 SQLite。跨机器运行时使用各自的持久本地磁盘，替换机器时恢复原分片目录。每个分片同时只允许一个写入者，已有状态目录不能更改分片总数。

记录提交前崩溃可能重发请求。提交后如导出中断，下一次运行从 SQLite 重建输出。消费端只读取含 READY.json 的已完成批次，清单提供各文件的 SHA-256 校验值。超大规模纯网址清单可用[预分片脚本](../examples/window.py)先拆再发，避免每台机器遍历全量输入。

<a id="plugins"></a>

## 插件目录与接入

| 插件 | 输入 → 输出 | 实现 |
| --- | --- | --- |
| 消息事件 | NDJSON → Event | [events](sources.py) |
| RSS、Atom、Sitemap | 本地 XML → Event | [feed](sources.py) |
| 浏览器 | 已打开的 Playwright 页面 → HTML 事件 | [rendered](plugins.py) |
| HTTP 和离线提取 | Event → Page | [Extract](plugins.py) |
| JSONL | 全部新结果 → records.jsonl | [jsonl](plugins.py) |
| Parquet | 成功文档 → documents.parquet | [parquet](plugins.py) |

将应用已打开的 Playwright 页面交给适配器。等待指定元素出现后，DOM 进入同一条处理链路。[独立 JS 渲染示例](../examples/render.py)。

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

新增输出插件只需提供接收临时目录和记录迭代器的函数，文件写入该目录。下游可以将完成的分区上传到自己的对象存储。首次运行前选定插件，已交付批次保持不变。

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
