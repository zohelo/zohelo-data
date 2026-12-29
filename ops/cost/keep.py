"""How long each layer is kept, and what a rule would free of the original files (STORE-006)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ingestion.common.r2 import archived, landing_objects, req, s3, sources
from ingestion.common.retention import known_versions, latest_digests, old_receipts
from ops.cost import lock

ROOT = Path(__file__).resolve().parents[2]


def yes(root: Path) -> dict[str, dict[str, Any]]:
    """The written yeses of the owner by source, read from root; empty when there are none."""
    path = root / "ingestion/common/retention_yes.yaml"
    if not path.exists():
        return {}
    found = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(found, dict):
        return {}
    return {name: entry for name, entry in found.items() if _is_yes(entry)}


def _is_yes(entry: Any) -> bool:
    """Whether an entry of the yes file has a keep_last of at least 1 and a yes_on."""
    if not isinstance(entry, dict):
        return False
    keep = entry.get("keep_last")
    return isinstance(keep, int) and not isinstance(keep, bool) and keep >= 1 and entry.get("yes_on") is not None


def report_keep() -> int:
    """The keep_last that the report counts for a source without a yes, from ops/cost/keep.yaml."""
    found = yaml.safe_load((ROOT / "ops/cost/keep.yaml").read_text(encoding="utf-8"))
    keep = found.get("report_keep_last") if isinstance(found, dict) else None
    if not isinstance(keep, int) or isinstance(keep, bool) or keep < 1:
        raise ValueError("ops/cost/keep.yaml needs report_keep_last >= 1")
    return keep


def plan(
    client: Any, bucket: str, source: str, keep_last: int
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The Archive files of a source, and those that a rule "keep the last <n>" would delete."""
    meta = landing_objects(client, bucket, source)
    stored = archived(client, bucket, source)
    versions = known_versions(meta, old_receipts(client, bucket, source))
    kept = latest_digests(versions, keep_last)
    seen = {digest for rows in versions.values() for _version, _ingested, digest in rows}
    doomed = [obj for digest, obj in stored.items() if digest in seen and digest not in kept]
    return stored, doomed


def _gb(objects: list[dict[str, Any]]) -> float:
    """The size of these objects in GB, to one decimal."""
    return round(sum(obj["size"] for obj in objects) / 1e9, 1)


def frees(source: str, keep_last: int) -> dict[str, Any]:
    """What "keep the last <n>" would free of the original files of a source: {"versions": 28, "gb": 1.4}."""
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    _stored, doomed = plan(client, bucket, source, keep_last)
    return {"versions": len(doomed), "gb": _gb(doomed)}


def source_lines(client: Any, bucket: str, source: str, keep_last: int, said_yes: bool) -> list[str]:
    """The report line of a source with originals; files are deleted only when the owner has said yes."""
    stored, doomed = plan(client, bucket, source, keep_last)
    if not stored:
        return []
    if not said_yes:
        return [f"{source}: keep the last {keep_last} => {len(doomed)} versions, {_gb(doomed)} GB, no yes"]
    failed = lock.delete(client, bucket, [obj["key"] for obj in doomed])
    deleted = len(doomed) - len(failed)
    line = f"{source}: keep the last {keep_last} => {len(doomed)} versions, {_gb(doomed)} GB, {deleted} deleted"
    return [line, *failed]


def main() -> int:
    """The step storage.keep, weekly: the report of every source with originals; nothing is deleted without a yes."""
    keep_default = report_keep()
    said = yes(ROOT)
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    for source in sources():
        keep = said[source]["keep_last"] if source in said else keep_default
        for line in source_lines(client, bucket, source, keep, source in said):
            print(line)
    return 0
