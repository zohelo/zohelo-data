"""The blocks of a source in the order in which they are loaded, and the tables they go into.

Moved here from warehouse/observations.py by FACTS-001.
Holds, unchanged: ENTITY, table_ids, fact_frequencies, statistical_subjects, fact_names, gold_block, fact_state,
fact_tables, create_retried, evolve, LEGACY_COLUMNS, ensure_fact, ensure_table, ROW_GROUP, SWAP_WAIT_SECONDS,
load_swapped, dbt_table_files, table_rows, silver_blocks, scan_local, blocks_of, MAP_DIGEST, expected_area,
remapped_blocks, POLISH_REGION_KEYS, REGION_KEYS, area_group, without_geography, PROBE_FILES, load_order,
recipe_of_file.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import time
from typing import Any

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from warehouse.observations_parts.settings import (
    FACT_COLUMNS,
    FACT_PARTITION,
    FACT_PREFIX,
    LATER_COLUMNS,
    SOURCES,
    TABLES,
)

WAREHOUSE = Path(__file__).resolve().parents[1]

SUBJECT_AREAS = WAREHOUSE / "seeds" / "subject_area.csv"

GOLD_SHAPE = WAREHOUSE.parent / "ops" / "gold_shape.yaml"

ENTITY = "block_id"

# The Parquet writer buffers a row group per thread; with names and JSON on every row, 1 M-row groups
# took more than 10 GB on one dataset (NAIO_10_FCP_U3, Dev trial 43202733905).
ROW_GROUP = 100_000

MAP_DIGEST = "zohelo.geography_map_digest"  # on gold.<source>_geography: the map its rows were last checked against

POLISH_REGION_KEYS = ("TERC:", "BDL:", "NUTS:PL")

REGION_KEYS = ("TERC:", "BDL:", "NUTS:")

PROBE_FILES = 200  # Silver files per query when the geography codes of waiting blocks are read

# Columns a table written before P3 holds and new files do not: kept until every block is rewritten (P3 PR 5 drops
# them); a file without them reads them as null.
LEGACY_COLUMNS = {"series": ("breakdown_json", "breakdown_label_json")}


def table_ids(source: str, namespace: str = "gold") -> dict[str, tuple[str, str]]:
    return {name: (namespace, f"{source}_{name}") for name in TABLES}


def fact_frequencies() -> dict[str, str]:
    """Frequency code -> the word of a subject fact's name (ops/gold_shape.yaml subject_fact_frequencies, the names
    ops/repo_check.py `gold shape` accepts)."""
    import yaml

    return {
        str(k): str(v)
        for k, v in yaml.safe_load(GOLD_SHAPE.read_text(encoding="utf-8"))["subject_fact_frequencies"].items()
    }


def statistical_subjects() -> list[str]:
    """The subject areas a per-block measure can go to: the statistical (periodic snapshot) rows of
    seeds/subject_area.csv."""
    import csv

    with SUBJECT_AREAS.open(encoding="utf-8", newline="") as handle:
        return [r["subject_area"] for r in csv.DictReader(handle) if r["kind"] == "statistical"]


def fact_names() -> list[str]:
    """Every subject fact a block can write to: fact_<subject_area>_<frequency word>."""
    return [f"fact_{subject}_{word}" for subject in statistical_subjects() for word in fact_frequencies().values()]


def gold_block(source: str, block: str) -> str:
    """The partition of a block in a subject fact (choice 3): rule:<source>:<block>."""
    return f"{FACT_PREFIX}:{source}:{block}"


def fact_state(table, source: str) -> dict[str, dict[str, Any]]:
    """Block -> its files in a subject fact (the partitions rule:<source>:<block>), from the file list only."""
    prefix = gold_block(source, "")
    if table is None:
        return {}
    return {k.removeprefix(prefix): v for k, v in et.state(table, FACT_PARTITION).items() if k and k.startswith(prefix)}


def fact_tables(cat, namespace: str) -> dict[str, Any]:
    """The subject facts that exist in the namespace: name -> table (one listing of the namespace)."""
    names = set(fact_names())
    listed = (
        bf.retry(lambda: cat.list_tables(namespace), "list_tables") if (namespace,) in cat.list_namespaces() else []
    )
    return {
        name: bf.retry(lambda n=name: cat.load_table((namespace, n)), "load_table")
        for _, name in listed
        if name in names
    }


def ensure_fact(cat, table_id: tuple[str, str]):
    """A subject fact, created when absent (columns FACT_COLUMNS, partition gold_block, compaction off as every block
    table); a table with other columns stops the run (appended columns are accepted, as ensure_table does).
    The creation is retried when the catalogue answers that it limits write requests (TooManyRequestsError, HTTP 429:
    the first run creates many facts between commits, Dev run 48489582446): ensure_table loads the table first, so a
    retry after a creation whose next request was refused finds the table and only sets the name mapping it lacks."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        table = bf.retry(lambda: cat.load_table(table_id), "fact")
    except NoSuchTableError:
        table = create_retried(cat, table_id, [*FACT_COLUMNS, *LATER_COLUMNS], FACT_PARTITION, "fact")
        et.configure(table_id)
        return table
    return evolve(table, table_id, [*FACT_COLUMNS, *LATER_COLUMNS], (), "fact")


def create_retried(cat, table_id: tuple[str, str], columns, partition, name: str):
    """bf.ensure_table retried on a refused write request (TooManyRequestsError, HTTP 429): it loads the table first, so
    a retry after a creation whose next request was refused finds the table; the name mapping it may then lack is set
    here (Dev runs 48489582446 for a fact, 48547071329 for a block table). A table another writer created between our
    load and our create (TableAlreadyExistsError, HTTP 409) is loaded and used as created by us."""
    from pyiceberg.exceptions import TableAlreadyExistsError

    def create():
        try:
            return bf.ensure_table(cat, table_id, columns, partition)
        except TableAlreadyExistsError:
            return bf.ensure_table(cat, table_id, columns, partition)  # loads the other writer's table

    table = bf.retry(create, f"create {name}")
    if "schema.name-mapping.default" not in table.properties:

        def name_mapping():
            current = cat.load_table(table_id)
            with current.transaction() as tx:
                tx.set_properties(**{"schema.name-mapping.default": current.schema().name_mapping.model_dump_json()})
            return cat.load_table(table_id)

        table = bf.retry(name_mapping, f"{name} name mapping")
    return table


def ensure_table(cat, name: str, table_id: tuple[str, str]):
    """The block table ``name`` (TABLES), created when absent; an older table is evolved (``evolve``)."""
    from pyiceberg.exceptions import NoSuchTableError

    columns = [*TABLES[name]["columns"], *(LATER_COLUMNS if name == "observations" else [])]
    try:
        table = bf.retry(lambda: cat.load_table(table_id), name)
    except NoSuchTableError:
        return create_retried(cat, table_id, columns, ENTITY, name)
    return evolve(table, table_id, columns, LEGACY_COLUMNS.get(name, ()), name)


def evolve(table, table_id: tuple[str, str], columns: list[tuple[str, str]], legacy: tuple[str, ...], name: str):
    """Legacy tolerance: a table written before columns were added holds the columns of its time, which are the first
    columns of ``columns`` in order (and its ``legacy`` columns, which new files no longer write); the missing ones are
    appended, optional, so its older files read them as null. Any other difference stops the run."""
    held = [f.name for f in table.schema().fields]
    kept = [c for c in held if c not in legacy]
    wanted = [c for c, _ in columns]
    if kept != wanted and kept == wanted[: len(kept)]:
        with table.update_schema() as update:
            for column, kind in columns[len(kept) :]:
                update.add_column(column, bf.TYPES[kind])
        table = bf.retry(lambda: table.refresh(), name)
        kept = [c for c in (f.name for f in table.schema().fields) if c not in legacy]
    if kept != wanted:
        raise RuntimeError(f"{'.'.join(table_id)} schema differs from warehouse/observations.py ({name})")
    return table


def expected_area(geo_map: dict[str, str], code: str | None) -> str | None:
    """The geography_key the build stage gives a source code: no code `_Z`, unmatched `_X`.
    A code written ``<code>#<area>[#<name>]`` is a unit that maps to ``<area>`` but does not hold it in its
    block (the source's rule, gold_gus_bdl_units.sql): it is stored as `_X` while the map still says
    ``<area>`` for ``<code>``; None (no stored key equals it) once the map says something else."""
    if code is None:
        return "_Z"
    if "#" in code:
        base, area = code.split("#", 2)[:2]
        return "_X" if geo_map.get(base, "_X") == area else None
    return geo_map.get(code, "_X")


def recipe_of_file(path: str) -> str:
    """The recipe in a Gold file name: ``<recipe>.<content>.parquet`` -> ``<recipe>``."""
    return et.recipe_of(path).rsplit(".", 1)[0]


SWAP_WAIT_SECONDS = 540


def load_swapped(cat, table_id: tuple[str, str]):
    """A Silver table that dbt builds. A model build of another run replaces such a table (drop and
    rename), so a table not found is read again every 30 s for up to 9 minutes, as gold.publish does
    (#2834); still missing, the run stops (nothing is built or removed)."""
    from pyiceberg.exceptions import NoSuchTableError

    deadline = time.monotonic() + SWAP_WAIT_SECONDS
    while True:
        try:
            return bf.retry(lambda: cat.load_table(table_id), "silver_table")
        except NoSuchTableError:
            if time.monotonic() > deadline:
                raise
            time.sleep(30)


def silver_blocks(cat, source: str) -> dict[str, dict[str, Any]]:
    """Block -> its Silver files, their size and rows, and the digest of their names, from file lists only.
    An entity source: the partitions of its Silver table. A source of dbt tables: each declared table is
    one block holding all the table's data files (dbt writes new files when it rebuilds a table, so their
    names tell a rebuild); an incremental model's delete files count in the recipe too, and such a block is read
    through an Iceberg scan (D44). A declared table that is missing or holds no file stops the run: it is a fault
    of the build, never a block that left the source, so nothing is removed from Gold for it."""
    spec = SOURCES[source]
    if "tables" not in spec:
        silver = bf.retry(lambda: cat.load_table(spec["silver"]), "silver_table")
        with_states = {}
        for relation, table_id in spec.get("with", {}).items():  # file lists only, as for Silver
            other = bf.retry(lambda t=table_id: cat.load_table(t), relation)
            with_states[relation] = et.state(other, other.spec().fields[0].name)
        return blocks_of(source, et.state(silver, silver.spec().fields[0].name), with_states)
    out: dict[str, dict[str, Any]] = {}
    for block, (table_id, _) in spec["tables"].items():
        table = load_swapped(cat, table_id)
        data, deletes = dbt_table_files(table)
        item: dict[str, Any] = {
            "paths": sorted(data),
            "bytes": sum(data.values()),
            "rows": table_rows(table),
        }
        if not item["paths"]:
            raise RuntimeError(f"{source}: {'.'.join(table_id)} holds no data file; nothing is built or removed")
        names = "\n".join(et.recipe_of(p) for p in sorted([*data, *deletes]))
        item["silver_recipe"] = sha256(names.encode()).hexdigest()[:16]
        if deletes:
            # An incremental model (strategy silver_units, D44) replaced some of its units: its data files still
            # hold the deleted rows, so the block is read through an Iceberg scan of this snapshot (work()).
            item["scan"] = {"table": list(table_id), "snapshot_id": table.current_snapshot().snapshot_id}
        out[block] = item
    return out


def dbt_table_files(table) -> tuple[dict[str, int], list[str]]:
    """The live files of a dbt Silver table, from its file list only: data file -> bytes, and the delete files
    (position or equality deletes, which an incremental model's replacements write; D44)."""
    if table.current_snapshot() is None:
        return {}, []
    files = table.inspect.files()
    data: dict[str, int] = {}
    deletes: list[str] = []
    for path, content, size in zip(
        files.column("file_path").to_pylist(),
        files.column("content").to_pylist(),
        files.column("file_size_in_bytes").to_pylist(),
        strict=True,
    ):
        if content == 0:
            data[path] = size
        else:
            deletes.append(path)
    return data, deletes


def table_rows(table) -> int:
    """Rows of a table's current snapshot, net of position deletes, from its summary (no file read)."""
    snapshot = table.current_snapshot()
    summary = snapshot.summary if snapshot and snapshot.summary else None
    if summary is None:
        return 0
    return int(summary["total-records"] or 0) - int(summary["total-position-deletes"] or 0)


def scan_local(scan: dict[str, Any], directory: Path) -> list[str]:
    """A block whose dbt Silver table has delete files (silver_blocks): the table's planned snapshot read through
    pyiceberg, which applies the deletes, written to one local Parquet file."""
    import pyarrow.parquet as pq

    from ingestion.common.r2 import catalog

    table = load_swapped(catalog(), tuple(scan["table"]))
    data = bf.retry(lambda: table.scan(snapshot_id=scan["snapshot_id"]).to_arrow(), "silver_scan")
    path = directory / "silver-scan.parquet"
    pq.write_table(data, path, row_group_size=ROW_GROUP)
    return [str(path)]


def blocks_of(
    source: str,
    silver_state: dict[str, dict[str, Any]],
    with_states: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Block -> its Silver files, their size, and the digest of their names. ``with_states`` (relation ->
    the state of another table with the same entities, SOURCES ``with``) adds each entity's files there:
    they are read with the block and their names are part of the digest; an entity without one is listed
    under ``missing`` and the block is rejected until the file exists."""
    block_of = SOURCES[source]["block_of"]
    out: dict[str, dict[str, Any]] = {}
    for entity, held in silver_state.items():
        if entity is None:
            continue
        item = out.setdefault(block_of(str(entity)), {"paths": [], "bytes": 0, "rows": 0})
        item["paths"] += held["paths"]
        item["bytes"] += held["bytes"]
        item["rows"] += held["rows"]
        for relation, state in (with_states or {}).items():
            found = state.get(entity, {}).get("paths", [])
            item.setdefault("with", {}).setdefault(relation, []).extend(found)
            if not found:
                item.setdefault("missing", []).append(f"{relation}:{entity}")
    for item in out.values():
        item["paths"].sort()
        names = "\n".join(et.recipe_of(p) for p in item["paths"])
        for relation, paths in sorted(item.get("with", {}).items()):
            paths.sort()
            names += f"\n{relation}\n" + "\n".join(et.recipe_of(p) for p in paths)
        item["silver_recipe"] = sha256(names.encode()).hexdigest()[:16]
    return out


def remapped_blocks(table, geo_map: dict[str, str], map_code=None) -> tuple[set[str], str]:
    """Blocks holding a geography code whose mapping differs from the map now, and the map's digest.
    The table's rows are read only when the map changed since they were last checked (table property).
    ``map_code`` (SOURCES ``map_code``) gives the map's key of a source code that carries more than it; a code the map
    lists whole is looked up whole."""
    digest = sha256(json.dumps(sorted(geo_map.items())).encode()).hexdigest()[:16]
    if table.properties.get(MAP_DIGEST) == digest or table.current_snapshot() is None:
        return set(), digest
    held = table.scan(selected_fields=("block_id", "geography_source_code", "geography_key")).to_arrow()
    rows = zip(
        held.column("block_id").to_pylist(),
        held.column("geography_source_code").to_pylist(),
        held.column("geography_key").to_pylist(),
        strict=True,
    )
    in_map = map_code or (lambda code: code)

    def expected(code: str | None) -> str | None:
        if map_code and code is not None and code in geo_map:  # listed whole (gus_dbw: seed dbw_area, D46)
            return geo_map[code]
        return expected_area(geo_map, code if code is None else in_map(code))

    changed = {block for block, code, key in rows if expected(code) != key}
    return changed, digest


def area_group(source: str, geo_map: dict[str, str], codes: set[str]) -> int:
    """The load-order group (index of GROUPS) of a block that holds these geography codes."""
    polish = SOURCES[source].get("polish_code", "")
    group = 2
    for code in codes:
        key = geo_map.get(code, "_X")
        if key.startswith(POLISH_REGION_KEYS) or (
            key == "_X" and polish and code.startswith(polish) and code != polish
        ):
            return 0
        if key not in ("_X", "_Z") and not key.startswith(REGION_KEYS):
            group = 1
    return group


def without_geography(source: str, lookups: dict[str, str]) -> set[str] | None:
    """Blocks whose structure has no geography dimension (upper case), from the source's structure lookup;
    None when the source declares no such lookup. A block the lookup does not list is not in the set."""
    import pyarrow.parquet as pq

    spec = SOURCES[source].get("geography_dimension")
    if not spec:
        return None
    lookup, block_column, dimension_column, dimension = spec
    table = pq.read_table(lookups[lookup], columns=[block_column, dimension_column])
    listed: dict[str, bool] = {}
    for block, held in zip(table.column(0).to_pylist(), table.column(1).to_pylist(), strict=True):
        if block is not None:
            listed[block.upper()] = listed.get(block.upper(), False) or str(held).lower() == dimension
    return {block for block, has in listed.items() if not has}


def load_order(
    source: str, todo: list[dict[str, Any]], geo_map: dict[str, str], seconds: float, no_area: set[str] | None = None
) -> tuple[dict[str, int], set[str]]:
    """Block -> load-order group, and the blocks whose group was decided. A block without a geography dimension
    (``no_area``, from the structure) is group 2 and nothing is read for it. For the others the group comes from
    the geography column of the Silver files of the blocks to build (one column; nothing is read for a block that
    needs no build). A block whose files were not read (the source names no geography column, or not within
    ``seconds``) is ordered with the countries (group 1) but is not decided: the run reports it apart."""
    import duckdb

    from warehouse import entity

    column = SOURCES[source].get("geography_column")
    groups = {c["block"]: 2 if c["block"] in (no_area or ()) else 1 for c in todo}
    decided = {c["block"] for c in todo if c["block"] in (no_area or ())}
    todo = [c for c in todo if c["block"] not in (no_area or ())]
    if not column or not todo:
        return groups, decided
    # DuckDB names a file as it was given; the scheme is dropped in case a version spells it another way
    block_of_path = {path.split("://", 1)[-1]: c["block"] for c in todo for path in c["paths"]}
    codes: dict[str, set[str]] = {c["block"]: set() for c in todo}
    read: set[str] = set()
    paths = [path for c in sorted(todo, key=lambda c: c["rows"]) for path in c["paths"]]
    deadline = time.monotonic() + seconds
    con = duckdb.connect()
    try:
        if any(path.startswith("s3://") for path in paths):
            entity._remote(con)
        for start in range(0, len(paths), PROBE_FILES):
            if time.monotonic() > deadline:
                break
            batch = paths[start : start + PROBE_FILES]
            files = ", ".join("'" + path.replace("'", "''") + "'" for path in batch)
            try:
                rows = con.execute(
                    f"SELECT DISTINCT filename, {column} FROM read_parquet([{files}], filename = true)"
                ).fetchall()
            except duckdb.Error:  # the order is a preference: a batch that cannot be read keeps group 1
                continue
            named = [(path.split("://", 1)[-1], code) for path, code in rows]
            if any(path not in block_of_path for path, _ in named):  # not one of the files asked for
                continue
            for path, code in named:
                if code is not None:
                    codes[block_of_path[path]].add(code)
            read.update(block_of_path[path.split("://", 1)[-1]] for path in batch)
    finally:
        con.close()
    for block in read:
        groups[block] = area_group(source, geo_map, codes[block])
    return groups, decided | read
