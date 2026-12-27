"""Read-only trial for PR 3778: decode held PDF files of every source that uses pypdf with the current and the new
version and compare the rows. Reads Landing/Archive objects only; no catalog request, no write."""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import pickle
import subprocess
import sys

NEW = "7.2.0"
SOURCES = ["pzh_epimeld", "uprp_statistics", "nid_monuments"]
PER_SOURCE = 20
WORK = Path("/tmp/pypdf_trial")


def decode_all(out: str) -> None:
    import pypdf

    print("pypdf", pypdf.__version__, flush=True)
    for source in SOURCES:
        package = importlib.import_module(f"ingestion.to_bronze.{source}")
        if not hasattr(package, "decode"):
            package = importlib.import_module(f"ingestion.to_bronze.{source}.load")
        result = {}
        for name in sorted((WORK / source).glob("*.json")):
            receipt = json.loads(name.read_text())
            try:
                rows = package.decode(name.with_suffix(".pdf").read_bytes(), receipt).to_pylist()
            except Exception as exc:
                rows = f"{type(exc).__name__}: {exc}"[:300]
            result[receipt["entity"]] = rows
        (WORK / f"{source}.{out}").write_bytes(pickle.dumps(result))


def download() -> None:
    from ingestion.common import bulk_bronze, r2

    client, bucket = r2.s3(), r2.req("STORAGE_LANDING_BUCKET_NAME")
    for source in SOURCES:
        keys = []
        for page in client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=f"01_landing/{source}/snapshot/data/"
        ):
            keys += [i["Key"] for i in page.get("Contents", []) if i["Key"].endswith(".receipt.json")]
        newest = {}
        for key in sorted(keys):  # the newest copy of each entity
            newest[key.split("/")[4]] = key
        entities = sorted(newest)
        step = max(1, len(entities) // PER_SOURCE)
        picked = sorted({*entities[::step][: PER_SOURCE - 1], *entities[-1:]})
        folder = WORK / source
        folder.mkdir(parents=True, exist_ok=True)
        n = 0
        for entity in picked:
            receipt = json.loads(client.get_object(Bucket=bucket, Key=newest[entity])["Body"].read())
            body = bulk_bronze.read_raw(client, bucket, source, receipt)
            if body.startswith(b"%PDF"):
                (folder / f"{n}.json").write_text(json.dumps(receipt))
                (folder / f"{n}.pdf").write_bytes(body)
                n += 1
        print(f"{source}: {len(entities)} entities held, {n} PDF files taken", flush=True)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "decode":
        decode_all(sys.argv[2])
        return 0
    download()
    target = WORK / "new"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--target", str(target),
                    f"pypdf=={NEW}"], check=True)  # fmt: skip
    jobs = []
    for out, path in (("old", "."), ("new", f"{target}:.")):
        code = "import sys; from dev.pypdf_compare_trial import decode_all; decode_all(sys.argv[1])"
        jobs.append(subprocess.Popen([sys.executable, "-c", code, out], env={**os.environ, "PYTHONPATH": path}))
    if any([job.wait() for job in jobs]):
        return 1
    for source in SOURCES:
        old, new = (pickle.loads((WORK / f"{source}.{v}").read_bytes()) for v in ("old", "new"))
        for entity, a in old.items():
            b = new[entity]
            if isinstance(a, str) or isinstance(b, str):
                print(f"{source} {entity}: {'SAME ERROR' if a == b else 'DIFFERENT'} old={a if isinstance(a, str) else len(a)}"
                      f" new={b if isinstance(b, str) else len(b)}")  # fmt: skip
                continue
            changed = [{k: (x[k], y[k]) for k in x if x[k] != y[k]} for x, y in zip(a, b, strict=False) if x != y]
            state = "SAME" if a == b else "DIFFERENT"
            print(f"{source} {entity}: {state} rows {len(a)} -> {len(b)}, changed {len(changed)}")
            fields: dict[str, int] = {}
            real = []
            for c in changed:
                for k, (x, y) in c.items():
                    fields[k] = fields.get(k, 0) + 1
                    if "".join(str(x).split()) != "".join(str(y).split()):  # more than white space
                        real.append((k, x, y))
            print("     fields", fields, "beyond white space:", len(real), real[:5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
