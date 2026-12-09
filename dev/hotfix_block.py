"""Dev check of the gold_series.sql hotfix (deleted before merge): a few real blocks of gus_bdl and gus_dbw built
into scratch zz_dev_hf with this branch's observations.py, then the scratch is removed. python -m dev.hotfix_block"""

from __future__ import annotations

import contextlib
import json
import time

from ingestion.common.r2 import catalog, req, s3
from warehouse import observations as obs

NS = "zz_dev_hf"
BLOCKS = {"gus_bdl": ["P1312", "P1355", "P2630"], "gus_dbw": ["1493_1204_93_4", "569_469_207_4"]}


def cleanup(cat, client, ns: str = NS) -> dict:
    NS = ns  # noqa: N806 - the scratch namespace to remove
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    gone = {"tables": 0, "objects": 0}
    for _ in range(3):
        listed = [t[1] for t in cat.list_tables(NS)] if (NS,) in cat.list_namespaces() else []
        if not listed:
            break
        for name in listed:
            with contextlib.suppress(Exception):
                cat.drop_table((NS, name))
                gone["tables"] += 1
        time.sleep(5)
    for _ in range(6):  # a namespace emptied a moment ago can refuse the drop: wait and try again
        with contextlib.suppress(Exception):
            cat.drop_namespace(NS)
        if (NS,) not in cat.list_namespaces():
            break
        for name in [t[1] for t in cat.list_tables(NS)]:
            with contextlib.suppress(Exception):
                cat.drop_table((NS, name))
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    gone["objects_left"] = sum(
        len(p.get("Contents", []))
        for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/")
    )
    gone["namespace_left"] = (NS,) in cat.list_namespaces()
    return gone



def main() -> int:
    cat, client = catalog(), s3()
    ok = True
    try:
        print("::notice title=hotfix cleanup before::" + json.dumps(cleanup(cat, client)), flush=True)
        for source, blocks in BLOCKS.items():
            out = obs.run(["--source", source, "--trial", NS, "--minutes", "60", "--only", *blocks])
            keep = {k: out.get(k) for k in ("result", "built", "rows", "series", "combinations", "rejected", "failed",
                                            "failed_blocks", "rejected_blocks", "series_by_sex_match")}
            ok = ok and out.get("failed") == 0 and (out.get("built") or 0) > 0
            print(f"::notice title=hotfix {source}::" + json.dumps(keep, default=str)[:3500], flush=True)
    finally:
        print("::notice title=hotfix cleanup::" + json.dumps(cleanup(cat, client)), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
