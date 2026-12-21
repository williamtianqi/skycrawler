# Performance and recovery · 性能与恢复

[How to reproduce](DISTRIBUTED.md) · [Benchmark](../tests/benchmark_stream.py) · [Raw runs](../tests/benchmark-results.txt) · [Crash tests](../tests/distributed_check.py)

## What we measured · 实测口径

Three trials per configuration on an isolated Linux ARM64 pod. Each trial sent **600 embedded HTML events** with distinct URLs across 32 hostnames and eight Kafka partitions. Each document was 1,065 UTF-8 bytes. The worker container shared 0.4 CPU and 800 MiB between the producer, consumers, benchmark driver and child processes. A single Kafka 3.9.1 broker and PostgreSQL 16 ran alongside it with separate 0.4 and 0.2 CPU limits. Python 3.12, SkyCrawler 0.1.1, confluent-kafka 2.16.2, psycopg 3.3.10 and PyArrow 26.0.1.

在 Linux ARM64 隔离容器中，每组跑 3 轮，每轮 600 个唯一网址，32 个主机名、8 个 Kafka 分区。每条消息内含 1,065 字节 HTML。生产者、消费者、测试脚本和子进程共用 0.4 核、800 MiB。Kafka 和 PostgreSQL 各自限制 0.4 核与 0.2 核。以下为各项指标分别取中位数。

| Metric · 指标 | 1 worker | 2 workers |
| --- | ---: | ---: |
| Committed revisions/s · 每秒入库版本 | 166.8 | 159.7 |
| Seconds to 600 commits · 600 条入库耗时 | 3.598 | 3.758 |
| Handler P50 · 处理耗时中位数 | 2.63 ms | 2.64 ms |
| Handler P95 · 处理耗时 P95 | 24.46 ms | 75.39 ms |
| App container CPU · 应用容器 CPU 秒 | 1.31 | 1.31 |
| Sampled container memory · 采样内存峰值 | 520.6 MiB | 558.9 MiB |
| Additional Parquet export · 另计导出耗时 | 0.496 s | 0.638 s |
| Rows per process · 各进程分配 | 600 | 300 + 300 |

- **Offline Python SDK** measured 360.4, 337.9 and 375.6 parses/s including subprocess startup and JSON decoding. It excludes Kafka, SQL and Parquet.
- **Durable rate** starts before producer setup, after group assignment, and stops when all rows are visible in PostgreSQL. Completion was polled every 50 ms. It excludes final offset confirmation, group shutdown and Parquet export. Each export was read back for row counts.
- **Handler latency** includes the database transaction, extraction and commit. It excludes time waiting in Kafka. The report UI separately shows extraction-only P95.
- **Memory** is the largest sampled application cgroup usage in each run, including file cache and resident tooling. It is not worker RSS. Broker and database memory are excluded.
- **Scope** is a short, warm, single-node benchmark. No public page downloads, JS execution, multi-node network hops or replication were timed. Use representative pages and hardware before planning capacity.

**怎样选并发**　这台限额机器上，单进程吞吐更高，处理延迟更低。双进程能均分分区，但没有增加可用 CPU。优先用单进程跑基线，再增加独立算力和分区。样本仅包含离线 HTML，无法推算真实网站下载速度、JS 渲染速度或生产集群容量。

**各环节分开看**　Python 离线解析含子进程启动和 JSON 解码。入库计时在分区分配完成后开始，包含生产者初始化、消息传递、解析和数据库提交，间隔 50 毫秒查询一次。最终位点确认和 Parquet 导出另计。处理 P95 包含数据库事务，报告界面里的 P95 仅计算提取阶段。内存是应用容器采样值，包含缓存。

## Failure tests · 故障验证

| Injected condition | Observed outcome |
| --- | --- |
| Process exited after SQL commit and before Kafka acknowledgement | Next consumer reused the outcome without extracting it again |
| Malformed payload and unapproved host | Two rejection records with hashes and no payload |
| Empty article and revised article | One failed and one successful revision |
| Parquet writer interrupted | No READY marker, subsequent export recovered both successful documents |
| Rename succeeded before export status was saved | Retry verified the original directory and produced no second partition |

进程在提交后退出，接手进程没有重复提取。空正文与无效消息分开记账。导出写入失败时没有发布完成标记，恢复后只有一个有效分区。
