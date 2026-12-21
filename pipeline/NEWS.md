# Live news · 实时新闻采集

[Home](../README.md) · [中文首页](../README.zh-CN.md) · [News worker](news.py) · [Feed client](news_http.py) · [Tests](../tests/test_news.py)

**Read every successful revision. Send only timely, qualified articles to the live index.** A short breaking alert can be valuable to a reader even when its text is too thin for a search document.

**快讯先给人看，达到标准的版本再进实时索引。** 例如，交通部门刚发了一句“站台变更”，读者可以立即看到。几分钟后补发的详细说明可以独立进入索引候选。

```mermaid
flowchart LR
    F["RSS / Atom / Sitemap"] --> Q["Deadline order"]
    W["Events / saved HTML"] --> Q
    Q --> H["Approved hosts"]
    H --> P["Fetch or parse"]
    P --> D[("Revision history")]
    D -->|Success| R["Reading feed"]
    D -->|All outcomes| A["Audit records"]
    R --> T{"Within target?"}
    T -->|Yes| G{"Quality rules"}
    G -->|Pass| I["Live index candidates"]
    classDef accent fill:#09675c,color:#fff,stroke:#4edaaf
    class R,I accent
```

## Try a news desk offline · 离线体验

The news command is in the source checkout. Run the commands below with Python 3.10+ on a supported platform. Use a fresh state directory for this example.

新闻命令随源码提供，安装 Python 包后在仓库根目录执行。首次试跑使用新目录。

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
pip install skycrawler
python examples/news_demo.py > stories.ndjson
python -m pipeline.news stories.ndjson live --format events --host news.example.org --every 1 --cycles 2
```

| Input · 事件 | Reading · 阅读 | Live index · 实时索引候选 |
| --- | --- | --- |
| 35-minute-old first edition · 35 分钟前的初稿 | Yes | Late · 已超时 |
| 3-minute-old update · 3 分钟前的修订 | Yes | Yes |
| Repeated update · 相同版本再次推送 | Reused · 复用 | Reused · 复用 |
| One-line alert · 一句话快讯 | Yes | Short · 短正文 |

First pass with the default settings yields **4 inputs, 3 extracted revisions, 1 duplicate, 1 live candidate**. The second pass reuses all four events. The demo generates timestamps relative to the current clock. Run it immediately after generation.

默认设置下第一轮处理 4 条事件，保存 3 个成功版本，复用 1 条重复推送，选出 1 条实时索引候选。第二轮复用全部 4 条。示例按生成时刻设置相对时间，请生成后随即执行。

## Connect an authorized publisher · 接入获授权的新闻源

Set FEED_URL to the publisher's direct HTTPS feed address. List the exact feed and article hosts. The worker checks robots.txt before retrieving the feed. Article requests follow the Rust client's access policy. A local XML path also works.

将 FEED_URL 设置为发布方提供的 HTTPS 订阅地址，分别允许订阅源和正文所在的主机。工具检查订阅源的 robots.txt，正文请求沿用 Rust 客户端的访问规则。也可以把网址替换成本地 XML 文件。

```sh
python -m pipeline.news "${FEED_URL:?Set the feed URL}" newsroom \
  --host "${FEED_HOST:?Set the feed hostname}" \
  --host "${ARTICLE_HOST:?Set the article hostname}" \
  --every 60 --target-minutes 25 --min-chars 120
```

- **Polling** — start a cycle every 60 seconds. Omit `--every` for one shot. A slow cycle delays the next. Run under a supervisor to restart on feed or transport errors. Incoming webhooks can call `run([event], state, hosts)` directly.
- **Target** — a successful revision is on time if extraction finishes between zero and 1,500 seconds after the indicated source time, inclusive. The deadline covers waiting and extraction. It excludes downstream indexing. Change the budget with `--target-minutes`.
- **Ordering** — within a snapshot, the closest eligible deadline goes first. Late and undated items follow. The worker emits each new revision immediately after processing it. A subsequent poll can still miss a story that disappeared between snapshots.
- **Time evidence** — prefer Atom updated, sitemap lastmod, RSS pubDate or Atom published. Updated times refer to the revision. Day-only values and timestamps without an offset are unknown. Future timestamps are counted separately. Missing timestamps use a first-seen revision key. Feed revisions rely on the supplied date string.
- **Storage** — dedicate one directory to each feed and policy. The SQLite key is the URL hash and revision. Failures are terminal for that pair. If a title changes without a date change, supply an event with an explicit new revision.

**轮询频率与时效目标分开设置。** 上面每 60 秒检查一次。25 分钟从来源标注的发布时间或修订时间算到提取完成，包含等待和抓取，未包含下游建索引。慢任务会推迟下一轮。只跑一轮可省略 --every，持续运行建议交由进程管理器处理源站故障后的重启。

**先处理临近截止的稿件。** 每份快照内，仍在时限内且最接近截止时间的稿件先处理。每条处理完成就写出结果。旧稿、日期不明的稿件随后处理。只有日期、没有时区或来源时间异常时，不能据此认定及时。修订时间表示本次版本时间，不能据此推断首次发布时间。

**版本和重试。** 每个来源和质量策略使用独立目录。相同网址与版本号只处理一次，失败也保留。未提供时间的条目按网址处理一次。正文变化但来源时间不变时，请通过事件提供新版本号。

## Read a completed batch · 消费结果

Read only directories containing READY.json below newsroom/shard=000. Use the checksums in the manifest before loading. Keep the URL hash and revision together. Compare publisher times before making an incoming version current.

只消费 newsroom/shard=000 下含 READY.json 的完整目录。按清单校验文件。保留网址哈希及版本号，更新当前索引前比较来源时间，避免迟到稿覆盖新稿。

| File | Use · 用途 |
| --- | --- |
| records.jsonl | Extraction outcome and raw success HTML · 抓取状态与成功页 HTML |
| reading.jsonl | All successful versions with Markdown and links · 阅读流 |
| index.jsonl | Timely versions passing title, body length and repetition checks · 实时索引候选 |
| news.json | Per-batch counts and thresholds · 分批统计与阈值 |
| READY.json | SHA-256 checksums · 文件校验清单 |

## Compare extraction fairly · 怎样做同页对照

When comparing with Firecrawl or another extractor, freeze one HTML snapshot per URL and feed identical bytes to both parsers. Record title, long-paragraph and code retention separately from navigation noise and false accepts. Report extraction latency separately from download and browser time. Reserve fresh domains for the final evaluation. Treat a reader-friendly result and an index-ready document as two different outcomes.

与 Firecrawl 等工具比较时，先固定同一批 HTML，再分别看标题、长段落、代码保留、导航噪声和误收。下载、浏览器渲染与解析分开计时。调参样本与最终验收样本分开。阅读流以保留内容为主，实时索引额外检查标题、去掉标题后的正文长度和重复段落。规则是可审计的初筛，仍需按站点抽样复核。
