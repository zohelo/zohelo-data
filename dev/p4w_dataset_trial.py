"""Dev trial of the breakdown dataset added to P4 PR 4 (#3672 "Scope added before merge", Deliverable #3665).

Scratch only: namespaces and prefixes zz_dev_p4wa (run A) and zz_dev_p4wb (run B), removed at the start and at the
end (dev/p4w_cleanup.py drops them too). Reads production Silver, the Gold lookups and the seeds (read-only).

1. Sample: the sample of trial 48510677684 (dev/p4w_trial.py `sample`, seed 3672: ~50 blocks of eurostat, gus_bdl,
   gus_dbw and the five declared sources), plus gus_psr2020 (its one block gus_psr2020_matrix).
2. Run A: the writer of 04888d59 (dev/p4w_prev_observations.py, that head's entity SQL in dev/p4w_prev/) into
   zz_dev_p4wa. Run B: this branch into zz_dev_p4wb.
3. Per block, A against B: the series_key|date_key fingerprint of the fact rows (observations + subject facts,
   ops/gold_keys.py), a value fingerprint over every fact column (breakdown_sk and the other keys included), and
   full-row fingerprints of _series, _breakdown, _breakdown_slot, _breakdown_member, _measures and _geography; series
   whose breakdown_sk differs. Expected: zero differences for every source that declares no dataset.
4. gus_psr2020 (declares the table as its dataset): built in B with 0 rejected (A: rejected, > 8 slots); slots per
   dataset, dimensions per table, grain (series_key x date_key), breakdown_sk orphans, breakdown texts shared by
   several tables (they get one breakdown_sk per table).

At most 10 notice annotations; details in the job log between `=== BEGIN <name>` and `=== END`.
Deleted before merge. python -m dev.p4w_dataset_trial
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback

from dev import p4w_trial as t
from ingestion.common.r2 import catalog, s3
from ops import gold_keys as gk
from warehouse import observations as obs

NA, NB = t.NA, t.NB
PREV_SQL = (
    "gold_breakdown_combinations",
    "gold_breakdown_slot",
    "gold_breakdown_member",
    "gold_breakdown",
    "gold_series",
    "gold_observations",
)
FACT_COLS = [c for c, _ in obs.FACT_COLUMNS]
TABLE_COLS = {name: [c for c, _ in spec["columns"]] for name, spec in obs.TABLES.items() if name != "observations"}
PSR = "gus_psr2020"


def prev_entity_dir() -> Path:
    target = t.TMP / "prev_entity"
    if not target.exists():
        shutil.copytree("warehouse/entity", target)
        for model in PREV_SQL:
            shutil.copyfile(f"dev/p4w_prev/{model}.sql", target / f"{model}.sql")
    return target


def run_prev(source: str, blocks: list[str], ns: str) -> tuple[dict, list[dict]]:
    dump = t.TMP / f"a_{source}.json"
    dump.unlink(missing_ok=True)
    env = {**os.environ, "P4W_DUMP": str(dump), "P4W_PREV_ENTITY": str(prev_entity_dir())}
    cmd = [sys.executable, "-m", "dev.p4w_prev_observations", "--source", source, "--trial", ns, "--minutes", "100"]
    proc = subprocess.run([*cmd, "--only", *blocks], env=env, capture_output=True, text=True)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{") and '"operation"' in ln]
    if not lines:
        t.log(
            f"run A {source} stderr",
            {"exit": proc.returncode, "stderr": proc.stderr[-6000:], "stdout": proc.stdout[-2000:]},
        )
        raise RuntimeError(f"run A {source} printed no result (exit {proc.returncode}): {proc.stderr[-300:]}")
    return json.loads(lines[-1]), (json.loads(dump.read_text()) if dump.exists() else [])


def fingerprints(con, paths: list[str], cols: list[str]) -> dict[str, tuple]:
    if not paths:
        return {}
    listed = ", ".join(cols)
    return {
        r[0]: (r[1], r[2])
        for r in con.execute(
            f"select block_id, sum(hash(x)::hugeint)::varchar, count(*) from (select block_id, {listed} "
            f"from {t.files(paths)}) as x group by 1"
        ).fetchall()
    }


def compare(con, source: str, blocks: list[str], a: dict, b: dict) -> dict:
    out: dict = {"blocks": len(blocks)}
    if not blocks:
        return out | {"error": "no block built by both runs"}
    ra, rb = t.rows_paths(a, blocks), t.rows_paths(b, blocks)
    measured = {}
    for side, paths in (("A", ra), ("B", rb)):
        measured[side] = {
            "block_column": "block_id",
            "blocks_selected": sorted(blocks),
            "tables": {f"{source}_rows": gk.measure(con, t.files(paths), gk.FACT_KEY, None, "block_id", True)},
        }
    diff = gk.compare(measured["A"], measured["B"])
    total = measured["B"]["tables"][f"{source}_rows"]["total"] or {}
    out.update(rows=total.get("rows"), keys=total.get("keys"), gold_keys_differences=len(diff), first=diff[:3])
    differing = {}
    fa, fb = fingerprints(con, ra, FACT_COLS), fingerprints(con, rb, FACT_COLS)
    differing["fact_rows"] = sorted(k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k))
    for name, cols in TABLE_COLS.items():
        pa_, pb = t.paths_of(a[name], blocks), t.paths_of(b[name], blocks)
        fa, fb = fingerprints(con, pa_, cols), fingerprints(con, pb, cols)
        differing[name] = sorted(k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k))
    out["blocks_differing"] = {k: len(v) for k, v in differing.items()}
    out["differing_examples"] = {k: v[:3] for k, v in differing.items() if v}
    sa, sb = t.paths_of(a["series"], blocks), t.paths_of(b["series"], blocks)
    if sa and sb:
        out["series_breakdown_sk_differing"] = con.execute(
            f"select count(*) from (select block_id, series_key, breakdown_sk from {t.files(sa)}) as x "
            f"full join (select block_id, series_key, breakdown_sk from {t.files(sb)}) as y "
            "using (block_id, series_key) where x.breakdown_sk is distinct from y.breakdown_sk"
        ).fetchone()[0]
        out["series"] = con.execute(f"select count(*) from {t.files(sb)}").fetchone()[0]
    return out


def psr_checks(con, b: dict, silver_rows: int) -> dict:
    block = "gus_psr2020_matrix"
    rows, series = t.rows_paths(b, [block]), t.paths_of(b["series"], [block])
    bd, slot = t.paths_of(b["breakdown"], [block]), t.paths_of(b["breakdown_slot"], [block])
    member = t.paths_of(b["breakdown_member"], [block])
    if not (rows and series and bd and slot):
        return {"missing": {"rows": len(rows), "series": len(series), "breakdown": len(bd), "slot": len(slot)}}
    one = lambda q: con.execute(q).fetchone()  # noqa: E731
    out: dict = {"silver_rows": silver_rows}
    out["rows"], out["duplicates_series_key_date_key"], out["null_breakdown_sk"] = one(
        f"select count(*), count(*) - count(distinct (series_key, date_key)), count(*) - count(breakdown_sk) "
        f"from {t.files(rows)}"
    )
    out["rows_by_table"] = dict(
        con.execute(
            f"select split_part(measure_key, ':', 4), count(*) from {t.files(rows)} group by 1 order by 1"
        ).fetchall()
    )
    out["series"], out["series_datasets"] = one(
        f"select count(*), count(distinct split_part(measure_key, ':', 4)) from {t.files(series)}"
    )
    out["breakdown_rows"], out["breakdown_sk_distinct"], out["datasets"] = one(
        f"select count(*), count(distinct breakdown_sk), count(distinct dataset_key) from {t.files(bd)}"
    )
    out["bad_dataset_keys"] = one(
        f"select count(*) from {t.files(bd)} where not starts_with(dataset_key, 'gus_psr2020:gus_psr2020_matrix:')"
    )[0]
    out["row_breakdown_sk_orphans"] = one(
        f"select count(*) from (select distinct breakdown_sk from {t.files(rows)}) "
        f"anti join (select breakdown_sk from {t.files(bd)}) using (breakdown_sk)"
    )[0]
    out["series_breakdown_sk_orphans"] = one(
        f"select count(*) from {t.files(series)} as s anti join (select breakdown_sk from {t.files(bd)}) "
        "using (breakdown_sk)"
    )[0]
    out["max_slots_per_dataset"], out["slot_rows"], out["slot_key_repeats"] = one(
        f"select max(slot), count(*), count(*) - count(distinct (dataset_key, slot)) from {t.files(slot)}"
    )
    out["dimensions_by_dataset"] = {
        r[0].rsplit(":", 1)[-1]: r[1]
        for r in con.execute(
            f"select dataset_key, string_agg(dimension_id, ',' order by slot) from {t.files(slot)} group by 1 "
            "order by 1"
        ).fetchall()
    }
    out["dimension_ids_in_block"] = one(f"select count(distinct dimension_id) from {t.files(slot)}")[0]
    out["dimension_repeated_in_dataset"] = one(
        f"select count(*) from (select dataset_key, dimension_id from {t.files(slot)} group by 1, 2 "
        "having count(*) > 1)"
    )[0]
    if member:
        out["member_rows"], out["member_key_repeats"] = one(
            f"select count(*), count(*) - count(distinct (dataset_key, dimension_id, code)) from {t.files(member)}"
        )
    # breakdown texts that stand in more than one table: one breakdown_sk per table (the dataset split at work)
    out["breakdown_texts_in_several_tables"], out["their_breakdown_sk"] = one(
        "select count(*), sum(keys) from (select split_part(series_key, '|', 3) as text, "
        "count(distinct split_part(measure_key, ':', 4)) as tables, count(distinct breakdown_sk) as keys "
        f"from {t.files(series)} group by 1 having count(distinct split_part(measure_key, ':', 4)) > 1)"
    )
    return out


def main(argv: list[str] | None = None) -> int:
    only = set(sys.argv[1:] if argv is None else argv)  # optional: the sources to run (default: all)
    tmp = Path("/mnt/p4wtrial")
    try:
        subprocess.run(["sudo", "mkdir", "-p", str(tmp)], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), str(tmp)], check=True)
    except Exception:
        tmp = Path(tempfile.mkdtemp(prefix="p4wtrial"))
    t.TMP = tmp
    (tmp / "duck").mkdir(parents=True, exist_ok=True)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = str(tmp / "duck")
    cat, client = catalog(), s3()
    obs.annotate = lambda *a, **k: None
    failed = False
    try:
        before = {ns: t.cleanup(cat, client, ns) for ns in (NA, NB)}
        plan_ = t.sample(cat)
        silver = obs.silver_blocks(cat, PSR)
        plan_[PSR] = {"sample": sorted(silver), "silver": silver, "blocks_in_silver": len(silver)}
        if only:
            plan_ = {s: v for s, v in plan_.items() if s in only}
        t.note(
            "dataset 1 sample",
            {
                "cleanup_before": {ns: [v["tables"], v["objects"]] for ns, v in before.items()},
                "digest branch eurostat, gus_psr2020": [obs.model_digest("eurostat"), obs.model_digest(PSR)],
                "psr breakdown_dataset": obs.SOURCES[PSR].get("breakdown_dataset"),
                **{
                    s: [
                        len(v["sample"]),
                        sum(v["silver"][b]["rows"] for b in v["sample"]),
                        sum(v["silver"][b]["bytes"] for b in v["sample"]),
                    ]
                    for s, v in plan_.items()
                },
            },
        )
        t.log("sample blocks", {s: v["sample"] for s, v in plan_.items()})
        a_out, b_out = {}, {}
        for source, item in plan_.items():
            try:
                a_out[source], _ = run_prev(source, item["sample"], NA)
            except Exception as exc:
                a_out[source] = {"error": f"{type(exc).__name__}: {str(exc)[:600]}"}
            t.log(
                f"run A {source} ({t.minutes()} min)",
                t.brief(a_out[source]) if "error" not in a_out[source] else a_out[source],
            )
            try:
                b_out[source], _ = t.run_new(source, item["sample"], NB)
            except Exception as exc:
                b_out[source] = {
                    "error": f"{type(exc).__name__}: {str(exc)[:600]}",
                    "trace": traceback.format_exc()[-1500:],
                }
            t.log(
                f"run B {source} ({t.minutes()} min)",
                t.brief(b_out[source]) if "error" not in b_out[source] else b_out[source],
            )
        runs = {
            s: {
                side: {
                    k: out[s].get(k)
                    for k in ("built", "rejected", "failed", "rows", "minutes", "worker_seconds", "error")
                }
                | {"rejected_blocks": (out[s].get("rejected_blocks") or [])[:3]}
                for side, out in (("A", a_out), ("B", b_out))
            }
            for s in plan_
        }
        t.note("dataset 2 runs", runs)
        con = t.connect(attach=False)
        a_states = {s: t.states(cat, s, NA) for s in plan_}
        b_states = {s: t.states(cat, s, NB) for s in plan_}
        compared = {}
        for source, item in plan_.items():
            if source == PSR:
                continue
            blocks = [
                b for b in item["sample"] if b in a_states[source]["measures"] and b in b_states[source]["measures"]
            ]
            try:
                compared[source] = compare(con, source, blocks, a_states[source], b_states[source])
            except Exception as exc:
                compared[source] = {
                    "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                    "trace": traceback.format_exc()[-1200:],
                }
            t.log(f"compare {source}", compared[source])
        t.note(
            "dataset 3 A vs B (non-declaring sources)",
            {
                s: {
                    k: v.get(k)
                    for k in (
                        "blocks",
                        "rows",
                        "gold_keys_differences",
                        "blocks_differing",
                        "series",
                        "series_breakdown_sk_differing",
                        "error",
                    )
                }
                for s, v in compared.items()
            },
        )
        if PSR not in plan_:
            return 1 if [s for s, v in compared.items() if v.get("error")] else 0
        try:
            psr = psr_checks(con, b_states[PSR], sum(v["rows"] for v in silver.values()))
        except Exception as exc:
            psr = {"error": f"{type(exc).__name__}: {str(exc)[:400]}", "trace": traceback.format_exc()[-1200:]}
        psr["A"] = {k: a_out[PSR].get(k) for k in ("built", "rejected", "error")} | {
            "rejected_blocks": a_out[PSR].get("rejected_blocks")
        }
        psr["B"] = {k: b_out[PSR].get(k) for k in ("built", "rejected", "failed", "error", "rejected_blocks")}
        t.note("dataset 4 gus_psr2020", psr)
        bad = [
            s
            for s, v in compared.items()
            if v.get("error")
            or v.get("gold_keys_differences")
            or any((v.get("blocks_differing") or {}).values())
            or v.get("series_breakdown_sk_differing")
        ]
        failed = bool(bad) or bool(psr.get("error")) or (b_out[PSR].get("rejected") or 0) > 0
        if bad:
            t.note("dataset differences", {"sources": bad}, "error")
    except Exception:
        failed = True
        t.note("dataset trial failed", {"trace": traceback.format_exc()[-3000:]}, "error")
    finally:
        after = {ns: t.cleanup(cat, client, ns) for ns in (NA, NB)}
        t.note("dataset cleanup", after)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
