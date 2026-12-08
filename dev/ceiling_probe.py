"""Dev probe (read-only): the three full-rebuild models over their row ceiling in platform build 47943963184
(reliability lane, alert #3216). Per table: row count of every snapshot (history), and for the metrics tables the
rows by source, frequency and geography level, plus duplicates by source x series_key x date_key. Writes nothing.
Deleted before merge.

python -m dev.ceiling_probe
"""

from __future__ import annotations

import datetime as dt
import json
import os

import duckdb

from ingestion.common.r2 import catalog

TABLES = ["gold.metrics_registered_unemployment_rate", "gold.measure_dimensions", "gold.metrics_lei_issued"]


def note(title: str, data) -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title={title}::{message}", flush=True)
    else:
        print(f"[notice] {title}: {message}", flush=True)


def history(table) -> list:
    out = []
    for snap in table.snapshots()[-12:]:
        s = snap.summary
        total = s.get("total-records") if s is not None else None
        out.append([dt.datetime.utcfromtimestamp(snap.timestamp_ms / 1000).strftime("%m-%d %H:%M"), total])
    return out


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    for name in TABLES:
        t = cat.load_table(name)
        arrow = t.scan().to_arrow()
        con.register("t", arrow)
        cols = set(arrow.column_names)
        data: dict = {"rows": arrow.num_rows, "history": history(t)}
        if "source_system" in cols and "frequency" in cols:
            data["by"] = con.execute(
                "select source_system, frequency, geography_level, count(*) n, count(distinct series_key) series, "
                "min(date_key) first, max(date_key) last from t group by all order by n desc limit 25"
            ).fetchall()
            data["dup_keys"] = con.execute(
                "select count(*) from (select source_system, series_key, date_key from t group by all having count(*) > 1)"
            ).fetchone()[0]
            data["by_measure"] = con.execute(
                "select measure_key, count(*) n from t group by all order by n desc limit 10"
            ).fetchall()
        elif "measure_key" in cols:
            data["measures"] = con.execute("select count(distinct measure_key) from t").fetchone()[0]
            data["by_dimension"] = con.execute(
                "select dimension, count(*) from t group by all order by 2 desc limit 15"
            ).fetchall()
        con.unregister("t")
        note(f"ceiling probe {name}", data)


if __name__ == "__main__":
    main()
