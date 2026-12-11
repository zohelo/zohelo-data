"""Dev trial of #3689: blocks whose every valued row has a period the calendar cannot place are explained exclusions.

Scratch only: namespace and prefix zz_dev_t3689, removed at the start and at the end. Reads production Silver and the
Gold lookups (read-only). Never writes production, never dispatches a Pipeline run.

1. Run 1: eurostat TEN00001, ENV_WAT_LTAA (expected: excluded), TUS_20LOC (expected: rejected), TEC00001 (built).
2. The scratch rejected table's rows (entity, error).
3. Run 2: the same filter: nothing to build; plan reads the error column (excluded_earlier 2, rejected_earlier 1).
4. A record with the error of before #3689 appended for ENV_WAT_LTAA (newest): run 3 checks it again, it is
   excluded again, and with only an exclusion the run annotation stays a notice.
5. Read-only: completeness("eurostat") of production (plan with create=False).

Deleted before merge. python -m dev.t3689_exclusions
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import tempfile
import time
import traceback

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import catalog, req, s3
from warehouse import observations as obs

NS = "zz_dev_t3689"
BLOCKS = ["TEN00001", "ENV_WAT_LTAA", "TUS_20LOC", "TEC00001"]
ANNOTATIONS: list[tuple[str, str]] = []
KEYS = (
    "result",
    "todo",
    "built",
    "rows",
    "rows_in_facts",
    "series",
    "silver_rows",
    "remaining",
    "rejected",
    "rejected_blocks",
    "rejected_earlier",
    "blocks_excluded",
    "excluded_rows",
    "excluded_blocks",
    "excluded_earlier",
    "failed",
    "failed_blocks",
    "minutes",
)


def log(title: str, data) -> None:
    print(f"=== BEGIN {title}\n{json.dumps(data, default=str, indent=1)}\n=== END {title}", flush=True)


def note(title: str, data) -> None:
    log(title, data)
    text = json.dumps(data, default=str, separators=(",", ":"))[:3880]
    print(f"::notice title={title}::" + text.replace("%", "%25").replace("\n", "%0A"), flush=True)


def cleanup(cat, client) -> dict:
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
    for _ in range(6):
        with contextlib.suppress(Exception):
            cat.drop_namespace(NS)
        if (NS,) not in cat.list_namespaces():
            break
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


def run(label: str, blocks: list[str]) -> dict:
    ANNOTATIONS.clear()
    out = obs.run(["--source", "eurostat", "--trial", NS, "--minutes", "40", "--workers", "2", "--only", *blocks])
    brief = {k: out.get(k) for k in KEYS}
    brief["annotations"] = list(ANNOTATIONS)
    brief["coverage"] = out.get("coverage")
    note(f"t3689 {label}", brief)
    return out


def rejected_rows(cat) -> list[dict]:
    table = cat.load_table((NS, obs.REJECTED[1]))
    rows = table.scan().to_arrow().to_pylist()
    return [{k: r[k] for k in ("entity", "raw_sha256", "error", "recorded_at")} for r in rows]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="t3689"))
    os.environ["DUCKDB_TEMP_DIRECTORY"] = str(tmp)
    original = obs.annotate

    def annotate(level, title, data):
        ANNOTATIONS.append((level, title))
        original(level, title, data)

    obs.annotate = annotate
    cat, client = catalog(), s3()
    status = 0
    try:
        log("cleanup before", cleanup(cat, client))
        listed = obs.silver_blocks(cat, "eurostat")
        note("t3689 0 silver", {b: {k: listed.get(b, {}).get(k) for k in ("rows", "bytes")} for b in BLOCKS})
        run("1 run", BLOCKS)
        first = rejected_rows(cat)
        log("rejected table after run 1", first)
        run("2 rerun", BLOCKS)
        env = next(r for r in first if r["entity"] == "eurostat:ENV_WAT_LTAA")
        bf.record_rejections(
            cat,
            (NS, obs.REJECTED[1]),
            [
                {
                    "entity": env["entity"],
                    "raw_sha256": env["raw_sha256"],
                    "landing_key": "",
                    "error": obs.EMPTY,
                    "recorded_at": datetime.now(UTC),
                    "code_sha": "legacy-trial",
                }
            ],
        )
        run("3 legacy recheck", BLOCKS)
        note(
            "t3689 rejected table",
            [{**r, "raw_sha256": r["raw_sha256"][-40:]} for r in rejected_rows(cat)],
        )
        try:
            log("completeness production (read-only)", obs.completeness("eurostat"))
        except Exception as exc:
            log("completeness error", {"error": f"{type(exc).__name__}: {exc}"[:800]})
    except Exception:
        status = 1
        log("error", traceback.format_exc()[-3000:])
    finally:
        log("cleanup after", cleanup(cat, client))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
