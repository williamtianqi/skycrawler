# SkyCrawler

[English](README.md) · **简体中文** · [PyPI](https://pypi.org/project/skycrawler/) · [npm](https://www.npmjs.com/package/skycrawler) · [下载命令行工具](https://github.com/williamtianqi/skycrawler/releases/tag/v0.1.0)

把本地 HTML 或一份网址清单变成可检索的正文、简化 Markdown 和链接。批量处理时，每个输入行都有对应结果。拿到一份几千行的清单，你可以查清哪些成功、哪些重复、哪些失败，以及上次处理到了哪里。

适合整理文章存档、制作搜索语料、核对一批获授权的网页。Python、Node.js 和命令行共用一个 Rust 核心，数据在本机处理，无需配置云账号、数据库或浏览器。

## 一分钟体验

按自己的开发语言选择一种安装方式。两个安装包都带可执行文件，支持 **Apple Silicon 的 macOS 11 及以上、Linux x86-64 和 Linux ARM64**。当前版本没有 Windows 和 Intel Mac 的预编译包。

### Python 3.10 及以上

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

### Node.js 18 及以上，附 TypeScript 类型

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

两段示例都能离线运行。传入的网址只用于补全相对链接。可以看到标题、正文和去掉页内锚点后的地址。

```text
# 山间笔记

下了第一场雪。
['https://example.org/day2']
```

## 为什么用 SkyCrawler

| 你的任务 | 工具怎么做 |
| --- | --- |
| 把已保存的网页转成知识库文档 | 用 `parse` 直接解析。优先提取 article，其次是 main 和 body，保留标题层级、段落和列表等基础结构。 |
| 只处理明确授权的地址 | 抓取前检查 robots.txt。提取到的链接只作为结果返回，不自动扩展站点，也不跟随重定向。 |
| 向数据使用者交代每一条输入的去向 | 返回原始行号和网址哈希。重复行保留标记，避免重复请求。失败行记录原因，不保存失败页面的正文。 |
| 批量任务被中断 | 保留 JSONL 结果文件，原命令再跑一次即可核对并复用已有记录。可以在输入文件末尾追加新地址。 |
| 团队使用不同语言 | Node.js 生成的 JSONL 可直接交给 Python 导出 CSV 或 Parquet，全程无需重新抓取。 |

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

- **403、429、跳转或验证页**　查看状态码和错误原因，遵守站点访问限制。工具不会自动通过验证或重试。
- **网页可见但正文为空**　工具不执行 JavaScript。动态网页可将合法取得的渲染后 HTML 交给 `parse`。复杂布局建议先抽样检查。
- **大小和网络限制**　HTML 上限为 4 MiB，每次 HTTP 请求超时为 15 秒，DNS 查询另计。默认拦截常见私网和回环地址，请勿将工具直接暴露为允许任意人提交网址的公共服务。

## 构建与参与开发

[构建、其他语言和测试](BUILD.md) · [Rust 核心](src/lib.rs) · [断点续跑](src/batch.rs) · [Python](python/skycrawler) · [Node.js](node) · [Go、Java 和 .NET](bindings)

提交修改前请执行 `cargo test --locked`。反馈提取问题时，请提供脱敏后的最小 HTML、预期正文、版本和操作系统，去掉私有网址、Cookie 和令牌。

源码采用 [BSD 三条款许可](LICENSE)，各依赖保留各自的许可证。最初的 v0.1.0 发行版早于源码公开。请从 main 分支获取源码，从发行页下载预编译包。
