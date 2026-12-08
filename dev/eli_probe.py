"""Probe the Sejm ELI API answers (read-only, the pipeline's own user agent, 2 s apart)."""
import time

import requests

from ingestion.to_landing.patterns.bulk_file import USER_AGENT

for path in ("/robots.txt", "/eli/acts", "/eli/acts/DU", "/eli/acts/DU/2026", "/eli/acts/MP/2025"):
    for accept in ("*/*", "application/json"):
        try:
            r = requests.get(
                f"https://api.sejm.gov.pl{path}",
                headers={"User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "identity"},
                timeout=60,
            )
            print(accept, path, r.status_code, r.headers.get("Content-Type"), len(r.content), repr(r.content[:200]), dict(r.headers))
        except requests.RequestException as exc:
            print(accept, path, "ERR", exc)
        time.sleep(2)
