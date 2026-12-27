#!/usr/bin/env python3
"""A point to return to for every stored table, made before a change of stored data goes live.

    python -m ops.stored_copy save --name NAME      marks the present state of every Bronze, Silver and Gold table
    python -m ops.stored_copy check --name NAME     compares today's tables with that state; ends with 1 on a loss
    python -m ops.stored_copy restore --name NAME   brings every changed or dropped table back to that state
    python -m ops.stored_copy end --name NAME       takes the marks away, so that the weekly cleaning may work again

No data is copied. An Iceberg table keeps its earlier states, and a tag protects one from `ops/expire_snapshots`. What
the tables looked like stands in one control file per copy, `_control/platform/stored_copies/NAME.json` in the lakehouse
bucket. While a copy is open, `ops/orphan_files --delete` deletes nothing, because the files of a dropped table are
needed to bring it back. Original files in Landing are not part of a copy: nothing in the product may change them.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import json
import re
from typing import Any

from pyiceberg.exceptions import NoSuchNamespaceError, NoSuchTableError
from pyiceberg.table.update import SetCurrentSchemaUpdate, SetDefaultSpecUpdate, SetSnapshotRefUpdate

from ingestion.common import catalog_budget
from ingestion.common.bronze_files import retry
from ingestion.common.r2 import catalog, req, storage_client
from ingestion.common.report import annotate
from warehouse.declared import GOLD_NAMESPACES

LAYERS = ("bronze", "silver", *GOLD_NAMESPACES)
FOLDER = "_control/platform/stored_copies/"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{2,60}")
LEAST_SHARE = 0.9  # a table that keeps less than this share of its rows has lost data


def tag(name: str) -> str:
    """The tag a copy sets on each table."""
    return f"copy-{name}"


def names(cat: Any) -> list[tuple[str, str]]:
    """Every table of the product; the temporary names of a table that is being replaced are left out."""
    found = []
    for layer in LAYERS:
        try:
            listed = retry(lambda layer=layer: cat.list_tables(layer), f"list {layer}")
        except NoSuchNamespaceError:
            continue
        found += [(layer, i[-1]) for i in listed if not i[-1].endswith(("__dbt_tmp", "__dbt_backup"))]
    return sorted(found)


def state(table: Any) -> dict[str, Any]:
    """What a table holds now: its columns with their types, its rows, and where its description lies."""
    snapshot = table.current_snapshot()
    rows = snapshot.summary.additional_properties.get("total-records") if snapshot and snapshot.summary else "0"
    return {
        "uuid": str(table.metadata.table_uuid),
        "snapshot": snapshot.snapshot_id if snapshot else None,
        "schema": table.metadata.current_schema_id,
        "spec": table.metadata.default_spec_id,
        "columns": {field.name: str(field.field_type) for field in table.schema().fields},
        "rows": int(rows) if rows is not None else None,
        "metadata": table.metadata_location,
    }


def losses(before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]) -> list[str]:
    """What is gone since the copy: tables, columns, types and rows. New tables and columns are no loss."""
    found = []
    for name, old in before.items():
        new = after.get(name)
        if new is None:
            found.append(f"{name}: the table is gone")
            continue
        gone = [column for column in old["columns"] if column not in new["columns"]]
        if gone:
            found.append(f"{name}: columns are gone: {', '.join(gone)}")
        other = [c for c, kind in old["columns"].items() if new["columns"].get(c, kind) != kind]
        if other:
            found.append(f"{name}: columns have another type: {', '.join(other)}")
        if old["rows"] and new["rows"] is not None and new["rows"] < old["rows"] * LEAST_SHARE:
            found.append(f"{name}: {old['rows']} rows became {new['rows']}")
    return found


def _place(name: str) -> dict[str, str]:
    return {"Bucket": req("STORAGE_LAKEHOUSE_BUCKET_NAME"), "Key": f"{FOLDER}{name}.json"}


def read(name: str) -> dict[str, dict[str, Any]]:
    """The tables as the copy found them."""
    return json.loads(storage_client().get_object(**_place(name))["Body"].read())


def open_copies() -> list[str]:
    """The names of the copies not ended yet."""
    listed = storage_client().list_objects_v2(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Prefix=FOLDER)
    return [item["Key"].removeprefix(FOLDER).removesuffix(".json") for item in listed.get("Contents", [])]


def build_used(now: datetime | None = None) -> bool:
    """Whether today's (UTC) full build is taken. A change of stored data needs it, so its copy waits for tomorrow."""
    now = now or datetime.now(UTC)
    state = catalog_budget.current(catalog_budget.R2Store().read()[0], catalog_budget.cycle_start(now))
    today = now.date().isoformat()
    built = sum(b["at"].startswith(today) for b in state["full_builds"])
    return state.get("no_retry_on") == today or built >= int(catalog_budget.config()["full_builds_per_day"])


def save(cat: Any, name: str) -> dict[str, Any]:
    """Tags every table and writes down what it holds. The control file stands before the first tag is set."""
    if name in open_copies():
        raise SystemExit(f"the copy {name} exists already")
    if build_used():
        raise SystemExit("today's full build is taken, so the change waits for tomorrow (UTC)")
    storage_client().put_object(**_place(name), Body=b"{}", ContentType="application/json")
    found = {}
    for identifier in names(cat):
        table = retry(lambda i=identifier: cat.load_table(i), f"load {identifier}")
        snapshot = table.current_snapshot()
        if snapshot:
            table.manage_snapshots().create_tag(snapshot.snapshot_id, tag(name)).commit()
        found[".".join(identifier)] = state(table)
    storage_client().put_object(**_place(name), Body=json.dumps(found).encode(), ContentType="application/json")
    return {"tables": len(found), "rows": sum(t["rows"] or 0 for t in found.values())}


def today(cat: Any) -> dict[str, dict[str, Any]]:
    """What the tables hold now."""
    return {".".join(i): state(retry(lambda i=i: cat.load_table(i), f"load {i}")) for i in names(cat)}


def bring_back(cat: Any, name: str, old: dict[str, Any]) -> str | None:
    """Brings one table back; the word for what was done, or None when it is as it was."""
    identifier = tuple(name.split(".", 1))
    try:
        table = cat.load_table(identifier)
    except NoSuchTableError:
        cat.register_table(identifier, old["metadata"])
        return "registered again"
    if str(table.metadata.table_uuid) != old["uuid"]:  # it was dropped and made anew, so its past lies elsewhere
        cat.drop_table(identifier)
        cat.register_table(identifier, old["metadata"])
        return "replaced by the earlier one"
    now = state(table)
    same_rows = now["snapshot"] == old["snapshot"] or (old["snapshot"] is None and not now["rows"])
    if same_rows and all(now[key] == old[key] for key in ("schema", "spec")):
        return None
    updates: list[Any] = [
        SetCurrentSchemaUpdate(schema_id=old["schema"]),
        SetDefaultSpecUpdate(spec_id=old["spec"]),
    ]
    if old["snapshot"] is not None:
        updates.append(SetSnapshotRefUpdate(ref_name="main", type="branch", snapshot_id=old["snapshot"]))
    elif now["rows"]:
        table.delete()  # it had never held a row
        table.refresh()
    with table.transaction() as change:
        change._apply(tuple(updates))
    return "set back"


def restore(cat: Any, name: str) -> dict[str, Any]:
    """Brings every table back and compares again. Tables made since the copy stay and are named."""
    before = read(name)
    done: dict[str, str] = {}
    errors: dict[str, str] = {}
    for table, old in before.items():
        try:
            did = retry(lambda t=table, o=old: bring_back(cat, t, o), f"restore {table}")
        except Exception as fault:  # every table gets its turn, then the run fails
            errors[table] = repr(fault)[:200]
            continue
        if did:
            done[table] = did
    after = today(cat)
    differs = [t for t, old in before.items() if t not in errors and _facts(after.get(t)) != _facts(old)]
    errors.update({table: "it is not as it was" for table in differs})
    return {"restored": done, "new_tables": sorted(set(after) - set(before)), "errors": errors}


def _facts(found: dict[str, Any] | None) -> Any:
    return found and [found["columns"], found["rows"]]


def end(cat: Any, name: str) -> dict[str, Any]:
    """Takes the tags away and then the control file. It asks the tables, so a copy that broke off is ended too."""
    removed = 0
    for identifier in names(cat):
        table = retry(lambda i=identifier: cat.load_table(i), f"load {identifier}")
        if tag(name) in table.metadata.refs:
            table.manage_snapshots().remove_tag(tag(name)).commit()
            removed += 1
    storage_client().delete_object(**_place(name))
    return {"tags_removed": removed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=("save", "check", "restore", "end"))
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    if not NAME.fullmatch(args.name):
        parser.error("a name has small letters, digits and hyphens")
    cat = catalog()
    if args.action == "check":
        lost = losses(read(args.name), today(cat))
        result: dict[str, Any] = {"losses": lost[:20], "loss_count": len(lost)}
        bad = bool(lost)
    else:
        result = {"save": save, "restore": restore, "end": end}[args.action](cat, args.name)
        bad = bool(result.get("errors"))
    print(json.dumps(result))
    annotate("error" if bad else "notice", f"stored copy {args.action}", {"name": args.name, **result})
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
