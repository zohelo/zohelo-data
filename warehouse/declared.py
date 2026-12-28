"""What the warehouse is declared to build: the shared lists of warehouse.yaml plus each source's own lines.

A source declares its Gold tables (`gold:`) and the row ceilings of its full-rebuild models
(`full_rebuild:`) in its own `ingestion/sources/<source>.yaml`, so a new source adds no line to
warehouse.yaml (docs/source-registration.md). warehouse.yaml keeps what belongs to no single source: the
conformed dimensions, facts, seeds and KPI metrics. Every reader of the two lists goes through this module
(warehouse/build.py, ops/checks/gold.py, ops/tracker.py, ops/retire_tables.py, ops/platform_inventory.py).
What dbt builds is found in its program files, so a new table needs no line in either list; its row ceiling stands as
`rows_at_most` (with `rows_exception` above one million) under `config: meta:` in the description file beside it.
A name in a list that no program builds any more has no effect. Reads files only: no R2, no dbt.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
import re
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLATFORM = ROOT / "warehouse" / "warehouse.yaml"
SOURCES = ROOT / "ingestion" / "sources"
# The catalog namespaces of the Gold layer: `gold` holds facts, dimensions, bridges and (until P5/P6 of the Gold
# redesign, docs/model.md) entity and catalogue tables; `gold_stage` holds the build stages and other staging tables
# (warehouse/models/gold_stage/). A `gold:` list names tables of both, as `gold.<table>` or `gold_stage.<table>`.
GOLD_NAMESPACES = ("gold", "gold_stage")
ALIAS = re.compile(r"alias\s*=\s*['\"]([a-z0-9_]+)['\"]")
# A subject fact: the per-block writers write it, dbt never does.
WRITTEN_PER_BLOCK = re.compile(r"materialized\s*=\s*['\"]gold_external['\"]")
# Tables that programs other than dbt write: gold.coverage by bronze.verify, the others by gold.observations.
OTHER_WRITERS = ("gold.coverage", "gold.observations_rejected")
PER_BLOCK_TABLES = (
    "observations",
    "series",
    "measures",
    "geography",
    "breakdown",
    "breakdown_slot",
    "breakdown_member",
)


def platform() -> dict[str, Any]:
    return yaml.safe_load(PLATFORM.read_text()) or {}


def sources() -> dict[str, dict[str, Any]]:
    """source_system → its declaration, in file-name order."""
    return {path.stem: yaml.safe_load(path.read_text()) or {} for path in sorted(SOURCES.glob("*.yaml"))}


def model_files() -> list[Path]:
    """The program files of the dbt models of every layer."""
    return [path for path in sorted((ROOT / "warehouse/models").rglob("*")) if path.suffix in (".sql", ".py")]


def built_by_dbt() -> list[str]:
    """`<namespace>.<table>` of every seed and every Gold model that dbt builds, by alias where a model has one."""
    names = [f"gold.{path.stem}" for path in sorted((ROOT / "warehouse/seeds").glob("*.csv"))]
    for path in model_files():
        namespace = path.relative_to(ROOT / "warehouse/models").parts[0]
        if namespace not in GOLD_NAMESPACES:
            continue
        text = path.read_text(encoding="utf-8")
        if not WRITTEN_PER_BLOCK.search(text):
            alias = ALIAS.search(text)
            names.append(f"{namespace}.{alias.group(1) if alias else path.stem}")
    return names


def written_by_others() -> set[str]:
    """The Gold tables that dbt does not build: OTHER_WRITERS and the tables per block of each source with a build
    stage warehouse/entity/gold_<source>_build.sql."""
    stages = (ROOT / "warehouse/entity").glob("gold_*_build.sql")
    sources_of_stages = [path.stem.removeprefix("gold_").removesuffix("_build") for path in stages]
    return {*OTHER_WRITERS, *(f"gold.{source}_{table}" for source in sources_of_stages for table in PER_BLOCK_TABLES)}


def gold() -> list[str]:
    """Every Gold table that exists by the program files, once: first those of warehouse.yaml `gold` and of each
    source's `gold:` list, in that order, then what dbt builds and no list names. A listed name that no program
    writes is left out. A name is `<namespace>.<table>` with a namespace of GOLD_NAMESPACES."""
    built = built_by_dbt()
    known = {*built, *written_by_others()}
    listed = list(platform().get("gold") or [])
    for config in sources().values():
        listed += config.get("gold") or []
    return list(dict.fromkeys([name for name in listed if name in known] + built))


def beside_models() -> list[tuple[str, dict[str, Any], str]]:
    """(model, ceiling, file name) of every description file under warehouse/models/ that states `rows_at_most`."""
    found = []
    for path in sorted((ROOT / "warehouse/models").rglob("*.yml")):
        text = path.read_text(encoding="utf-8")
        if "rows_at_most" not in text:
            continue
        for model in (yaml.safe_load(text) or {}).get("models") or []:
            meta = (model.get("config") or {}).get("meta") or {}
            if "rows_at_most" in meta:
                more = {"exception": meta["rows_exception"]} if "rows_exception" in meta else {}
                found.append((model["name"], {"rows": meta["rows_at_most"], **more}, path.name))
    return found


def ceilings_by_file() -> list[tuple[str, dict[str, Any], str]]:
    """(model, ceiling, file name) of every declared ceiling whose model exists: warehouse.yaml, each source's own
    file, then the description files beside the models."""
    declared = [(model, entry, PLATFORM.name) for model, entry in (platform().get("full_rebuild") or {}).items()]
    for source, config in sources().items():
        entries = (config.get("full_rebuild") or {}).items()
        declared += [(model, entry, f"{source}.yaml") for model, entry in entries]
    models = {path.stem for path in model_files()}
    return [one for one in declared + beside_models() if one[0] in models]


def full_rebuild() -> dict[str, dict[str, Any]]:
    """model → {rows: ceiling[, exception]} of every full-rebuild dbt model (owner policy #822), from
    ceilings_by_file(). A model declared twice keeps the first entry; ops/checks/gold.py fails on it
    (`full_rebuild_twice`)."""
    ceilings: dict[str, dict[str, Any]] = {}
    for model, entry, _ in ceilings_by_file():
        ceilings.setdefault(model, entry)
    return ceilings


def ceiling(entry: dict[str, Any], today: dt.date | None = None) -> int:
    """The row ceiling of one `full_rebuild` entry on `today`: `rows`, plus `per_week` rows for every full
    week since `since` when the model keeps one copy per snapshot of a source that loads on a schedule
    (#3595: the GLEIF totals grow by one weekly golden copy). The allowance never shrinks the ceiling
    before `since`, and a model that grows faster than declared still warns and fails as before."""
    rows = int(entry["rows"])
    per_week = entry.get("per_week")
    if not per_week:
        return rows
    since = entry["since"]
    since = since if isinstance(since, dt.date) else dt.date.fromisoformat(str(since))
    weeks = max(0, ((today or dt.date.today()) - since).days // 7)
    return rows + int(per_week) * weeks


def full_rebuild_twice() -> list[str]:
    """Models whose ceiling is declared in more than one file, as `model (file, file)`."""
    seen: dict[str, list[str]] = {}
    for model, _, file in ceilings_by_file():
        seen.setdefault(model, []).append(file)
    return sorted(f"{model} ({', '.join(files)})" for model, files in seen.items() if len(files) > 1)
