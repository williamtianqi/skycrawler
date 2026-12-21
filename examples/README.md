# Fresh articles and large archives · 时效性抓取与大规模存档

[Python](../python/README.md) · [Node.js](../node/README.md) · [Source](../src)

### One article, two schedules · 两种时效策略

An RSS event or webhook can trigger a fetch immediately. For scheduled refreshes, have your scheduler produce one immutable URL list every 30 minutes. Compare source timestamps or feed IDs upstream. Keep an article in the next window if the publisher edits it. Track discovery, fetch and index timestamps separately to measure freshness.

新闻源有推送时，收到事件即可抓取。定时更新时，用外部调度器每半小时根据来源时间或事件 ID 生成一份增量名单。旧文章发生修订时也放入新窗口。分别记录首次发现、抓取完成和索引可查的时间，就知道延迟发生在哪一步。

```python
from skycrawler import Crawler

def on_article(url, index):
    page = Crawler().fetch(url)
    if page.ok:
        index.upsert(page.url_sha256, page.markdown)
    return page.ok, page.error
```

Here `index` is your application’s search adapter. 实际使用时传入提供 upsert 方法的搜索客户端。

### Host partitions · 按主机分片

From a clone, install the Python package and put your authorized URLs in delta.txt. Run the split step once. Dispatch one run command per shard to workers sharing a durable filesystem with file locking. Use one owner per shard.

在仓库根目录安装 Python 包，把获授权的网址写入 delta.txt。只执行一次拆分。下面两条 run 命令可分别交给两台机器，工作目录使用支持文件锁的共享存储。每个分片同时只交给一个进程。

```sh
pip install skycrawler
python examples/window.py split delta.txt day01-0930 2
python examples/window.py run day01-0930 0
python examples/window.py run day01-0930 1
```

Wait for both commands to finish. Check each summary against the input line count. Each shard has its own zero-based index. Use window, shard and index together to look up a row. A failed worker can restart with the exact same run command. To refresh again, choose a new directory such as day01-1000.

核对两份摘要的 inputs 合计与原文件行数。行号在各分片内从零开始，按时间窗、分片号和行号定位记录。中断后原样执行相应 run 命令即可恢复。下一窗口使用新目录。分片按主机划分，扩容最适合多站点任务。

### Render, then extract · JS 渲染后提取

```sh
pip install playwright
python -m playwright install chromium
python examples/render.py
```

The browser inserts a report after the initial HTML loads. The script waits for the paragraph and prints Markdown. Replace the demo content with your authorized browser session and use the live page URL as the base.

示例在本机浏览器里延迟生成一段快讯，等正文出现后输出 Markdown。接入已有 Playwright 会话时，将示例 HTML 换成已打开的页面，使用当前网页地址解析相对链接。

### Index and archive · 索引与归档

Use a queue for dispatch, JSONL for recovery and your own consumers for storage. Commit a task after its output is durable. Update the current search document by URL key and keep historical versions by window. A completed failure is a terminal row. Put explicitly selected retries into a new list.

由消息队列分派任务，JSONL 保存结果与断点，存储端确认写入后再提交任务。按网址哈希更新搜索文档，按时间窗保留历史版本。失败行已经记录，需重试的地址可另建清单。

```python
from skycrawler import export
export("day01-0930/000.jsonl", "part-000.csv")
# With pyarrow installed
# export("day01-0930/000.jsonl", "part-000.parquet")
```
