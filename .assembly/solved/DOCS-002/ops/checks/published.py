"""Rules about the published files and the models of KPIs.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: PUBLISHED, PUBLISHED_SCHEMAS, JSON_TYPES, _schema_problems, dbt_compile, published_contract,
DOMAIN_SEED, DOMAIN_INTERNAL_COLUMNS, domain_columns_problems, PERIOD_FORMATS, published_v2_problems,
published_v2_seeds, METRICS_TABLE, KPI_FACT_ENTITIES, semantic_models, kpi_metrics.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

from ops.checks.briefs import briefs_problems

ROOT = Path(__file__).resolve().parents[2]

PUBLISHED = ROOT / "warehouse" / "published"

# Fixture path pattern (relative to warehouse/published/fixtures) → schema name in warehouse/published/schemas.
PUBLISHED_SCHEMAS = {  # Path.match matches from the right: v2 entries first ("status.json" matches "v2/status.json")
    "v2/catalog.json": "v2/catalog",
    "v2/latest.json": "v2/latest",
    "v2/calendar.json": "v2/calendar",
    "v2/status.json": "v2/status",
    "v2/briefs.json": "v2/briefs",
    "v2/kpi/*/series.json": "v2/series",
    "catalog/catalog.json": "catalog",
    "manifest.json": "manifest",
    "status.json": "status",
    "kpi/*/latest.json": "kpi_latest",
    "feed/changes.json": "feed_changes",
    "geo/*.geojson": "geo",
    "v2/topics.json": "v2/topics",
}

JSON_TYPES = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def dbt_compile() -> list[str]:
    """Every dbt model and data test compiles offline to one statement that DuckDB parses (ops/dbt_compile.py)."""
    result = subprocess.run(
        [sys.executable, "-m", "ops.dbt_compile"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    if result.returncode == 0:
        return []
    return result.stdout.strip().splitlines()[-40:] or [result.stderr.strip()[-1500:] or "ops.dbt_compile failed"]


def published_contract() -> list[str]:
    """Each JSON or GeoJSON fixture of the published layer (docs/published.md) has every required key of
    its schema, and every present property has the schema's JSON type (recursing into objects and array
    items); every feature of a GeoJSON fixture has the level named by the file. Every published KPI of the
    catalog fixture outside publish.SKIP has a kpi/<kpi_key>/latest.json fixture (D26)."""
    import json

    fixtures = PUBLISHED / "fixtures"
    problems = []
    for fixture in sorted([*fixtures.rglob("*.json"), *fixtures.rglob("*.geojson")]):
        rel = fixture.relative_to(fixtures)
        name = next((n for pattern, n in PUBLISHED_SCHEMAS.items() if rel.match(pattern)), None)
        if name is None:
            problems.append(f"{rel}: no schema in PUBLISHED_SCHEMAS")
            continue
        schema = json.loads((PUBLISHED / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
        data = json.loads(fixture.read_text(encoding="utf-8"))
        problems += [f"{rel}: {p}" for p in _schema_problems(data, schema, "$")]
        if fixture.suffix == ".geojson":
            for i, feature in enumerate(data.get("features") or []):
                level = ((feature or {}).get("properties") or {}).get("level")
                if level != fixture.stem:
                    problems.append(f"{rel}: feature {i} level {level!r} is not {fixture.stem!r}")
    # D26: every published KPI outside publish.SKIP has a latest.json fixture. SKIP is read with ast
    # because warehouse.publish imports duckdb.
    # The program is being divided (PUBL-001 and on), so its parts are read as one.
    parts = [ROOT / "warehouse" / "publish.py", *sorted((ROOT / "warehouse" / "publish_parts").glob("*.py"))]
    tree = ast.Module([n for p in parts for n in ast.parse(p.read_text(encoding="utf-8")).body], [])
    skip = next(
        set(ast.literal_eval(node.value))
        for node in tree.body
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SKIP" for t in node.targets)
    )
    problems += domain_columns_problems(tree)
    catalog = json.loads((fixtures / "catalog" / "catalog.json").read_text(encoding="utf-8"))
    for kpi in catalog.get("kpis") or []:
        key = kpi.get("kpi_key")
        if kpi.get("status") != "published":
            continue
        latest = fixtures / "kpi" / str(key) / "latest.json"
        if key in skip:
            if latest.exists():
                problems.append(f"kpi/{key}/latest.json: {key!r} is in publish.SKIP and must have no latest.json (D26)")
        elif not latest.exists():
            problems.append(f"kpi/{key}/latest.json: missing for published KPI {key!r} (D26)")
        elif (found := json.loads(latest.read_text(encoding="utf-8")).get("kpi_key")) != key:
            problems.append(f"kpi/{key}/latest.json: kpi_key {found!r} is not {key!r}")
    v2 = {
        f.relative_to(fixtures / "v2").as_posix(): json.loads(f.read_text(encoding="utf-8"))
        for f in sorted((fixtures / "v2").rglob("*.json"))
        if f.name != "topics.json"
    }
    problems += [f"v2: {p}" for p in published_v2_problems(v2)]
    return problems


DOMAIN_SEED = Path("warehouse/seeds/domain.csv")

# Columns of seeds/domain.csv that stay out of the published domain files (catalog.json `domains`,
# catalog/dim_domain.parquet): internal Gold columns (P4, #3665: the subject area of a group or subgroup).
DOMAIN_INTERNAL_COLUMNS = ("subject_area",)


def domain_columns_problems(publish_tree: ast.Module) -> list[str]:
    """The header of seeds/domain.csv is publish.DOMAIN_COLUMNS followed by DOMAIN_INTERNAL_COLUMNS, so a new column
    of the seed is classified as published (DOMAIN_COLUMNS) or internal before it lands (#3669 contract review, note
    2: otherwise the allowlist leaves it out of catalog.json and dim_domain silently). publish_tree: warehouse/
    publish.py parsed (it imports duckdb, so DOMAIN_COLUMNS is read with ast)."""
    published = next(
        (
            tuple(ast.literal_eval(node.value))
            for node in publish_tree.body
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "DOMAIN_COLUMNS" for t in node.targets)
        ),
        None,
    )
    if published is None:
        return ["warehouse/publish.py: no DOMAIN_COLUMNS (the published columns of seeds/domain.csv)"]
    header = tuple((ROOT / DOMAIN_SEED).read_text(encoding="utf-8").splitlines()[0].split(","))
    expected = published + DOMAIN_INTERNAL_COLUMNS
    if header != expected:
        return [
            f"{DOMAIN_SEED}: header {', '.join(header)} is not publish.DOMAIN_COLUMNS + DOMAIN_INTERNAL_COLUMNS of "
            f"ops/repo_check.py ({', '.join(expected)}); classify a new column as published or internal"
        ]
    return []


PERIOD_FORMATS = {"M": r"[0-9]{4}-(0[1-9]|1[0-2])", "Q": r"[0-9]{4}-Q[1-4]", "A": r"[0-9]{4}"}


def published_v2_problems(files: dict[str, dict]) -> list[str]:
    """Cross-file rules of published contract v2 (docs/published.md) over the files of 06_published/v2/ by path
    (catalog.json, latest.json, calendar.json, status.json, kpi/<kpi_key>/series.json): every catalog KPI has its
    series.json and the reverse; units, geographies, sources, dimensions and members used are declared in the
    catalog; periods are sorted, unique and of the KPI's frequency, with first_period/last_period at the ends; a
    series with its own frequency (another than the KPI's) follows periods_by_frequency of it, whose lists are
    sorted, unique, of their frequency and each used; one series per geography × source × members; every series has
    one value or null per period of its own and at least one value; flags only on its periods; latest.json has one
    value per KPI and geography, taken from the shown-frequency total series of its source (period and value), never
    from a series of another frequency; next_release is the KPI's first calendar.json date.
    gold.publish runs it before writing v2 (warehouse/publish_v2.py); the published contract check on the fixtures."""
    import json

    problems = []
    for name in ("catalog.json", "latest.json", "calendar.json", "status.json"):
        if name not in files:
            problems.append(f"{name}: missing")
    if "catalog.json" not in files:
        return problems
    catalog = files["catalog.json"]
    kpis = {k["kpi_key"]: k for k in catalog.get("kpis", [])}
    units = {u["unit_key"] for u in catalog.get("units", [])}
    geos = {g["key"] for g in catalog.get("geographies", [])}
    sources = {s["source_key"] for s in catalog.get("sources", [])}
    members = {d["dimension_key"]: {m["key"] for m in d.get("members", [])} for d in catalog.get("dimensions", [])}
    if len(kpis) != len(catalog.get("kpis", [])):
        problems.append("catalog.json: a kpi_key occurs twice")
    for dim, keys in members.items():
        if "_T" in keys:
            problems.append(f"catalog.json: dimension {dim} lists the total _T as a member")
    series = {name.split("/")[1]: doc for name, doc in files.items() if name.startswith("kpi/")}
    problems += [f"kpi/{k}/series.json: missing for catalog KPI {k}" for k in kpis if k not in series]
    problems += [f"kpi/{k}/series.json: {k} is not in catalog.json" for k in series if k not in kpis]
    for key, kpi in kpis.items():
        where = f"catalog.json {key}"
        if kpi["unit_key"] not in units:
            problems.append(f"{where}: unit {kpi['unit_key']} not in units")
        problems += [f"{where}: geography {g} not in geographies" for g in kpi["geographies"] if g not in geos]
        problems += [f"{where}: source {s} not in sources" for s in kpi["source_keys"] if s not in sources]
        problems += [f"{where}: dimension {d} not in dimensions" for d in kpi["dimension_keys"] if d not in members]
    for key, doc in series.items():
        kpi = kpis.get(key)
        where = f"kpi/{key}/series.json"
        if kpi is None:
            continue
        periods = doc["periods"]
        if doc["kpi_key"] != key:
            problems.append(f"{where}: kpi_key {doc['kpi_key']} is not {key}")
        if doc["frequency"] != kpi["frequency"]:
            problems.append(f"{where}: frequency {doc['frequency']} is not the catalog's {kpi['frequency']}")
        if periods != sorted(set(periods)):
            problems.append(f"{where}: periods are not sorted and unique")
        fmt = PERIOD_FORMATS.get(doc["frequency"], ".*")
        problems += [f"{where}: period {p} is not {doc['frequency']}" for p in periods if not re.fullmatch(fmt, p)]
        if periods and (periods[0], periods[-1]) != (kpi["first_period"], kpi["last_period"]):
            problems.append(f"{where}: periods {periods[0]}…{periods[-1]} differ from the catalog's range")
        others = doc.get("periods_by_frequency", {})
        for frequency, axis in others.items():
            at = f"{where} periods_by_frequency.{frequency}"
            if frequency == doc["frequency"] or frequency not in PERIOD_FORMATS:
                problems.append(f"{at}: not another frequency than {doc['frequency']} of M, Q, A")
                continue
            if not axis or axis != sorted(set(axis)):
                problems.append(f"{at}: periods are empty or not sorted and unique")
            fmt = PERIOD_FORMATS[frequency]
            problems += [f"{at}: period {p} is not {frequency}" for p in axis if not re.fullmatch(fmt, p)]
            if not any(s.get("frequency") == frequency for s in doc["series"]):
                problems.append(f"{at}: no series has frequency {frequency}")
        series_keys = set()
        for i, s in enumerate(doc["series"]):
            at = f"{where} series[{i}]"
            series_key = (s["geography"], s["source_key"], json.dumps(s["members"], sort_keys=True))
            if series_key in series_keys:
                problems.append(f"{at}: geography, source and members occur twice")
            series_keys.add(series_key)
            own: list[str] | None = periods
            if "frequency" in s:
                own = others.get(s["frequency"])
                if own is None:
                    problems.append(f"{at}: frequency {s['frequency']} has no periods_by_frequency")
            if own is not None and len(s["values"]) != len(own):
                problems.append(f"{at}: {len(s['values'])} values for {len(own)} periods")
            if all(v is None for v in s["values"]):
                problems.append(f"{at}: no value")
            if s["geography"] not in kpi["geographies"]:
                problems.append(f"{at}: geography {s['geography']} not in the KPI's geographies")
            if s["source_key"] not in kpi["source_keys"]:
                problems.append(f"{at}: source {s['source_key']} not in the KPI's source_keys")
            if s["unit_key"] not in units:
                problems.append(f"{at}: unit {s['unit_key']} not in units")
            for dim, member in s["members"].items():
                if dim not in kpi["dimension_keys"] or member not in members.get(dim, set()):
                    problems.append(f"{at}: member {dim}={member} not declared")
            if own is not None:
                problems += [f"{at}: flag on unknown period {p}" for p in s.get("flags", {}) if p not in own]
    seen = set()
    for v in files.get("latest.json", {}).get("values", []):
        where = f"latest.json {v['kpi_key']} {v['geography']}"
        if (v["kpi_key"], v["geography"]) in seen:
            problems.append(f"{where}: occurs twice")
        seen.add((v["kpi_key"], v["geography"]))
        if v["kpi_key"] not in kpis:
            problems.append(f"{where}: KPI not in catalog.json")
            continue
        if v["geography"] not in kpis[v["kpi_key"]]["geographies"]:
            problems.append(f"{where}: geography not in the KPI's geographies")
        if v["kpi_key"] in series:
            doc = series[v["kpi_key"]]
            if v["period"] not in doc["periods"]:
                problems.append(f"{where}: period {v['period']} not in series.json periods")
            else:
                at = doc["periods"].index(v["period"])
                shown = [
                    s
                    for s in doc["series"]
                    if (s["geography"], s["source_key"]) == (v["geography"], v["source_key"])
                    and not s["members"]
                    and "frequency" not in s
                ]
                if not shown or shown[0]["values"][at] != v["value"]:
                    problems.append(f"{where}: value is not the shown-frequency series of {v['source_key']}")
        if v["unit_key"] not in units:
            problems.append(f"{where}: unit {v['unit_key']} not in units")
    first: dict[str, str] = {}
    for r in sorted(files.get("calendar.json", {}).get("releases", []), key=lambda r: r["date"]):
        for k in r["kpi_keys"]:
            if k not in kpis:
                problems.append(f"calendar.json {r['date']}: KPI {k} not in catalog.json")
            first.setdefault(k, r["date"])
    for key, kpi in kpis.items():
        if kpi["next_release"] != first.get(key):
            problems.append(f"catalog.json {key}: next_release {kpi['next_release']} is not {first.get(key)}")
    if "briefs.json" in files:
        problems += briefs_problems(
            files["briefs.json"], kpis, series, files.get("latest.json", {}), files.get("calendar.json", {})
        )
    return problems


def published_v2_seeds() -> list[str]:
    """Seeds of published contract v2: frequency (M, Q or A), aggregation and polarity are one value per v2 key of
    kpi_v2_map.csv; a concept with a ready kpi_v2_map row (in v2 whatever its status, O37) has definition_en and
    definition_pl in kpi.csv; every unit of
    unit.csv has decimals in unit_decimals.csv; kpi_member.csv names v2 keys of the map."""
    from warehouse.seed_rows import rows

    problems = []
    v2map = rows("kpi_v2_map")
    for field in ("frequency", "aggregation", "polarity"):
        values: dict[str, set[str]] = {}
        for r in v2map:
            values.setdefault(r["v2_key"], set()).add(r[field])
        problems += [f"kpi_v2_map.csv {k}: several {field} values {sorted(v)}" for k, v in values.items() if len(v) > 1]
    problems += [
        f"kpi_v2_map.csv {r['v2_key']}: frequency {r['frequency']} is not M, Q or A"
        for r in v2map
        if r["frequency"] not in PERIOD_FORMATS
    ]
    ready = {r["concept_key"] for r in v2map if r["concept_key"] and r["status"] == "ready"}
    for kpi in rows("kpi"):  # O37: a concept with a ready map row reaches v2 whatever its status
        if kpi["kpi_key"] in ready:
            for field in ("definition_en", "definition_pl"):
                if not kpi[field]:
                    problems.append(f"kpi.csv {kpi['kpi_key']}: v2 concept (ready map row) without {field}")
    decimals = {r["unit_key"] for r in rows("unit_decimals")}
    problems += [
        f"unit_decimals.csv: no decimals for unit {u['unit_key']}"
        for u in rows("unit")
        if u["unit_key"] not in decimals
    ]
    keys = {r["v2_key"] for r in v2map}
    problems += [
        f"kpi_member.csv: {r['v2_key']} is not a v2 key of kpi_v2_map.csv"
        for r in rows("kpi_member")
        if r["v2_key"] not in keys
    ]
    return problems


def _schema_problems(value: object, schema: dict, where: str) -> list[str]:
    types = schema.get("type")
    types = [types] if isinstance(types, str) else types or []
    if types and not any(JSON_TYPES[t](value) for t in types):
        return [f"{where}: expected {'|'.join(types)}, got {type(value).__name__}"]
    problems = []
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{where}: {value!r} is not one of {schema['enum']}")
    pattern = schema.get("pattern")
    if isinstance(value, str) and pattern and re.search(pattern, value) is None:
        problems.append(f"{where}: {value!r} does not match {pattern}")
    if isinstance(value, dict):
        problems += [f"{where}: missing required key {k!r}" for k in schema.get("required", []) if k not in value]
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                problems += _schema_problems(value[key], sub, f"{where}.{key}")
    if isinstance(value, list) and len(value) < schema.get("minItems", 0):
        problems.append(f"{where}: {len(value)} items, fewer than {schema['minItems']}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            problems += _schema_problems(item, schema["items"], f"{where}[{i}]")
    return problems


def semantic_models() -> list[str]:
    """No semantic model reads a metrics table (gold.metrics_<kpi>, poc_metrics_*): the tables were deleted in P1 of
    the Gold redesign (#3609, D51) and KPIs are metrics on the facts (O55); then the KPI metric rules (kpi_metrics).
    The semantic models are those of semantic_models/*.yml (gold.yml: the subject facts, generated; dimensions.yml)."""
    semantic: dict[str, list] = {"semantic_models": []}
    for path in sorted((ROOT / "warehouse" / "semantic_models").glob("*.yml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        semantic["semantic_models"] += spec.get("semantic_models") or []
    problems = [
        f"semantic models: {entry.get('name')} reads a metrics table ({entry.get('model')}); KPIs are metrics on "
        "the facts under semantic_models/kpi/ (O55, D51)"
        for entry in semantic.get("semantic_models") or []
        if METRICS_TABLE.search(str(entry.get("model", "")))
    ]
    return problems + kpi_metrics(semantic)


METRICS_TABLE = re.compile(r"\bref\(\s*['\"](?:poc_)?metrics_\w+['\"]\s*\)|\bgold\.metrics_\w+")

KPI_FACT_ENTITIES = {"series", "measure", "geography"}


def kpi_metrics(semantic: dict) -> list[str]:
    """Gold redesign P1 (#3609): the KPI metric files under warehouse/semantic_models/kpi/ are exactly what
    `python -m warehouse.semantic` generates and every published KPI has one. The semantic models they read keep
    what their filters and #2509 need: each fact model the entities series, measure, geography and the dimensions
    source_system, geography_key; measure the dimensions unit and kpi_keys; geography the dimension
    geography_level; series the dimension is_total."""
    from warehouse import seed_rows
    from warehouse import semantic as kpi_semantic

    problems = [f"semantic models: {p}" for p in kpi_semantic.problems()]
    models = {m.get("name"): m for m in semantic.get("semantic_models") or []}

    def names(model: dict, kind: str) -> set[str]:
        return {item.get("name") for item in model.get(kind) or []}

    for name in [n for n in models if str(n).startswith("fact_")]:
        for missing in sorted(KPI_FACT_ENTITIES - names(models[name], "entities")):
            problems.append(f"semantic models: {name} has no entity {missing}")
        for missing in sorted({"source_system", "geography_key"} - names(models[name], "dimensions")):
            problems.append(f"semantic models: {name} has no dimension {missing}")
    for name, wanted in (
        ("measure", {"unit", "kpi_keys"}),
        ("geography", {"geography_level"}),
        ("series", {"is_total"}),
    ):
        for missing in sorted(wanted - names(models.get(name) or {}, "dimensions")):
            problems.append(f"semantic models: {name} has no dimension {missing}")
    defined = kpi_semantic.defined()
    for row in seed_rows.rows("kpi"):
        if row["status"] == "published" and row["kpi_key"] not in defined:
            problems.append(f"semantic models: published KPI {row['kpi_key']} has no semantic_models/kpi file")
    return problems
