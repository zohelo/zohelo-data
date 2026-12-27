"""Trial: does R2 bring stored tables back the way ops/stored_copy.py does it? Works only in the scratch namespace
zz_dev_storedcopy and the scratch folder of the same name, and removes both at the end."""

from __future__ import annotations

import json
from urllib.parse import urlparse

import pyarrow as pa

from ingestion.common.r2 import catalog, req, storage_client
from ops import stored_copy

SCRATCH = "zz_dev_storedcopy"
stored_copy.LAYERS = (SCRATCH,)
stored_copy.FOLDER = f"{SCRATCH}/"
stored_copy.build_used = lambda: False  # this trial builds nothing
ROWS = pa.table({"day": [f"2026-01-{n:02}" for n in range(1, 21)], "value": list(range(1, 21))})
NAMES = ("changed", "dropped", "replaced", "untouched")


def rows(cat, name):
    return cat.load_table((SCRATCH, name)).scan().to_arrow().sort_by("day").select(["day", "value"]).to_pylist()


def main() -> int:
    cat = catalog()
    places: set[str] = set()
    results: dict[str, object] = {}
    bad = False
    cat.create_namespace_if_not_exists(SCRATCH)
    try:
        for name in NAMES:
            table = cat.create_table((SCRATCH, name), schema=ROWS.schema)
            places.add(table.location())
            table.append(ROWS)
        results["save"] = stored_copy.save(cat, "trial-r2")
        one = cat.load_table((SCRATCH, "changed"))
        with one.update_schema() as change:
            change.delete_column("value")
        one.overwrite(pa.table({"day": ["2026-01-01"]}))
        cat.drop_table((SCRATCH, "dropped"))
        cat.drop_table((SCRATCH, "replaced"))
        other = cat.create_table((SCRATCH, "replaced"), schema=pa.schema([("other", pa.string())]))
        places.add(other.location())
        results["losses"] = stored_copy.losses(stored_copy.read("trial-r2"), stored_copy.today(cat))
        results["restore"] = stored_copy.restore(cat, "trial-r2")
        for name in NAMES:
            same = rows(cat, name) == ROWS.to_pylist()
            results[name] = "as it was" if same else "NOT as it was"
            bad |= not same
        cat.load_table((SCRATCH, "dropped")).append(ROWS)
        results["new rows after the return"] = len(rows(cat, "dropped")) == 40
        results["end"] = stored_copy.end(cat, "trial-r2")
        bad |= bool(results["restore"]["errors"]) or len(results["losses"]) < 3
    finally:
        for identifier in cat.list_tables(SCRATCH):
            cat.drop_table(identifier)
        cat.drop_namespace(SCRATCH)
        results["removed files"] = clean(places)
        text = json.dumps(results, default=str)
        print(text)
        print(f"::notice title=stored copy on R2::{text[:3500]}")
    return int(bad)


def clean(places: set[str]) -> int:
    """Deletes the files of the tables this script made, and its scratch folder."""
    client, count = storage_client(), 0
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    spots = [urlparse(p) for p in places]
    if any(s.netloc != bucket or len(s.path.strip("/")) < 20 for s in spots):
        raise SystemExit(f"unexpected places, nothing deleted: {sorted(places)}")
    for prefix in [s.path.strip("/") + "/" for s in spots] + [f"{SCRATCH}/"]:
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                client.delete_object(Bucket=bucket, Key=item["Key"])
                count += 1
    return count


if __name__ == "__main__":
    raise SystemExit(main())
