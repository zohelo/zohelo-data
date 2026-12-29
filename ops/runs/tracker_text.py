"""Texts and small answers for the tracker; nothing here asks GitHub or the store."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
import fnmatch
import functools
from pathlib import Path
import re
from typing import Any

from ingestion.common.bronze_files import retry
from ops.orphan_files import namespaces
from ops.platform_inventory import SCRATCH
from warehouse.declared import GOLD_NAMESPACES

ROOT = Path(__file__).resolve().parents[1]

LAYERS = ("bronze", "silver", "gold")

# Catalog namespace -> its layer (the declaration list that names its tables): gold_stage is part of the Gold layer.
LAYER_OF = {"bronze": "bronze", "silver": "silver", **{namespace: "gold" for namespace in GOLD_NAMESPACES}}

GOLD_ALIAS = re.compile(r"alias\s*=\s*['\"]([a-z0-9_]+)['\"]")

STAGES = ("landing", "bronze", "silver", "gold", "semantic", "catalog", "portal")

TEMP = re.compile(r"__dbt_(tmp|backup)$")


def completeness_cell(report: dict[str, Any], layer: str, against: str) -> str:
    """'✅ 100% of … · n/m · rows' — ✅ at 99% or more (owner rule R6), ⚠️ below, ❌ at 0."""
    pct = report[f"{layer}_pct"]
    done = report[f"{layer}_complete"]
    total = report["entities"] if layer == "bronze" else report["bronze_complete"]
    icon = "✅" if pct >= 99 else ("⚠️" if done else "❌")
    extra = f" · {report['rejected_count']} rejected" if layer == "bronze" and report.get("rejected_count") else ""
    return f"{icon} {pct:g}% {against} · {done:,}/{total:,} · {number(report[f'{layer}_rows'])} rows{extra}"


def table_facts(cat) -> dict[str, dict[str, Any]]:
    """Rows, snapshot count and last write of every Iceberg table of every namespace (metadata only)."""
    out = {}
    for namespace in namespaces(cat):
        label = ".".join(namespace)
        for identifier in retry(lambda namespace=namespace: cat.list_tables(namespace), f"list {label}"):
            table = retry(lambda identifier=identifier: cat.load_table(identifier), f"load {identifier}")
            snapshot = table.current_snapshot()
            summary = snapshot.summary if snapshot is not None and snapshot.summary is not None else {}
            written = datetime.fromtimestamp(snapshot.timestamp_ms / 1000, UTC) if snapshot else None
            out[".".join(identifier)] = {
                "rows": int(summary.get("total-records") or 0),
                "snapshots": len(table.metadata.snapshots),
                "written": written,
            }
    return out


def green_days(found: list[dict[str, Any]], ids: list[str]) -> dict[str, dict[str, Any]]:
    """Per source: green scheduled days in a row, newest first, until the first red day (a day with a
    run that concluded failure or timed_out); the last red day; the number of days with runs."""
    out = {}
    for source in ids:
        prefix = f"Pipeline · {source} · "
        by_day: dict[str, bool] = {}
        for r in found:
            if (r.get("display_title") or "").startswith(prefix):
                date = r["created_at"][:10]
                red = r.get("conclusion") in ("failure", "timed_out")
                by_day[date] = by_day.get(date, False) or red
        streak, last_red = 0, None
        for date in sorted(by_day, reverse=True):
            if by_day[date]:
                last_red = date
                break
            streak += 1
        out[source] = {"green_days": streak, "last_red": last_red, "days_with_runs": len(by_day)}
    return out


def day(moment: datetime | None) -> str:
    return moment.strftime("%d %b") if moment else "–"


def number(rows: int) -> str:
    for unit, size in (("bn", 1e9), ("M", 1e6), ("k", 1e3)):
        if rows >= size:
            return f"{rows / size:.1f}{unit}"
    return str(rows)


def issue_marks(found: list[dict[str, Any]]) -> str:
    """Issue links for a cell: 🔴 problem, 🔵 in progress, ⬜ planned."""
    marks = []
    for issue in sorted(found, key=lambda i: i["number"]):
        labels = {label["name"] for label in issue["labels"]}
        if labels & {"bug", "alert"}:
            icon = "🔴"
        elif "status:in-progress" in labels:
            icon = "🔵"
        else:
            icon = "⬜"
        marks.append(f"{icon} #{issue['number']}")
    return " ".join(marks)


@functools.cache
def subject_facts() -> frozenset[str]:
    """The subject facts gold.fact_<subject_area>_<frequency> (Gold redesign P4, #3665): the per-block writer
    (warehouse/observations.py) writes them before their dbt models are declared (P4 PR 6), so a subject fact is current
    without a `gold:` entry, never a leftover to ops/retire_tables.py."""
    from ops.gold_keys import subject_fact_names

    return frozenset(subject_fact_names())


def classify(
    name: str,
    registry: dict[str, dict[str, Any]],
    shared_gold: list[str],
    *,
    demo_namespaces: Iterable[str] = (),
) -> tuple[str, str | None]:
    """(class, source) of a catalog table: current, copy, legacy, leftover (also any table of a
    `zz_dev_` scratch namespace), current/demo (a table of a declared demo namespace), or other
    (a table outside bronze / silver / gold / gold_stage that nothing declares; reported, never retired)."""
    namespace = name.rsplit(".", 1)[0]
    if any(part.startswith(SCRATCH) for part in namespace.split(".")):
        return "leftover", None
    if namespace in demo_namespaces:
        return "current", "demo"
    if namespace not in LAYER_OF:
        return ("current", "platform") if name in shared_gold else ("other", None)
    layer = LAYER_OF[namespace]
    if TEMP.search(name):
        return "leftover", None
    if name in shared_gold:
        return "current", "platform"
    if namespace == "gold" and name.split(".", 1)[1] in subject_facts():
        return "current", "platform"  # written by gold.observations (warehouse/observations.py, P4 #3665)
    for source, config in registry.items():  # declared tables first: legacy globs may be broad
        if name in (config.get(layer) or []):
            built = layer == "bronze" and "bronze.load" in (config.get("activities") or [])
            modelled = layer == "silver" and (
                (ROOT / "warehouse" / "models" / "silver" / source).is_dir()
                or (
                    "bronze.load" in (config.get("activities") or [])
                    and (ROOT / "warehouse" / "entity" / f"{name.split('.', 1)[1]}.sql").is_file()
                )
            )  # Silver written during bronze.load by warehouse/entity/<table>.sql (design #875) is current
            return ("current" if built or modelled else "copy"), source
    for source, config in registry.items():
        if any(fnmatch.fnmatch(name, g) for g in config.get("legacy_tables") or []):
            return "legacy", source
    return "leftover", None
