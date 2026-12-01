"""Read-only: what failed run 46723944067 (gus_bdl gold.observations, first load) left in Gold.
Reads table metadata only; writes nothing."""

from collections import Counter

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse import observations as ob

cat = bf.retry(catalog, "catalog")
ids = ob.table_ids("gus_bdl")
states, info = {}, {}
for name, tid in ids.items():
    try:
        t = cat.load_table(tid)
    except Exception as exc:  # noqa: BLE001
        info[name] = {"error": f"{type(exc).__name__}: {str(exc)[:150]}"}
        continue
    snaps = t.metadata.snapshots
    cur = t.current_snapshot()
    states[name] = et.state(t, ob.ENTITY)
    info[name] = {
        "blocks": len(states[name]),
        "files": sum(len(s["paths"]) for s in states[name].values()),
        "rows": sum(s["rows"] for s in states[name].values()),
        "multi_file_blocks": sum(1 for s in states[name].values() if len(s["paths"]) > 1),
        "snapshots": len(snaps),
        "current": None if cur is None else {
            "ts": cur.timestamp_ms, "op": cur.summary.operation.value if cur.summary else None,
            "zohelo_op": (cur.summary.additional_properties or {}).get("zohelo.operation") if cur.summary else None,
            "total_records": (cur.summary.additional_properties or {}).get("total-records") if cur.summary else None,
        },
        "props": {k: v for k, v in t.metadata.properties.items() if "digest" in k.lower()},
    }
annotate("notice", "gold gus_bdl tables", info)
if states:
    allb = set().union(*(set(s) for s in states.values()))
    recipes = {}
    pattern = Counter()
    partial = []
    for b in sorted(allb):
        held = tuple(name for name in ids if b in states.get(name, {}))
        pattern[",".join(held)] += 1
        r = {name: frozenset(et.recipe_of(p).split(".")[0] for p in states[name][b]["paths"]) for name in held}
        if len(held) < len(ids) or len(set(r.values())) > 1:
            partial.append(b)
    annotate("notice", "gold gus_bdl block presence", {
        "blocks_any_table": len(allb), "by_tables_held": dict(pattern), "partial_or_mixed": len(partial),
        "partial_sample": partial[:15],
        "in_observations": len(states.get("observations", {})),
    })
try:
    annotate("notice", "gold gus_bdl completeness", ob.completeness("gus_bdl"))
except Exception as exc:  # noqa: BLE001
    annotate("warning", "completeness failed", {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
