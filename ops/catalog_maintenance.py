#!/usr/bin/env python3
"""Show, and with --apply set, the R2 Data Catalog maintenance settings.

Without arguments this only reads and annotates the settings. With --apply it turns the catalog's own snapshot
expiration and compaction off (D57): the hourly expiry job cost about 72,000 billed catalog requests a day.
The data policy (#822: keep only the current snapshot) is applied weekly by `ops/expire_snapshots --apply`, and
files the expired snapshots leave behind are removed by `ops/orphan_files --delete`.
"""

from __future__ import annotations

import argparse

import requests

from ingestion.common.entity_tables import SNAPSHOT_POLICY
from ingestion.common.r2 import req
from ingestion.common.report import annotate

API = "https://api.cloudflare.com/client/v4/accounts/{account}/r2-catalog/{bucket}"

# Design #875: compaction off. It rewrote files named after their Landing SHA-256 under other
# names, which broke the loaders' record of what is loaded (NBP doubled, #803; column scans).
COMPACTION_POLICY = {"state": "disabled"}


def call(method: str, url: str, headers: dict, body: dict | None = None) -> dict:
    """One API call as {status, result, errors}; network errors and non-JSON bodies are reported, not raised."""
    try:
        response = requests.request(method, url, headers=headers, json=body, timeout=30)
    except requests.RequestException as exc:
        return {"status": None, "result": None, "errors": [str(exc)[:300]]}
    try:
        payload = response.json()
    except ValueError:
        payload = {"errors": [response.text[:300]]}
    return {"status": response.status_code, "result": payload.get("result"), "errors": payload.get("errors")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="turn snapshot expiration (D57) and compaction (#875) off")
    args = parser.parse_args(argv)

    base = API.format(account=req("PLATFORM_ACCOUNT_ID"), bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"))
    headers = {"Authorization": f"Bearer {req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}"}
    out: dict = {}
    if args.apply:
        out["update"] = call(
            "POST",
            f"{base}/maintenance-configs",
            headers,
            {"snapshot_expiration": SNAPSHOT_POLICY, "compaction": COMPACTION_POLICY},
        )
    out["catalog"] = call("GET", base, headers)
    out["maintenance"] = call("GET", f"{base}/maintenance-configs", headers)
    failed = any(part["status"] != 200 for part in out.values())
    if args.apply and not failed:
        config = (out["maintenance"]["result"] or {}).get("maintenance_config", {})
        current = config.get("snapshot_expiration", {})
        mismatch = {key: current.get(key) for key, value in SNAPSHOT_POLICY.items() if current.get(key) != value}
        if (config.get("compaction") or {}).get("state") != COMPACTION_POLICY["state"]:
            mismatch["compaction"] = (config.get("compaction") or {}).get("state")
        if mismatch:
            out["policy_mismatch"] = mismatch
            failed = True
    annotate("error" if failed else "notice", "catalog maintenance", out)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
