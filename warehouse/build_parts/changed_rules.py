"""What the store says about a table, and the limits for a full rebuild."""

from __future__ import annotations

from collections.abc import Iterable
import hashlib
import re
from typing import Any

BLOCK_TAG = "gold_block"  # a Gold block: its children read it only when its table exists

OBSERVATIONS_MACRO = "poc_observations"  # macros/poc_blocks.sql: reads a waiting block (no table) as zero rows

BUILT_FROM = "zohelo.built_from_ms"

FINGERPRINT = "zohelo.build_fingerprint"

# A Bronze commit stamped just before a build started may become visible only after dbt
# read that table; the recorded start is moved back by this margin (an extra rebuild at worst).
START_MARGIN_MS = 10 * 60 * 1000

BUILD_BLOCKS = "zohelo.build_blocks"  # property: digest of the block models such a model was built with

# Position deletes pile up when blocks are replaced wholesale. In the snapshot summary total-records still counts
# the deleted rows, so the table is rewritten in full once more than half of its counted rows are deleted
# (total-position-deletes > total-records / 2; the spec's "deletes > records" can never fire, Dev 45750296222).
POSITION_DELETE_SHARE = 0.5

# Compaction is off (#875): each incremental replacement adds a data file and one or more delete files, and every scan
# of the table reads them all (R2 GETs). The live data + delete files right after a full build are recorded as
# BASE_FILES; more than FILE_GROWTH_LIMIT files added since then rebuilds the table in full ("file growth", #3204 B2).
BASE_FILES = "zohelo.base_files"

FILE_GROWTH_LIMIT = 64


def block_set(meta: dict[str, Any]) -> str:
    """Digest of the project's Gold block model names (tag gold_block): what a per-block model was built with."""
    names = sorted(
        node["name"]
        for node in meta["nodes"].values()
        if node.get("resource_type") == "model" and BLOCK_TAG in node.get("tags", [])
    )
    return hashlib.sha256("\n".join(names).encode()).hexdigest()[:32]


def table_state(cat, namespace: str, table: str) -> dict[str, Any] | None:
    """Current snapshot time and build properties of a table; None when it does not exist."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        loaded = cat.load_table((namespace, table))
    except NoSuchTableError:
        return None
    snapshot = loaded.current_snapshot()
    props = loaded.properties
    summary = snapshot.summary if snapshot and snapshot.summary else None
    return {
        "snapshot_ms": snapshot.timestamp_ms if snapshot else 0,
        "built_from_ms": int(props[BUILT_FROM]) if BUILT_FROM in props else None,
        "fingerprint": props.get(FINGERPRINT),
        "build_blocks": props.get(BUILD_BLOCKS),
        "records": int(summary["total-records"] or 0) if summary else 0,
        "position_deletes": int(summary["total-position-deletes"] or 0) if summary else 0,
        "files": live_files(summary),
        "base_files": int(props[BASE_FILES]) if BASE_FILES in props else None,
    }


def never_written(state: dict[str, Any] | None) -> bool:
    """True for a table that does not exist or exists without any snapshot: created, never written.

    A source run whose first read fails can leave its Bronze table created but empty (gus_strateg, 26 Nov: the
    loader creates the table, the read fails before the first append). Such a table is a source before its first
    load, so the models reading it wait as for a missing table, and a waiting model whose own table was never
    written either holds no rows that could go stale, so it is not stalled (#3216, #3391)."""
    return state is None or not state["snapshot_ms"]


def live_files(summary: Any) -> int | None:
    """Live data + delete files of a snapshot summary; None when the summary does not count them."""
    if not summary or summary["total-data-files"] is None:
        return None
    return int(summary["total-data-files"]) + int(summary["total-delete-files"] or 0)


def too_many_deletes(own: dict[str, Any]) -> bool:
    """True when more than POSITION_DELETE_SHARE of the table's counted rows are position deletes."""
    return own.get("position_deletes", 0) > POSITION_DELETE_SHARE * own.get("records", 0)


def file_growth(own: dict[str, Any]) -> bool:
    """True when more than FILE_GROWTH_LIMIT data + delete files were added since the last full build."""
    files, base = own.get("files"), own.get("base_files")
    return files is not None and base is not None and files - base > FILE_GROWTH_LIMIT


def waiting_tests(meta: dict[str, Any], waiting: Iterable[str]) -> dict[str, str]:
    """unique_id → name of every data test that reads a model named in ``waiting``; pure.

    dbt selects a test as soon as one of its parents is selected (eager indirect selection), so a test that joins
    a waiting model to a shared one (a relationships test to a reference table, a singular test over several
    sources) would run when the shared model is rebuilt, against a table that does not exist yet (#2948).

    A waiting Gold block (tag BLOCK_TAG) does not hold back a test that reads the blocks through
    ``poc_observations()`` (OBSERVATIONS_MACRO among its macros) and does not ref the block itself: that macro reads
    a block without a table as zero rows (the plan's ``empty_blocks``, the dbt var ``waiting_blocks``), exactly as
    for the models that union the blocks, which a waiting block does not hold back either (plan()). Otherwise the
    Gold gates that read every block (tests/fact_grain.sql, kpi_value_range.sql, fact_keys.sql, …; P4 PR 7, #3691)
    would be left out of every build while any one new source waits for its first load. Any other waiting parent,
    or a block the test refs by name, still holds it back. Cases: WAITING_TESTS_CASES (ops/repo_check.py)."""
    names = set(waiting)
    held = {
        uid: BLOCK_TAG in node.get("tags", [])
        for uid, node in meta["nodes"].items()
        if node.get("resource_type") == "model" and node["name"] in names
    }
    out = {}
    for uid, node in meta["nodes"].items():
        if node.get("resource_type") != "test":
            continue
        depends = node.get("depends_on", {})
        reads = held.keys() & set(depends.get("nodes", []))
        if any(m.rsplit(".", 1)[-1] == OBSERVATIONS_MACRO for m in depends.get("macros", [])):
            code = node.get("raw_code") or ""
            reads = {
                p
                for p in reads
                if not held[p] or re.search(r"\bref\(\s*['\"]" + re.escape(meta["nodes"][p]["name"]) + "['\"]", code)
            }
        if reads:
            out[uid] = node["name"]
    return out
