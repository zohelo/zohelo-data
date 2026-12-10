"""Read-only Dev probe (#3670): Eurostat's own titles of dataset PRESERVE and of MIPS_SA indicator TIPSNA40_2
(the runner reaches the Eurostat API; nothing is written). Deleted before the merge."""

from __future__ import annotations

import json
import sys

import requests

from ingestion.common.report import annotate

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
BASE = "https://ec.europa.eu/eurostat/api/dissemination"


def main() -> int:
    notes: dict = {}
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    for name, url, params in (
        ("PRESERVE", f"{BASE}/statistics/1.0/data/PRESERVE", {"lang": "en", "geo": "PL"}),
        (
            "MIPS_SA TIPSNA40_2",
            f"{BASE}/statistics/1.0/data/MIPS_SA",
            {"lang": "en", "geo": "PL", "indic": "TIPSNA40_2"},
        ),
        ("MIPS_SA TIPSNA40", f"{BASE}/statistics/1.0/data/MIPS_SA", {"lang": "en", "geo": "PL", "indic": "TIPSNA40"}),
    ):
        try:
            response = session.get(url, params=params, timeout=120)
            data = response.json()
            notes[name] = {
                "status": response.status_code,
                "label": data.get("label"),
                "updated": data.get("updated"),
                "dimensions": {
                    k: v.get("category", {}).get("label")
                    for k, v in (data.get("dimension") or {}).items()
                    if k != "time"
                },
                "extension": {k: data.get("extension", {}).get(k) for k in ("annotation", "datasetId")},
                "error": data.get("error"),
            }
        except Exception as exc:
            notes[name] = f"error {type(exc).__name__}: {str(exc)[:300]}"
    try:
        response = session.get(f"{BASE}/sdmx/2.1/dataflow/ESTAT/PRESERVE", params={"format": "JSON"}, timeout=120)
        notes["PRESERVE dataflow"] = response.text[:3000]
    except Exception as exc:
        notes["PRESERVE dataflow"] = f"error {exc}"
    print(json.dumps(notes, default=str, indent=1))
    annotate("notice", "p4b meta", notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
