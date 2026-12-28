#!/usr/bin/env python3
"""archive.prune: apply a source's Archive retention policy.

Policy in ingestion/sources/<source>.yaml, e.g.::

    archive_policy:
      retention: {keep_latest: 1, keep_days: 90}
      prune: report          # report | delete

Snapshot sources: an Archive file is kept when it is one of the ``keep_latest`` newest
versions of its entity, when it was ingested within ``keep_days``, when Bronze still
holds it, when it is still in Landing, or when nothing tells its version (kept and
reported). Everything else is deleted when ``prune: delete`` and the owner has given a
written yes for the source in ingestion/common/retention_yes.yaml; receipts are never
deleted. ``prune: report`` only reports. Sources without ``retention`` keep everything
(delta / append-only raw is never pruned by default).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

import yaml

from ingestion.common.r2 import archived, landing_objects, req, s3, sources
from ingestion.common.report import annotate, step_summary

YES_FILE = Path(__file__).with_name("retention_yes.yaml")
Versions = dict[tuple[str, str], list[tuple[str, str, str]]]


@dataclass
class Facts:
    """What is known about the Archive files of one source."""

    latest: set[str]
    in_bronze: set[str]
    present: set[str]
    newest_ingest: dict[str, datetime]


def bronze_hashes(source: str) -> set[str]:
    from ingestion.common.bronze_files import SOURCE_TABLES, proven_hashes

    return proven_hashes(source)[0] if source in SOURCE_TABLES else set()


def old_receipts(client, bucket: str, source: str) -> dict[str, list[dict[str, Any]]]:
    """Receipts of retired Landing layouts kept in the Archive (05_archive/<s>/landing_receipts_*/)."""
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix=f"05_archive/{source}/landing_receipts_"
    ):
        keys += [o["Key"] for o in page.get("Contents", []) if o["Key"].endswith(".json")]

    def read(key: str):
        body = json.loads(client.get_object(Bucket=bucket, Key=key)["Body"].read())
        digest = body.get("sha256") or body.get("raw_sha256")
        entity = body.get("dataset_code") or body.get("dataset_id") or key.split("/")[-2]
        version = str(body.get("version_token") or body.get("eurostat_version") or key.rsplit("/", 1)[1].split(".")[0])
        ingested = str(body.get("ingested_at") or body.get("retrieved_at_utc") or body.get("downloaded_at") or "")
        return digest, {"receipt": key, "entity": entity, "version": version, "ingested": ingested}

    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    with ThreadPoolExecutor(max_workers=16) as pool:
        for digest, info in pool.map(read, keys):
            if digest:
                out[digest].append(info)
    return out


def ingested_time(value: str) -> datetime | None:
    for fmt in ("%Y%m%dT%H%M%SZ",):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None


def yes_keep(source: str) -> int:
    """The keep_last of the owner's written yes for a source; 0 when there is no valid yes."""
    try:
        found = yaml.safe_load(YES_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return 0
    entry = found.get(source) if isinstance(found, dict) else None
    if not isinstance(entry, dict):
        return 0
    keep = entry.get("keep_last")
    if not isinstance(keep, int) or isinstance(keep, bool) or keep < 1:
        return 0
    try:
        date.fromisoformat(str(entry.get("yes_on")))
    except ValueError:
        return 0
    return keep


def policy_numbers(retention: dict[str, Any]) -> tuple[int, float]:
    """The keep_latest and keep_days of a retention policy, checked."""
    latest, days = retention.get("keep_latest", 1), retention.get("keep_days", 90)
    if not isinstance(latest, int) or latest < 1 or not isinstance(days, (int, float)) or days < 0:
        raise ValueError(f"retention needs keep_latest >= 1 and keep_days >= 0: {retention}")
    return latest, float(days)


def known_versions(meta: dict[str, dict[str, Any]], legacy: dict[str, list[dict[str, Any]]]) -> Versions:
    """Every known version: (area, entity) -> [(version, ingested, digest)]."""
    versions: Versions = defaultdict(list)
    for digest, item in meta.items():
        for path in item.get("snapshot_paths", []):
            versions[(path["area"], path["entity"])].append((path["version"], path["ingested"], digest))
    for digest, infos in legacy.items():
        for info in infos:
            versions[("data", info["entity"])].append((info["version"], info["ingested"], digest))
    return versions


def latest_digests(versions: Versions, keep_latest: int) -> set[str]:
    """The digests of the newest keep_latest versions of every entity."""
    latest: set[str] = set()
    for rows in versions.values():
        newest = sorted(set(rows), key=lambda r: (r[0], r[1]), reverse=True)
        kept_versions = []
        for version, _ingested, digest in newest:
            if version not in kept_versions:
                kept_versions.append(version)
            if len(kept_versions) > keep_latest:
                break
            latest.add(digest)
    return latest


def newest_ingests(versions: Versions) -> dict[str, datetime]:
    """The newest known ingest time of every digest."""
    newest_ingest: dict[str, datetime] = {}
    for rows in versions.values():
        for _version, ingested, digest in rows:
            when = ingested_time(ingested)
            if when and (digest not in newest_ingest or when > newest_ingest[digest]):
                newest_ingest[digest] = when
    return newest_ingest


def reason_of(digest: str, facts: Facts, cutoff: datetime) -> str:
    """Why an Archive file is kept, or "to_prune" when no rule keeps it."""
    if digest in facts.latest:
        return "kept_latest_version"
    if digest in facts.in_bronze:
        return "kept_in_bronze"
    if digest in facts.present:
        return "kept_still_in_landing"
    when = facts.newest_ingest.get(digest)
    if when is None:
        return "kept_version_unknown"
    if when >= cutoff:
        return "kept_within_days"
    return "to_prune"


def sort_archive(
    stored: dict[str, dict[str, Any]], facts: Facts, cutoff: datetime
) -> tuple[Counter[str], list[tuple[str, dict[str, Any]]]]:
    """Give every Archive file its reason; return the counts and the files to prune."""
    reasons: Counter[str] = Counter()
    doomed: list[tuple[str, dict[str, Any]]] = []
    for digest, obj in stored.items():
        reason = reason_of(digest, facts, cutoff)
        reasons[reason] += 1
        if reason == "to_prune":
            doomed.append((digest, obj))
    return reasons, doomed


def delete_files(client: Any, bucket: str, doomed: list[tuple[str, dict[str, Any]]]) -> int:
    """Delete the Archive files of doomed; receipts are never listed here. Returns how many went."""
    keys = [obj["key"] for _, obj in doomed]
    for start in range(0, len(keys), 1000):
        batch = keys[start : start + 1000]
        response = client.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True})
        if response.get("Errors"):
            raise RuntimeError(f"delete failed: {response['Errors'][:3]}")
    return len(keys)


def prune(source: str, keep_latest: int, keep_days: float, apply: bool) -> dict[str, Any]:
    """Find the Archive files that no rule keeps, delete them when apply is set, and return the summary."""
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    meta = landing_objects(client, bucket, source)
    stored = archived(client, bucket, source)
    versions = known_versions(meta, old_receipts(client, bucket, source))
    facts = Facts(
        latest=latest_digests(versions, keep_latest),
        in_bronze=bronze_hashes(source),
        present={digest for digest, item in meta.items() if item.get("present")},
        newest_ingest=newest_ingests(versions),
    )
    reasons, doomed = sort_archive(stored, facts, datetime.now(UTC) - timedelta(days=keep_days))
    deleted = delete_files(client, bucket, doomed) if apply else 0
    return {
        "source": source,
        "mode": "delete" if apply else "report",
        "keep_latest": keep_latest,
        "keep_days": keep_days,
        "archive_files": len(stored),
        "archive_gb": round(sum(o["size"] for o in stored.values()) / 1e9, 2),
        **reasons,
        "prune_gb": round(sum(o["size"] for _, o in doomed) / 1e9, 2),
        "deleted_objects": deleted,
        "prune_examples": [o["key"] for _, o in doomed[:5]],
    }


def verdict(wanted: bool, yes: int, deleted: int) -> str:
    """The line that says what the clean-up did, and that a yes of the owner is missing when it is needed."""
    if wanted and not yes:
        return "0 deleted, a yes of the owner is missing"
    return f"{deleted} files deleted, 0 receipts"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    args = parser.parse_args(argv)
    policy = (sources().get(args.source) or {}).get("archive_policy") or {}
    retention = policy.get("retention")
    if not retention:
        annotate("notice", f"{args.source} archive retention", {"result": "no retention policy; nothing pruned"})
        return 0
    keep_latest, keep_days = policy_numbers(retention)
    yes = yes_keep(args.source)
    wanted = policy.get("prune") == "delete"
    summary = prune(args.source, max(keep_latest, yes), keep_days, wanted and yes > 0)
    print(json.dumps(summary, sort_keys=True, default=str))
    print(verdict(wanted, yes, summary["deleted_objects"]))
    annotate("notice", f"{args.source} archive retention", summary)
    step_summary(
        f"## {args.source} · archive retention\n\n```json\n{json.dumps(summary, indent=2, default=str)}\n```\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
