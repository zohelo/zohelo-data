"""Gold P1 PR 3 identity trial (#3609 section 3.4); read-only, deleted before the merge.

In one process, on production Gold, with one generated_at, one checked_at map and the live v2 latest.json /
briefs.json as `previous` for both arms: arm OLD reads the gold.metrics_<kpi> tables, arm NEW builds the same rows
from the facts (warehouse/kpi.py). Both go through licence_gated, v1_rows, kpi_series + parquet, kpi_latest and
publish_v2.build; every file is compared byte for byte. NEW is built a second time from shuffled fact rows and must
give the same bytes. Also reported: rows per concept in both arms, KPI × measure pairs of gold.concept_measures with
more than one row, tie groups on the old sort keys, orphans, seconds, peak RSS and catalog requests per arm, and the
snapshot ids of the tables read (the run fails when one changes). Writes nothing to R2.
"""

from __future__ import annotations

from collections import Counter
import contextlib
import io
import json
import os
from pathlib import Path
import random
import sys
import time

import pyarrow as pa
import pyarrow.parquet as pq


def rss_peak_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return round(int(line.split()[1]) / 1024, 1)
    return -1.0


def reset_peak() -> None:
    with contextlib.suppress(OSError):
        Path("/proc/self/clear_refs").write_text("5")


def dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def outputs(tables: dict[str, pa.Table], ctx: dict) -> dict[str, bytes]:
    """Every v1 KPI file, v1 catalog.json and every v2 file from metrics-shaped tables, as bytes."""
    from warehouse import publish as p
    from warehouse import publish_v2

    files: dict[str, bytes] = {}
    entries = []
    v1_tables: dict[str, pa.Table] = {}
    for kpi in ctx["kpis"]:
        key = kpi["kpi_key"]
        if kpi["status"] != "published" or p.licence_blocked(key, ctx["measures"], ctx["licensed"]):
            continue
        metrics = tables.get(key)
        if metrics is None:
            files[f"v1 missing {key}"] = b""
            continue
        metrics = p.licence_gated(metrics, ctx["licensed"], key)
        v1_tables[key] = metrics
        rows = p.v1_rows(metrics)
        series = p.kpi_series(rows, ctx["measures"], key, kpi["unit_key"])
        files[f"v1/kpi/{key}/series.parquet"] = p.parquet(series)
        entries.append(p.kpi_entry(kpi, series, ctx["domains"], ctx["checked_at"], ctx["generated_at"]))
        if key in p.SKIP:
            continue
        latest = p.kpi_latest(rows, ctx["measures"], ctx["checked_at"], key, kpi["unit_key"], ctx["generated_at"])
        files[f"v1/kpi/{key}/latest.json"] = dumps(latest)
    v1_catalog = p.catalog_json(entries, ctx["generated_at"])
    files["v1/catalog/catalog.json"] = dumps(v1_catalog)
    v2_in = {**{c: t for c, t in tables.items() if c in ctx["v2_concepts"]}, **v1_tables}
    built, _context = publish_v2.build(
        v2_in, ctx["checked_at"], ctx["releases"], v1_catalog, ctx["status"], ctx["generated_at"], ctx["previous"]
    )
    for name, doc in built.items():
        files[f"v2/{name}"] = dumps(doc)
    return files


def ties(table: pa.Table, keys: list[str]) -> int:
    """Rows that share the key with another row (the order between them is the input's)."""
    counts = Counter(tuple(r.values()) for r in table.select(keys).to_pylist())
    return sum(n for n in counts.values() if n > 1)


def parquet_table(data: bytes) -> pa.Table:
    return pq.read_table(io.BytesIO(data))


def main() -> int:
    from ingestion.common import r2
    from ingestion.common.r2 import catalog, s3
    from ingestion.common.report import annotate
    from warehouse import kpi, publish_v2
    from warehouse import publish as p

    out_dir = Path(os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = catalog()
    client = s3()
    seeds = {name: p.seed(name) for name in ("kpi", "kpi_measure", "kpi_v2_map", "domain", "source", "licence")}
    licensed = p.licensed_sources(seeds["source"], seeds["licence"])
    v1 = [
        k["kpi_key"]
        for k in seeds["kpi"]
        if k["status"] == "published" and not p.licence_blocked(k["kpi_key"], seeds["kpi_measure"], licensed)
    ]
    v2_concepts = {e["concept"] for e in publish_v2.v2_kpis(seeds["kpi"], seeds["kpi_v2_map"])}
    concepts = set(v1) | v2_concepts
    exported = concepts & kpi.defined()
    report: dict = {"concepts": len(concepts), "defined": len(exported), "not_defined": sorted(concepts - exported)}

    snaps_start = kpi.snapshots(cat, "gold")
    metric_snaps = {}
    for c in sorted(concepts):
        try:
            metric_snaps[c] = cat.load_table(("gold", f"metrics_{c}")).metadata.current_snapshot_id
        except Exception:
            metric_snaps[c] = None

    # arm NEW first, through the production preload with kpi_source facts (its peak RSS on a clean process)
    assert p.kpi_source() == "facts", "run on the branch with kpi_source: facts"
    reset_peak()
    calls0 = dict(r2.CATALOG_CALLS)
    t0 = time.monotonic()
    preloaded = p.preload(cat, client, p.PREFIX, "gold", seeds["kpi_measure"], licensed, True)
    if preloaded.get("lost"):
        annotate("error", "p1_compare: preload lost tables", preloaded["lost"])
        return 1
    read_all = preloaded["tables"]
    new_tables = {
        name[len("metrics_") :]: t for (ns, name), t in read_all.items() if ns == "gold" and name.startswith("metrics_")
    }
    kpi_info = preloaded.get("kpi") or {}
    report["new"] = {
        "seconds_preload": round(time.monotonic() - t0, 1),
        "peak_rss_mb": rss_peak_mb(),
        "catalog_calls": {k: v - calls0.get(k, 0) for k, v in r2.CATALOG_CALLS.items() if v - calls0.get(k, 0)},
        "kpi_tables": len(new_tables),
        "orphans": kpi_info.get("orphans", 0),
        "attempts": kpi_info.get("attempts"),
        "seconds": 0,
    }

    # arm OLD
    reset_peak()
    calls0 = dict(r2.CATALOG_CALLS)
    t0 = time.monotonic()
    old_tables = {}
    for c in sorted(concepts):
        with contextlib.suppress(Exception):
            old_tables[c] = p.gold(cat, "gold", f"metrics_{c}", waits=())
    report["old"] = {
        "seconds": round(time.monotonic() - t0, 1),
        "peak_rss_mb": rss_peak_mb(),
        "catalog_calls": {k: v - calls0.get(k, 0) for k, v in r2.CATALOG_CALLS.items() if v - calls0.get(k, 0)},
        "tables": len(old_tables),
    }

    # schema and rows per concept, before any publisher
    rows_diff = {}
    schema_diff = {}
    for c in sorted(concepts):
        o, n = old_tables.get(c), new_tables.get(c)
        on, nn = (o.num_rows if o is not None else None), (n.num_rows if n is not None else None)
        if on != nn:
            rows_diff[c] = [on, nn]
        if o is not None and n is not None and o.schema.remove_metadata() != n.schema.remove_metadata():
            schema_diff[c] = {
                "old": [f"{f.name}:{f.type}" for f in o.schema],
                "new": [f"{f.name}:{f.type}" for f in n.schema],
            }
    report["rows_differ"] = rows_diff
    report["schemas_differ"] = dict(list(schema_diff.items())[:3]) | {"count": len(schema_diff)}
    try:
        cm = p.gold(cat, "gold", "concept_measures", waits=(), selected_fields=("concept_key", "measure_key"))
        pairs = Counter((r["concept_key"], r["measure_key"]) for r in cm.to_pylist())
        report["concept_measures_duplicates"] = sorted(f"{a}|{b}x{n}" for (a, b), n in pairs.items() if n > 1)
    except Exception as error:
        report["concept_measures_duplicates"] = f"not read: {error}"

    # shared context of both arms
    read = read_all
    generated_at = p.iso(p.datetime.now(p.UTC))
    checked_at = p.checked(read[p.COVERAGE])
    ctx = {
        "kpis": seeds["kpi"],
        "measures": seeds["kpi_measure"],
        "licensed": licensed,
        "domains": {d["domain_key"]: d for d in seeds["domain"]},
        "checked_at": checked_at,
        "generated_at": generated_at,
        "v2_concepts": v2_concepts,
        "releases": read[p.RELEASES].to_pylist() if p.RELEASES in read else [],
        "status": p.status_json(seeds["source"], checked_at, {}, generated_at),
        "previous": {
            name: publish_v2._published(client, publish_v2.V2_PREFIX + name) for name in ("latest.json", "briefs.json")
        },
    }
    old_files = outputs(old_tables, ctx)
    new_files = outputs(new_tables, ctx)

    # tie groups of the old sort keys, in the OLD rows (where the order before this PR was the input's)
    tie_report = {}
    for c, t in sorted(old_tables.items()):
        rows = p.v1_rows(p.licence_gated(t, licensed, c)) if c in v1 else t
        n = ties(
            rows.filter(pa.compute.is_valid(rows.column("value"))),
            ["source_system", "measure_key", "geography_key", "date_key"],
        )
        if n:
            tie_report[c] = n
    report["tie_rows_old_series_key"] = tie_report

    differ, table_equal, only = [], [], []
    for name in sorted(set(old_files) | set(new_files)):
        a, b = old_files.get(name), new_files.get(name)
        if a is None or b is None:
            only.append(f"{name} only in {'NEW' if a is None else 'OLD'}")
        elif a != b:
            if name.endswith(".parquet") and parquet_table(a).equals(parquet_table(b)):
                table_equal.append(name)
            else:
                differ.append(name)
    report["files"] = {
        "compared": len(set(old_files) & set(new_files)),
        "byte_equal": len(set(old_files) & set(new_files)) - len(differ) - len(table_equal),
    }
    report["files_differ"] = differ
    report["files_table_equal_only"] = table_equal
    report["files_one_side"] = only
    for name in differ[:5]:
        a, b = old_files[name], new_files[name]
        if name.endswith(".parquet"):
            ta, tb = parquet_table(a), parquet_table(b)
            report.setdefault("examples", {})[name] = {
                "rows": [ta.num_rows, tb.num_rows],
                "schema_equal": ta.schema.equals(tb.schema),
                "sorted_equal": ta.sort_by([(f, "ascending") for f in ta.column_names if f != "value"]).equals(
                    tb.sort_by([(f, "ascending") for f in tb.column_names if f != "value"])
                )
                if ta.schema.equals(tb.schema)
                else None,
            }
        else:
            i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
            report.setdefault("examples", {})[name] = {
                "old": a[max(0, i - 120) : i + 120].decode("utf-8", "replace"),
                "new": b[max(0, i - 120) : i + 120].decode("utf-8", "replace"),
            }

    # the publishers on shuffled KPI rows: the output must not depend on the input's physical order
    rng = random.Random(3609)
    shuffled = {}
    for c, t in new_tables.items():
        idx = list(range(t.num_rows))
        rng.shuffle(idx)
        shuffled[c] = t.take(pa.array(idx, pa.int64()))
    new2 = outputs(shuffled, ctx)
    report["shuffled_differ"] = sorted(n for n in set(new2) | set(new_files) if new2.get(n) != new_files.get(n))

    snaps_end = kpi.snapshots(cat, "gold")
    changed = [n for n in snaps_start if snaps_start[n] != snaps_end[n]]
    for c in sorted(concepts):
        try:
            if cat.load_table(("gold", f"metrics_{c}")).metadata.current_snapshot_id != metric_snaps[c]:
                changed.append(f"metrics_{c}")
        except Exception:
            pass
    report["snapshots_changed"] = changed
    report["snapshots"] = snaps_end
    go = (
        not differ
        and not only
        and not report["shuffled_differ"]
        and not changed
        and report["new"]["orphans"] == 0
        and report["new"]["seconds_preload"] <= 600
        and report["new"]["peak_rss_mb"] <= 8192
    )
    report["verdict"] = "GO" if go else "NO-GO"
    (out_dir / "p1_compare.json").write_text(json.dumps(report, indent=1, default=str))
    annotate("notice" if go else "error", f"p1_compare: {report['verdict']}", report)
    print(json.dumps(report, indent=1, default=str)[:20000])
    return 0 if go else 1


if __name__ == "__main__":
    sys.exit(main())
