"""What a run says at its end.

Moved here from warehouse/observations.py by FACTS-002.
Holds, unchanged: coverage, commit_phases, COMMIT_PHASES_NOTICE, annotate_commit_phases, REJECTED, completeness,
load_ranks, blocks_in_gold.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
from typing import Any

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse.observations_parts.blocks import ENTITY, table_ids
from warehouse.observations_parts.plan import export_assignment, export_lookups, export_promotion, model_digest, plan
from warehouse.observations_parts.settings import SOURCES

REJECTED = ("gold", "observations_rejected")


def load_ranks(source: str, lookups: dict[str, str]) -> dict[str, int]:
    """Block -> its place in the load order (decision O43), from the lookup the source names: the rank
    of the highest value the block has in the rank column (ranks: ascending (upper bound, rank) pairs).
    Empty for a source without such a lookup; a block the lookup does not know is built with the last group."""
    import pyarrow.parquet as pq

    order = SOURCES[source].get("load_order")
    if not order:
        return {}
    lookup, block_column, rank_column, ranks = order
    data = pq.read_table(lookups[lookup], columns=[block_column, rank_column])
    highest: dict[str, int] = {}
    for block, value in zip(data.column(block_column).to_pylist(), data.column(rank_column).to_pylist(), strict=True):
        if block is not None and value is not None:
            highest[block] = max(highest.get(block, value), value)
    return {
        SOURCES[source]["block_of"](str(block)): next((rank for bound, rank in ranks if value <= bound), ranks[-1][1])
        for block, value in highest.items()
    }


def blocks_in_gold(cat, source: str, namespace: str = "gold") -> int:
    """Blocks the source's measures table holds (every built block has measures; its rows may all be in subject
    facts, P4); 0 when the table does not exist. Reads metadata only."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        table = bf.retry(lambda: cat.load_table(table_ids(source, namespace)["measures"]), "measures")
    except NoSuchTableError:
        return 0
    return len(et.state(table, ENTITY))


def coverage(
    source: str,
    p: dict,
    built: list[dict[str, Any]],
    removed: set[str],
    excluded_now: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Series in Gold over loaded series, after a run (docs/gold-coverage.md, decision 10), from the tables'
    file lists as the plan read them plus the run's own results; no data is read.

    A block in Gold holds every loaded series that no stated rule excludes (it is accepted whole), so its
    loaded series are its Gold series: the row count of its file in gold.<source>_series. The loaded series
    of a block that waits or is rejected are not known before its first build; they are estimated from its
    Silver rows at the series-per-Silver-row ratio of the blocks in Gold, and the result says so.

    A block not in Gold that is an explained exclusion (EXCLUDED: recorded earlier, ``p["excluded"]``, or by this
    run, ``excluded_now``; block -> its Silver rows with a value) loads no series: it is counted apart, with those
    rows, and left out of the blocks not in Gold, the estimate and the Silver row share."""
    series = dict(p["series_held"])
    for block in removed:
        series.pop(block, None)
    for result in built:
        series[result["block"]] = result["series"]
    silver_rows = p["silver_rows"]
    excluded = {
        block: rows
        for block, rows in {**p.get("excluded", {}), **(excluded_now or {})}.items()
        if block in silver_rows and block not in series
    }
    in_gold = sum(series.values())
    rows_in_gold = sum(silver_rows.get(block, 0) for block in series)
    rows_waiting = sum(rows for block, rows in silver_rows.items() if block not in series and block not in excluded)
    waiting = sum(1 for block in silver_rows if block not in series and block not in excluded)
    estimate = round(in_gold / rows_in_gold * rows_waiting) if rows_in_gold and rows_waiting else 0
    out = {
        "blocks_in_gold": len(series),
        "blocks_in_silver": len(silver_rows),
        "blocks_not_in_gold": waiting,
        "blocks_excluded": len(excluded),  # explained exclusions, not in blocks_not_in_gold
        "excluded_rows": sum(excluded.values()),  # their Silver rows with a value
        "series_in_gold": in_gold,
        "loaded_series": in_gold + estimate,
        "loaded_series_estimated": estimate,  # of the blocks not in Gold; 0 = the number is exact
        "coverage_pct": round(100 * in_gold / (in_gold + estimate), 2) if in_gold + estimate else 0.0,
        "silver_rows_in_gold_blocks_pct": round(100 * rows_in_gold / (rows_in_gold + rows_waiting), 2)
        if rows_in_gold + rows_waiting
        else 0.0,
    }
    if waiting and not rows_in_gold:
        out["coverage_pct"] = 0.0
    return out


def commit_phases(tables: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per table: commits, attempts, data files added and deleted, manifests after the last commit, and seconds by
    phase (et.PHASES) in total and per commit."""
    out = {}
    for name, item in sorted(tables.items()):
        n = item["commits"]
        out[name] = {
            **{k: item[k] for k in ("commits", "attempts", "data_files_added", "data_files_deleted", "manifests")},
            "seconds": {phase: round(item["seconds"][phase], 1) for phase in et.PHASES},
            "mean_seconds": {phase: round(item["seconds"][phase] / n, 2) for phase in et.PHASES} if n else {},
        }
    return out


COMMIT_PHASES_NOTICE = 3600  # characters of one commit phases notice (report.ANNOTATION_LIMIT is 3900)


def annotate_commit_phases(source: str, phases: dict[str, dict[str, Any]]) -> None:
    """The per-table commit phases as notices, as many as the annotation limit needs: per table [commits,
    attempts, data files added, deleted, manifests, [total seconds by phase], [mean seconds by phase]]."""
    rows = {
        name: [
            t["commits"],
            t["attempts"],
            t["data_files_added"],
            t["data_files_deleted"],
            t["manifests"],
            [round(t["seconds"][p]) for p in et.PHASES],
            [t["mean_seconds"].get(p, 0) for p in et.PHASES],
        ]
        for name, t in phases.items()
    }
    head = {"columns": ["commits", "attempts", "files_added", "files_deleted", "manifests", "seconds", "mean_seconds"]}
    head["phases"] = list(et.PHASES)
    parts: list[dict[str, Any]] = []
    for name, row in rows.items():
        if not parts or len(json.dumps({**head, "tables": {**parts[-1], name: row}})) > COMMIT_PHASES_NOTICE:
            parts.append({})
        parts[-1][name] = row
    for number, part in enumerate(parts, 1):
        annotate("notice", f"{source} gold commit phases {number}/{len(parts)}", {**head, "tables": part})


def completeness(source: str) -> dict[str, Any]:
    """Gold against Silver for the source, from file lists (and the geography rows when the map changed):
    blocks holding the expected recipe. Reads only."""
    from pyiceberg.exceptions import NoSuchTableError

    cat = bf.retry(catalog, "catalog")
    with tempfile.TemporaryDirectory() as directory:
        _, geo_map = export_lookups(cat, source, Path(directory))
        _, promotion = export_promotion(cat, source, Path(directory))
        paths, digest = export_assignment(source, Path(directory))
        try:
            p = plan(
                cat,
                source,
                model_digest(source),
                geo_map,
                "gold",
                REJECTED,
                None,
                create=False,
                promotion=promotion,
                assignment={"paths": paths, "digest": digest},
            )
        except NoSuchTableError as exc:
            return {"source": source, "error": f"table missing: {exc}"}
    return {
        "source": source,
        "blocks_in_silver": p["blocks"],
        "gold_complete": len(p["complete"]),
        "to_build": len(p["todo"]),
        "remapped_geography": p["remapped"],
        "remapped_promotion": p["remapped_promotion"],
        "remapped_assignment": p["remapped_assignment"],
        "rejected": len(p["rejected"]),
        "rejected_sample": p["rejected"][:10],
        "excluded": len(p["excluded"]),
        "excluded_sample": sorted(p["excluded"])[:10],
        "to_remove": len(p["gone"]),
    }
