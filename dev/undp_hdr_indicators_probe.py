"""Dev probe (read-only): indicators of silver.undp_hdr_indices outside the accepted list (platform builds
47635030491 and 47645817099 failed on accepted_values with 2 results). Writes nothing. Deleted before merge.

python -m dev.undp_hdr_indicators_probe
"""

from __future__ import annotations

import json
import os

import duckdb

from ingestion.common.r2 import catalog

ACCEPTED = ['abr', 'co2_prod', 'coef_ineq', 'diff_hdi_phdi', 'eys', 'eys_f', 'eys_m', 'gdi', 'gdi_group', 'gii',
            'gii_rank', 'gni_pc_f', 'gni_pc_m', 'gnipc', 'hdi', 'hdi_f', 'hdi_m', 'hdi_rank', 'ihdi', 'ineq_edu',
            'ineq_inc', 'ineq_le', 'le', 'le_f', 'le_m', 'lfpr_f', 'lfpr_m', 'loss', 'mf', 'mmr', 'mys', 'mys_f',
            'mys_m', 'phdi', 'pop_total', 'pr_f', 'pr_m', 'rankdiff_hdi_phdi', 'se_f', 'se_m']


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def main() -> None:
    cat = catalog()
    t = cat.load_table(("silver", "undp_hdr_indices")).scan().to_arrow()
    con = duckdb.connect()
    con.register("s", t)
    q = lambda sql, p=None: con.execute(sql, p or []).fetchall()  # noqa: E731
    note("overview", {
        "rows": q("select count(*) from s")[0][0],
        "versions": q("select source_version, raw_sha256, count(*) from s group by all"),
        "indicators": q("select count(distinct indicator) from s")[0][0],
        "years": q("select min(year), max(year) from s")[0],
        "areas": q("select count(distinct iso3) from s")[0][0],
    })
    acc = "(" + ",".join("'" + a + "'" for a in ACCEPTED) + ")"
    note("new indicators", q(
        f"select indicator, count(*), count(value), min(year), max(year), count(distinct iso3), "
        f"min(value), max(value), any_value(column_name) from s where indicator not in {acc} group by all"))
    note("dropped indicators", q(
        f"select a from (select unnest({ACCEPTED!r}::varchar[]) as a) where a not in (select distinct indicator from s)"))
    note("new indicators PL", q(
        f"select indicator, year, value from s where iso3 = 'POL' and indicator not in {acc} order by 1, 2 desc limit 12"))
    note("per indicator max year", q("select indicator, max(year), count(*) from s group by 1 order by 1"))
    try:
        b = cat.load_table(("bronze", "undp_hdr_values")).scan(
            selected_fields=("raw_sha256", "source_version", "ingested_at")).to_arrow()
        con.register("b", b)
        note("bronze versions", q("select source_version, raw_sha256, min(ingested_at), count(*) from b group by all"))
    except Exception as exc:  # read-only probe: report and go on
        note("bronze read", repr(exc)[:500], "warning")


if __name__ == "__main__":
    main()
