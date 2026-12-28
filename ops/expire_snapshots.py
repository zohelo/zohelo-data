#!/usr/bin/env python3
"""Expire Iceberg snapshots the catalog's own maintenance leaves behind (policy #822, #820).

The R2 Data Catalog setting (ops/catalog_maintenance) keeps 1 snapshot and expires older
ones after 1 hour, but it does not expire snapshots of tables without new commits (#820).
This script applies the same policy to every Bronze / Silver / Gold (gold and gold_stage) table: snapshots
older than MAX_AGE that are neither the current snapshot nor a branch/tag head.

Without --apply it only lists them (annotation per run, tables with most snapshots
first). With --apply it removes them from each table's metadata, one commit per table, but only when
--approve gives the code the report names for exactly this list (ops/cost/approval.py); otherwise
nothing is removed. Data files they leave unreferenced are removed by `ops/orphan_files --delete`.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import json
from typing import Any

from pyiceberg.exceptions import CommitFailedException, NoSuchNamespaceError

from ingestion.common.bronze_files import retry
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from ops.cost.approval import gate
from warehouse.declared import GOLD_NAMESPACES

LAYERS = ("bronze", "silver", *GOLD_NAMESPACES)  # catalog namespaces; gold_stage exists once its first table is built
MAX_AGE = timedelta(hours=1)  # policy #822: the grace for queries running during a commit
Plan = tuple[str, tuple[str, ...], list[int], int]  # table name, identifier, expirable snapshot ids, snapshots before


def expirable(table, cutoff_ms: int) -> list[int]:
    """Snapshot ids older than the cutoff, except the current snapshot and branch/tag heads."""
    protected = {ref.snapshot_id for ref in table.metadata.refs.values()}
    current = table.metadata.current_snapshot_id
    return sorted(
        s.snapshot_id
        for s in table.metadata.snapshots
        if s.timestamp_ms < cutoff_ms and s.snapshot_id != current and s.snapshot_id not in protected
    )


def fit(payload: dict[str, Any], rows: list[tuple[str, list]], limit: int = 3800) -> dict[str, Any]:
    """The payload with as many per-table rows as fit in one annotation (list last)."""
    payload["tables"] = {}
    for name, row in rows:
        if len(json.dumps({**payload, "tables": {**payload["tables"], name: row}})) > limit:
            break
        payload["tables"][name] = row
    return payload


def expiry_plan(cat: Any, cutoff_ms: int) -> list[Plan]:
    """Every table that has snapshots to expire, in the order of the layers."""
    plan: list[Plan] = []
    for layer in LAYERS:
        try:
            listed = cat.list_tables(layer)
        except NoSuchNamespaceError:
            continue
        for identifier in listed:
            name = f"{layer}.{identifier[-1]}"
            table = retry(lambda identifier=identifier: cat.load_table(identifier), f"load {name}")
            ids = expirable(table, cutoff_ms)
            if ids:
                plan.append((name, tuple(identifier), ids, len(table.metadata.snapshots)))
    return plan


def expire_one(cat: Any, identifier: tuple[str, ...], ids: list[int]) -> int:
    """Expires these snapshots of one table in one commit; the table's snapshot count afterwards."""
    cat.load_table(identifier).maintenance.expire_snapshots().by_ids(ids).commit()
    return len(cat.load_table(identifier).metadata.snapshots)


def expire_tables(cat: Any, plan: list[Plan]) -> tuple[list[tuple[str, list[int]]], dict[str, str], int]:
    """One commit per table; the rows (before, expirable, after), the errors by table and the number expired."""
    rows: list[tuple[str, list[int]]] = []
    errors: dict[str, str] = {}
    expired = 0
    for name, identifier, ids, before in plan:
        after = before
        try:
            after = expire_one(cat, identifier, ids)
            expired += len(ids)
        except (CommitFailedException, OSError) as exc:  # report every table, then fail the run
            errors[name] = repr(exc)[:200]
        rows.append((name, [before, len(ids), after]))
    return rows, errors, expired


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="expire the listed snapshots")
    parser.add_argument("--approve", default="", help="the code the report names for exactly this list")
    args = parser.parse_args(argv)

    cat = catalog()
    cutoff_ms = int((datetime.now(UTC) - MAX_AGE).timestamp() * 1000)
    plan = expiry_plan(cat, cutoff_ms)
    total = sum(len(ids) for _, _, ids, _ in plan)
    names = [f"{name} {len(ids)}" for name, _, ids, _ in plan]
    approved = gate(names, f"{total} old versions", args.approve, args.apply)
    applying = args.apply and approved
    rows = [(name, [before, len(ids), before]) for name, _, ids, before in plan]
    errors: dict[str, str] = {}
    expired = 0
    if applying:
        rows, errors, expired = expire_tables(cat, plan)
    rows.sort(key=lambda row: (-row[1][1], row[0]))
    payload = {
        "mode": "apply" if applying else "dry-run",
        "max_age_hours": MAX_AGE.total_seconds() / 3600,
        "format": "table: [snapshots before, expirable, snapshots after]",
        "tables_with_expirable": len(rows),
        "expirable": sum(row[1][1] for row in rows),
        "expired": expired,
        "error_count": len(errors),
        "errors": dict(list(errors.items())[:5]),
    }
    annotate("error" if errors else "notice", "expire snapshots", fit(payload, rows))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
