"""Read-only check, temporary: did the latest-only prune drop data when a newest file was rejected?"""
from __future__ import annotations

from collections import Counter
import json

from pyiceberg.exceptions import NoSuchTableError

from ingestion.common.bronze_files import SOURCE_TABLES, loaded_hashes, retry
from ingestion.common.latest import keep_digests
from ingestion.common.lineage import accumulating
from ingestion.common.r2 import catalog, landing_objects, req, s3, sources
from ingestion.common.report import annotate


def main() -> int:
    client, bucket, cat = s3(), req("STORAGE_LANDING_BUCKET_NAME"), catalog()
    summary: Counter = Counter()
    hits, errors = [], []
    for source in sorted(sources()):
        if accumulating(source) or source not in SOURCE_TABLES:
            continue
        tables, rejections = SOURCE_TABLES[source]
        try:
            rows = []
            for table_id in rejections:
                try:
                    table = retry(lambda t=table_id: cat.load_table(t), "load")
                except NoSuchTableError:
                    continue
                if table.current_snapshot() is not None:
                    rows += table.scan().to_arrow().to_pylist()
            summary["sources_checked"] += 1
            if not rows:
                continue
            summary["sources_with_rejections"] += 1
            meta = landing_objects(client, bucket, source)
            keep = keep_digests(meta)
            current = [r for r in rows if r["raw_sha256"] in keep]
            past = len(rows) - len(current)
            summary["past_rejections"] += past
            if not current:
                continue
            held = {}
            for table_id in tables:
                try:
                    held[".".join(table_id)] = loaded_hashes(cat.load_table(table_id))
                except NoSuchTableError:
                    continue
            everywhere = set().union(*held.values()) if held else set()
            for r in current:
                digest = r["raw_sha256"]
                if digest in everywhere:
                    continue
                places = {(p["area"], p["entity"]) for p in meta[digest].get("snapshot_paths", [])}
                older = {
                    d: item for d, item in meta.items()
                    if d != digest and any((p["area"], p["entity"]) in places for p in item.get("snapshot_paths", []))
                }
                hits.append({
                    "source": source,
                    "entity": sorted(e for _, e in places),
                    "older_files": len(older),
                    "older_in_bronze": len(set(older) & everywhere),
                    "older_in_landing": sum(bool(i.get("present")) for i in older.values()),
                    "error": str(r.get("error"))[:120],
                    "recorded_at": str(r.get("recorded_at"))[:19],
                })
        except Exception as exc:  # report and go on: one source must not hide the others
            errors.append({"source": source, "error": f"{type(exc).__name__}: {exc}"[:200]})
    summary["newest_rejected"] = len(hits)
    summary["data_gone"] = sum(h["older_files"] > 0 and h["older_in_bronze"] == 0 for h in hits)
    annotate("notice", "rejected newest: summary", {**summary, "errors": len(errors)})
    per = Counter((h["source"], h["older_files"] > 0 and not h["older_in_bronze"]) for h in hits)
    annotate("notice", "rejected newest: per source", sorted([s, gone, n] for (s, gone), n in per.items()))
    for line in hits[:400]:
        print(json.dumps(line, default=str), flush=True)
    for line in errors:
        print(json.dumps(line), flush=True)
    annotate("notice", "rejected newest: errors", errors[:15])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
