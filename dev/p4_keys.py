"""Dev probe of P3 PR 4 (#3655): why the trial's Eurostat sample differs from production in series_key for some
blocks under main's code and this branch's alike (trial 48340135381: 76 fingerprint lines, A = B).

Scratch zz_dev_p4 only (removed before and after, namespace included): builds the trial's Eurostat sample with this
branch's code, fingerprints it against production per block (ops/gold_keys.py), and for every differing block counts
the series keys only in production and only in the rebuild, with examples and the parts of the key that differ
(measure, geography, breakdown), plus the production file's recipe against the rebuild's. Deleted before merge.
python -m dev.p4_keys
"""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
import subprocess
import time
import traceback

from dev import p4_trial as t
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, s3
from ops import gold_keys as gk
from warehouse import observations as obs


def main() -> int:
    cat, client = catalog(), s3()
    obs.annotate = lambda *a, **k: None
    tmp = Path("/mnt/p4keys")
    with contextlib.suppress(Exception):
        subprocess.run(["sudo", "mkdir", "-p", str(tmp)], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), str(tmp)], check=True)
        t.TMP = tmp
    t.TMP.joinpath("duck").mkdir(parents=True, exist_ok=True)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = str(t.TMP / "duck")
    out: dict = {}
    try:
        out["cleanup_before"] = t.cleanup(cat, client)
        t.patch_maps_branch(cat)
        plan_ = t.sample(cat)
        blocks = plan_["eurostat"]["sample"]
        run, _ = t.run_new("eurostat", blocks)
        out["run"] = t.summary_brief(run)
        b = t.states(cat, "eurostat", ("series",))["series"]
        prod = et.state(cat.load_table(("gold", "eurostat_series")), "block_id")
        con = t.connect("8GB")
        measured = {}
        for side, state in (("production", prod), ("B", b)):
            measured[side] = {
                "block_column": "block_id",
                "blocks_selected": sorted(blocks),
                "measured_at": side,
                "tables": {
                    "eurostat_series": gk.measure(
                        con, t.files(t.paths_of(state, blocks)), "series_key", None, "block_id", True
                    )
                },
            }
        diffs = gk.compare(measured["production"], measured["B"])
        out["differences"] = diffs
        differing = sorted({d.split(":")[0].split()[-1] for d in diffs})
        out["differing_blocks"] = differing
        detail = {}
        for block in differing:
            pp, pb = t.paths_of(prod, [block]), t.paths_of(b, [block])
            con.execute(f"create or replace temp table p as select * from {t.files(pp)}")
            con.execute(f"create or replace temp table n as select * from {t.files(pb)}")
            one = lambda q: con.execute(q).fetchall()  # noqa: E731
            detail[block] = {
                "recipes (production file, rebuild file)": [obs.recipe_of_file(x) for x in (*pp, *pb)],
                "rows (production, rebuild)": one("select (select count(*) from p), (select count(*) from n)")[0],
                "only_in_production": one("select count(*) from p anti join n using (series_key)")[0][0],
                "only_in_rebuild": one("select count(*) from n anti join p using (series_key)")[0][0],
                "examples only in production": one(
                    "select series_key, geography_key, geography_source_code from p anti join n using (series_key) "
                    "order by 1 limit 4"
                ),
                "examples only in rebuild": one(
                    "select series_key, geography_key, geography_source_code from n anti join p using (series_key) "
                    "order by 1 limit 4"
                ),
                "geography (code, production key, rebuild key, series) where they differ": one(
                    "select coalesce(p.geography_source_code, n.geography_source_code), p.geography_key, "
                    "n.geography_key, count(*) from p join n on p.measure_key = n.measure_key "
                    "and p.geography_source_code = n.geography_source_code "
                    "and p.series_key <> n.series_key and p.geography_key <> n.geography_key "
                    "group by all order by 4 desc limit 12"
                ),
                "measure_key only in production / rebuild": [
                    one(
                        "select count(distinct measure_key) from p where measure_key not in (select measure_key from n)"
                    )[0][0],
                    one(
                        "select count(distinct measure_key) from n where measure_key not in (select measure_key from p)"
                    )[0][0],
                ],
                "geography_key only in production / rebuild": [
                    one(
                        "select list(distinct geography_key order by geography_key)[1:15] from p "
                        "where geography_key not in (select geography_key from n)"
                    )[0][0],
                    one(
                        "select list(distinct geography_key order by geography_key)[1:15] from n "
                        "where geography_key not in (select geography_key from p)"
                    )[0][0],
                ],
            }
        out["detail"] = detail
        con.close()
        t.note("p4 keys eurostat vs production", {k: v for k, v in out.items() if k != "detail"})
        t.log("p4 keys detail", detail)
    except Exception:
        t.note("p4 keys failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
    finally:
        time.sleep(5)
        gone = t.cleanup(cat, client)
        errors = []
        for _ in range(20):  # the trial left the emptied namespace behind once: try for up to 10 minutes
            if (t.NS,) not in cat.list_namespaces():
                break
            try:
                cat.drop_namespace(t.NS)
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {str(exc)[:200]}")
                time.sleep(30)
        gone["namespace_left_after_retries"] = (t.NS,) in cat.list_namespaces()
        gone["drop_errors"] = errors[:3]
        t.note("p4 keys cleanup", {"cleanup": gone})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
