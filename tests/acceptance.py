"""Offline-only acceptance. Install the wheel + pyarrow first, and run from project root."""
import csv
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

import pyarrow.parquet as pq
from skycrawler import Crawler, export, canonicalize_url

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PAGE = """<html><head><title>新闻测试</title></head>
<body><nav>菜单</nav><article><h1>标题</h1><p>第一段。</p>
<script>bad()</script><p>第二段。</p></article>
<a href="/next#part">读更多</a><a href="/next">链接</a></body></html>"""
seen = []


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        seen.append(self.path)
        status = {"/denied": 403, "/redirect": 302}.get(self.path, 200)
        body = PAGE.encode("gbk")
        mime = "text/html; charset=GBK"
        if self.path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /private\n"
            mime = "text/plain"
        if self.path == "/large":
            body = b"x" * 4200000
        self.send_response(status)
        self.send_header("Content-Type", mime)
        if self.path == "/redirect":
            self.send_header("Location", "/next")
        if self.path == "/challenge":
            self.send_header("cf-mitigated", "challenge")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionResetError, BrokenPipeError):
            pass


def call(*args):
    return subprocess.check_output(args, text=True, timeout=120).strip()


def check_bindings(url, expected, temp):
    call("npm", "install", "--ignore-scripts", "--no-audit", "--no-fund",
         "--prefix", temp, DIST / "skycrawler-0.1.0.tgz")
    node = temp / "run.mjs"
    node.write_text("""import {Crawler} from 'skycrawler';
console.log(JSON.stringify(await new Crawler().fetch(process.argv[2])));""")
    assert json.loads(call("node", node, url)) == expected
    assert json.loads(call(temp / "node_modules/.bin/skycrawler", "fetch", url)) == expected
    print("Node.js SDK + CLI OK", flush=True)
    java = temp / "Test.java"
    java.write_text("""import skycrawler.SkyCrawler;
class Test {public static void main(String[] args) throws Exception {
    System.out.println(new SkyCrawler().fetch(args[0]));
}}""")
    assert json.loads(call("java", "-cp", DIST / "skycrawler-0.1.0.jar", java, url)) == expected
    print("Java JAR OK", flush=True)
    dot = temp / "dot"
    dot.mkdir()
    (dot / "Demo.csproj").write_text("""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework>
<NuGetAudit>false</NuGetAudit></PropertyGroup>
<ItemGroup><PackageReference Include="SkyCrawler" Version="0.1.0"/></ItemGroup>
</Project>""")
    (dot / "Program.cs").write_text(
        "System.Console.WriteLine((await new SkyCrawler.Crawler().FetchAsync(args[0])).GetRawText());")
    call("dotnet", "restore", dot, "--source", DIST, "--packages", dot / "cache")
    assert json.loads(call("dotnet", "run", "--project", dot, "--no-restore", "--", url).splitlines()[-1]) == expected
    print(".NET NuGet OK", flush=True)
    go = temp / "demo.go"
    go.write_text("""package main
import("context"; "os"; "encoding/json"; sdk "skycrawler.local/sdk")
func main(){
 p,e:= (sdk.Crawler{}).Fetch(context.Background(),os.Args[1]);if e!=nil{panic(e)}
 json.NewEncoder(os.Stdout).Encode(p)
}""")
    result = json.loads(subprocess.check_output(["go", "run", go, url], cwd=ROOT / "bindings/go", timeout=120))
    assert {k.lower(): v for k, v in result.items()} == expected
    print("Go SDK OK", flush=True)


def acceptance(temp, base):
    crawler = Crawler()
    url = base + "/article"
    os.environ.pop("SKYCRAWLER_TEST_LOOPBACK", None)
    assert crawler.fetch(url).error == "non_public_host"
    assert crawler.fetch("file:///etc/hosts").error == "invalid_url"
    assert crawler.parse("<title>Access Denied</title><p>denied</p>").html == ""
    assert canonicalize_url("HTTPS://Example.COM:443/news#top") == "https://example.com/news"
    os.environ["SKYCRAWLER_TEST_LOOPBACK"] = "1"
    p = crawler.fetch(url)
    assert p.ok and p.status == 200 and p.html == PAGE and p.title == "新闻测试", p
    assert p.text == "标题\n\n第一段。\n\n第二段。" and p.markdown.startswith("# 标题")
    assert p.links == [base + "/next"] and p.url_sha256 == hashlib.sha256(url.encode()).hexdigest()
    assert crawler.parse(PAGE, url).text == p.text
    assert json.loads(call("skycrawler", "fetch", url)) == vars(p)
    print("Python wheel + CLI, GBK, URL policy, HTML extraction OK", flush=True)
    check_bindings(url, vars(p), temp)
    seen.clear()
    src, out = temp / "urls.txt", temp / "pages.jsonl"
    src.write_text("\n".join([url, url, base + "/private", base + "/denied", base + "/redirect",
                              base + "/challenge", base + "/large", "bad"]) + "\n")
    state = crawler.run(src, out)
    assert state == dict(inputs=8, unique=7, duplicates=1, succeeded=1, failed=6, resumed=0), state
    rows = list(map(json.loads, out.read_text().splitlines()))
    assert [r["error"] for r in rows] == [None, "duplicate", "robots_denied", "http_error",
                                           "redirect", "access_page", "too_large", "invalid_url"], rows
    assert all(not r["html"] for r in rows[1:])
    assert seen.count("/article") == 1 and "/next" not in seen and "/private" not in seen
    seen.clear()
    with out.open("ab") as f:
        f.write(b'{"index":8,"title":"\xe4')
    with src.open("a") as f:
        f.write(url + "\n")
    state = crawler.run(src, out)
    assert state["resumed"] == 8 and state["duplicates"] == 2 and not seen
    src.write_text("invalid\n")
    old = out.read_bytes()
    try:
        crawler.run(src, out)
        raise AssertionError("expected mismatch")
    except RuntimeError:
        assert out.read_bytes() == old
    export(out, temp / "output.parquet")
    export(out, temp / "output.csv")
    assert pq.read_table(temp / "output.parquet").num_rows == 9
    with (temp / "output.csv").open(encoding="utf-8-sig") as f:
        assert len(list(csv.DictReader(f))) == 9
    print("Batch, dedup, failure metadata, no traversal, resume, CSV, Parquet OK")


if __name__ == "__main__":
    os.environ["PATH"] = str(DIST) + os.pathsep + os.environ["PATH"]
    with tempfile.TemporaryDirectory() as tmp, http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            acceptance(Path(tmp), "http://127.0.0.1:" + str(server.server_port))
        finally:
            server.shutdown()
