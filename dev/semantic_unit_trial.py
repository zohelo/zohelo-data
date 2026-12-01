"""Dev trial for #2509: unit and source guards in the semantic layer (warehouse/semantic_models/gold.yml).

Usage: python -m dev.semantic_unit_trial

Read only: nothing is written to R2. Steps:
  parse     `dbt parse` on the branch; every semantic model of target/semantic_manifest.json has the dimensions
            source_system, unit, frequency (and geography_level with a geography entity); manifest.json
            (warehouse/catalog.py manifest_object) is printed to show it is unchanged in shape
  mix       per published metrics table in production: rows by source_system x unit x geography_level x frequency,
            and how many sources, units, levels and frequencies an unfiltered query would mix
  poland    per metrics table, Poland (geography_key PL), the newest year present for every annual source: the
            value per source and unit, and what an unfiltered sum / average over those rows would return

Output: $DEV_OUTPUT_DIR/semantic_unit_trial.json and at most 9 annotations.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import duckdb

from ingestion.common import r2

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
KPIS = {  # kpi_key: semantic aggregation of its one measure (gold.yml)
    "population": "sum",
    "gdp_current_prices": "sum",
    "gdp_per_capita": "avg",
    "gdp_volume_growth": "avg",
    "inflation": "avg",
    "unemployment_rate": "avg",
    "fx_rate": "avg",
}


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    endpoint = r2.req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [r2.req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [r2.req("STORAGE_WRITE_ACCESS_KEY"), r2.req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?)",
        [r2.req("STORAGE_LAKEHOUSE_CATALOG_NAME"), r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    return con


def parse_step() -> dict:
    proc = subprocess.run(
        ["dbt", "parse", "--profiles-dir", ".", "--target", "prod", "--no-partial-parse"],
        cwd=ROOT / "warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {"ok": False, "tail": proc.stdout[-1500:] + proc.stderr[-500:]}
    semantic = json.loads((ROOT / "warehouse/target/semantic_manifest.json").read_text())
    models, missing = {}, []
    for model in semantic["semantic_models"]:
        dims = [d["name"] for d in model["dimensions"]]
        has_geo = any(e["name"] == "poc_geography" for e in model["entities"])
        need = ["source_system", "unit", "frequency"] + (["geography_level"] if has_geo else [])
        missing += [f"{model['name']}.{n}" for n in need if n not in dims]
        models[model["name"]] = dims
    sys.path.insert(0, str(ROOT))
    from warehouse import catalog, seed_rows

    manifest = catalog.manifest_object(semantic, seed_rows.rows("kpi"), "trial")
    shape = {m["kpi_key"]: [d["dimension_key"] for d in m["dimensions"]] for m in manifest["metrics"]}
    return {"ok": not missing, "missing": missing, "models": models, "manifest_dimensions": shape}


def mix_step(con) -> dict:
    out = {}
    for kpi in KPIS:
        rows = con.execute(
            f"select source_system, unit, geography_level, frequency, count(*) "
            f"from r2.gold.metrics_{kpi} group by all order by all"
        ).fetchall()
        out[kpi] = {
            "rows": sum(r[4] for r in rows),
            "sources": sorted({r[0] for r in rows}),
            "units": sorted({str(r[1]) for r in rows}),
            "levels": sorted({str(r[2]) for r in rows}),
            "frequencies": sorted({str(r[3]) for r in rows}),
            "groups": [list(r) for r in rows],
        }
    return out


def poland_step(con) -> dict:
    out = {}
    for kpi, agg in KPIS.items():
        rows = con.execute(
            f"""
            with pl as (
                select source_system, unit, frequency, year, value
                from r2.gold.metrics_{kpi}
                where geography_key = 'PL' and value is not null
            ),
            yr as (select min(y) as year from (select source_system, max(year) as y from pl group by 1))
            select source_system, unit, frequency, count(*) as n, avg(value) as v
            from pl where year = (select year from yr) group by all order by all
            """
        ).fetchall()
        year = con.execute(
            f"select min(y) from (select max(year) as y from r2.gold.metrics_{kpi} "
            f"where geography_key = 'PL' and value is not null group by source_system)"
        ).fetchone()[0]
        values = [r[4] * r[3] for r in rows] if agg == "sum" else None
        total_rows = sum(r[3] for r in rows)
        unfiltered = (
            sum(values)
            if values is not None
            else (sum(r[4] * r[3] for r in rows) / total_rows if total_rows else None)
        )
        out[kpi] = {
            "year": year,
            "per_source": [
                {"source": r[0], "unit": r[1], "frequency": r[2], "rows": r[3], "value": round(r[4], 4)} for r in rows
            ],
            f"unfiltered_{agg}": None if unfiltered is None else round(unfiltered, 4),
            "units_mixed": len({r[1] for r in rows}) > 1,
            "sources_mixed": len({r[0] for r in rows}) > 1,
        }
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {"parse": parse_step()}
    con = connect()
    report["mix"] = mix_step(con)
    report["poland"] = poland_step(con)
    (OUT / "semantic_unit_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))

    p = report["parse"]
    annotate(
        "notice" if p["ok"] else "error",
        "semantic trial: parse",
        {"ok": p["ok"], "missing": p.get("missing"), "manifest_dimensions": p.get("manifest_dimensions")},
    )
    mix = {
        k: {key: v[key] for key in ("rows", "sources", "units", "levels", "frequencies")}
        for k, v in report["mix"].items()
    }
    annotate("notice", "semantic trial: mix per metrics table", mix)
    for kpi, v in report["poland"].items():
        annotate("notice", f"semantic trial: Poland {kpi}", v)
    return 0 if p["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
