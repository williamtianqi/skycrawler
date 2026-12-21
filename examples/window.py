"""Partition a frozen list of new or changed URLs, then run one shard per worker."""
import argparse
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit
from skycrawler import Crawler


def partition(source, directory, count):
    if not 1 <= count <= 256:
        raise ValueError("choose 1 to 256 shards")
    directory.mkdir(parents=True, exist_ok=False)
    with source.open(encoding="utf-8") as urls, ExitStack() as stack:
        outputs = [stack.enter_context((directory / f"{i:03}.txt").open("x", encoding="utf-8"))
                   for i in range(count)]
        for line in urls:
            url = line.strip()
            try:
                host = (urlsplit(url).hostname or "").lower().rstrip(".").encode("idna")
            except (ValueError, UnicodeError):
                host = b""
            shard = int.from_bytes(hashlib.sha256(host).digest(), "big") % count
            outputs[shard].write(url + "\n")
    (directory / "READY").write_text(str(count), encoding="ascii")


def work(directory, index):
    count = int((directory / "READY").read_text(encoding="ascii"))
    if not 0 <= index < count:
        raise ValueError("unknown shard")
    source = directory / f"{index:03}.txt"
    return Crawler(concurrency=4).run(source, source.with_suffix(".jsonl"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    split = commands.add_parser("split")
    split.add_argument("input", type=Path)
    split.add_argument("directory", type=Path)
    split.add_argument("count", type=int)
    run = commands.add_parser("run")
    run.add_argument("directory", type=Path)
    run.add_argument("index", type=int)
    args = parser.parse_args()
    if args.command == "split":
        partition(args.input, args.directory, args.count)
    else:
        print(json.dumps(work(args.directory, args.index)))
