"""Apply a per-entity model (warehouse/entity/<model>.sql) to one entity's input file (design #875).

A Silver model is plain SQL that selects from the relation ``bronze`` (the one Bronze file of the
entity version); small lookup tables can be passed as extra relations. The Gold models of a block
(``gold_*.sql``, docs/gold-coverage.md) work the same way over the block's Silver files, with the
input relation named by ``source_view``. The result is written
as one ZSTD Parquet file, which the loader then puts in place of the entity's partition in
Silver. Checks run on the result before it is accepted: the row count matches the rule of the
model (``same_rows``: one Silver row per Bronze row), the listed columns are never null, the
grain (``unique_key``) holds, and no row meets ``reject_if``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from ingestion.common.r2 import req

MODELS = Path(__file__).parent / "entity"


class EntityModelError(ValueError):
    """The model's result breaks its contract for this entity (the entity is rejected, not loaded)."""


class EntityRunError(RuntimeError):
    """The model could not run (storage, memory, I/O): not a verdict on the data; retried next run."""


def _connect(memory_limit: str, temp_directory: str | None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory_limit}'")
    con.execute("SET preserve_insertion_order = false")
    if temp_directory:
        con.execute(f"SET temp_directory = '{temp_directory}'")
    return con


def _remote(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("INSTALL httpfs; LOAD httpfs")
    scheme, _, endpoint = req("STORAGE_ENDPOINT_URL").rstrip("/").partition("://")
    con.execute(  # plain HTTP: the temporary store of the proofs (ops/proof/store.py)
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path', USE_SSL ?)",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint, scheme != "http"],
    )


def apply(
    model: str,
    bronze: str | list[str],
    output: Path,
    *,
    not_null: tuple[str, ...] = (),
    same_rows: bool = True,
    unique_key: tuple[str, ...] = (),
    unique_max_rows: int = 0,
    reject_if: str = "",
    lookups: dict[str, str | list[str]] | None = None,
    memory_limit: str = "10GB",
    temp_directory: str | None = None,
    source_view: str = "bronze",
    row_group_size: int = 1_000_000,
    prepare: dict[str, str] | None = None,
    replace: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run warehouse/entity/<model>.sql over one input file, or the files of one entity (local paths or
    s3:// URIs), read as the relation ``source_view``. The writer holds one row group per thread in
    memory: wide rows need a smaller ``row_group_size``. ``prepare`` (table name -> model) runs
    other models first, in order, and keeps each result as a table the model can read: a small lookup
    made from the input is then known to be small when the model's joins are planned. A lookup is one
    Parquet file or a list of them (the files of the entity in another table). ``replace`` (text -> text) is
    applied to the model's SQL before it runs (not to the ``prepare`` steps); each text must occur in it.
    ``unique_max_rows`` skips the ``unique_key`` check for a larger output (0: always check)."""
    sql = (MODELS / f"{model}.sql").read_text(encoding="utf-8")
    for old, new in (replace or {}).items():
        if old not in sql:
            raise EntityRunError(f"{model}: no {old!r} to replace")
        sql = sql.replace(old, new)
    output = Path(output)
    if output.exists():
        raise EntityModelError(f"{output} must be a fresh path")
    con = _connect(memory_limit, temp_directory)
    try:
        inputs = [bronze] if isinstance(bronze, str) else list(bronze)
        tables = {name: [v] if isinstance(v, str) else list(v) for name, v in (lookups or {}).items()}
        if any(str(v).startswith("s3://") for v in [*inputs, *(p for paths in tables.values() for p in paths)]):
            _remote(con)
        files = ", ".join("'" + str(path).replace(chr(39), "") + "'" for path in inputs)
        con.execute(f"CREATE VIEW {source_view} AS SELECT * FROM read_parquet([{files}])")
        for name, paths in tables.items():
            listed = ", ".join("'" + str(path).replace(chr(39), "") + "'" for path in paths)
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet([{listed}])")
        for name, step in (prepare or {}).items():
            step_sql = (MODELS / f"{step}.sql").read_text(encoding="utf-8")
            con.execute(f"CREATE TEMP TABLE {name} AS {step_sql}")
        target = str(output).replace("'", "''")
        options = f"FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE {int(row_group_size)}"
        con.execute(f"COPY ({sql}) TO '{target}' ({options})")
        bronze_rows = con.execute(f"SELECT count(*) FROM {source_view}").fetchone()[0]
        checks = ", ".join([f"count(*) FILTER (WHERE {c} IS NULL)" for c in not_null] or ["0"])
        rows, *nulls = con.execute(f"SELECT count(*), {checks} FROM read_parquet('{target}')").fetchone()
        if unique_max_rows and rows > unique_max_rows:
            unique_key = ()  # too large to check in memory
        keys = (
            con.execute(
                f"SELECT count(*) FROM (SELECT DISTINCT {', '.join(unique_key)} FROM read_parquet('{target}'))"
            ).fetchone()[0]
            if unique_key
            else rows
        )
        flagged = (
            con.execute(f"SELECT count(*) FROM read_parquet('{target}') WHERE {reject_if}").fetchone()[0]
            if reject_if
            else 0
        )
        sample = (
            con.execute(f"SELECT * FROM read_parquet('{target}') WHERE {reject_if} LIMIT 3").fetchall()
            if flagged
            else []
        )
    except duckdb.Error as exc:
        output.unlink(missing_ok=True)
        raise EntityRunError(f"{model}: {str(exc)[:600]}") from exc
    finally:
        con.close()
    problems = [f"{c} null in {n} rows" for c, n in zip(not_null, nulls[: len(not_null)], strict=True) if n]
    if same_rows and rows != bronze_rows:
        problems.append(f"{rows} Silver rows for {bronze_rows} Bronze rows")
    if keys != rows:
        problems.append(f"{rows - keys} rows repeat the key ({', '.join(unique_key)})")
    if flagged:
        problems.append(f"{flagged} rows where {reject_if}, e.g. {[list(map(str, r)) for r in sample]}")
    if problems:
        output.unlink(missing_ok=True)
        raise EntityModelError(f"{model}: " + "; ".join(problems))
    return {"rows": rows, "bronze_rows": bronze_rows, "bytes": output.stat().st_size}
