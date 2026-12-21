"""Print timestamped offline news events. No page downloads."""
from datetime import datetime, timedelta, timezone
import json

now = datetime.now(timezone.utc)
for revision, minutes, body in [
    ("1", 35, "The station opens at noon. " * 6),
    ("2", 3, "The first train now leaves at 11 am. " * 5),
    ("2", 3, "The first train now leaves at 11 am. " * 5),
    ("3", 1, "Platform changed."),
]:
    print(json.dumps({"url": "https://news.example.org/live", "revision": revision,
                      "updated": (now - timedelta(minutes=minutes)).isoformat(),
                      "html": f"<article><h1>Service update</h1><p>{body}</p></article>"}))
