"""Read-only: list every 00_manual/ object in both buckets (key, size, date) and parse the newest UOKiK export's
shape. Prints counts only, never entry text (parties can be natural persons)."""
import json, os
from ingestion.common.r2 import storage_client

c = storage_client()
found = []
for env in ("STORAGE_LANDING_BUCKET_NAME", "STORAGE_LAKEHOUSE_BUCKET_NAME"):
    bucket = os.environ.get(env, "")
    if not bucket:
        continue
    for prefix in ("00_manual/", "01_landing/uokik_decisions/", ""):
        resp = c.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=1000) if prefix else None
        if prefix:
            for o in resp.get("Contents", []):
                print(f"::notice title={env}::{o['Key']} {o['Size']} {o['LastModified']:%Y-%m-%dT%H:%MZ}")
                found.append((bucket, o))
    # also look for a json uploaded at the top level or under a uokik-like name
    resp = c.list_objects_v2(Bucket=bucket, MaxKeys=1000, Delimiter="/")
    tops = [p["Prefix"] for p in resp.get("CommonPrefixes", [])] + [o["Key"] for o in resp.get("Contents", [])]
    print(f"::notice title={env} top level::{tops[:40]}")
js = [(b, o) for b, o in found if "uokik" in o["Key"].lower() and o["Key"].endswith(".json")]
if js:
    b, o = max(js, key=lambda x: x[1]["LastModified"])
    d = json.loads(c.get_object(Bucket=b, Key=o["Key"])["Body"].read())
    e = d.get("viewentry", [])
    docs = sum(1 for x in e if x.get("@unid") and len(str(x["@position"]).split(".")) == 3)
    print(f"::notice title=uokik export::key={o['Key']} entries={len(e)} decisions={docs} toplevel={d.get('@toplevelentries')} timestamp={d.get('@timestamp')}")
else:
    print("::warning title=uokik export::no UOKiK .json under 00_manual/ in either bucket")
