"""Drop the scratch namespaces of the P4 PR 4 trial (zz_dev_p4wa, zz_dev_p4wb, zz_dev_p4wc) and their objects.

Run 48469514571 left zz_dev_p4wa and zz_dev_p4wb with tables (drops failed silently). Every failure is printed here.
Scratch only; deleted before merge. python -m dev.p4w_cleanup
"""

from __future__ import annotations

import json
import time

from ingestion.common.r2 import catalog, req, s3

NAMESPACES = ("zz_dev_p4wa", "zz_dev_p4wb", "zz_dev_p4wc")


def drop(cat, client, ns: str) -> dict:
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    out = {"tables": 0, "errors": {}, "objects": 0}
    for attempt in range(12):
        listed = [t for t in cat.list_tables(ns)] if (ns,) in cat.list_namespaces() else []
        print(json.dumps({"ns": ns, "attempt": attempt, "tables_listed": len(listed)}), flush=True)
        if not listed:
            break
        for t in listed:
            try:
                cat.drop_table(t)
                out["tables"] += 1
            except Exception as exc:
                key = f"{type(exc).__name__}: {str(exc)[:200]}"
                out["errors"][key] = out["errors"].get(key, 0) + 1
                print(json.dumps({"drop": ".".join(t), "error": key}), flush=True)
            time.sleep(0.5)
        time.sleep(10 * (attempt + 1))
    for attempt in range(6):
        try:
            if (ns,) in cat.list_namespaces():
                cat.drop_namespace(ns)
        except Exception as exc:
            print(json.dumps({"drop_namespace": ns, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}), flush=True)
        if (ns,) not in cat.list_namespaces():
            break
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            out["objects"] += len(keys)
    out["namespace_left"] = (ns,) in cat.list_namespaces()
    out["tables_left"] = len(cat.list_tables(ns)) if out["namespace_left"] else 0
    return out


def main() -> int:
    cat, client = catalog(), s3()
    result = {ns: drop(cat, client, ns) for ns in NAMESPACES}
    text = json.dumps(result, separators=(",", ":"))[:3900]
    print(f"::notice title=p4w cleanup::{text}", flush=True)
    return 0 if not any(v["namespace_left"] for v in result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
