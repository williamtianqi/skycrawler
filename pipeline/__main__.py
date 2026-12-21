"""Process one local snapshot or poll an atomically refreshed file."""
import argparse
import json
from pathlib import Path
import time
from .plugins import jsonl, parquet
from .sources import events, feed
from .worker import process


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("--host", action="append", required=True)
    parser.add_argument("--format", choices=["events", "feed"], default="events")
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--parquet", action="store_true")
    parser.add_argument("--every", type=int, metavar="SECONDS")
    parser.add_argument("--cycles", type=int, help="Stop after N polls")
    args = parser.parse_args()
    if args.every is not None and args.every < 1:
        parser.error("--every must be positive")
    if args.cycles is not None and (args.cycles < 1 or not args.every):
        parser.error("--cycles requires --every and a positive count")
    read = events if args.format == "events" else feed
    outputs = (jsonl, parquet) if args.parquet else (jsonl,)
    rounds = 0
    while True:
        start = time.monotonic()
        stats = process(read(args.input), args.state, args.host, args.index, args.shards,
                        sinks=outputs)
        print(json.dumps(stats), flush=True)
        rounds += 1
        if not args.every or args.cycles == rounds:
            break
        time.sleep(max(0, args.every - (time.monotonic() - start)))


if __name__ == "__main__":
    main()
