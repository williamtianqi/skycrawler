# Run the distributed pipeline · 分布式运行指南

[Home](../README.md) · [中文版首页](../README.zh-CN.md) · [Queue](broker.py) · [Worker](distributed.py) · [Warehouse](warehouse.py) · [Report](report.py)

A source checkout adds Kafka scheduling and PostgreSQL delivery to the published Python SDK. Run the small local pipeline with `python -m pipeline` when one machine is enough.

公开仓库里的分布式插件复用已发布的 Python SDK。任务量较小时可以直接运行单机版 `python -m pipeline`。下面的命令从仓库根目录执行。

```mermaid
flowchart LR
  S["Feeds / events"] --> P["Producer"]
  P -->|host key| K[("Kafka")]
  K --> W1["Worker A"]
  K --> W2["Worker B"]
  W1 --> D[("PostgreSQL")]
  W2 --> D
  D --> V["sky_documents"]
  D --> B["Parquet + READY"]
  D --> R["HTML report"]
  classDef main fill:#086557,color:#fff,stroke:#4bceb1
  classDef service fill:#153456,color:#fff,stroke:#76a1cb
  class K,D service
  class W1,W2,P main
```

## 1. Install from source · 准备环境

Use Python 3.10 or newer on a supported platform. Docker Compose is optional if you already have an isolated Kafka broker and a PostgreSQL database.

需要 Python 3.10 或更高版本。已有独立 Kafka 和 PostgreSQL 环境时可跳过 Compose。测试环境使用一次性目录及独立数据库，避免指向生产服务。

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
python3 -m venv .venv
. .venv/bin/activate
pip install skycrawler -r pipeline/requirements.txt
```

### Disposable local services · 临时服务

```sh
export SKY_DEV_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(20))')
docker compose -f pipeline/compose.yaml up -d --wait
export SKY_KAFKA=127.0.0.1:19092
export SKY_PG="postgresql://sky:${SKY_DEV_PASSWORD}@127.0.0.1:15432/sky"
```

The Compose profile is for local development. For existing deployments set SKY_KAFKA to broker addresses, SKY_PG to a PostgreSQL DSN and optional SKY_KAFKA_OPTIONS to a JSON object of librdkafka options for your TLS or SASL configuration. Use secret injection. Never commit these settings. Use a dedicated database and initialize it with a role that may create tables, indexes and views.

Compose 仅供本地开发。使用已有服务时，通过环境变量注入 Kafka 地址、PostgreSQL 连接串以及可选的 SKY_KAFKA_OPTIONS，后者接收 librdkafka 的 TLS 或 SASL 配置 JSON。不要提交凭据。初始化时需要库表、视图和索引创建权限。

## 2. Run a full cycle · 跑通完整链路

```sh
export SKY_TOPIC=news_demo
export SKY_GROUP=news_workers
python -m pipeline.distributed init --partitions 4 --replicas 1
python -m pipeline.distributed submit examples/news.ndjson
python -m pipeline.distributed worker --host news.example.org --maximum 3 --idle 30
python -m pipeline.distributed status
python -m pipeline.distributed export output --limit 256
python -m pipeline.distributed report report.html
```

Open report.html in a browser. A new stream yields three messages, two successful revisions, one duplicate and zero pending documents after export. The report shows committed revisions per partition, the P95 extraction time, rejected messages and export backlog. It contains no article bodies, URLs or connection strings. The stream name and error labels are visible. Choose a new report filename for each snapshot.

用浏览器打开 report.html，右上角切换中英文。新建的流应收到 3 条消息，保存 2 个成功版本，复用 1 条重复记录，导出后待交付数为 0。报告按分区展示已提交版本、提取耗时 P95、拒收数和待导出数。报告仅包含汇总、流名称和错误分类。每次生成请换新文件名。

## 3. Continuous work · 持续调度

```sh
python -m pipeline.distributed submit feed.xml --format feed --every 1800
# Run on each worker with the same topic, group, database and approved hosts.
python -m pipeline.distributed worker --host news.example.org --host blog.example.org
```

A feed collector updates the local XML snapshot atomically. Polling republishes entries. The database skips previously committed URL revisions before fetching. A webhook can use the same [producer API](broker.py) with Event objects. Inline HTML must fit the 900,000-byte message envelope. Prefer URL events for large pages.

上游原子替换本地 XML 快照。轮询会重新投递快照中的条目，工作进程在发出请求前查重。推送场景可以直接调用 [enqueue](broker.py) 投递 Event。内嵌 HTML 更适合小页面，消息总大小上限为 900,000 字节。

Kafka routes by hostname and redistributes partitions among members of a consumer group. Each process handles one message at a time. Keep the partition count stable and the same allowlist on all workers. A single hot hostname stays on one partition. The local demo uses one broker. Choose a replication factor and minimum in-sync replicas appropriate for the real cluster. Have a service manager restart a worker that exits on infrastructure errors.

Kafka 以主机名为消息键，在消费组内分配分区。每个进程依次处理消息，增加进程可接管空闲分区。同一热门主机仍由一个分区处理。运行中保持分区数和允许的主机一致。单副本仅适合临时环境。实际部署按集群配置副本和最小同步副本数，进程异常退出后由外部进程管理器拉起。

## 4. What gets committed · 写入与确认

```mermaid
sequenceDiagram
  participant K as Kafka
  participant W as Worker
  participant D as PostgreSQL
  participant F as Filesystem
  K->>W: Deliver event
  W->>D: Lock stream + URL + revision
  alt First occurrence
    W->>W: Fetch or parse
    W->>D: Store outcome
  else Previously committed
    D-->>W: Reuse outcome
  end
  D-->>W: Commit
  W->>K: Confirm contiguous offsets
  D->>D: Freeze successful export rows
  D->>F: Stage Parquet and SHA-256 manifest
  F->>F: Rename completed directory
  F-->>D: Mark batch delivered
```

- **Delivery** — Kafka is at-least-once. The PostgreSQL transaction commits first. Offsets are confirmed every 32 handled messages by default, on idle, or after roughly one second of work. Rebalance drops unconfirmed offsets. A crash before SQL commit can repeat the fetch. A crash after commit reuses the shared ledger.
- **Identity** — one topic per independent dataset. Never recycle a topic name for a different source in the same database. A URL and revision identify one terminal outcome per topic. Reissued failure retries need an explicit new revision. The per-task transaction holds one database connection during extraction.
- **Warehouse** — query sky_documents for successful revisions and sky_results for all outcomes. sky_rejected keeps reason, Kafka coordinates and payload hash. It stores no raw rejected message. Use an isolated database with a trusted search path. PostgreSQL retains decoded HTML in successful results. Plan retention and backups accordingly.
- **Export** — invoke export on a schedule after ingestion. A session lock serializes exporters per stream. Each UTC partition holds successful documents plus READY.json under stream, date, hour and batch UUID. Use the same durable filesystem and path to resume. An interrupted batch keeps its membership. An exporter can verify an already renamed directory before marking it delivered. Object-store upload and index synchronization belong to downstream consumers.

**确认顺序**　先提交 PostgreSQL，后确认 Kafka。数据库不可用时进程退出，未确认消息留给接手者。入库前崩溃可能重发请求，入库后重投会复用结果。同一主题中网址和版本号共同决定唯一性，已记录的失败如需重试请使用显式新版本。

**数据去向**　sky_documents 提供成功版本，sky_results 保留全部终态，sky_rejected 只保留拒收原因、位置和消息哈希。按需安排导出命令，成功文档按 UTC 分区生成 Parquet 和校验清单。中断后复用原目录恢复。对象存储同步和搜索索引由下游接入。历史结果含成功页面的 HTML，请单独管理权限与保留周期。

```sql
SELECT stream, partition_id, ok, count(*)
FROM sky_results GROUP BY stream, partition_id, ok;
SELECT stream, revision, title FROM sky_documents ORDER BY received_at DESC LIMIT 10;
```

## 5. Verify and clean up · 验证与清理

Use only a disposable environment. The tests create independent topics and rows. The final command removes the local Compose project's test volumes. Run it only when the sandbox data can be discarded.

仅在专用临时环境执行。测试会创建独立主题和记录。最后一条命令会移除该 Compose 测试项目的数据卷，请在无需保留测试数据时使用。

```sh
PYTHONPATH=. python tests/distributed_check.py
PYTHONPATH=. python tests/benchmark_stream.py --rows 600
docker compose -f pipeline/compose.yaml down -v
```
