"""#3178 probe, read-only: the KRS bulletin days around 27 Nov, then the branch's landing.inspect (no writes)."""

from datetime import date, timedelta
import json

import requests

from ingestion.common.report import annotate
from ingestion.to_landing.ms_krs import extract as ex
from ingestion.to_landing.patterns import bulk_file

session = requests.Session()
session.headers.update({"User-Agent": bulk_file.USER_AGENT, "Accept": "application/json"})
rows = []
for n in range(5):
    day = date(2026, 11, 25) + timedelta(days=n)
    r = session.get(ex.BULLETIN_URL.format(day=day.isoformat()), timeout=(20, 60))
    row = {"day": day.isoformat(), "status": r.status_code, "type": r.headers.get("content-type", "")[:40]}
    try:
        body = r.json()
        row["numbers"] = len(body) if isinstance(body, list) else type(body).__name__
    except ValueError:
        row["bytes"] = len(r.content)
        row["head"] = r.text[:120].replace("\n", " ")
    rows.append(row)
    ex.time.sleep(1.0)
print(json.dumps(rows))
annotate("notice", "krs bulletin days", {"days": rows})
print("inspect exit", ex.inspect())
