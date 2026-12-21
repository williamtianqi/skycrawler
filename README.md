# SkyCrawler

[Download v0.1.0 / 下载安装包](https://github.com/williamtianqi/skycrawler/releases/tag/v0.1.0) · [SHA-256](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/SHA256SUMS)

Local HTML extraction and batch fetching. Runs on your computer without a cloud account, API key or Rust toolchain. This repository distributes binaries and documentation. Install from PyPI or npm, or download the release assets below.

本地运行的 HTML 正文提取与批量抓取工具。无需账号或 API Key。Python 用户可以直接从 [PyPI](https://pypi.org/project/skycrawler/) 安装，Node.js 用户可从 [npm](https://www.npmjs.com/package/skycrawler) 安装。根据使用的语言选择一条命令。

```sh
# Python 3.10+
pip install skycrawler

# Node.js 18+
npm install skycrawler
```

| Platform / 平台 | Python 3.10+ | Node.js 18+ | CLI |
|---|---|---|---|
| macOS Apple Silicon | [Wheel](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-macosx_11_0_arm64.whl) | [npm tarball](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-darwin-arm64.tgz) | [Binary](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-darwin-arm64) |
| Linux x86-64 | [Wheel](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-linux_x86_64.whl) | [npm tarball](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-linux-x64.tgz) | [Binary](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-linux-x64) |
| Linux ARM64 | [Wheel](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-linux_aarch64.whl) | [npm tarball](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-linux-arm64.tgz) | [Binary](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-linux-arm64) |

macOS 11+ Apple Silicon tested. Linux builds cross-compiled and checked for architecture and package integrity only. Windows and Intel macOS are not supported by these builds. Packages are unsigned.

## Python

In a virtual environment, run the command for your platform. 在虚拟环境中选择对应系统的一条命令。

~~~bash
# macOS Apple Silicon
python3 -m pip install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-macosx_11_0_arm64.whl
# Linux x86-64
python3 -m pip install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-linux_x86_64.whl
# Linux ARM64
python3 -m pip install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-py3-none-linux_aarch64.whl
~~~

~~~python
from skycrawler import Crawler

crawler = Crawler(concurrency=4)
page = crawler.parse("<main><h1>Hello</h1><p>你好</p></main>")
print(page.markdown)
# page = crawler.fetch(url)
# print(crawler.run("urls.txt", "pages.jsonl"))
~~~

## Node.js

~~~bash
# macOS Apple Silicon
npm install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-darwin-arm64.tgz
# Linux x86-64
npm install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-linux-x64.tgz
# Linux ARM64
npm install https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0-linux-arm64.tgz
~~~

~~~js
const { Crawler } = require("skycrawler");
const crawler = new Crawler();
crawler.parse("<p>Hello</p>").then(page => console.log(page.text));
~~~

## CLI / 命令行

Python installs the CLI. Alternatively download your platform binary, verify it against SHA256SUMS, rename it to skycrawler and make it executable. Node users can run the installed CLI at ./node_modules/.bin/skycrawler.

~~~bash
skycrawler --version
echo '<p>Hello</p>' | skycrawler parse https://example.invalid/
skycrawler fetch "$AUTHORIZED_URL"
skycrawler run urls.txt pages.jsonl 4
~~~

One authorized URL per line. Use the same input and JSONL file to resume. Preserve input order. Duplicate rows are flagged and failures are recorded. Only use a dedicated output file. A successful extraction indicates nonempty text, not verified article quality.

每行一个授权 URL。重新运行同一命令会核对已写入的行并续跑。失败行也会保留，重复行不会重复抓取。结果包含网址和成功页面的 HTML，请妥善保管。默认检查 robots.txt，不跟随重定向、不自动扩链、不执行 JavaScript。响应上限为 4 MiB。仅访问获准使用的页面。

## Java 17+ / .NET 8 / Go

Install the matching CLI on PATH first. Download the [Java JAR](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/skycrawler-0.1.0.jar) and add it to the classpath, or add the [.NET package](https://github.com/williamtianqi/skycrawler/releases/download/v0.1.0/SkyCrawler.0.1.0.nupkg) from a local NuGet folder.

~~~java
String json = new skycrawler.SkyCrawler().parse("<p>Hello</p>", "https://example.invalid/");
~~~

~~~csharp
var result = await new SkyCrawler.Crawler().ParseAsync("<p>Hello</p>", "https://example.invalid/");
~~~

Go can read the CLI JSON using the standard library. No public Go module is required.

~~~go
cmd := exec.Command("skycrawler", "parse", "https://example.invalid/")
cmd.Stdin = strings.NewReader("<p>Hello</p>")
data, err := cmd.Output()
~~~
