"""Small answers for the plan: digests, sources of a block and what stands in Gold.

Moved here from warehouse/facts.py by FACTS-010.
Holds, unchanged: FEED, gold_block, RULE_BLOCK, pairs_digest, block_sources, curated_state, matches,
dataset_expression, INDICATOR, INDICATOR_COLUMNS, export_indicator.
"""

from __future__ import annotations

from fnmatch import fnmatchcase
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from warehouse import observations as ob

FEED = "curated"  # gold_block = curated:<block model>

# The per-block writer's gold_block; the curated feed puts its own in place (entity.apply checks the text is there).
RULE_BLOCK = "'rule:' || b.source_system || ':' || b.block_id as gold_block"

INDICATOR = ("gold", "dim_indicator")

INDICATOR_COLUMNS = ("measure_key", "indicator_sk", "source_sk", "subject_area", "source_system", "feed", "is_special")


def dataset_expression(regs: dict[str, dict[str, Any]]) -> str:
    """poc_breakdown_dataset_key() of macros/source_registration.sql as one SQL expression: the declared
    `breakdown_dataset` of each registration that has one, by its source_system, in name order; else
    source_system || ':' || block_id."""
    declared = sorted((r["sources"][0], r["breakdown_dataset"]) for r in regs.values() if r["breakdown_dataset"])
    if not declared:
        return ob.DATASET_MARK
    cases = " ".join(f"when '{source}' then ({expression})" for source, expression in declared)
    return f"case source_system {cases} else source_system || ':' || block_id end"


def gold_block(model: str) -> str:
    return f"{FEED}:{model}"


def export_indicator(cat, directory: Path) -> tuple[dict[str, str], dict[str, list[tuple]]]:
    """gold.dim_indicator's curated measures as the projection's `measures` (measure_key, indicator_sk, source_sk,
    subject_area), and the routing lists (`subject_areas`, `fact_frequency`) as the per-block writer has them, as local
    Parquet files; and source_system -> its measures' (measure_key, indicator_sk, source_sk, subject_area), sorted,
    for the recipes. The table is a dbt table the model build may be swapping: read as the per-block writer reads one
    (ob.load_swapped)."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    table = ob.load_swapped(cat, INDICATOR)
    data = bf.retry(lambda: table.scan(selected_fields=INDICATOR_COLUMNS).to_arrow(), "dim_indicator")
    data = data.filter(pc.and_(pc.equal(data.column("feed"), FEED), pc.invert(data.column("is_special"))))
    keys = data.column("measure_key").to_pylist()
    if len(set(keys)) != len(keys):
        raise RuntimeError(f"gold.dim_indicator repeats {len(keys) - len(set(keys))} curated measure_key values")
    paths = {"measures": str(directory / "measures.parquet")}
    pq.write_table(data.select(["measure_key", "indicator_sk", "source_sk", "subject_area"]), paths["measures"])
    by_source: dict[str, list[tuple]] = {}
    for row in data.select(["source_system", "measure_key", "indicator_sk", "source_sk", "subject_area"]).to_pylist():
        by_source.setdefault(row["source_system"], []).append(
            (row["measure_key"], row["indicator_sk"], row["source_sk"], row["subject_area"])
        )
    for name, columns, rows in (
        ("subject_areas", ("subject_area",), [(s,) for s in ob.statistical_subjects()]),
        ("fact_frequency", ("frequency", "word"), sorted(ob.fact_frequencies().items())),
    ):
        paths[name] = str(directory / f"{name}.parquet")
        pq.write_table(
            pa.table({c: pa.array([r[i] for r in rows], pa.string()) for i, c in enumerate(columns)}), paths[name]
        )
    return paths, {source: sorted(rows) for source, rows in by_source.items()}


def pairs_digest(by_source: dict[str, list[tuple]], sources: list[str]) -> str:
    """Digest of the measures of the block's source systems as dim_indicator gives them (keys and subject area)."""
    rows = [[s, *map(str, r)] for s in sorted(sources) for r in by_source.get(s, [])]
    return sha256(json.dumps(rows).encode()).hexdigest()[:8]


def block_sources(item: dict[str, Any], memory: str = "1GB") -> list[str]:
    """The source_system values a block's build table holds (one column of its files, or of its scan)."""
    from warehouse import entity

    con = entity._connect(memory, None)
    try:
        if item.get("scan"):
            import pyarrow.compute as pc

            table = ob.load_swapped(catalog(), tuple(item["scan"]["table"]))
            data = bf.retry(
                lambda: table.scan(
                    snapshot_id=item["scan"]["snapshot_id"], selected_fields=("source_system",)
                ).to_arrow(),
                "block_sources",
            )
            return sorted(str(v) for v in pc.unique(data.column("source_system")).to_pylist() if v is not None)
        entity._remote(con)
        files = ", ".join("'" + p.replace("'", "") + "'" for p in item["paths"])
        rows = con.execute(f"select distinct source_system from read_parquet([{files}])").fetchall()
    finally:
        con.close()
    return sorted(str(r[0]) for r in rows if r[0] is not None)


def curated_state(table) -> dict[str, list[str]]:
    """Block model -> its files in a subject fact (the partitions curated:<block model>), from the file list only."""
    if table is None:
        return {}
    prefix = gold_block("")
    return {
        k.removeprefix(prefix): v["paths"]
        for k, v in et.state(table, ob.FACT_PARTITION).items()
        if k and k.startswith(prefix)
    }


def matches(only: set[str] | None, model: str) -> bool:
    return only is None or any(fnmatchcase(model.upper(), pattern) for pattern in only)
