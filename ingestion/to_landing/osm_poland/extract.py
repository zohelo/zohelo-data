#!/usr/bin/env python3
"""OpenStreetMap Poland Landing: tag counts per voivodeship from the owner's release of the 16 Geofabrik extracts.

Route (owner decision O49, docs/sources/osm_poland.md, register CD-027): the owner downloads the 16 voivodeship
extracts of Geofabrik (``europe/poland/<voivodeship>-latest.osm.pbf``) in a browser and attaches them to a GitHub
release of this repository tagged ``osm-poland-YYYY-MM`` (assets named ``<voivodeship>-<YYMMDD>.osm.pbf``, YYMMDD =
the extract's date). Landing reads only that release (GitHub API and the asset downloads of this repository); it never
contacts Geofabrik or any OpenStreetMap server.

The newest ``osm-poland-*`` release (by tag; pre-releases count) must hold exactly the 16 voivodeship files, each
once and all of one date, else the run fails and lands nothing. Per voivodeship (entity ``counts_<voivodeship>``,
version = the extract date): the asset is downloaded to a temporary file (size checked against the release), read once
with DuckDB spatial ``ST_ReadOSM``, and reduced before Landing to the number of OSM objects (nodes, ways, relations)
per tag key of KEYS and value as tagged; the PBF itself is never stored. Written only when the asset (id, size) is not
landed yet and the reduced bytes differ from the newest copy. One download at a time.
Modes: inspect (the release vs Landing, no download, no writes), load, verify.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any

import requests

from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.patterns import bulk_file

SOURCE = "osm_poland"
REPOSITORY = "zohelo/zohelo-data"
RELEASES = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
TAG = re.compile(r"^osm-poland-(\d{4})-(\d{2})$")
ASSET = re.compile(r"^([a-z-]+)-(\d{6})\.osm\.pbf$")
VOIVODESHIPS = {  # Geofabrik file name -> TERC code of the voivodeship
    "dolnoslaskie": "02", "kujawsko-pomorskie": "04", "lubelskie": "06", "lubuskie": "08", "lodzkie": "10",
    "malopolskie": "12", "mazowieckie": "14", "opolskie": "16", "podkarpackie": "18", "podlaskie": "20",
    "pomorskie": "22", "slaskie": "24", "swietokrzyskie": "26", "warminsko-mazurskie": "28", "wielkopolskie": "30",
    "zachodniopomorskie": "32",
}  # fmt: skip
# Closed list of counted tag keys (docs/sources/osm_poland.md): features people, services and infrastructure. Free-text
# keys (name, addr:*, opening_hours, …) are never read.
KEYS = [
    "amenity", "building", "craft", "emergency", "healthcare", "highway", "historic", "landuse", "leisure", "man_made",
    "natural", "office", "power", "public_transport", "railway", "shop", "sport", "tourism",
]  # fmt: skip
TIMEOUT = (30, 300)
RETRIES = 3


def entity(name: str) -> str:
    return "counts_" + name.replace("-", "_")


def specs() -> list[dict[str, Any]]:
    """The 16 entities (one per voivodeship), for the shared verify and the Bronze loader."""
    return [{"entity": entity(name), "format": "json"} for name in VOIVODESHIPS]


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": bulk_file.USER_AGENT, "Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    return s


def newest_release(s: requests.Session) -> dict[str, Any]:
    """The newest osm-poland-YYYY-MM release and its 16 assets, checked; RuntimeError on any other shape."""
    r = s.get(RELEASES, timeout=TIMEOUT)
    r.raise_for_status()
    found = [x for x in r.json() if TAG.match(x.get("tag_name", "")) and not x.get("draft")]
    if not found:
        raise RuntimeError("no osm-poland-YYYY-MM release")
    release = max(found, key=lambda x: x["tag_name"])
    assets, dates, other = {}, set(), []
    for a in release.get("assets", []):
        m = ASSET.match(a["name"])
        if not m or m.group(1) not in VOIVODESHIPS:
            other.append(a["name"])
            continue
        if m.group(1) in assets:
            raise RuntimeError(f"{release['tag_name']}: two files for {m.group(1)}")
        dates.add(m.group(2))
        assets[m.group(1)] = {"id": a["id"], "name": a["name"], "size": a["size"], "date": m.group(2),
                              "url": a["browser_download_url"], "api_url": a["url"]}  # fmt: skip
    missing = sorted(set(VOIVODESHIPS) - set(assets))
    if missing or other or len(dates) != 1:
        raise RuntimeError(
            f"{release['tag_name']}: missing {missing}, unknown files {other[:5]}, dates {sorted(dates)}"
        )
    date = dates.pop()
    datetime.strptime(date, "%y%m%d")  # a real date, else ValueError
    return {"tag": release["tag_name"], "id": release["id"], "date": date, "assets": assets}


def version(date: str) -> str:
    return datetime.strptime(date, "%y%m%d").strftime("%Y%m%dT000000Z")


def download(s: requests.Session, asset: dict[str, Any], path: Path) -> str:
    """The asset to a local file through the API (octet-stream), size checked; returns its SHA-256."""
    for attempt in range(RETRIES):
        digest, size = sha256(), 0
        try:
            with s.get(
                asset["api_url"], headers={"Accept": "application/octet-stream"}, stream=True, timeout=TIMEOUT
            ) as r:
                r.raise_for_status()
                with path.open("wb") as handle:
                    for block in r.iter_content(8 << 20):
                        handle.write(block)
                        digest.update(block)
                        size += len(block)
            if size != asset["size"]:
                raise RuntimeError(f"{asset['name']}: {size} of {asset['size']} bytes")
            return digest.hexdigest()
        except (requests.RequestException, RuntimeError) as exc:
            if attempt == RETRIES - 1:
                raise RuntimeError(f"{asset['name']}: {type(exc).__name__}: {str(exc)[:200]}") from exc
            time.sleep(30 * (attempt + 1))
    raise RuntimeError("unreachable")


def count(path: Path) -> dict[str, Any]:
    """Objects per kind x tag key (KEYS) x value, and objects read per kind, from one PBF (DuckDB spatial)."""
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    con.execute(
        "create temp table osm as select kind::varchar as kind, tags from st_readosm(?) where kind <> 'changeset'",
        [str(path)],
    )
    totals = dict(con.execute("select kind, count(*) from osm group by 1 order by 1").fetchall())
    rows = con.execute(
        """select kind, e.key, e.value, count(*) as objects
           from (select kind, unnest(map_entries(tags)) as e from osm where tags is not null)
           where e.key in (select unnest(?)) and e.value is not null and e.value <> ''
           group by all order by 2, 3, 1""",
        [KEYS],
    ).fetchall()
    con.close()
    return {"totals": totals, "rows": [[k, key, value, int(n)] for k, key, value, n in rows]}


def document(name: str, release: dict[str, Any], counted: dict[str, Any]) -> bytes:
    asset = release["assets"][name]
    body = {"source": SOURCE, "voivodeship": name, "terc": VOIVODESHIPS[name], "release": release["tag"],
            "file": asset["name"], "extract_date": datetime.strptime(asset["date"], "%y%m%d").date().isoformat(),
            "keys": KEYS, "objects_read": counted["totals"], "fields": ["kind", "key", "value", "objects"],
            "rows": counted["rows"]}  # fmt: skip
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def run(mode: str, landing_root: str) -> int:
    from ingestion.common.r2 import req, s3

    client, bucket, s = s3(), req("STORAGE_LANDING_BUCKET_NAME"), session()
    started = time.monotonic()
    summary: dict[str, Any] = {"source": SOURCE, "mode": mode, "outcomes": {}, "failed": []}
    try:
        release = newest_release(s)
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        summary["failed"].append(f"release: {type(exc).__name__}: {str(exc)[:300]}")
        release = None
    if release:
        summary.update({"release": release["tag"], "extract_date": release["date"]})
        for name, asset in release["assets"].items():
            spec = {"entity": entity(name), "format": "json"}
            folder = bulk_file.prefix(SOURCE, spec["entity"], landing_root)
            held = bulk_file.landed(client, bucket, folder)
            same = [r for r in held if (r.get("detail") or {}).get("asset_id") == asset["id"]
                    and (r.get("detail") or {}).get("asset_size") == asset["size"]]  # fmt: skip
            if same:
                outcome = "current"
            elif mode == "inspect":
                outcome = "stale" if held else "missing"
            else:
                try:
                    outcome = land(client, bucket, s, release, name, spec, held, landing_root)
                except (requests.RequestException, RuntimeError, ValueError) as exc:
                    summary["failed"].append(f"{name}: {type(exc).__name__}: {str(exc)[:300]}")
                    break  # one failure stops the run; the next run continues with what is missing
            summary["outcomes"][outcome] = summary["outcomes"].get(outcome, 0) + 1
    summary["seconds"] = round(time.monotonic() - started)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True), flush=True)
    annotate("error" if summary["failed"] else "notice", f"{SOURCE} landing {mode}", summary)
    step_summary(f"## {SOURCE} · landing {mode}\n\n```json\n{json.dumps(summary, indent=2, ensure_ascii=False)}\n```\n")
    return 1 if summary["failed"] else 0


def land(client, bucket: str, s, release: dict, name: str, spec: dict, held: list, landing_root: str) -> str:
    asset = release["assets"][name]
    with tempfile.TemporaryDirectory(prefix=f"zohelo-{SOURCE}-") as temporary:
        pbf = Path(temporary) / "extract.osm.pbf"
        raw_digest = download(s, asset, pbf)
        body = document(name, release, count(pbf))
        pbf.unlink()
        digest = sha256(body).hexdigest()
        if held and held[-1]["sha256"] == digest:
            return "unchanged"
        path = Path(temporary) / "counts.json"
        path.write_bytes(body)
        bulk_file.check_format(path, "json")
        bulk_file.put_landed(
            client,
            bucket,
            SOURCE,
            spec,
            path,
            held,
            {
                "sha256": digest,
                "size_bytes": len(body),
                "version_token": version(asset["date"]),
                "ingested_at": bulk_file.stamp(datetime.now(UTC)),
            },
            {"version_basis": "extract date in the file name", "source_url": asset["url"], "final_url": None},
            {
                "pattern": "osm_release_counts",
                "format": "json",
                "reduced": "tag counts (KEYS) per kind, key, value",
                "release": release["tag"],
                "asset_id": asset["id"],
                "asset_name": asset["name"],
                "asset_size": asset["size"],
                "asset_sha256": raw_digest,
            },
            landing_root,
        )
    return "landed_changed" if held else "landed_new"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=["inspect", "load", "verify"], required=True)
    parser.add_argument("--landing-root", default="01_landing")
    args = parser.parse_args(argv)
    if args.mode == "verify":  # every receipt has its file in Landing or the Archive (bulk_file pattern)
        return bulk_file.main(SOURCE, "verify", landing_root=args.landing_root, specs=specs())
    return run(args.mode, args.landing_root)


if __name__ == "__main__":
    raise SystemExit(main())
