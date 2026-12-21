<p align="center">
  <img src="skycrawler.svg" width="100%" alt="SkyCrawler — 从网页到可检索的正文">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/williamtianqi/skycrawler/archive/refs/heads/main.zip">下载完整源码 ZIP</a> · <a href="BUILD.md">从源码构建</a> · <a href="examples/README.md">全链路实战</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/skycrawler/"><img alt="PyPI" src="https://img.shields.io/pypi/v/skycrawler?label=PyPI&amp;color=087f8c"></a>
  <a href="https://www.npmjs.com/package/skycrawler"><img alt="npm" src="https://img.shields.io/npm/v/skycrawler?color=cb3837"></a>
  <a href="https://github.com/williamtianqi/skycrawler/actions/workflows/test.yml"><img alt="Source tests" src="https://github.com/williamtianqi/skycrawler/actions/workflows/test.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License BSD 3-Clause" src="https://img.shields.io/badge/license-BSD--3--Clause-45658a"></a>
</p>

**SkyCrawler 把 HTML 变成可检索的文档。** 单页提取直接用 Rust 核心，持续更新可接入订阅源，多机任务通过 Kafka 分配，用 PostgreSQL 共享抓取历史。

| 选择你的任务 | 运行方式 | 得到什么 |
| --- | --- | --- |
| [实时新闻](pipeline/NEWS.md) | 每分钟轮询，25 分钟可调目标 | 首发与修订去重、快讯阅读流、实时索引候选 |
| [提取单页](#30-秒看到结果) | Python 或 Node.js | Markdown、纯文本、链接和 HTML |
| [定时增量](pipeline/README.zh-CN.md) | 仓库源码 | RSS、Atom、Sitemap、Playwright 适配与历史版本 |
| [分布式采集](pipeline/DISTRIBUTED.md) | Kafka + PostgreSQL | 主机分区、消费组接管、事务写入、Parquet 分区 |
| [查看运行报告](pipeline/report.py) | 离线 HTML | 分区统计、提取 P95、拒收消息和待导出文档 |

[性能实测](pipeline/PERFORMANCE.md) · [恢复测试](tests/distributed_check.py) · [源码导航](#从哪里开始读源码)

## 30 秒看到结果

选一种语言即可。安装包内置可执行文件，支持 Apple Silicon Mac、Linux x86-64 和 ARM64。下面的例子可以离线运行。

```sh
pip install skycrawler
```

```python
from skycrawler import Crawler

html = '<article><h1>山间笔记</h1><p>下了第一场雪。</p></article><a href="/day2#map">下一篇</a>'
page = Crawler().parse(html, "https://example.org/day1")
print(page.markdown)
print(page.links)
```

<details>
<summary><b>使用 Node.js</b> · npm install skycrawler</summary>

```sh
npm install skycrawler
```

```js
const { Crawler } = require("skycrawler");
const html = '<article><h1>山间笔记</h1><p>下了第一场雪。</p></article><a href="/day2#map">下一篇</a>';
new Crawler().parse(html, "https://example.org/day1").then(page => {
  console.log(page.markdown);
  console.log(page.links);
});
```

</details>

**运行结果**

```text
# 山间笔记

下了第一场雪。
['https://example.org/day2']
```

标题层级保留在 Markdown 中，相对链接补全为绝对地址，页内锚点自动去掉。解析过程中不会请求下一页。

## 一条快讯，两种交付

首发只有一句话时，先让读者看到。修订稿补全细节后，检查标题、正文长度、重复度和时效，再交给搜索。每篇稿件完成后单独交付，迟到的旧稿留在历史记录里。

[发现即抓与首发核验](pipeline/NEWS.md#first-editions--首发新闻) · [试跑新闻更新](pipeline/NEWS.md) · [接入 RSS 和 Atom](pipeline/news_http.py) · [查看时效判断代码](pipeline/news.py)

## 从订阅源到数仓

多个进程共享持久化的版本记录。如果进程在数据库提交后、确认 Kafka 消息前退出，接手者可直接复用已保存的结果。

[Kafka](pipeline/broker.py) → [Workers](pipeline/distributed.py) → [PostgreSQL](pipeline/warehouse.py) → [Parquet](pipeline/plugins.py) · [Runbook / 运行指南](pipeline/DISTRIBUTED.md)

[![SkyCrawler performance on ARM64](pipeline/results.svg)](pipeline/PERFORMANCE.md)

本次两进程均分了任务，但共用同一份 CPU 配额，P95 延迟反而升高。测试输入是内嵌 HTML。[指标口径与复现方法](pipeline/PERFORMANCE.md)。

## 单机处理架构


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

| 目标 | 代码与实战 |
| --- | --- |
| 首发立即处理，修订内容每 30 分钟更新 | [来源与调度](pipeline/README.zh-CN.md#freshness) |
| 等待 JS 渲染完成再提取正文 | [浏览器适配器](pipeline/plugins.py) · [演示](examples/render.py) |
| 多台机器独立回填历史数据 | [分片与恢复流程](pipeline/README.zh-CN.md#workers) |
| 对接数仓、搜索和知识库 | [插件目录](pipeline/README.zh-CN.md#plugins) |

**试跑一次增量更新**　Python 安装包提供核心引擎，定时调度和插件随仓库源码提供。

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
pip install skycrawler
python -m pipeline examples/news.ndjson demo --host news.example.org
```

3 条事件包含一次重复推送和一次修订，最终保存 2 个版本。再跑一遍会复用全部 3 条记录。示例使用内嵌 HTML，全程离线。

## 从哪里开始读源码

从[命令行入口](src/main.rs)开始，每个命令都能找到对应的 Rust 函数。各语言 SDK 调用同一份可执行文件，再读取 JSON 结果。

| 模块 | 实现位置 |
| --- | --- |
| Rust | [fetch](src/lib.rs#L238) · [parse](src/lib.rs#L86) · [run](src/batch.rs) · [Page](src/lib.rs#L19) |
| Python | [Crawler & export](python/skycrawler/__init__.py) · [URL keys](python/skycrawler/canonical_url.py) |
| Node.js | [Crawler](node/index.cjs) · [TypeScript](node/index.d.ts) · [CLI](node/registry/cli.cjs) · [Runtime](node/registry/native.cjs) |
| Go · Java · .NET | [Go](bindings/go/skycrawler.go) · [Java](bindings/java/SkyCrawler.java) · [C#](bindings/dotnet/Crawler.cs) |
| 构建与测试 | [Build](build.sh) · [Packaging](prepare_registry.py) · [Rust tests](tests/core.rs) · [SDK tests](tests/acceptance.py) |

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
cargo test --release --locked
```

[Python 3.10+](python/README.md) · [Node.js 18+](node/README.md) · [Go / Java / .NET / Rust](BUILD.md) · [发行版本](https://github.com/williamtianqi/skycrawler/releases/latest)

<details>
<summary><b>批处理命令、恢复规则和输出字段</b></summary>

## 从单页到批量

只抓取有权访问的网页。先将环境变量 `AUTHORIZED_URL` 设为获授权的完整网址。使用 npm 安装时，将命令中的 `skycrawler` 换成 `npx --no-install skycrawler`。

```sh
printf '<main>离线示例</main>' | skycrawler parse https://example.org/
skycrawler fetch "${AUTHORIZED_URL:?请先设置授权网址}"
skycrawler run urls.txt pages.jsonl 4
```

将网址保存在 UTF-8 编码的 `urls.txt`，每行一个完整的 HTTP 或 HTTPS 地址。最后一个参数为并发数，可选 1 至 16，默认 4。单次批处理中，同一主机的请求串行执行。批量处理优先用 `run`，可以省去每个网址单独启动命令行进程的开销。

```python
from skycrawler import Crawler, export

stats = Crawler(concurrency=4).run("urls.txt", "pages.jsonl")
print(stats)
export("pages.jsonl", "pages.csv")
# 安装 pyarrow 后，可再导出 Parquet
# export("pages.jsonl", "pages.parquet")
```

```js
const { Crawler } = require("skycrawler");
new Crawler({ concurrency: 4 }).run("urls.txt", "pages.jsonl").then(console.log);
```

**怎样读懂结果**　假设第一行抓取成功，第二行与第一行相同，第三行返回 403，得到的摘要如下。

```json
{"inputs":3,"unique":2,"duplicates":1,"succeeded":1,"failed":1,"resumed":0}
```

原样再跑时，`resumed` 变成 3，不发新请求。成功数和失败数包括复用的记录。失败行也算已处理，如需重试，应将允许重试的地址单独保存，使用新的输出文件。修改或重排已经处理的输入会导致校验失败。进程崩溃时，尚未写完的请求可能重发。

每个任务使用独立的输出文件。JSONL 里可能包含敏感网址和完整 HTML，请限制访问。CSV 和 Parquet 导出需要新的文件名。

## 字段和常见问题

| 字段 | 如何使用 |
| --- | --- |
| `ok`、`error`、`status` | 先看 `ok`，再判断正文质量。成功表示提取到了非空文本。离线解析时 HTTP 状态为空。 |
| `url`、`url_sha256` | 批量去重按去掉首尾空白后的网址计算 SHA-256，查询参数顺序影响结果。需要规范化时，Python 提供 `canonicalize_url` 和 `canonical_url_hash`。 |
| `title`、`text`、`markdown`、`html` | 标题、纯文本、简化 Markdown、解码后的 HTML。复杂表格和样式可能丢失。 |
| `links` | 最多返回 2,000 个去重后的 HTTP(S) 链接，移除锚点，可能包含站外链接。 |
| `index`、`duplicate` | 仅批量结果包含，从 0 开始计数。重复行单独统计，不计入失败。 |

单页抓取可调用 Python 的 `Crawler().fetch(url)` 或 JavaScript 的 `await new Crawler().fetch(url)`。命令执行成功也可能返回 `ok=false`，请同时检查结果字段。参数错误或断点冲突会导致进程报错。

</details>

请处理获授权的网址。[反馈问题](https://github.com/williamtianqi/skycrawler/issues)时附上已脱敏的最小 HTML 示例。开源协议为 [BSD 三条款许可](LICENSE)。
