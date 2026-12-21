# Build SkyCrawler · 源码构建

[English guide](README.md) · [中文使用说明](README.zh-CN.md)

## 1. Rust library and CLI · 核心与命令行

Use a recent stable Rust toolchain on Linux or macOS. Cargo.lock pins dependency versions. The commands below build the local executable without installing it system-wide.

在 Linux 或 macOS 上准备新版稳定 Rust 工具链。以下命令按锁定的依赖版本构建，生成的命令行工具仅在当前终端加入 PATH。

```sh
git clone https://github.com/williamtianqi/skycrawler.git
cd skycrawler
cargo test --locked --release
cargo build --locked --release
export PATH="$PWD/target/release:$PATH"
skycrawler --version
printf '<main>Hello</main>' | skycrawler parse https://example.org/
```

To use Rust directly, declare a local path dependency in your Cargo.toml. Rust takes the URL first. Python and Node.js take the HTML first.

Rust 项目可在 Cargo.toml 中引用本地源码。注意 Rust 解析函数先传网址，再传 HTML，顺序与 Python 和 Node.js 相反。

```toml
[dependencies]
skycrawler = { path = "../skycrawler" }
```

```rust
let page = skycrawler::parse("https://example.org/", "<p>Hello</p>");
assert_eq!(page.text, "Hello");
```

## 2. Local SDK packages · 构建本机安装包

Use Python 3.12, Node.js 22 and npm for the following example. Install JDK 17+ and the .NET 8 SDK before building to include the JAR and NuGet package. Add Go 1.21+ for the full acceptance test.

以下示例使用 Python 3.12、Node.js 22 和 npm。构建前安装 JDK 17 及以上版本和 .NET 8 SDK 可同时生成 JAR 和 NuGet 包。完整验收还需要 Go 1.21 及以上版本。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install build 'setuptools>=77.0.3' wheel pyarrow
./build.sh
python -m pip install dist/*.whl
python demo.py
python tests/acceptance.py
```

The test starts a temporary loopback HTTP server. It checks GBK decoding, identical results across language bindings, access rules, duplicates, interruption recovery and exports. Keep SKYCRAWLER_TEST_LOOPBACK unset outside tests. The local Node package is built for the host platform. Install it in a separate test directory with the absolute path to the generated .tgz file.

验收脚本仅访问临时回环服务，验证 GBK 解码、跨语言输出、访问规则、去重、断点恢复和导出。测试之外不要开启 SKYCRAWLER_TEST_LOOPBACK。构建出的 Node 包仅适用于当前平台，可在独立测试目录中通过 npm install 加上 .tgz 绝对路径安装。

## 3. Other SDKs · 其他语言

Keep the CLI on PATH. Each wrapper starts a local subprocess and reads its JSON output. The [release page](https://github.com/williamtianqi/skycrawler/releases/tag/v0.1.0) includes prebuilt CLI, JAR and NuGet downloads.

先将命令行工具加入 PATH。各语言通过本机子进程读取 JSON，无需启动服务器。也可从[发行页](https://github.com/williamtianqi/skycrawler/releases/tag/v0.1.0)下载 CLI、JAR 和 NuGet 包。

**Java 17+** · Add dist/skycrawler-0.1.0.jar to the classpath. 将 JAR 加入类路径，返回 JSON 字符串。

```java
String json = new skycrawler.SkyCrawler().parse("<p>Hello</p>", "https://example.org/");
```

**.NET 8** · In your app directory, install from the build folder. 在应用目录指定本地包目录。

```sh
dotnet add package SkyCrawler --version 0.1.0 --source /absolute/path/to/skycrawler/dist
```

```csharp
var page = await new SkyCrawler.Crawler().ParseAsync("<p>Hello</p>", "https://example.org/");
Console.WriteLine(page.GetProperty("text").GetString());
```

**Go 1.21+** · In the consuming module, point the local replacement to your clone. 在调用方模块中将依赖指向本地源码。

```sh
go mod edit -replace=skycrawler.local/sdk=/absolute/path/to/skycrawler/bindings/go
go get skycrawler.local/sdk
```

```go
package main

import (
    "context"
    "fmt"
    sdk "skycrawler.local/sdk"
)

func main() {
    page, err := (sdk.Crawler{}).Parse(context.Background(), "<p>Hello</p>", "https://example.org/")
    if err != nil { panic(err) }
    fmt.Println(page.Text)
}
```

## 4. Release packaging · 跨平台打包

For maintainers only. Start with an Apple Silicon build and two statically linked Linux executables. Pass each executable to package_linux.py with x86_64 or aarch64. Run tests/verify_packages.py, then prepare_registry.py with pyelftools and wheel installed. It stages the registry artifacts under dist/registry without uploading them. Verify target architectures and run each artifact on its target before distributing.

仅维护者需要此步骤。先准备 Apple Silicon 构建和两种静态链接的 Linux 可执行文件。分别运行 package_linux.py，参数为文件路径和 x86_64 或 aarch64。运行 tests/verify_packages.py 后，在已安装 pyelftools 和 wheel 的环境执行 prepare_registry.py。脚本只在 dist/registry 中生成待发布包，不执行上传。发布前请检查架构并在各目标系统试运行。
