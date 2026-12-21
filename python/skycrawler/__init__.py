"""Typed Python interface to the SkyCrawler executable."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from .canonical_url import canonicalize_url, canonical_url_hash

__all__ = ["Crawler", "Page", "canonicalize_url", "canonical_url_hash", "export"]
_BINARY = Path(__file__).resolve().parent / "bin" / "skycrawler"


@dataclass(frozen=True)
class Page:
    url: str
    url_sha256: str
    status: int | None
    ok: bool
    error: str | None
    title: str
    text: str
    markdown: str
    html: str
    links: list[str]


def _call(*args: str, body: str = "") -> dict:
    result = subprocess.run(
        [_BINARY, *args], input=body.encode(), capture_output=True, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    return json.loads(result.stdout)


class Crawler:
    def __init__(self, concurrency: int = 4):
        if type(concurrency) is not int or not 1 <= concurrency <= 16:
            raise ValueError("concurrency must be an integer between 1 and 16")
        self.concurrency = concurrency

    def fetch(self, url: str) -> Page:
        return Page(**_call("fetch", url))

    def parse(self, html: str, url: str = "https://example.invalid/") -> Page:
        return Page(**_call("parse", url, body=html))

    def run(self, source: str | Path, output: str | Path) -> dict:
        """The JSONL file doubles as a restart checkpoint."""
        target = Path(output)
        if target.suffix.lower() != ".jsonl":
            raise ValueError("Use a .jsonl checkpoint and export() for CSV/Parquet")
        return _call("run", str(source), str(output), str(self.concurrency))


def _rows(source: Path) -> Iterator[dict]:
    with source.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def export(source: str | Path, destination: str | Path) -> None:
    """Convert a completed checkpoint without downloading the pages again."""
    source, destination = Path(source), Path(destination)
    suffix = destination.suffix.lower()
    if suffix not in (".csv", ".parquet"):
        raise ValueError("destination must end with .csv or .parquet")
    with destination.open("xb") as target:
        try:
            if suffix == ".parquet":
                from itertools import islice
                import pyarrow as pa
                import pyarrow.parquet as pq
                schema = pa.schema([
                    ("index", pa.int64()), ("duplicate", pa.bool_()),
                    ("url", pa.string()), ("url_sha256", pa.string()),
                    ("status", pa.int64()), ("ok", pa.bool_()),
                    ("error", pa.string()), ("title", pa.string()),
                    ("text", pa.string()), ("markdown", pa.string()),
                    ("html", pa.string()), ("links", pa.list_(pa.string())),
                ])
                records = _rows(source)
                with pq.ParquetWriter(target, schema) as writer:
                    while batch := list(islice(records, 8)):
                        writer.write_table(pa.Table.from_pylist(batch, schema=schema))
            else:
                from io import TextIOWrapper
                with TextIOWrapper(target, encoding="utf-8-sig", newline="") as out:
                    fields = ["index", "duplicate", *Page.__annotations__]
                    writer = csv.DictWriter(out, fieldnames=fields)
                    writer.writeheader()
                    for row in _rows(source):
                        row["links"] = json.dumps(row["links"], ensure_ascii=False)
                        for key, value in row.items():
                            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                                row[key] = "'" + value
                        writer.writerow(row)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


def main() -> None:
    os.execv(_BINARY, [str(_BINARY), *sys.argv[1:]])
