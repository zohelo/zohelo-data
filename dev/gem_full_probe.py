"""Read-only probe for #2904 (World Bank GEM, API source 15): series catalogue, economies, and request timings
for country batches. No writes to R2. Output: stdout and /tmp/dev-output/*.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time

import requests

from ingestion.to_landing.world_bank_icp.extract import USER_AGENT

API = "https://api.worldbank.org/v2/sources/15"
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output"))
S = requests.Session()
S.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})


def get(path: str, timeout: int = 330):
    t0 = time.monotonic()
    try:
        r = S.get(f"{API}/{path}", timeout=timeout)
        took = round(time.monotonic() - t0, 1)
        return r.status_code, took, r.content
    except requests.RequestException as exc:
        return f"{type(exc).__name__}", round(time.monotonic() - t0, 1), b""


def save(name: str, body) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_bytes(body if isinstance(body, bytes) else json.dumps(body, indent=1).encode())


def main() -> int:
    out = {}
    st, took, body = get("?format=json")
    print("source", st, took, body[:400])
    st, took, body = get("series?format=json&per_page=1000")
    save("series.json", body)
    listing = json.loads(body)
    series = [(v["id"], v["value"]) for c in listing["source"][0]["concept"] for v in c["variable"]]
    print("SERIES", len(series))
    for sid, name in series:
        print("S|" + sid + "|" + name)
    time.sleep(2)
    st, took, body = get("country?format=json&per_page=1000")
    save("country.json", body)
    print("country listing", st, took, body[:300])
    countries = []
    try:
        parsed = json.loads(body)
        countries = [(v["id"], v["value"]) for c in parsed["source"][0]["concept"] for v in c["variable"]]
    except Exception as exc:  # noqa: BLE001 probe
        print("country parse failed", exc)
    print("COUNTRIES", len(countries))
    for cid, name in countries:
        print("C|" + cid + "|" + name)
    time.sleep(2)
    for sid in ("CPTOTSAXN", series[0][0]):
        st, took, body = get(f"series/{sid}/metadata?format=json")
        save(f"meta_{sid}.json", body)
        print("META", sid, st, took, body[:600])
        time.sleep(2)
    codes = [c for c, _ in countries]
    trials = [
        ("CPTOTSAXN", "POL"),
        ("CPTOTSAXN", ";".join(c for c in codes if c.startswith("P"))),
        ("CPTOTSAXN", ";".join(c for c in codes if c.startswith("S"))),
        ("CPTOTSAXN", ";".join(codes[:50])),
    ]
    other = [s for s, _ in series if s not in ("CPTOTSAXN",)]
    if other:
        trials.append((other[0], ";".join(c for c in codes if c.startswith("S"))))
        trials.append((other[5 if len(other) > 5 else 0], ";".join(codes[:50])))
    timings = []
    for sid, batch in trials:
        st, took, body = get(f"country/{batch}/series/{sid}/time/all?format=json&per_page=50000")
        info = {"series": sid, "countries": batch.count(";") + 1, "status": st, "seconds": took, "bytes": len(body)}
        try:
            p = json.loads(body)
            info.update({"pages": p.get("pages"), "total": p.get("total")})
            data = p["source"]["data"]
            info["non_null"] = sum(1 for d in data if d.get("value") is not None)
            times = {v["id"] for d in data for v in d["variable"] if v["concept"] == "Time"}
            info["freq"] = sorted({("Q" if "Q" in t else "M" if "M" in t else "A") for t in times})
            if not timings:
                save("sample_pol.json", body)
        except Exception as exc:  # noqa: BLE001 probe
            info["parse"] = f"{type(exc).__name__}: {str(exc)[:100]} {body[:200]!r}"
        print("TIMING", json.dumps(info))
        timings.append(info)
        time.sleep(3)
    out["timings"] = timings
    save("timings.json", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
