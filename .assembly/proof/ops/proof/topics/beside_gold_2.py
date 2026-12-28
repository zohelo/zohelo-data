"""Scenario check of TOPIC-008: the four tables of topics leave Gold.

Written by the architect before the code. The four models in warehouse/models/gold/topics get
schema=var('meta_schema', 'meta') in their config line; a trial sets meta_schema, as it sets gold_schema today. Their
names, columns, rows and files stay. No other program has to change: publishing asks
warehouse/build_parts/table_group.py for the group of a table, and models name each other by ref().
"""

from __future__ import annotations

import ast
from datetime import UTC, date, datetime, timedelta
import importlib
from pathlib import Path
import re
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.tables import tables
from ops.proof.topic_models import Topics

ROOT = Path(__file__).resolve().parents[3]
FOLDER = "warehouse/models/gold/topics"
NAMES = ("topic_matches", "topic_daily", "topic_rank", "topic_quality")
PROVES = ["{FOLDER}/{name}.sql"]
OLD = re.compile(rf"\bgold(?:\.|['\"],\s*['\"])({'|'.join(NAMES)})\b")
TODAY = date(2026, 12, 27)
TEXT = pa.string()


def made() -> Topics:
    """The four tables from 100 days with three headlines about prices of ten."""
    held = Topics(str(TODAY))
    days = [TODAY - timedelta(days=ago) for ago in range(100)]
    held.put("topic", [{"topic_key": "prices", "status": "active"}])
    word = {"topic_key": "prices", "lang": "pl", "pattern": "inflacj", "weight": 1.0, "exclude": None}
    kinds = pa.schema([(name, pa.float64() if name == "weight" else TEXT) for name in word])
    held.put("topic_keyword", pa.Table.from_pylist([word], kinds))
    signals = ("gdelt_query", "wiki_article")
    held.put("topic_signal", [{"topic_key": "prices", "signal": name, "value": "x"} for name in signals])
    held.put("news_outlet", [{"outlet_key": "x", "status": "active"}])
    headlines = []
    for day in days:
        noon = datetime(day.year, day.month, day.day, 11, tzinfo=UTC)
        for number in range(10):
            title = f"Inflacja {number}" if number < 3 else f"Pogoda {number}"
            row = {"headline_id": f"{day}-{number}", "title": title, "lang": "pl", "outlet_key": "x"}
            headlines.append(row | {"published_at": noon, "first_seen_at": noon, "url": "https://example.org"})
    held.put("news_headlines", headlines)
    held.put("topic_volume", [{"topic_key": "prices", "day": day, "volume_share": 0.001, "tone": 0.0} for day in days])
    held.put("topic_attention", [{"topic_key": "prices", "day": day, "views": 100} for day in days])
    held.put("release_calendar", pa.schema([("kpi_key", TEXT), ("release_at", TEXT)]).empty_table())
    held.put("kpi_v2_map", pa.schema([("concept_key", TEXT), ("v2_key", TEXT)]).empty_table())
    held.put("topic_kpi", [{"topic_key": "prices", "kpi_key": "cpi", "role": "main"}])
    held.put("releases", [{"release_id": "r", "release_date": date(2027, 9, 1), "kpi_keys": ""}])
    held.put("bridge_release_kpi", [{"release_id": "r", "kpi_key": "cpi"}])
    held.build(*NAMES)
    return held


def group(held: Topics, name: str) -> str:
    """Where dbt would write the table."""
    said = held.settings[name]
    return f"{said.get('schema', 'gold')}.{said.get('alias', name)}"


def code(path: Path) -> str:
    """The text of a program without its explanations."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".sql":
        return re.sub(r"\{#.*?#\}|/\*.*?\*/|--[^\n]*", "", text, flags=re.S)
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            node.value.value = ""
    return ast.unparse(tree)


def old_addresses() -> str:
    """Programs that name an old address, and models that still write to one."""
    found = []
    for folder in ("ingestion", "ops", "warehouse"):
        for path in sorted([*(ROOT / folder).rglob("*.py"), *(ROOT / folder).rglob("*.sql")]):
            name = path.relative_to(ROOT).as_posix()
            if not name.startswith("ops/proof/") and "target/" not in name and OLD.search(code(path)):
                found.append(name)
    found += [
        name
        for name in ("warehouse/models/gold/topics/topic_daily.sql", "warehouse/models/gold/topics/topic_rank.sql")
        if not re.search(r"schema\s*=", code(ROOT / name))
    ]
    return f"{len(found)} matches" + "".join(f", {name}" for name in found)


def published() -> str:
    """The rows publishing reads for the file of the topics, when only the new table exists."""
    module: Any = importlib.import_module("warehouse.publish_parts.tables_v1")
    row = {"period": "day", "rank": 1, "topic_key": "prices", "score": 1.8, "trend": "up", "window_to": TODAY}
    row |= {"window_from": TODAY, "headlines": 5, "prev_score": 1.0, "z_news": 1.0, "z_volume": 1.0, "z_attention": 1.0}
    with tables({"meta.topic_rank": [row, row | {"rank": 2, "score": 9.9}]}) as catalog:
        wanted = [key for key in module.support_reads("gold", production=False) if key[1] == "topic_rank"]
        held, missing, _ = module.read_tables(catalog, wanted, set(wanted), waits=())
    changed = sum(found["score"] == 9.9 for table in held.values() for found in table.to_pylist())
    return f"{changed} changed row in the file, {len(missing)} tables missed"


def main() -> int:
    """All scenarios of TOPIC-008."""
    cases = Cases()

    def moved() -> str:
        held = made()
        ranks = held.rows("select period, rank, topic_key from topic_rank order by period")
        same = ranks == [(period, 1, "prices") for period in ("day", "month", "quarter", "week", "year")]
        counts = [held.rows(f"select count(*) from {name}")[0][0] for name in ("topic_matches", "topic_quality")]
        same = same and counts == [300, 5]
        return f"{group(held, 'topic_rank')}, {'same rows' if same else [ranks, counts]}"

    cases.same("S-TOPIC-008-1", "topic_rank", found=moved, expected="meta.topic_rank, same rows")
    cases.same(
        "S-TOPIC-008-1",
        "where the four tables stand",
        found=lambda: [group(held, name) for held in [made()] for name in ("topic_daily", "topic_rank")],
        expected=[f"meta.{name}" for name in ("topic_daily", "topic_rank")],
    )
    cases.same("S-TOPIC-008-2", "gold.topic_rank", found=old_addresses, expected="0 matches")
    cases.same("S-TOPIC-008-1", "1 changed row", found=published, expected="1 changed row in the file, 0 tables missed")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
