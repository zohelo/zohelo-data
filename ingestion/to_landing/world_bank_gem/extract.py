#!/usr/bin/env python3
"""World Bank GEM Landing: every Global Economic Monitor series (API source 15) for every economy it lists.

Route (docs/sources/world_bank_gem.md; decision of 12 Nov 2026: the World Bank API like world_bank_icp). The GEM
bulk file on DataBank (GemDataEXTR.zip) was last modified in March 2024 while the source was updated on
2026-09-08, so it is stale; the API serves the current data. A request for every economy (``country/all``) or for
several series at once does not finish (HTTP 524 after 300 s, Dev probes 43270092150, 43275104514, 43278796642),
while one series for 27 economies answered in about 70 s on 12 Nov and one series for 50 economies in 1.6 s on
30 Nov (Dev probe 46403920802; the API answers fast once it holds the page). So the request is one series for a
small batch of economies (#2904): the economies of the catalogue (220 on 30 Nov, countries and the World Bank's
groups) split by the first letter of their ISO alpha-3 code into ten fixed groups of at most 33 (``COUNTRY_GROUPS``),
so a new or removed economy changes one group only. Entity = one series × one group, every period (annual,
quarterly and monthly codes in one answer):
``/v2/sources/15/country/<ISO3;ISO3…>/series/<id>/time/all?format=json&per_page=50000``; entity name
``series_<id>__countries_<A-B>``. Version = the source's ``lastupdated`` date, so an entity is fetched again only
when the World Bank updates GEM (three small catalogue requests otherwise). A group without one value for a series
(every record null) is not landed and is counted as ``no_values``.

Layout (docs/landing.md): ``<root>/world_bank_gem/snapshot/data/<entity>/<version>__<ingested>.json`` + receipt.
The entities ``series_<id>`` of the first build (one series for the EU27 members) are no longer landed; Silver
reads the grouped entities only.

Modes: inspect (declared entities vs Landing: missing / stale / current), load (missing, then stale; unchanged
bytes are not written again; time-budgeted and resumable per entity, exit 2 when the budget ends first), verify
(every receipt has its data file, in Landing or the Archive). Polite access as the ICP extractor (its fetch: one
request at a time, a pause, bounded retries with backoff on 429/5xx and timeouts, an identifying User-Agent). An
entity that still fails is recorded and the others are landed; the run then exits 1, as it does when the catalogue
lists a series that ``SERIES`` does not declare (it is not landed until it is declared with its unit in Gold).
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import time
from typing import Any

import requests

from ingestion.common.r2 import archive_key, archived, get_with_backoff, req, s3
from ingestion.common.report import annotate, step_summary
from ingestion.to_landing.world_bank_icp.extract import USER_AGENT, as_json, fetch, put_new

SOURCE = "world_bank_gem"
SOURCE_ID = 15
API = "https://api.worldbank.org/v2"
PER_PAGE = 50000
PAUSE_SECONDS = 2.0
# Every series of source 15 (36 listed on 30 Nov 2026, Dev probe 46403920802), ids as in the API. Each one has its
# unit in the Gold build stage by rule (warehouse/entity/gold_world_bank_gem_build.sql); the curated stage
# (macro poc_world_bank_gem_series) builds eight of them.
SERIES = [
    "CORENS",  # core CPI, not seasonally adjusted
    "CORESA",  # core CPI, seasonally adjusted
    "CPTOTNSXN",  # CPI price, not seasonally adjusted
    "CPTOTSAXMZGY",  # CPI price, % y-o-y, median weighted, seasonally adjusted
    "CPTOTSAXN",  # CPI price, seasonally adjusted
    "CPTOTSAXNZGY",  # CPI price, % y-o-y (name: "not seas. adj."; definition: seasonally adjusted)
    "DMGSRMRCHNSCD",  # imports merchandise, customs, current US$, millions, not seasonally adjusted
    "DMGSRMRCHNSKD",  # imports merchandise, customs, constant US$, millions, not seasonally adjusted
    "DMGSRMRCHNSXD",  # imports merchandise, customs, price, US$, not seasonally adjusted
    "DMGSRMRCHSACD",  # imports merchandise, customs, current US$, millions, seasonally adjusted
    "DMGSRMRCHSAKD",  # imports merchandise, customs, constant US$, millions, seasonally adjusted
    "DMGSRMRCHSAXD",  # imports merchandise, customs, price, US$, seasonally adjusted
    "DPANUSLCU",  # official exchange rate, LCU per USD, period average
    "DPANUSSPB",  # exchange rate, new LCU per USD extended backward, period average
    "DPANUSSPF",  # exchange rate, old LCU per USD extended forward, period average
    "DSTKMKTXD",  # stock markets, US$
    "DSTKMKTXN",  # stock markets, LCU
    "DXGSRMRCHNSCD",  # exports merchandise, customs, current US$, millions, not seasonally adjusted
    "DXGSRMRCHNSKD",  # exports merchandise, customs, constant US$, millions, not seasonally adjusted
    "DXGSRMRCHNSXD",  # exports merchandise, customs, price, US$, not seasonally adjusted
    "DXGSRMRCHSACD",  # exports merchandise, customs, current US$, millions, seasonally adjusted
    "DXGSRMRCHSAKD",  # exports merchandise, customs, constant US$, millions, seasonally adjusted
    "DXGSRMRCHSAXD",  # exports merchandise, customs, price, US$, seasonally adjusted
    "IMPCOV",  # months import cover of foreign reserves
    "IPTOTNSKD",  # industrial production, constant US$
    "IPTOTSAKD",  # industrial production, constant US$, seasonally adjusted
    "NEER",  # nominal effective exchange rate
    "NYGDPMKTPSACD",  # GDP, current US$, millions, seasonally adjusted
    "NYGDPMKTPSACN",  # GDP, current LCU, millions, seasonally adjusted
    "NYGDPMKTPSAKD",  # GDP, constant 2010 US$, millions, seasonally adjusted
    "NYGDPMKTPSAKN",  # GDP, constant 2010 LCU, millions, seasonally adjusted
    "REER",  # real effective exchange rate
    "RETSALESSA",  # retail sales volume, index
    "TOT",  # terms of trade
    "TOTRESV",  # total reserves
    "UNEMPSA_",  # unemployment rate, percent
]
# Economies per request: the first letter of the ISO alpha-3 code, ten fixed groups (13 to 33 economies each on
# 30 Nov 2026; one series for 50 economies is 7 MB and well under one page of 50,000 records).
COUNTRY_GROUPS = ("A-B", "C-D", "E-F", "G-H", "I-K", "L-M", "N-P", "Q-S", "T-V", "W-Z")


def prefix(root: str) -> str:
    return f"{root.rstrip('/')}/{SOURCE}/snapshot/data/"


def version(session: requests.Session) -> tuple[str, list[str], list[str]]:
    """The source's lastupdated date, the series it lists (to fail loudly on a renamed series) and its economies."""
    address = f"{API}/sources/{SOURCE_ID}?format=json"
    meta = as_json(fetch(session, address)[0], address)
    token = meta[1][0]["lastupdated"].replace("-", "") + "T000000Z"
    listed: dict[str, list[str]] = {}
    for concept in ("series", "country"):
        time.sleep(PAUSE_SECONDS)
        address = f"{API}/sources/{SOURCE_ID}/{concept}?format=json&per_page=1000"
        listing = as_json(fetch(session, address)[0], address)
        if int(listing["total"]) > 1000:
            raise RuntimeError(f"GEM lists {listing['total']} {concept} codes, more than one page")
        listed[concept] = [v["id"] for c in listing["source"][0]["concept"] for v in c["variable"]]
    return token, listed["series"], listed["country"]


def group_of(country: str) -> str:
    """The fixed group of an ISO alpha-3 code (its first letter); an unexpected code fails loudly."""
    for group in COUNTRY_GROUPS:
        first, last = group.split("-")
        if first <= country[:1] <= last:
            return group
    raise RuntimeError(f"GEM economy code {country!r} fits no country group")


def groups(countries: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for country in sorted(set(countries)):
        out.setdefault(group_of(country), []).append(country)
    return out


def entity_name(series_id: str, group: str) -> str:
    return f"series_{series_id}__countries_{group}"


def series_url(series_id: str, countries: list[str]) -> str:
    joined = ";".join(countries)
    return f"{API}/sources/{SOURCE_ID}/country/{joined}/series/{series_id}/time/all?format=json&per_page={PER_PAGE}"


def landed(client, bucket: str, root: str) -> dict[str, list[dict[str, Any]]]:
    """Receipts in Landing by entity, newest (version, ingested) last (the first build's ``series_<id>`` too)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix(root)):
        for o in page.get("Contents", []):
            if o["Key"].endswith(".receipt.json"):
                body = {**json.loads(get_with_backoff(client, bucket, o["Key"])), "receipt_key": o["Key"]}
                out.setdefault(body["entity"], []).append(body)
    for rows in out.values():
        rows.sort(key=lambda r: (r["version_token"], r["ingested_at"]))
    return out


def state(rows: list[dict[str, Any]] | None, token: str) -> str:
    if not rows:
        return "missing"
    return "current" if rows[-1]["version_token"] >= token else "stale"


def land_entity(
    client, bucket: str, root: str, session, series_id: str, group: str, countries: list[str], token: str, held
) -> str:
    """One series for one country group; bytes equal to the newest landed copy are not written again."""
    time.sleep(PAUSE_SECONDS)
    entity = entity_name(series_id, group)
    address = series_url(series_id, countries)
    body, headers = fetch(session, address)
    parsed = as_json(body, address)
    if int(parsed["pages"]) != 1:
        raise RuntimeError(f"{entity}: {parsed['pages']} pages, expected one")
    values = sum(1 for record in parsed["source"]["data"] if record.get("value") is not None)
    if not values:  # nothing to load: Bronze would reject a file without one observation
        return "no_values"
    digest = sha256(body).hexdigest()
    before = held[-1] if held else None
    if before and before["sha256"] == digest:
        return "unchanged"
    ingested = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    key = f"{prefix(root)}{entity}/{token}__{ingested}.json"
    put_new(client, bucket, key, body, "application/json")
    receipt = {
        "schema_version": 2,
        "kind": "world_bank_gem_landing",
        "source_id": SOURCE,
        "entity": entity,
        "series_id": series_id,
        "country_group": group,
        "countries": countries,
        "records": int(parsed["total"]),
        "observations": values,
        "content": "snapshot",
        "area": "data",
        "source_kind": "world_bank_api_v2_json",
        "version_token": token,
        "ingested_at": ingested,
        "source_url": address,
        "sha256": digest,
        "size_bytes": len(body),
        "object": {"bucket": bucket, "key": key},
        "http": {"content_type": headers.get("Content-Type"), "last_modified": headers.get("Last-Modified")},
        "replaces_sha256": before["sha256"] if before else None,
        "code_sha": os.environ.get("GITHUB_SHA", ""),
    }
    put_new(
        client,
        bucket,
        key[: -len(".json")] + ".receipt.json",
        json.dumps(receipt, indent=2, sort_keys=True).encode(),
        "application/json",
    )
    return "landed_changed" if before else "landed_new"


def run_verify(client, bucket: str, root: str, held: dict[str, list]) -> dict[str, Any]:
    present = set()
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix(root)):
        present |= {o["Key"] for o in page.get("Contents", []) if not o["Key"].endswith(".receipt.json")}
    stored = archived(client, bucket, SOURCE)
    problems = [
        r["object"]["key"]
        for rows in held.values()
        for r in rows
        if r["object"]["key"] not in present
        and stored.get(r["sha256"], {}).get("key") != archive_key(SOURCE, r["sha256"], r["object"]["key"])
    ]
    return {
        "receipts": sum(len(v) for v in held.values()),
        "missing_data": len(problems),
        "missing_sample": problems[:10],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("inspect", "load", "verify"), required=True)
    parser.add_argument("--filter", default="", help="comma separated series ids (default: every declared series)")
    parser.add_argument("--budget-minutes", type=float, default=120)
    parser.add_argument("--landing-root", default="01_landing", help="Landing root (a zz_dev_ prefix in Dev trials)")
    args = parser.parse_args(argv)
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    held = landed(client, bucket, args.landing_root)
    if args.mode == "verify":
        summary: dict[str, Any] = {"mode": "verify", **run_verify(client, bucket, args.landing_root, held)}
        status = 1 if summary["missing_data"] else 0
    else:
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        token, listed, economies = version(session)
        unknown = [s for s in SERIES if s not in listed]
        if unknown:
            raise RuntimeError(f"GEM no longer lists the declared series {unknown}")
        undeclared = sorted(set(listed) - set(SERIES))
        wanted = {s.strip() for s in args.filter.split(",") if s.strip()}
        series = [s for s in SERIES if not wanted or s in wanted]
        by_group = groups(economies)
        plan = [(s, g) for s in series for g in COUNTRY_GROUPS if g in by_group]
        states = {(s, g): state(held.get(entity_name(s, g)), token) for s, g in plan}
        counts = Counter(states.values())
        summary = {
            "mode": args.mode,
            "source_version": token,
            "series": len(series),
            "economies": len(set(economies)),
            "entities": len(plan),
            "series_not_declared": undeclared,
            **counts,
        }
        status = 1 if undeclared else 0
        if args.mode == "load":
            deadline = time.monotonic() + args.budget_minutes * 60
            outcomes: Counter = Counter()
            failed: list[dict[str, str]] = []
            order = [k for k in plan if states[k] == "missing"] + [k for k in plan if states[k] == "stale"]
            for series_id, group in order:
                if time.monotonic() > deadline:
                    outcomes["not_started_time_budget"] += 1
                    continue
                entity = entity_name(series_id, group)
                try:
                    outcomes[
                        land_entity(
                            client,
                            bucket,
                            args.landing_root,
                            session,
                            series_id,
                            group,
                            by_group[group],
                            token,
                            held.get(entity),
                        )
                    ] += 1
                except RuntimeError as exc:  # one entity failing must not stop the others; recorded, run ends red
                    failed.append({"entity": entity, "error": str(exc)[:200]})
            summary.update(outcomes)
            summary["failed_entities"] = failed[:5]
            summary["failed_count"] = len(failed)
            if failed or undeclared:
                status = 1
            elif outcomes["not_started_time_budget"]:
                status = 2
    print(json.dumps(summary, sort_keys=True, default=str))
    annotate("error" if status == 1 else "notice", f"world_bank_gem landing {args.mode}", summary)
    step_summary(
        f"## world_bank_gem · landing {args.mode}\n\n```json\n{json.dumps(summary, indent=2, default=str)}\n```\n"
    )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
