#!/usr/bin/env python3
"""Gold keys (read-only): a fingerprint of the series keys of gold.dim_series and the subject facts (Gold redesign P2).

The P2 namespace move (docs/model.md, "Migration") must leave every `series_key` unchanged. This script measures, for
gold.dim_series (and with ``--subject-facts`` the subject facts; the five frequency facts gold.fact_annual … _daily
until Gold redesign P4 PR 7, #3665, retired them, so a baseline that holds them reports them missing now), per table
and per Gold block (`gold_block`, the block model that emitted the rows; the move keeps the model names), and for the
whole table: rows, distinct `series_key`, the distinct keys (`series_key` for dim_series, `series_key|date_key` for a
fact), keys that are NULL, and the bit_xor and the sum (HUGEINT) of each key's 64-bit hash, the first 64 bits of its
md5 read as a signed BIGINT (the formula of `poc_sk`, #3633 item 4). Equal fingerprints mean the same set of keys per
block, short of a collision in both the xor and the sum.

Reads the tables through DuckDB's Iceberg attach of the R2 Data Catalog (READ_ONLY); writes nothing to R2. Run it
when no build is in flight: a build swaps tables while they are read.

Output: the full JSON (one entry per table and block) to --out, default $OPS_OUTPUT_DIR/gold-keys.json, the table
totals as an annotation and in the job summary. ``--compare <baseline.json>`` (an earlier output) prints every
difference and exits 1 when there is any; the namespaces may differ (a Dev trial against production).
``--compare run:<id>`` reads the baseline from the artifact ``ops-gold_keys-<id>`` of an earlier Ops run of this
script (GitHub API, token GITHUB_TOKEN), so a production comparison needs no local file; that artifact is kept 90 days
(.github/workflows/ops.yml), and an expired one stops the run with a message.

Per-block sources (Gold redesign P3, #3649): ``--source <source> ...`` measures, instead of dim_series and the facts,
the D35 tables of those sources (warehouse/observations.py, `table_ids`), per block (`block_id`) and in total:
gold.<source>_series with `series_key` as the key, and with ``--observations`` also gold.<source>_observations with
`series_key|date_key` (its `series` measure is not counted, NULL, to spare a second distinct aggregate). Each table is
one scan with grouping sets, and the distinct counts hold every distinct key of the table in memory (DuckDB spills
to disk): `_series` is cheap (Eurostat about 50 M rows); `_observations` of Eurostat is about 7,000 M rows, more than
one Ops run can read, so measure the big three's observations with ``--block`` (tens of blocks per run) and the
small sources' whole. The tables appear in the JSON as `<source>_series` / `<source>_observations`, so the same
sources in a trial namespace compare with production (``--namespace zz_dev_... --compare run:<id>``). A comparison
covers the tables the new measurement holds; a baseline table not measured now (another source, or the observations
without ``--observations``) is skipped, a table measured now and not in the baseline is a difference.

Subject facts (Gold redesign P4, #3665): ``--subject-facts`` adds every subject fact that exists in the namespace
(`fact_<subject_area>_<frequency>`, the names `repo_check` `gold shape` accepts: warehouse/seeds/subject_area.csv
and ops/gold_shape.yaml `subject_fact_frequencies`), each by `gold_block` (`rule:<source>:<block>` or
`curated:<block model>`) with the key `series_key|date_key`, beside dim_series. A subject fact
that does not exist is not listed, so the measurement holds the facts built so far.

Args: ``[--namespace gold] [--out PATH] [--source SOURCE ... [--observations]] [--block BLOCK ...]
[--subject-facts] [--compare BASELINE]``. ``--block`` measures only those blocks (`gold_block`, or with ``--source``
`block_id`, the same ids in every source given); a comparison then covers those blocks of the baseline and no table
totals.
"""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
import json
import os
from pathlib import Path
from typing import Any

BLOCK = "gold_block"
SOURCE_BLOCK = "block_id"  # the block column of the per-block tables (warehouse/observations.py TABLES)
FACT_KEY = "series_key || '|' || cast(date_key as varchar)"
# table -> the key whose hash is fingerprinted
TABLES = {"dim_series": "series_key"}
# The first 64 bits of md5, signed: the expression of macros/poc_keys.sql (`poc_sk`, #3633 item 4).
HASH = "cast(cast(cast('0x' || substr(md5({key}), 1, 16) as ubigint) as bit) as bigint)"
MEASURES = ("rows", "series", "keys", "null_keys", "xor", "sum")
# per-block table -> the key whose hash is fingerprinted (gold.<source>_<table>)
SOURCE_TABLES = {"series": "series_key", "observations": FACT_KEY}
ROOT = Path(__file__).resolve().parent.parent
SUBJECT_AREAS = ROOT / "warehouse" / "seeds" / "subject_area.csv"
GOLD_SHAPE = ROOT / "ops" / "gold_shape.yaml"


def subject_fact_names() -> list[str]:
    """Every subject fact name the target model allows (P4, #3665): fact_<subject_area>_<frequency word> for each
    row of seeds/subject_area.csv and word of ops/gold_shape.yaml subject_fact_frequencies, and fact_<subject_area>
    for an event or snapshot subject (the rule of ops/repo_check.py `gold shape`)."""
    import yaml

    words = yaml.safe_load(GOLD_SHAPE.read_text(encoding="utf-8"))["subject_fact_frequencies"].values()
    with SUBJECT_AREAS.open(newline="", encoding="utf-8") as handle:
        subjects = list(csv.DictReader(handle))
    names = [f"fact_{s['subject_area']}_{word}" for s in subjects for word in words]
    names += [f"fact_{s['subject_area']}" for s in subjects if s["kind"] != "statistical"]
    return sorted(names)


def subject_fact_tables(con, namespace: str, database: str = "r2") -> dict[str, str]:
    """table -> key of the subject facts that exist in `namespace` (by gold_block, key series_key|date_key)."""
    wanted = subject_fact_names()
    found = con.execute(
        "select table_name from information_schema.tables where table_catalog = ? and table_schema = ? "
        "and table_name in (select unnest(?)) order by 1",
        [database, namespace, wanted],
    ).fetchall()
    return {name: FACT_KEY for (name,) in found}


def measure_sql(
    relation: str, key: str, blocks: list[str] | None = None, block: str = BLOCK, series: bool = True
) -> tuple[str, list[Any]]:
    """The query of one table's fingerprint: a row per block (column `block`) and one for the whole table (block
    NULL, whole 1). With series=False the distinct series_key are not counted (NULL)."""
    where = f"where {block} in (select unnest(?))" if blocks else ""
    sql = f"""
        with keyed as (
            select {block} as block, series_key, {key} as k, {HASH.format(key=key)} as h
            from {relation}
            {where}
        )
        select
            block,
            grouping(block) as whole,
            count(*) as rows,
            {"count(distinct series_key)" if series else "cast(null as bigint)"} as series,
            count(distinct k) as keys,
            count(*) filter (where k is null) as null_keys,
            bit_xor(h) as xor,
            sum(cast(h as hugeint)) as sum
        from keyed
        group by grouping sets ((block), ())
        order by whole, block
    """
    return sql, [blocks] if blocks else []


def measure(
    con, relation: str, key: str, blocks: list[str] | None = None, block: str = BLOCK, series: bool = True
) -> dict[str, Any]:
    """{"total": {...}, "blocks": {block: {...}}} of one table; each entry holds MEASURES (xor and sum are None when
    every key is NULL, as for an empty table)."""
    sql, params = measure_sql(relation, key, blocks, block, series)
    out: dict[str, Any] = {"total": None, "blocks": {}}
    for block, whole, *values in con.execute(sql, params).fetchall():
        entry = {name: (int(v) if v is not None else None) for name, v in zip(MEASURES, values, strict=True)}
        if whole:
            out["total"] = entry
        else:
            out["blocks"][str(block)] = entry
    return out


def connect():
    """DuckDB with the R2 Data Catalog attached READ_ONLY as `r2` (the Ops credentials; nothing is written)."""
    import duckdb

    from ingestion.common.catalog_budget import enable_http_logging
    from ingestion.common.r2 import req

    con = duckdb.connect(":memory:")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    enable_http_logging(con)  # its catalog requests count (#3695): logged from before the ATTACH
    con.execute("SET preserve_insertion_order = false")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?, READ_ONLY)",
        [req("STORAGE_LAKEHOUSE_CATALOG_NAME"), req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    return con


def source_tables(sources: list[str], observations: bool = False) -> dict[str, str]:
    """`<source>_<table>` -> key of the per-block tables measured for `sources`: `_series`, and `_observations`
    when asked. The table names are those of warehouse/observations.py `table_ids` (D35)."""
    from warehouse import observations as builder

    unknown = sorted(set(sources) - set(builder.SOURCES))
    if unknown:
        raise SystemExit(f"--source: not a per-block source (warehouse/observations.py SOURCES): {unknown}")
    wanted = {"series", "observations"} if observations else {"series"}
    return {
        builder.table_ids(source)[table][1]: key
        for source in sources
        for table, key in SOURCE_TABLES.items()
        if table in wanted
    }


def fingerprint(
    con,
    namespace: str,
    database: str | None = "r2",
    blocks: list[str] | None = None,
    tables: dict[str, str] | None = None,
    block: str = BLOCK,
) -> dict[str, Any]:
    """The fingerprint of every table of `tables` (table -> key; default TABLES, dim_series) in
    `namespace`, by the block column `block`; a table that does not exist is {"missing": true}. A table whose key
    is FACT_KEY and whose block column is not gold_block (a per-block `_observations`) counts no series."""
    import duckdb

    measured: dict[str, Any] = {}
    for table, key in (tables or TABLES).items():
        relation = ".".join(part for part in (database, namespace, table) if part)
        series = block == BLOCK or key != FACT_KEY
        try:
            measured[table] = measure(con, relation, key, blocks, block, series)
        except duckdb.CatalogException:
            measured[table] = {"missing": True}
    return {
        "namespace": namespace,
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "hash": HASH.format(key="<key>"),
        "block_column": block,
        "blocks_selected": sorted(blocks) if blocks else None,
        "tables": measured,
    }


def compare(baseline: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Every difference between two fingerprints, one line each; empty when they agree. When `current` measured only
    some blocks, only those blocks of the baseline are compared and the table totals are not."""
    selected = current.get("blocks_selected")
    if baseline.get("blocks_selected") and baseline["blocks_selected"] != selected:
        return [f"the baseline measured only blocks {baseline['blocks_selected']}; compare against a full baseline"]
    columns = (baseline.get("block_column", BLOCK), current.get("block_column", BLOCK))
    if columns[0] != columns[1]:
        return [f"the baseline is by {columns[0]} and this measurement by {columns[1]}; compare like with like"]
    problems = []
    tables = set(current["tables"])
    if columns[1] == BLOCK:  # dim_series and the subject facts: every table of either side
        tables |= set(baseline["tables"])
    if selected:
        seen = {b for entry in (baseline, current) for t in entry["tables"].values() for b in t.get("blocks") or {}}
        problems += [f"block {block}: in neither measurement" for block in selected if block not in seen]
    for table in sorted(tables):
        if table not in baseline["tables"] and columns[1] != BLOCK:
            problems.append(f"{table}: not in the baseline")
            continue
        before, now = (
            baseline["tables"].get(table) or {"missing": True},
            current["tables"].get(table) or {"missing": True},
        )
        if before.get("missing") or now.get("missing"):
            if before.get("missing") != now.get("missing"):
                state = {True: "missing", None: "present"}
                problems.append(
                    f"{table}: {state[now.get('missing')]} now, {state[before.get('missing')]} in the baseline"
                )
            continue
        old_blocks = before["blocks"]
        if selected:
            old_blocks = {b: v for b, v in old_blocks.items() if b in selected}
        else:
            problems += [
                f"{table} total: {name} {before['total'][name]} -> {now['total'][name]}"
                for name in MEASURES
                if before["total"][name] != now["total"][name]
            ]
        for block in sorted(set(old_blocks) | set(now["blocks"])):
            old, new = old_blocks.get(block), now["blocks"].get(block)
            if old is None or new is None:
                problems.append(f"{table} {block}: only in the {'baseline' if new is None else 'new measurement'}")
                continue
            problems += [
                f"{table} {block}: {name} {old[name]} -> {new[name]}" for name in MEASURES if old[name] != new[name]
            ]
    return problems


def summary(result: dict[str, Any]) -> str:
    """The table totals as a Markdown table for the job summary."""
    lines = [
        f"## Gold keys of `{result['namespace']}`",
        "",
        "| table | blocks | " + " | ".join(MEASURES) + " |",
        "|---|---:|" + "---:|" * len(MEASURES),
    ]
    for table, entry in result["tables"].items():
        if entry.get("missing"):
            lines.append(f"| {table} | missing |" + " |" * len(MEASURES))
            continue
        total = entry["total"]
        lines.append(f"| {table} | {len(entry['blocks'])} | " + " | ".join(str(total[m]) for m in MEASURES) + " |")
    return "\n".join(lines) + "\n"


def load_baseline(spec: str) -> dict[str, Any]:
    """The baseline fingerprint: a JSON file, or ``run:<id>``, the gold-keys.json in the artifact
    ``ops-gold_keys-<id>`` of that Ops run of this repository."""
    if not spec.startswith("run:"):
        return json.loads(Path(spec).read_text(encoding="utf-8"))
    import io
    import urllib.error
    import urllib.request
    import zipfile

    run_id = spec.removeprefix("run:")
    if not run_id.isdigit():
        raise SystemExit(f"--compare run:<id> needs a numeric run id, got {spec!r}")
    api = f"https://api.github.com/repos/{os.environ.get('GITHUB_REPOSITORY', 'zohelo/zohelo-data')}"
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}

    def get(url: str) -> bytes:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as response:
            return response.read()

    name = f"ops-gold_keys-{run_id}"
    artifacts = json.loads(get(f"{api}/actions/runs/{run_id}/artifacts?name={name}"))["artifacts"]
    if not artifacts:
        raise SystemExit(f"run {run_id} has no artifact {name}")
    if artifacts[0].get("expired"):
        raise SystemExit(
            f"run {run_id}: the artifact {name} has expired (gold_keys artifacts are kept 90 days, "
            ".github/workflows/ops.yml); take a new baseline, or pass the baseline JSON as a file"
        )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    # The download answers with a redirect to a signed storage URL, fetched without the GitHub token.
    request = urllib.request.Request(artifacts[0]["archive_download_url"], headers=headers)
    try:
        urllib.request.build_opener(NoRedirect).open(request, timeout=120)
        raise SystemExit(f"run {run_id}: the artifact download did not redirect")
    except urllib.error.HTTPError as redirect:
        if redirect.code not in (301, 302, 303, 307, 308):
            raise
        location = redirect.headers["Location"]
    with urllib.request.urlopen(location, timeout=300) as response:
        data = response.read()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return json.loads(archive.read("gold-keys.json"))


def main(argv: list[str] | None = None) -> int:
    from ingestion.common.report import annotate, step_summary

    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--namespace", default="gold", help="the namespace of the tables measured")
    parser.add_argument("--out", default=None, help="the JSON output (default $OPS_OUTPUT_DIR/gold-keys.json)")
    parser.add_argument(
        "--block", nargs="+", default=None, help="measure only these blocks (gold_block; with --source block_id)"
    )
    parser.add_argument(
        "--source",
        nargs="+",
        default=None,
        help="per-block sources (D35): measure gold.<source>_series (by block_id) instead of dim_series and the facts",
    )
    parser.add_argument(
        "--observations",
        action="store_true",
        help="with --source: also gold.<source>_observations (about 7,000 M rows for Eurostat; use --block there)",
    )
    parser.add_argument(
        "--subject-facts",
        action="store_true",
        help="also every subject fact fact_<subject_area>_<frequency> that exists, by gold_block (P4, #3665)",
    )
    parser.add_argument(
        "--compare",
        default=None,
        help="a baseline JSON file of an earlier run, or run:<id> (the ops-gold_keys-<id> artifact of that Ops run): "
        "exit 1 on any difference",
    )
    args = parser.parse_args(argv)
    if args.observations and not args.source:
        parser.error("--observations needs --source")
    if args.subject_facts and args.source:
        parser.error("--subject-facts measures by gold_block; it does not go with --source")
    tables = source_tables(args.source, args.observations) if args.source else None
    block = SOURCE_BLOCK if args.source else BLOCK
    baseline = load_baseline(args.compare) if args.compare else None

    from ingestion.common import catalog_budget, r2

    con = connect()
    try:
        if args.subject_facts:
            tables = {**TABLES, **subject_fact_tables(con, args.namespace)}
        result = fingerprint(con, args.namespace, blocks=args.block, tables=tables, block=block)
    finally:
        # DuckDB's catalog requests, annotated and recorded by the Ops runner (catalog_budget run, #3695)
        r2.add_catalog_calls(catalog_budget.duckdb_requests(con), duckdb=True)
        con.close()
    out = Path(args.out or Path(os.environ.get("OPS_OUTPUT_DIR", ".")) / "gold-keys.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    totals = {
        table: "missing" if entry.get("missing") else [len(entry["blocks"]), *(entry["total"][m] for m in MEASURES)]
        for table, entry in result["tables"].items()
    }
    annotate("notice", "gold keys", {"namespace": args.namespace, "format": ["blocks", *MEASURES], **totals})
    step_summary(summary(result))
    missing = [table for table, entry in result["tables"].items() if entry.get("missing")]
    if missing:
        annotate("warning", "gold keys: tables not found", {"namespace": args.namespace, "tables": missing})
    if baseline is None:
        return 0

    problems = compare(baseline, result)
    for problem in problems:
        print(problem, flush=True)
    if not problems:
        annotate("notice", "gold keys: no difference", {"baseline": baseline.get("measured_at")})
        step_summary(f"No difference from the baseline of {baseline.get('measured_at')}.\n")
        return 0
    annotate("error", "gold keys: differences", {"count": len(problems), "first": problems[:20]})
    step_summary(
        f"**{len(problems)} differences** from the baseline of {baseline.get('measured_at')}:\n\n"
        + "\n".join(f"- {p}" for p in problems[:300])
        + ("\n- …" if len(problems) > 300 else "")
        + "\n"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
