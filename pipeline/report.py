"""Generate a portable, offline report. Never include article content or credentials."""
from datetime import datetime, timezone
import json
from pathlib import Path


def write_report(store, destination):
    with store.db.transaction():
        store.db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        stats = store.stats()
        parts = store.db.execute("""SELECT partition_id, count(*),
            count(*) FILTER (WHERE ok),
            percentile_cont(0.95) WITHIN GROUP (ORDER BY
                (outcome->>'elapsed_s')::double precision * 1000)
            FROM sky_results WHERE stream=%s GROUP BY 1 ORDER BY 1""",
            (store.stream,)).fetchall()
        failures = store.db.execute("""SELECT outcome->>'error', count(*)
            FROM sky_results WHERE stream=%s AND NOT ok GROUP BY 1 ORDER BY 2 DESC LIMIT 8""",
            (store.stream,)).fetchall()
    data = dict(stats=stats, partitions=parts, errors=failures, stream=store.stream,
                created=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    source = Path(__file__).with_name("report.html").read_text()
    # Page data is inert JSON, and displayed values are assigned via textContent.
    encoded = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    with Path(destination).open("x", encoding="utf-8") as f:
        f.write(source.replace("__SKY_DATA__", encoded))
