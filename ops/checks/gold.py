"""Rules about the tables of Gold.

Moved here from ops/repo_check.py by DOCS-001.
Holds, unchanged: EXTERNAL, GOLD_ALIAS, GOLD_FOLDERS, gold_namespace, PER_BLOCK_TABLES, NOT_DBT_GOLD, gold_list,
observations_entries, GOLD_BLOCK_TAG, GOLD_SHARED_LISTS, GOLD_BLOCK_EXEMPT, SOURCE_MACROS, REGISTRATION,
REGISTERED_MODEL, REGISTERED_BLOCKS, CTE_NAME, MAP_GEOGRAPHY, registrations, VALUE_RANGES, VALUE_RANGE_CALL,
VALUE_RANGE_MODELS, MACRO_NAME, value_ranges, gold_blocks, GOLD_STAGING_NAME, GOLD_ONLY_READERS, gold_namespaces,
INCREMENTAL, POLICY_ROWS, EXCEPTION, full_rebuild, growth_allowance, git.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]

MACRO_NAME = re.compile(r"\{%-?\s*macro\s+(\w+)")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


INCREMENTAL = re.compile(r"materialized\s*=\s*['\"]incremental['\"]")

# A model dbt never writes (Gold redesign P4, #3665 choice 8): no rows to bound, so no full_rebuild ceiling.
EXTERNAL = re.compile(r"materialized\s*=\s*['\"]gold_external['\"]")

POLICY_ROWS = 1_000_000  # owner policy #822: only tables below ~1M rows are rebuilt in full

EXCEPTION = re.compile(r"^#\d+$")


def full_rebuild(files: list[Path]) -> list[str]:
    """Every dbt model, SQL or Python, that is not incremental (the project default is a full-rebuild table)
    has a row ceiling under `full_rebuild`, in its source's ingestion/sources/<source>.yaml or, for a shared
    model, in warehouse/warehouse.yaml (warehouse/declared.py), and in one place only; a ceiling above 1M rows
    names the issue that makes it incremental or records the owner's exception (#868). A model materialized
    gold_external (a subject fact, written per block outside dbt) needs none."""
    from warehouse import declared as declarations

    declared = declarations.full_rebuild()
    models = {
        f.stem: INCREMENTAL.search((ROOT / f).read_text()) is not None
        for f in files
        if f.parts[:2] == ("warehouse", "models")
        and f.suffix in (".sql", ".py")
        and (ROOT / f).exists()
        and not EXTERNAL.search((ROOT / f).read_text())
    }
    problems = [
        f"full_rebuild: model {name} is not incremental and has no row ceiling (its source's "
        "ingestion/sources/<source>.yaml, or warehouse.yaml for a shared model)"
        for name, incremental in sorted(models.items())
        if not incremental and name not in declared
    ]
    problems += [f"full_rebuild: {twice} is declared twice" for twice in declarations.full_rebuild_twice()]
    for name, entry in sorted(declared.items()):
        if name not in models:
            problems.append(f"full_rebuild: {name} is not a model")
            continue
        if models[name]:
            problems.append(f"full_rebuild: {name} is incremental; remove it")
        rows = entry.get("rows") if isinstance(entry, dict) else None
        if not isinstance(rows, int) or isinstance(rows, bool) or rows <= 0:
            problems.append(f"full_rebuild: {name} needs rows: <positive integer>")
        elif rows > POLICY_ROWS and not EXCEPTION.match(str(entry.get("exception", ""))):
            problems.append(f'full_rebuild: {name} ceiling {rows:,} > 1M needs exception: "#<issue>"')
        problems += growth_allowance(name, entry) if isinstance(entry, dict) else []
    return problems


def growth_allowance(name: str, entry: dict) -> list[str]:
    """An optional weekly allowance of a snapshot model (#3595): `per_week` (positive integer) and `since`
    (a date) come together; the effective ceiling (warehouse/declared.py `ceiling`) must stay below the
    1M-row policy for the next five years unless the entry has an exception issue."""
    per_week, since = entry.get("per_week"), entry.get("since")
    if per_week is None and since is None:
        return []
    if not isinstance(per_week, int) or isinstance(per_week, bool) or per_week <= 0:
        return [f"full_rebuild: {name} needs per_week: <positive integer> with since"]
    try:
        start = since if isinstance(since, date) else date.fromisoformat(str(since))
    except ValueError:
        return [f"full_rebuild: {name} needs since: <YYYY-MM-DD> with per_week"]
    from warehouse import declared as declarations

    horizon = declarations.ceiling(entry, start + timedelta(days=5 * 365))
    if horizon > POLICY_ROWS and not EXCEPTION.match(str(entry.get("exception", ""))):
        return [f'full_rebuild: {name} grows to {horizon:,} > 1M within five years; needs exception: "#<issue>"']
    return []


GOLD_ALIAS = re.compile(r"alias\s*=\s*['\"]([a-z0-9_]+)['\"]")

# The model folders of the Gold layer and the namespace dbt builds each into (warehouse/dbt_project.yml):
# models/gold -> gold, models/gold_stage -> gold_stage (build stages and other staging, Gold redesign P2).
GOLD_FOLDERS = {("warehouse", "models", "gold"): "gold", ("warehouse", "models", "gold_stage"): "gold_stage"}


def gold_namespace(f: Path) -> str | None:
    """The Gold namespace a model file under warehouse/models/gold/ or warehouse/models/gold_stage/ is built into;
    None for any other file."""
    return GOLD_FOLDERS.get(f.parts[:3])


# Gold tables that dbt does not build: gold.coverage is written by each source's bronze.verify
# (ingestion/common/coverage.py); the per-block tables of a source with a build stage
# warehouse/entity/gold_<source>_build.sql are written by gold.observations (warehouse/observations.py, D35).
PER_BLOCK_TABLES = (
    "observations",
    "series",
    "measures",
    "geography",
    "breakdown",
    "breakdown_slot",
    "breakdown_member",
)

NOT_DBT_GOLD = {"gold.coverage", "gold.observations_rejected"} | {
    f"gold.{stage.stem.removeprefix('gold_').removesuffix('_build')}_{table}"
    for stage in (ROOT / "warehouse" / "entity").glob("gold_*_build.sql")
    for table in PER_BLOCK_TABLES
}


def gold_list(files: list[Path]) -> list[str]:
    """The declared Gold list (warehouse.yaml `gold` plus each source's `gold:`, warehouse/declared.py) holds every
    Gold model (by alias, as `gold.<alias>` under models/gold and `gold_stage.<alias>` under models/gold_stage) and
    seed of the dbt project plus the tables dbt does not build (NOT_DBT_GOLD), and nothing else
    (ops/retire_tables.py retires unlisted Gold tables). A model materialized gold_external (a subject fact: the
    per-block writers write it, dbt never does; ops/tracker.py keeps every subject fact current) need not be listed."""
    from warehouse import declared

    built = set()
    for f in files:
        if not (ROOT / f).exists():
            continue
        namespace = gold_namespace(f)
        if namespace and f.suffix in (".sql", ".py") and not EXTERNAL.search((ROOT / f).read_text()):
            alias = GOLD_ALIAS.search((ROOT / f).read_text())
            built.add(f"{namespace}." + (alias.group(1) if alias else f.stem))
        elif f.parent == Path("warehouse/seeds") and f.suffix == ".csv":
            built.add("gold." + f.stem)
    listed = set(declared.gold())
    problems = [
        f"gold: {name} is built by the dbt project but not listed (`gold:` of its source's "
        "ingestion/sources/<source>.yaml, or warehouse.yaml `gold` for a shared table)"
        for name in built - listed
    ]
    problems += [f"gold: {name} is listed but is not a Gold model or seed" for name in listed - built - NOT_DBT_GOLD]
    # A source authorized for the per-block load declares the tables it writes (D34): an undeclared Gold table
    # is a leftover to ops/retire_tables.py.
    for source, config in declared.sources().items():
        if "gold.observations" not in (config.get("activities") or []):
            continue
        wanted = {f"gold.{source}_{table}" for table in PER_BLOCK_TABLES} | {"gold.observations_rejected"}
        problems += [
            f"gold: {name} is written by gold.observations of {source} but is not in `gold:` of "
            f"ingestion/sources/{source}.yaml"
            for name in sorted(wanted - set(config.get("gold") or []))
        ]
        if not (ROOT / "warehouse" / "entity" / f"gold_{source}_build.sql").exists():
            problems.append(
                f"{source}: gold.observations needs the build stage warehouse/entity/gold_{source}_build.sql"
            )
    problems += observations_entries(declared.sources())
    return sorted(problems)


def observations_entries(sources: dict[str, dict]) -> list[str]:
    """Every source authorized for gold.observations has a builder entry (warehouse/observations.py, or
    `gold_observations:` in its own YAML, docs/source-registration.md), and every declared table names a
    build stage that exists and a Silver table the source lists."""
    try:
        from warehouse import observations
    except ValueError as error:  # a bad or doubled `gold_observations:` declaration
        return [f"gold_observations: {error}"]
    problems = []
    for source, config in sources.items():
        if "gold.observations" in (config.get("activities") or []) and source not in observations.SOURCES:
            problems.append(
                f"{source}: gold.observations needs `gold_observations:` in ingestion/sources/{source}.yaml"
            )
        for table, stage in ((config.get("gold_observations") or {}).get("tables") or {}).items():
            if not (ROOT / "warehouse" / "entity" / f"{stage}.sql").exists():
                problems.append(f"{source}: gold_observations table {table}: no warehouse/entity/{stage}.sql")
            if f"silver.{table}" not in (config.get("silver") or []):
                problems.append(f"{source}: gold_observations table {table} is not in its `silver:` list")
    return problems


GOLD_BLOCK_TAG = re.compile(r"tags\s*=\s*\[[^\]]*['\"]gold_block['\"]")

# The shared block lists of macros/poc_blocks.sql, emptied into the sources' own files on 27 November; they stay gone.
GOLD_SHARED_LISTS = re.compile(r"macro\s+(poc_legacy_block_models|poc_legacy_activated_blocks)\s*\(")

GOLD_BLOCK_EXEMPT = {"poc_build_check"}  # reads the blocks; not a block

# Per-source registration (docs/source-registration.md): warehouse/macros/sources/<source_system>.sql
SOURCE_MACROS = Path("warehouse/macros/sources")

REGISTRATION = re.compile(r"\{%-?\s*macro\s+poc_(source|geography)__(\w+)\s*\(\s*\)\s*-?%\}(.*?)\{%-?\s*endmacro", re.S)

REGISTERED_MODEL = re.compile(r"['\"]block_model['\"]\s*:\s*['\"](\w+)['\"]")

REGISTERED_BLOCKS = re.compile(r"['\"](activated|blocks)['\"]\s*:")

CTE_NAME = re.compile(r"^\s*(\w+) as \(", re.M)

MAP_GEOGRAPHY = Path("warehouse/models/gold_stage/poc_map_geography.sql")


def registrations(files: list[Path]) -> tuple[dict[str, dict], list[str]]:
    """({source_system: {"block_model": model or None, "activated": bool, "geography": bool}}, problems) of the
    per-source Gold registrations: the macros poc_source__<source_system>() and poc_geography__<source_system>()
    live in warehouse/macros/sources/<source_system>.sql and nowhere else, and <source_system> is a declared
    source (ingestion/sources/<source_system>.yaml). The CTEs of a geography macro are named <source_system>
    or <source_system>_<x>, and no name is used twice: not by a CTE written in poc_map_geography.sql (a source
    that is still mapped there) and not by another source (dbt compiles two CTEs of one name; DuckDB fails on
    them only in the build)."""
    found: dict[str, dict] = {}
    problems = []
    taken = {name: str(MAP_GEOGRAPHY) for name in CTE_NAME.findall((ROOT / MAP_GEOGRAPHY).read_text())}
    for f in files:
        if f.parts[:2] != ("warehouse", "macros") or f.suffix != ".sql" or not (ROOT / f).exists():
            continue
        for kind, source, body in REGISTRATION.findall((ROOT / f).read_text()):
            if f != SOURCE_MACROS / f"{source}.sql":
                problems.append(f"{f}: macro poc_{kind}__{source} belongs in {SOURCE_MACROS}/{source}.sql")
            if not (ROOT / "ingestion/sources" / f"{source}.yaml").exists():
                problems.append(
                    f"{f}: poc_{kind}__{source}: {source} is not a source (ingestion/sources/{source}.yaml)"
                )
            entry = found.setdefault(source, {"block_model": None, "activated": False, "geography": False})
            if kind == "geography":
                entry["geography"] = True
                names = CTE_NAME.findall(body)
                if source not in names:
                    problems.append(f"{f}: poc_geography__{source} must define the CTE `{source} as (...)`")
                for name in names:
                    if name != source and not name.startswith(f"{source}_"):
                        problems.append(f"{f}: CTE {name} of poc_geography__{source} must be named {source}_<x>")
                    if name in taken:
                        problems.append(f"{f}: CTE {name} of poc_geography__{source} already exists in {taken[name]}")
                    taken[name] = f"poc_geography__{source}"
                continue
            model = REGISTERED_MODEL.search(body)
            entry["block_model"] = model.group(1) if model else None
            entry["activated"] = REGISTERED_BLOCKS.search(body) is not None
            if model is None:
                problems.append(f"{f}: poc_source__{source} must return 'block_model': '<poc_build_ model>'")
        if f.parent == SOURCE_MACROS and not (ROOT / "ingestion/sources" / f"{f.stem}.yaml").exists():
            problems.append(f"{f}: the file name must be a source_system (ingestion/sources/{f.stem}.yaml)")
    return found, problems


# Per-source value ranges (docs/source-registration.md, "Value ranges"): warehouse/macros/value_range/<source>.sql
VALUE_RANGES = Path("warehouse/macros/value_range")
CALCULATED = "calculated"  # the KPIs that we calculate ourselves; no source gives their range

MACRO_NAME = re.compile(r"\{%-?\s*macro\s+(\w+)\s*\(")

VALUE_RANGE_CALL = re.compile(r"\bpoc_value_range__\w+")

VALUE_RANGE_MODELS = re.compile(r"['\"]models['\"]\s*:")


def value_ranges(files: list[Path]) -> list[str]:
    """A source's value-range bounds for the test kpi_value_range:
    warehouse/macros/value_range/<source_system>.sql is named after a declared source (or CALCULATED) and defines
    one macro, poc_value_range__<source_system>(), which returns {'bounds': [...]} only (the `models` lists went
    with the metrics tables, #3609), and no file elsewhere defines one. No model calls such a macro:
    warehouse/changed.py leaves these files out of every build fingerprint, so a bound change rebuilds nothing; a model
    reading them would not be rebuilt when they change."""
    problems = []
    for f in files:
        if f.suffix != ".sql" or not (ROOT / f).exists():
            continue
        text = (ROOT / f).read_text()
        if f.parent == VALUE_RANGES:
            if f.stem != CALCULATED and not (ROOT / "ingestion/sources" / f"{f.stem}.yaml").exists():
                problems.append(f"{f}: the file name must be a source_system (ingestion/sources/{f.stem}.yaml)")
            if MACRO_NAME.findall(text) != [f"poc_value_range__{f.stem}"]:
                problems.append(f"{f}: define exactly one macro, poc_value_range__{f.stem}()")
            if VALUE_RANGE_MODELS.search(text):
                problems.append(f"{f}: return {{'bounds': [...]}} only; `models` went with the metrics tables (#3609)")
            continue
        if f.parts[:2] == ("warehouse", "macros"):
            for name in MACRO_NAME.findall(text):
                if name.startswith("poc_value_range__"):
                    problems.append(f"{f}: macro {name} belongs in {VALUE_RANGES}/{name[17:]}.sql")
        if f.parts[:2] == ("warehouse", "models") and VALUE_RANGE_CALL.search(text):
            problems.append(f"{f}: a model must not call poc_value_range__ macros (only the tests *_value_range.sql)")
    return problems


def gold_blocks(files: list[Path]) -> list[str]:
    """Every Gold build stage model (poc_build_*.sql under models/gold or models/gold_stage, except poc_build_check) is
    tagged `gold_block` and declared exactly once, registered by its source (poc_source__<source_system>() in
    warehouse/macros/sources/<source_system>.sql); the tagged models are exactly the declared ones, and each
    registration has activated blocks. The shared lists of macros/poc_blocks.sql (poc_legacy_block_models,
    poc_legacy_activated_blocks) do not come back. warehouse/changed.py lets a waiting block's children build;
    poc_observations() unions only the declared blocks."""
    stages, tagged = set(), set()
    for f in files:
        if not gold_namespace(f) or f.suffix != ".sql" or not (ROOT / f).exists():
            continue
        if f.stem.startswith("poc_build_") and f.stem not in GOLD_BLOCK_EXEMPT:
            stages.add(f.stem)
        if GOLD_BLOCK_TAG.search((ROOT / f).read_text()):
            tagged.add(f.stem)
    registered, problems = registrations(files)
    for f in files:
        if f.parts[:2] == ("warehouse", "macros") and f.suffix == ".sql" and (ROOT / f).exists():
            problems += [
                f"{f}: macro {name}: a Gold block is registered in {SOURCE_MACROS}/<source_system>.sql, not in a "
                "shared list (docs/source-registration.md)"
                for name in GOLD_SHARED_LISTS.findall((ROOT / f).read_text())
            ]
    entries: dict[str, str] = {}
    for source, entry in sorted(registered.items()):
        model = entry["block_model"]
        if model is None:
            continue
        if model in entries:
            problems.append(f"Gold block {model} is declared twice (poc_source__{source} and {entries[model]})")
        entries[model] = source
        if not entry["activated"]:
            problems.append(f"poc_source__{source}: no `activated` select and no `blocks` list")
    problems += [f"{m}: a Gold build stage must be tagged gold_block" for m in stages - tagged]
    declare = "register it in warehouse/macros/sources/<source_system>.sql (docs/source-registration.md)"
    problems += [f"{m} is a Gold build stage but not declared: {declare}" for m in stages - set(entries)]
    problems += [f"{m} is tagged gold_block but not declared: {declare}" for m in tagged - set(entries)]
    problems += [f"{m} is declared a Gold block but not tagged gold_block" for m in set(entries) - tagged]
    return sorted(problems)


# Gold redesign P2 (#3633): the staging of the Gold layer (build stages, poc_src_*, the geography map, the checks and
# every Gold block) is built into the namespace gold_stage from warehouse/models/gold_stage/, never into gold.
GOLD_STAGING_NAME = re.compile(r"^poc_(build|src|map)_|_check$")

# The writers of the published files read Gold from the namespace gold only (#3633).
GOLD_ONLY_READERS = (Path("warehouse/publish.py"), Path("warehouse/publish_v2.py"), Path("warehouse/kpi.py"))


def gold_namespaces(files: list[Path]) -> list[str]:
    """No staging model under warehouse/models/gold/: a model named poc_build_*, poc_src_*, poc_map_* or *_check, or
    tagged gold_block, belongs in warehouse/models/gold_stage/ (namespace gold_stage, Gold redesign P2). The published
    files are written from gold only: warehouse/publish.py, publish_v2.py and kpi.py never name the staging
    namespace."""
    problems = []
    for f in files:
        if gold_namespace(f) != "gold" or f.suffix not in (".sql", ".py") or not (ROOT / f).exists():
            continue
        if GOLD_STAGING_NAME.search(f.stem) or GOLD_BLOCK_TAG.search((ROOT / f).read_text(encoding="utf-8")):
            problems.append(f"{f}: a Gold staging model; it belongs in warehouse/models/gold_stage/ (docs/model.md)")
    for f in GOLD_ONLY_READERS:
        if (ROOT / f).exists() and "gold_stage" in (ROOT / f).read_text(encoding="utf-8"):
            problems.append(f"{f}: names gold_stage; the published files are read from the namespace gold only")
    return problems
