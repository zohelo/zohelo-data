"""Which blocks have to be loaded.

Moved here from warehouse/observations.py by FACTS-002.
Holds, unchanged: ASSIGNMENT_DIGEST, export_assignment, assignment_remapped, export_lookups, PROMOTIONS, QUALIFIERS,
PROMOTION_DIGEST, export_promotion, promotion_remapped, EXCLUDED_ROWS, model_digest, matches, plan.
"""

from __future__ import annotations

from fnmatch import fnmatchcase
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from warehouse.observations_parts.blocks import (
    ENTITY,
    ensure_table,
    fact_frequencies,
    fact_state,
    fact_tables,
    load_swapped,
    recipe_of_file,
    remapped_blocks,
    silver_blocks,
    statistical_subjects,
    table_ids,
)
from warehouse.observations_parts.settings import (
    ASSIGNMENT,
    COMBINATIONS,
    EMPTY,
    FACT_COLUMNS,
    FACT_SORT,
    SOURCES,
    TABLES,
)
from warehouse.observations_parts.work import ASSIGNED, EXCLUDED, LABELS, build_stages

MODELS = Path(__file__).resolve().parents[1] / "entity"

ASSIGNMENT_DIGEST = "zohelo.assignment_digest"  # on gold.<source>_measures, as MAP_DIGEST on _geography

# Promotion maps (D50 rule 5): the conformed dimension -> its gold_stage map and key column. A map row is keyed by
# source_system, source_dimension (the breakdown's dimension id; a source with SOURCES `map_scope: block` writes
# `<block>:<dimension>`) and source_code; only `exact` rows put the key on gold.<source>_breakdown.
PROMOTIONS = {"sex": ("gold_stage", "map_sex", "sex_key"), "age": ("gold_stage", "map_age", "age_key")}

# Pairs that make an exact promotion of another dimension inexact in the combinations that hold them: source ->
# (dimension id, code, promoted dimension, match type). Eurostat agedef=REACH counts the age reached during the year,
# while the exact map_age rows read the code as completed age (#3649, PR 2 review).
QUALIFIERS: dict[str, tuple[tuple[str, str, str, str], ...]] = {"eurostat": (("agedef", "REACH", "age", "partial"),)}

PROMOTION_DIGEST = "zohelo.promotion_map_digest"  # on gold.<source>_breakdown_member, as MAP_DIGEST on _geography

EXCLUDED_ROWS = re.compile(r"(\d+) rows with a value$")


def export_assignment(source: str, directory: Path) -> tuple[dict[str, str], str]:
    """The source's rows of the lists that decide a measure's subject area and additivity (gold_measure_assignment.sql)
    and the routing lists (statistical subject areas, fact frequency words), as local Parquet files read by the
    block's measures and fact rows; and their digest (a rejection holds for these lists only). Read from the
    repository (warehouse/seed_rows.py), the same files the dbt build reads into gold.indicator_subject etc."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from warehouse import seed_rows

    def own(name: str, columns: tuple[str, ...]) -> list[tuple]:
        return sorted(
            tuple(r.get(c) or "" for c in columns) for r in seed_rows.rows(name) if r.get("source_system") == source
        )

    tables = {
        "subject_rows": (
            ("measure_key_pattern", "domain_key"),
            own("indicator_subject", ("measure_key_pattern", "domain_key")),
        ),
        "domains": (
            ("domain_key", "subject_area"),
            sorted((r["domain_key"], r.get("subject_area") or "") for r in seed_rows.rows("domain")),
        ),
        "additivity_rows": (
            ("measure_key_pattern", "additivity"),
            own("indicator_additivity", ("measure_key_pattern", "additivity")),
        ),
        "unit_rows": (
            ("unit_code", "measure_key_pattern", "unit_key"),
            own("unit_map", ("unit_code", "measure_key_pattern", "unit_key")),
        ),
        "units": (
            ("unit_key", "is_rate"),
            sorted((r["unit_key"], r.get("is_rate") or "") for r in seed_rows.rows("unit")),
        ),
        "subject_areas": (("subject_area",), [(s,) for s in statistical_subjects()]),
        "fact_frequency": (("frequency", "word"), sorted(fact_frequencies().items())),
    }
    paths = {}
    for name, (columns, rows) in tables.items():
        paths[name] = str(directory / f"{name}.parquet")
        data = {c: pa.array([r[i] for r in rows], pa.string()) for i, c in enumerate(columns)}
        pq.write_table(pa.table(data), paths[name])
    text = json.dumps({name: rows for name, (_, rows) in sorted(tables.items())})
    return paths, sha256(text.encode()).hexdigest()[:16]


def assignment_remapped(table, paths: dict[str, str], digest: str, memory: str = "2GB") -> set[str]:
    """Blocks holding a measure whose subject area, domain or additivity differs from what the lists say now
    (gold.<source>_measures against gold_measure_assignment.sql over the same measures). The table's rows are read
    only when the lists changed since they were last checked (table property ASSIGNMENT_DIGEST); a table written
    before the columns existed holds them as null, so each of its blocks differs."""
    if table is None or table.properties.get(ASSIGNMENT_DIGEST) == digest or table.current_snapshot() is None:
        return set()
    held_columns = {f.name for f in table.schema().fields}
    fields = ("block_id", "measure_key", "unit_key", *ASSIGNED)
    if not set(fields) <= held_columns:
        return set(et.state(table, ENTITY))
    import duckdb

    held = table.scan(selected_fields=fields).to_arrow()
    con = duckdb.connect()
    try:
        con.execute(f"SET memory_limit = '{memory}'")
        con.register("held", held)
        for name, path in paths.items():
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.replace(chr(39), '')}')")
        con.execute("CREATE VIEW build AS SELECT measure_key, unit_key AS unit_code FROM held")
        sql = (MODELS / f"{ASSIGNMENT}.sql").read_text(encoding="utf-8")
        on = " or ".join(f"h.{c} is distinct from a.{c}" for c in ASSIGNED)
        rows = con.execute(
            f"with a as ({sql}) select distinct h.block_id from held as h left join a using (measure_key) where {on}"
        ).fetchall()
    finally:
        con.close()
    return {r[0] for r in rows}


def export_lookups(cat, source: str, directory: Path) -> tuple[dict[str, str], dict[str, str]]:
    """The source's lookup tables as local Parquet files (read once per run), and its geography map
    (source code -> geography_key)."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    spec = SOURCES[source]
    paths, geo_map = {}, {}
    for name, (namespace, table, columns, only_source) in spec["lookups"].items():
        data = bf.retry(lambda n=namespace, t=table, c=columns: cat.load_table((n, t)).scan(selected_fields=c), name)
        data = data.to_arrow()
        if only_source:
            column, value = only_source if isinstance(only_source, tuple) else ("source_system", only_source)
            data = data.filter(pc.equal(data.column(column), value)).drop_columns([column])
        if name in spec["keyed_by"]:
            codes, keys = data.column("source_code").to_pylist(), data.column("geography_key").to_pylist()
            geo_map = dict(zip(codes, keys, strict=True))
        paths[name] = str(directory / f"{name}.parquet")
        pq.write_table(data, paths[name])
    if spec.get("map_model"):
        import duckdb

        con = duckdb.connect()
        try:
            for name, path in paths.items():
                con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.replace(chr(39), '')}')")
            for name, model in spec.get("map_views", {}).items():
                con.execute(f"CREATE VIEW {name} AS\n" + (MODELS / f"{model}.sql").read_text(encoding="utf-8"))
            data = con.sql((MODELS / f"{spec['map_model']}.sql").read_text(encoding="utf-8")).to_arrow_table()
        finally:
            con.close()
        codes, keys = data.column("source_code").to_pylist(), data.column("geography_key").to_pylist()
        geo_map = dict(zip(codes, keys, strict=True))
        if len(geo_map) != len(codes):  # two rows for one code would repeat every row of that unit
            raise RuntimeError(
                f"{source}: {spec['map_model']} gives {len(codes) - len(geo_map)} codes more than one area"
            )
        for name in spec["keyed_by"]:
            paths[name] = str(directory / f"{name}.by_rule.parquet")
            pq.write_table(data, paths[name])
    return paths, geo_map


def export_promotion(cat, source: str, directory: Path) -> tuple[dict[str, str], dict[str, Any]]:
    """The source's rows of the promotion maps (PROMOTIONS) and its qualifier pairs (QUALIFIERS) as the local
    lookups ``promotion`` and ``qualifier``, and the same rows for the changed-map check (``promotion_remapped``):
    {"rows": {(block or None, dimension_id, code): (promoted_to, conformed_key, match_type)}, "dimensions":
    {(block or None, dimension_id): promoted_to}, "qualifiers": {(dimension_id, code): (promoted_to, match_type)},
    "scoped": bool, "digest": str}. A code listed twice, or a dimension promoted to two dimensions, stops the run:
    either would repeat the block's pairs."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    scoped = SOURCES[source].get("map_scope") == "block"
    rows: dict[tuple[str | None, str, str], tuple[str, str, str]] = {}
    dimensions: dict[tuple[str | None, str], str] = {}
    for promoted_to, (namespace, table, key) in PROMOTIONS.items():
        fields = ("source_system", "source_dimension", "source_code", key, "match_type")
        data = bf.retry(lambda n=namespace, t=table, f=fields: load_swapped(cat, (n, t)).scan(selected_fields=f), table)
        data = data.to_arrow()
        for system, dimension, code, value, match in zip(*(data.column(f).to_pylist() for f in fields), strict=True):
            if system != source or dimension is None or code is None:
                continue
            block = None
            if scoped:
                if ":" not in dimension:
                    raise ValueError(f"{source}: {table} names dimension {dimension!r}, not <block>:<dimension>")
                block, dimension = dimension.split(":", 1)
            if dimensions.setdefault((block, dimension), promoted_to) != promoted_to:
                raise ValueError(f"{source}: dimension {dimension!r} is in two promotion maps")
            if (block, dimension, code) in rows:
                raise ValueError(f"{source}: {table} lists {dimension!r} {code!r} twice")
            rows[(block, dimension, code)] = (promoted_to, value, match)
    qualifiers = {(d, c): (to, match) for d, c, to, match in QUALIFIERS.get(source, ())}
    paths = {"promotion": str(directory / "promotion.parquet"), "qualifier": str(directory / "qualifier.parquet")}
    promoted = [(to, block, d, c, value, match) for (block, d, c), (to, value, match) in rows.items()]
    qualifying = [(d, c, to, match) for (d, c), (to, match) in qualifiers.items()]
    for path, names, listed_rows in (
        (
            paths["promotion"],
            ("promoted_to", "map_block", "dimension_id", "code", "conformed_key", "match_type"),
            promoted,
        ),
        (paths["qualifier"], ("dimension_id", "code", "promoted_to", "match_type"), qualifying),
    ):
        table = {name: pa.array([r[i] for r in listed_rows], pa.string()) for i, name in enumerate(names)}
        pq.write_table(pa.table(table), path)
    listed = sorted([[b or "", d, c, *(v or "" for v in value)] for (b, d, c), value in rows.items()])
    text = json.dumps({"rows": listed, "qualifiers": sorted([*k, *v] for k, v in qualifiers.items())})
    digest = sha256(text.encode()).hexdigest()[:16]
    return paths, {"rows": rows, "dimensions": dimensions, "qualifiers": qualifiers, "scoped": scoped, "digest": digest}


def promotion_remapped(table, promotion: dict[str, Any]) -> tuple[set[str], str]:
    """Blocks holding a breakdown code whose promotion differs from the maps now (gold.<source>_breakdown_member:
    promoted_to, conformed_key, match_type), and the maps' digest. The table's rows are read only when the maps
    changed since they were last checked (table property PROMOTION_DIGEST), as for the geography map."""
    digest = promotion["digest"]
    if table is None or table.properties.get(PROMOTION_DIGEST) == digest or table.current_snapshot() is None:
        return set(), digest
    fields = ("block_id", "dataset_key", "dimension_id", "code", "promoted_to", "conformed_key", "match_type")
    held = table.scan(selected_fields=fields).to_arrow()
    members = list(zip(*(held.column(f).to_pylist() for f in fields), strict=True))
    # (block, dataset) -> promoted dimension -> match type its qualifier pair sets (a qualifier holds in its dataset)
    qualified: dict[tuple[str, str], dict[str, str]] = {}
    for block, dataset, dimension, code, *_ in members:
        if (dimension, code) in promotion["qualifiers"]:
            to, match = promotion["qualifiers"][(dimension, code)]
            qualified.setdefault((block, dataset), {})[to] = match
    changed = set()
    for block, dataset, dimension, code, *now in members:
        scope = block if promotion["scoped"] else None
        to = promotion["dimensions"].get((scope, dimension))
        key, match = promotion["rows"].get((scope, dimension, code), (None, None, None))[1:] if to else (None, None)
        if match == "exact" and key != "_T" and to in qualified.get((block, dataset), {}):
            match = qualified[(block, dataset)][to]
        if [to, key, match] != now:
            changed.add(block)
    return changed, digest


def model_digest(source: str) -> str:
    """Digest of the Gold SQL of the source: with the Silver files and the block's geography mapping it
    decides a block's Gold files."""
    digest = sha256()
    spec = SOURCES[source]
    stages = sorted(set(build_stages(source).values()))
    rules = (spec.get("map_model"), *spec.get("map_views", {}).values(), *spec.get("prepare", {}).values(), *stages)
    projections = (
        COMBINATIONS["model"],
        spec.get("breakdown_labels", LABELS),
        ASSIGNMENT,
        *(t["model"] for t in TABLES.values()),
    )
    for model in (*(m for m in rules if m), *projections):
        digest.update((MODELS / f"{model}.sql").read_bytes())
    if spec.get("breakdown_dataset"):  # the source's dataset expression is part of its rule
        digest.update(spec["breakdown_dataset"].encode())
    # the subject facts' frequency words, columns and order (P4, #3665), and which subject areas are statistical (a
    # row goes to a subject fact only for those; a measure's own subject enters through the assignment pairs)
    digest.update(
        json.dumps([sorted(fact_frequencies().items()), FACT_COLUMNS, FACT_SORT, statistical_subjects()]).encode()
    )
    return digest.hexdigest()[:12]


def matches(only: set[str] | None, block: str) -> bool:
    """Whether a block is in the run's filter: block ids or globs, compared in upper case; no filter = all."""
    return only is None or any(fnmatchcase(block.upper(), pattern) for pattern in only)


def plan(
    cat,
    source: str,
    digest: str,
    geo_map: dict[str, str],
    namespace: str,
    rejected_id: tuple[str, str],
    only: set[str] | None,
    create: bool = True,
    promotion: dict[str, Any] | None = None,
    assignment: dict[str, Any] | None = None,
) -> dict:
    """What each block needs, from the tables' file lists: build (new Silver files, new rule, a changed
    mapping of one of its geography or promoted breakdown codes, a changed subject area or additivity of one of its
    measures), or removal (the block left Silver). The subject facts the source's blocks are in count as tables of
    the block (P4). ``assignment``: {"paths", "digest"} of export_assignment.
    ``create=False`` (checks): reads only, never creates a table; a table that does not exist yet holds no block."""
    from pyiceberg.exceptions import NoSuchTableError

    listed = silver_blocks(cat, source)
    if not listed:
        raise RuntimeError(f"{source}: the Silver table lists no blocks; nothing is built or removed")
    blocks = {b: v for b, v in listed.items() if matches(only, b)}
    ids = table_ids(source, namespace)
    states, tables = {}, {}
    for name, table_id in ids.items():
        if create:
            tables[name] = ensure_table(cat, name, table_id)
        else:
            try:
                tables[name] = bf.retry(lambda t=table_id: cat.load_table(t), name)
            except NoSuchTableError:
                tables[name] = None
        states[name] = et.state(tables[name], ENTITY) if tables[name] is not None else {}
    if tables["geography"] is None:
        remapped, map_digest = set(), sha256(json.dumps(sorted(geo_map.items())).encode()).hexdigest()[:16]
    else:
        remapped, map_digest = remapped_blocks(tables["geography"], geo_map, SOURCES[source].get("map_code"))
    promotion = promotion or {"digest": "", "rows": {}, "dimensions": {}, "qualifiers": {}, "scoped": False}
    promoted, promotion_digest = promotion_remapped(tables["breakdown_member"], promotion)
    assignment = assignment or {"paths": {}, "digest": ""}
    assigned = (
        assignment_remapped(tables["measures"], assignment["paths"], assignment["digest"])
        if assignment["paths"]
        else set()
    )
    maps_digest = f"{map_digest}.{promotion_digest}.{assignment['digest']}"  # a rejection holds for these maps only
    # the subject facts that exist, and the source's blocks in each (rule:<source>:<block>)
    facts = fact_tables(cat, namespace)
    fact_states = {name: fact_state(table, source) for name, table in facts.items()}
    refused = bf.retry(lambda: bf.rejected_hash_errors(cat, rejected_id), "rejected")
    # a block that built no row before exclusions were told apart (#3689) is checked once more, where the source
    # states its periods (SOURCES `unplaced`): the check then records an exclusion or a rejection that says why
    recheck = bool(SOURCES[source].get("unplaced"))
    todo, rejected, complete = [], [], []
    excluded: dict[str, int] = {}  # block -> its Silver rows with a value, none on a period the calendar places
    for block, item in sorted(blocks.items()):
        recipe = f"{item['silver_recipe']}.{digest}"  # the worker adds the block's geography and promotion digests
        error = refused.get(f"{source}:{block}:{recipe}.{maps_digest}")  # a fixed map retries the block
        if error is not None and error.startswith(EXCLUDED):
            found = EXCLUDED_ROWS.search(error)
            excluded[block] = int(found.group(1)) if found else 0
            continue
        if error is not None and not (recheck and error == EMPTY):
            rejected.append(block)
            continue
        held = [{recipe_of_file(p) for p in states[name].get(block, {}).get("paths", [])} for name in ids]
        # a table that may be empty and holds no file of the block counts as holding the recipe (they are committed
        # first, and measures, never empty, last: a block counts as built only when measures holds its recipe)
        held = [h for name, h in zip(ids, held, strict=True) if h or not TABLES[name].get("may_be_empty")]
        held += [{recipe_of_file(p) for p in state[block]["paths"]} for state in fact_states.values() if block in state]
        current = len(held[0]) == 1 and all(h == held[0] for h in held) and next(iter(held[0])).startswith(recipe + ".")
        if current and block not in remapped and block not in promoted and block not in assigned:
            complete.append(block)
        else:
            todo.append({"block": block, "recipe": recipe, **item})
    held_blocks = set().union(*(set(state) for state in [*states.values(), *fact_states.values()]))
    # a block leaves Gold only when it left Silver; a rejected new version keeps the version Gold holds
    gone = sorted(b for b in held_blocks if b not in listed and matches(only, b))
    # for the coverage annotation: a block is in Gold when the measures table (committed last) holds it
    series_held = {b: states["series"].get(b, {}).get("rows", 0) for b in states["measures"]}
    return {
        "blocks": len(blocks),
        "series_held": series_held,
        "silver_rows": {b: v["rows"] for b, v in listed.items()},
        "todo": todo,
        "rejected": rejected,
        "excluded": excluded,
        "complete": complete,
        "gone": gone,
        "held": len(held_blocks),
        "remapped": len(remapped & set(blocks)),
        "remapped_promotion": len(promoted & set(blocks)),
        "remapped_assignment": len(assigned & set(blocks)),
        "assignment_digest": assignment["digest"],
        "facts": facts,
        "fact_held": {name: set(state) for name, state in fact_states.items()},
        "map_digest": map_digest,
        "promotion_digest": promotion_digest,
        "maps_digest": maps_digest,
        "ids": ids,
        "tables": tables,
    }
