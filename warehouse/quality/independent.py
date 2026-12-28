"""Data quality: one failure does not stop the others (QUAL-002): the outcome of a build and the states kept after
it."""

from __future__ import annotations

from datetime import date
import json
import os

from botocore.exceptions import ClientError
from pyiceberg.exceptions import NoSuchTableError

from ingestion.common import r2
from warehouse import seed_rows
from warehouse.build_parts import late_tables

FILE = "_control/state/build.json"


def outcome(result: dict[str, str]) -> str:
    """What the build did: the tables built and the tables kept as they were, each in alphabetical order."""
    built = sorted(table for table, state in result.items() if state == "built")
    kept = sorted(table for table, state in result.items() if state != "built")
    built_text = ", ".join(built) or "nothing"
    kept_text = ", ".join(kept) or "nothing"
    return f"built: {built_text}; kept: {kept_text}"


def states(
    result: dict[str, str],
    late: dict[str, dict[str, str]],
    refused: list[dict[str, str]],
    measures: list[dict[str, str]],
    before: list[dict[str, str]],
    today: str,
) -> list[dict[str, str]]:
    """The state of every table, block and KPI after this build, in the order of their names."""
    kept = {entry["table"]: entry for entry in before if entry["source"] == "warehouse"}
    entries = dict(kept)
    for table, state in result.items():
        entries[table] = _table_state(table, state, late, kept, today)
    for block in refused:
        key = f"{block['source']}:{block['block']}"
        entries[key] = _entry(block["source"], key, "late", block["reason"], "")
        for kpi in _kpis_reading(key, measures):
            entries[f"kpi:{kpi}"] = _entry(block["source"], f"kpi:{kpi}", "late", f"waits for {key}", "")
    return [entries[table] for table in sorted(entries)]


def refused() -> list[dict[str, str]]:
    """The blocks refused: source, block and reason of each row of gold.observations_rejected, without the excluded."""
    try:
        rows = (
            r2.catalog()
            .load_table("gold.observations_rejected")
            .scan(selected_fields=("source_system", "block", "error"))
            .to_arrow()
            .to_pylist()
        )
    except NoSuchTableError:
        return []
    return [
        {"source": row["source_system"], "block": row["block"], "reason": row["error"]}
        for row in rows
        if not row["error"].startswith("excluded: ")
    ]


def ended(result: dict[str, str]) -> None:
    """Prints how the build ended, then keeps the state of every table, block and KPI in FILE."""
    print(outcome(result))
    entries = states(
        result,
        late_tables.read(),
        refused(),
        seed_rows.rows("kpi_measure"),
        _read_states(),
        date.today().isoformat(),
    )
    _write_states(entries)


def _table_state(
    table: str,
    state: str,
    late: dict[str, dict[str, str]],
    kept: dict[str, dict[str, str]],
    today: str,
) -> dict[str, str]:
    """The entry of a table of this build: good when built, else late with its reason and its last good day."""
    if state == "built":
        return _entry("warehouse", table, "good", "", today)
    last_good = kept[table]["last_good"] if table in kept else ""
    return _entry("warehouse", table, "late", _reason(table, state, late), last_good)


def _reason(table: str, state: str, late: dict[str, dict[str, str]]) -> str:
    """Why a table that was not built is late."""
    if table in late:
        reason = late[table]["reason"]
        return "its own error" if reason == "own error" else reason
    return "its own error" if state == "failed" else "waits for a failed table"


def _kpis_reading(key: str, measures: list[dict[str, str]]) -> list[str]:
    """The KPIs with a measure that reads the block of this key, in name order."""
    return sorted({m["kpi_key"] for m in measures if m["measure_key_pattern"].startswith(f"{key}:")})


def _entry(source: str, table: str, state: str, reason: str, last_good: str) -> dict[str, str]:
    """One kept state, with its keys in the order of the file."""
    return {"source": source, "table": table, "state": state, "reason": reason, "last_good": last_good}


def _read_states() -> list[dict[str, str]]:
    """The states kept last time; none when the file does not exist yet."""
    try:
        body = r2.storage_client().get_object(Bucket=_bucket(), Key=FILE)["Body"].read()
    except ClientError as fault:
        if fault.response["Error"]["Code"] not in ("NoSuchKey", "404"):
            raise
        return []
    return json.loads(body)


def _write_states(entries: list[dict[str, str]]) -> None:
    """Keeps the states as the file of the build."""
    body = json.dumps(entries, separators=(",", ":")).encode("utf-8")
    r2.storage_client().put_object(Bucket=_bucket(), Key=FILE, Body=body)


def _bucket() -> str:
    """The bucket of the lakehouse, from the environment of the job."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
