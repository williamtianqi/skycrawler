# SkyCrawler for Node.js

[GitHub · 开源地址](https://github.com/williamtianqi/skycrawler) · [English guide](https://github.com/williamtianqi/skycrawler/blob/main/README.md) · [中文文档](https://github.com/williamtianqi/skycrawler/blob/main/README.zh-CN.md) · [Examples · 示例](https://github.com/williamtianqi/skycrawler/tree/main/examples) · [BSD-3-Clause](https://github.com/williamtianqi/skycrawler/blob/main/LICENSE)

**From a breaking story to a searchable archive.** Extract clean text, Markdown, links and decoded HTML with a local Rust engine. Process a single page as soon as a feed changes, or distribute a frozen list across workers and resume each shard independently.

**从新闻更新到全站存档。** 用 Rust 核心把网页转成正文、Markdown、链接和 HTML。新文章发现后可立即抓取，历史存档可以离线重算，大批量任务可按主机分片并独立续跑。

## Install · 安装

Node.js 18+ · TypeScript types included · macOS 11+ Apple Silicon · Linux x86-64 / ARM64

```sh
npm install skycrawler
```

## Try it offline

The package includes its Rust executable. Start with a saved article, resolve relative links and inspect Markdown without starting a server or a browser.

```js
const { Crawler } = require("skycrawler");
const html = '<article><h1>Weather</h1><p>First snow.</p></article><a href="/map">Map</a>';
new Crawler().parse(html, "https://example.org/news").then(page => {
  console.log(page.markdown);
  console.log(page.links);
});
```

The result contains the heading **Weather**, the paragraph **First snow.** and the absolute link `https://example.org/map`.

## Build a live collection pipeline

1. **Capture fresh content.** Connect an RSS reader, sitemap monitor or webhook. Send urgent URLs straight to `fetch`. For a 30-minute schedule, have your scheduler write newly discovered or changed URLs to a UTF-8 file, one URL per line.
2. **Scale across workers.** Partition the window by hostname and give each worker an independent input and JSONL checkpoint. The [partitioning example](https://github.com/williamtianqi/skycrawler/blob/main/examples/window.py) keeps the same hostname on one shard. Increase workers as the number of distinct hosts grows.
3. **Resume after interruptions.** Each row carries its index and SHA-256 URL key. The same command checks the saved prefix and resumes. Duplicate rows stay traceable. Failures include a reason. Use a new output for each refresh window so edited pages can be fetched again.
4. **Index the results.** Filter on `ok`, apply your quality checks and use `url_sha256` as the document key. Keep the window identifier for version history. Send Markdown to a RAG pipeline or plain text to full-text search.

```js
const { Crawler } = require("skycrawler");
new Crawler({ concurrency: 4 }).run("delta.txt", "window-0930.jsonl").then(console.log);
```

The package ships TypeScript declarations. Use `await new Crawler().fetch(url)` for a single URL. Pipe JSONL to your indexer or use the Python SDK to export CSV and Parquet.

## JavaScript pages with Playwright

For a dashboard or a client-rendered article, pass an already opened, authorized Playwright page to this adapter. Wait for the content you need, then extract the rendered DOM with the same schema used for static HTML.

```js
const { Crawler } = require("skycrawler");

async function extractRendered(page) {
  await page.locator("article p").first().waitFor();
  return new Crawler().parse(await page.content(), page.url);
}
```

## 中文使用指南

### 从网页得到可用正文

安装包内置 Rust 程序，无需配置数据库或云账号。下面的例子离线运行，输出带标题的 Markdown 和补全后的地图链接。

```js
const { Crawler } = require("skycrawler");
const html = '<article><h1>天气简报</h1><p>今天下了第一场雪。</p></article><a href="/map">地图</a>';
new Crawler().parse(html, "https://example.org/news").then(page => {
  console.log(page.markdown);
  console.log(page.links);
});
```

### 怎样搭建时效性抓取链路

以新闻搜索为例，09:00 收到一条新稿，直接调用 `fetch` 抓取。09:30 由调度器汇总半小时内新增和修订的链接，写入 `delta.txt`，每行一个完整网址。批处理用独立的时间窗文件保存结果。

```sh
npx --no-install skycrawler run delta.txt window-0930.jsonl 4
```

- **分片扩容**　用[分片示例](https://github.com/williamtianqi/skycrawler/blob/main/examples/window.py)将同一主机分到同一份清单。不同机器领取不同分片，各自写入独立文件。某台机器中断时，只需要恢复对应分片。
- **断点与去重**　相同命令重跑会复用已完成的记录。重复网址保留输入行号，失败记录保留原因。下一时间窗使用新文件，已更新的旧网址就能再次抓取。
- **JS 渲染**　用 Playwright 打开获授权的页面，等正文元素出现后，将渲染后的 HTML 和当前网址传给 `parse`。上方的 Node.js 函数可以直接接入已有浏览器流程，也可运行[离线演示](https://github.com/williamtianqi/skycrawler/blob/main/examples/render.py)。
- **搜索与知识库**　先检查 `ok` 和正文质量，再按 `url_sha256` 更新索引。保留时间窗即可追踪历史版本。Python 可导出 CSV 和 Parquet，Node.js 可直接消费 JSONL。已有 HTML 可以随时重新提取，无需重复下载。

[End-to-end walkthrough · 全链路实战](https://github.com/williamtianqi/skycrawler/blob/main/examples/README.md) · [Report an issue · 问题反馈](https://github.com/williamtianqi/skycrawler/issues)

Fetch only content you are authorized to access. 请仅处理获授权的内容。
