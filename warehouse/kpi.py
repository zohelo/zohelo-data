"""KPI rows exported from the Gold facts and dimensions (Gold redesign P1, #3609, O55).

The input of ``gold.publish`` since the ``gold.metrics_<kpi>`` tables were deleted (D51): the same rows and columns
that the macro ``poc_concept_metrics()`` (deleted in P2 of the Gold redesign) wrote into them, built in memory from the
subject facts, ``dim_series``, ``dim_breakdown`` with ``dim_breakdown_slot``, ``dim_measure``, ``dim_geography``,
``dim_calendar`` and ``gold.bridge_kpi_measure``. Nothing is stored back in Gold. The value is normalised to the
KPI's unit only here, by the one text of ``poc_rescale`` (D33); the facts keep values as published.

The facts read (Gold redesign P4 PR 6, #3665 choice 9): the subject facts ``gold.fact_<subject_area>_<frequency>`` of
the subject areas ``gold.dim_indicator`` gives the wanted measures, their ``curated:`` blocks only (the curated feed,
warehouse/facts.py, holds the hand-key measures the KPIs name; the rule feed's blocks are other measures). Those are
the rows the five frequency facts held (P4 PR 5 trial; those facts were retired in P4 PR 7), so the output is
unchanged. Only the facts of the measures' frequencies (``dim_indicator.frequencies``) are read. A wanted measure whose
subject area is not statistical has no fact and no rows; it is listed (``unassigned``), and gold.publish names it in a
warning.

A KPI is exported only when it is defined in the semantic layer (``defined()``: it has a file under
semantic_models/kpi/).

Two guards keep a concurrent build from going unnoticed (a build swaps ``dim_series`` and the curated feed then
replaces blocks in the facts, where one metrics table was one consistent snapshot): the snapshot ids of the dbt tables
read are taken before and after the scans, and a fact row whose series has no ``dim_series`` row (an orphan) is never
dropped by the join. Either one means read again after the next wait, and when the waits are used up the inputs are
lost (``gold.publish`` then defers, as for a missing table). Each subject fact is read at the snapshot it had when its
read began (the per-block writers commit other blocks into the same tables at any time, which the KPI rows never hold).

The column ``breakdown_json`` of the rows is assembled here (Gold redesign P3 PR 3, #3659): Gold holds no breakdown
JSON since P3, a series has the key of its source combination (``dim_series.breakdown_sk``), and the combination's
codes stand in its slots (``dim_breakdown``), each slot naming its dimension (``dim_breakdown_slot``) for the
combination's dataset (``dataset_key``: the block, or the part of it the source declares, un_sdg's measure, #3649).
The text is one JSON object of those pairs in slot order (``{}`` without any), the same keys and codes the build
stage's text held, which is all that publish.py and publish_v2.py read from it (they parse it); for a declared part
the key order is that part's slot order, not the block's.
"""

from __future__ import annotations

from pathlib import Path
import re
import time
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.compute as pc

from warehouse.build_parts import table_group
from warehouse.kpi_rules.shared import BUILD_WAIT_SECONDS, read_tables

PROJECT = Path(__file__).resolve().parent
FEED = "curated:"  # gold_block prefix of the curated feed's blocks in the subject facts (warehouse/facts.py)
FACT_MODELS = Path(__file__).resolve().parent / "models" / "gold" / "facts"
BRIDGE = "bridge_kpi_measure"
INDICATOR = "dim_indicator"  # the subject area of each curated measure
DIMS = ("dim_series", "dim_breakdown", "dim_breakdown_slot", "dim_measure", "dim_geography", "dim_calendar")
SLOTS = 8  # the slot columns of gold.dim_breakdown (slot_1_code … slot_8_code)
TABLES = (BRIDGE, INDICATOR, *DIMS)  # the dbt tables read, compared by snapshot id before and after the reads
FACT_FIELDS = (
    "series_key",
    "measure_key",
    "geography_key",
    "date_key",
    "frequency",
    "value",
    "observation_status_key",
    "source_system",
)
# The columns of the old metrics tables, in their order (the deleted macro poc_concept_metrics()).
COLUMNS = (
    "concept_key",
    "source_system",
    "measure_key",
    "measure_name",
    "definition",
    "series_key",
    "breakdown_json",
    "geography_key",
    "geography_name",
    "geography_level",
    "country_key",
    "wojewodztwo_key",
    "date_key",
    "year",
    "month_label",
    "frequency",
    "value",
    "unit",
    "value_published",
    "unit_published",
    "observation_status_key",
)


def defined() -> set[str]:
    """The KPIs defined in the semantic layer: the stems of semantic_models/kpi/*.yml."""
    from warehouse import semantic

    return semantic.defined()


def rescale_sql(value: str, ratio: str) -> str:
    """The poc_rescale macro of warehouse/macros/poc_metrics.sql rendered for these expressions: the one text of
    the KPI rescale, shared with the dbt models and tests."""
    import jinja2

    text = (PROJECT / "macros" / "poc_metrics.sql").read_text(encoding="utf-8")
    match = re.search(r"\{% macro poc_rescale\(value, ratio\) %\}.*?\{% endmacro %\}", text, re.S)
    if not match:
        raise ValueError("poc_rescale not found in warehouse/macros/poc_metrics.sql")
    return str(jinja2.Environment().from_string(match.group(0)).module.poc_rescale(value, ratio)).strip()


FACT_SCHEMA = pa.schema(
    [
        ("series_key", pa.string()),
        ("measure_key", pa.string()),
        ("geography_key", pa.string()),
        ("date_key", pa.date32()),
        ("frequency", pa.string()),
        ("value", pa.float64()),
        ("observation_status_key", pa.string()),
        ("source_system", pa.string()),
    ]
)  # FACT_FIELDS of a subject fact (warehouse/observations.py FACT_COLUMNS), for a read without any fact


def measure_keys(bridge: pa.Table, concepts: set[str]) -> list[str]:
    """The measures of the wanted KPIs, from the bridge."""
    rows = bridge.select(["kpi_key", "measure_key"]).to_pylist()
    return sorted({r["measure_key"] for r in rows if r["kpi_key"] in concepts})


def subject_areas(indicator: pa.Table, keys: list[str]) -> dict[str, tuple[str, list[str] | None]]:
    """measure_key → (subject area, frequency codes) of each wanted measure, from gold.dim_indicator (subject_area,
    frequencies '|A|Q|'); ('_U', None) when it has no row, None codes when its frequencies are unknown."""
    found = {
        r["measure_key"]: (r["subject_area"] or "_U", [c for c in (r["frequencies"] or "").split("|") if c] or None)
        for r in indicator.select(["measure_key", "subject_area", "frequencies"]).to_pylist()
    }
    return {key: found.get(key, ("_U", None)) for key in keys}


def fact_names(wanted: list[tuple[str, list[str] | None]], listed: set[str]) -> list[str]:
    """The subject facts that hold the wanted (subject area, frequency codes) pairs and exist (``listed``: the
    namespace's table names): the fact of each code, every frequency's fact where the codes are unknown; pure."""
    from warehouse import observations

    words = observations.fact_frequencies()
    names = {
        f"fact_{subject}_{words[code]}"
        for subject, codes in wanted
        for code in (codes if codes is not None else words)
        if code in words
    }
    return sorted(names & listed)


def absent_facts(wanted: list[tuple[str, list[str] | None]], listed: set[str]) -> list[str]:
    """The subject facts of the wanted measures' known frequencies (statistical subject areas only) that the namespace
    does not hold: their rows are not read. Not waited for (a per-block writer creates a fact with its first block,
    and dim_indicator.frequencies counts the rule feed's frequencies too), but reported; pure."""
    from warehouse import observations

    words = observations.fact_frequencies()
    statistical = set(observations.statistical_subjects())
    names = {
        f"fact_{subject}_{words[code]}"
        for subject, codes in wanted
        if subject in statistical and codes is not None
        for code in codes
        if code in words
    }
    return sorted(names - listed)


def unmodelled_facts(listed: set[str]) -> list[str]:
    """Subject facts in the namespace without a dbt model under models/gold/facts/ (no tests, no semantic model, no
    KPI metric at that frequency; `python -m warehouse.semantic --fact <name>` adds one); pure apart from the file
    listing."""
    from warehouse import observations

    models = {path.stem for path in FACT_MODELS.glob("fact_*.sql")}
    return sorted((set(observations.fact_names()) & listed) - models)


def home(name: str, namespace: str) -> tuple[str, str]:
    """The (namespace, table) that a table is read from: a subject fact from the namespace, any other table from
    the group its program gives it (table_group.group)."""
    return (namespace, name) if name.startswith("fact_") else (table_group.group(name), name)


def input_scans(namespace: str, keys: list[str], facts: dict[str, int | None]) -> dict[tuple[str, str], dict[str, Any]]:
    """(namespace, table) → pyiceberg scan arguments of the facts and dimensions rows() reads, given the measures and
    the subject facts to read (name → the snapshot id to read it at; None: the current one)."""
    from pyiceberg.expressions import And, In, StartsWith

    scans: dict[tuple[str, str], dict[str, Any]] = {
        (namespace, fact): {
            "row_filter": And(In("measure_key", keys), StartsWith("gold_block", FEED)),
            "selected_fields": FACT_FIELDS,
            **({"snapshot_id": snapshot} if snapshot is not None else {}),
        }
        for fact, snapshot in facts.items()
    }
    scans[home("dim_series", namespace)] = {
        "row_filter": In("measure_key", keys),
        "selected_fields": ("series_key", "breakdown_sk", "is_total"),
    }
    scans[home("dim_breakdown", namespace)] = {
        "selected_fields": ("breakdown_sk", "dataset_key", *(f"slot_{n}_code" for n in range(1, SLOTS + 1))),
    }
    scans[home("dim_breakdown_slot", namespace)] = {"selected_fields": ("dataset_key", "slot", "dimension_id")}
    scans[home("dim_measure", namespace)] = {
        "row_filter": In("measure_key", keys),
        "selected_fields": ("measure_key", "measure_name", "unit_key"),
    }
    scans[home("dim_geography", namespace)] = {
        "selected_fields": ("geography_key", "name", "level_name", "country_key", "wojewodztwo_key"),
    }
    scans[home("dim_calendar", namespace)] = {"selected_fields": ("date_key", "year", "month_label")}
    return scans


def snapshots(cat, namespace: str, names=TABLES) -> dict[str, int | None]:
    """The current snapshot id of each table (None when it is missing or has none)."""
    from pyiceberg.exceptions import NoSuchTableError

    ids: dict[str, int | None] = {}
    for name in names:
        try:
            ids[name] = cat.load_table(home(name, namespace)).metadata.current_snapshot_id
        except NoSuchTableError:
            ids[name] = None
    return ids


# The breakdown text of a combination with pairs: its slots' (dimension id, code) as one JSON object in slot order
# (the dataset's own dimension order, the order the build stage wrote them). A combination without pairs has no row
# here and its text is '{}'.
BREAKDOWN_TEXT = f"""
    select
        breakdown_sk,
        cast(to_json(map(list(dimension_id order by slot), list(code order by slot))) as varchar) as breakdown_json
    from (
        select
            b.breakdown_sk,
            s.slot,
            s.dimension_id,
            [{", ".join(f"b.slot_{n}_code" for n in range(1, SLOTS + 1))}][s.slot] as code
        from dim_breakdown as b
        inner join dim_breakdown_slot as s on b.dataset_key = s.dataset_key
    )
    where code is not null
    group by breakdown_sk
"""


def connect(inputs: dict[str, pa.Table]) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection with the inputs registered: facts (the subject facts read, in one), bridge and the
    dimensions, and the view ``breakdown_text`` (breakdown_sk → breakdown_json, BREAKDOWN_TEXT)."""
    con = duckdb.connect()
    facts = [inputs[name].select(list(FACT_FIELDS)) for name in sorted(inputs) if name.startswith("fact_")]
    con.register("facts", pa.concat_tables(facts, promote_options="permissive") if facts else FACT_SCHEMA.empty_table())
    con.register("bridge", inputs[BRIDGE])
    for name in DIMS:
        con.register(name, inputs[name])
    con.execute(f"create temp view breakdown_text as {BREAKDOWN_TEXT}")
    return con


def orphans(inputs: dict[str, pa.Table]) -> int:
    """Fact rows of a wanted measure whose series has no dim_series row, plus series of a wanted measure whose
    combination has no dim_breakdown row, plus slot codes of the wanted series' combinations without their
    dim_breakdown_slot row (published as a missing pair): a build swapped one table and not the other while they
    were read."""
    con = connect(inputs)
    # con.execute() returns the connection itself: fetch each count before the next query
    facts = con.execute("select count(*) from facts as f anti join dim_series as s using (series_key)").fetchone()[0]
    series = con.execute(
        "select count(*) from dim_series as s anti join dim_breakdown as b using (breakdown_sk)"
    ).fetchone()[0]
    codes = ", ".join(f"b.slot_{n}_code" for n in range(1, SLOTS + 1))
    slots = con.execute(
        f"""
        select count(*) from (
            select b.dataset_key, unnest(range(1, {SLOTS + 1})) as slot, unnest([{codes}]) as code
            from dim_breakdown as b
            semi join dim_series as s using (breakdown_sk)
        ) as c
        anti join dim_breakdown_slot as s on c.dataset_key = s.dataset_key and c.slot = s.slot
        where c.code is not null
        """
    ).fetchone()[0]
    return facts + series + slots


def read(cat, namespace: str, concepts: set[str], waits=None) -> dict[str, Any]:
    """The inputs of rows() for the wanted KPIs, read through publish.read_tables.

    Returns ``inputs`` (table name → Arrow; None when lost), ``lost`` (the tables still missing after the waits, or
    the reason the reads never agreed), ``orphans`` and ``snapshots`` (the ids the dbt tables were read at),
    ``facts`` (the number of subject facts read), ``unassigned`` (the wanted measures whose subject area has no fact),
    ``absent_facts`` and ``unmodelled_facts`` (see those functions) and
    ``attempts``. Every table feeds live files, so every one is waited for, except a subject fact that does not exist
    (``absent_facts``: its rows are left out and gold.publish warns)."""
    waits = BUILD_WAIT_SECONDS if waits is None else waits
    bridge_key, indicator_key = home(BRIDGE, namespace), home(INDICATOR, namespace)
    first = [bridge_key, indicator_key]
    first_scans = {indicator_key: {"selected_fields": ("measure_key", "subject_area", "frequencies")}}
    reason: list[str] = []
    found = 0
    for attempt, wait in enumerate((None, *waits), start=1):
        if wait is not None:
            time.sleep(wait)
        before = snapshots(cat, namespace)
        tables, missing, _ = read_tables(cat, first, set(first), waits=waits, scans=first_scans, never_empty=set(first))
        if missing:
            return {"inputs": None, "lost": sorted(".".join(k) for k in missing), "orphans": 0, "attempts": attempt}
        keys = measure_keys(tables[bridge_key], concepts)
        subjects = subject_areas(tables[indicator_key], keys)
        listed = {name for _ns, name in cat.list_tables(namespace)}
        facts = fact_names(list(subjects.values()), listed)
        scans = input_scans(namespace, keys, snapshots(cat, namespace, facts))
        read_in, missing, _ = read_tables(cat, list(scans), set(scans), waits=waits, scans=scans)
        if missing:
            return {"inputs": None, "lost": sorted(".".join(k) for k in missing), "orphans": 0, "attempts": attempt}
        inputs = {BRIDGE: tables[bridge_key], INDICATOR: tables[indicator_key]}
        inputs |= {name: t for (_ns, name), t in read_in.items()}
        after = snapshots(cat, namespace)
        found = orphans(inputs)
        if before == after and not found:
            held = {subject for subject, codes in subjects.values() if fact_names([(subject, codes)], set(facts))}
            return {
                "inputs": inputs,
                "lost": [],
                "orphans": 0,
                "snapshots": after,
                "facts": len(facts),
                "unassigned": sorted(key for key, (subject, _codes) in subjects.items() if subject not in held),
                "absent_facts": absent_facts(list(subjects.values()), listed),
                "unmodelled_facts": unmodelled_facts(listed),
                "attempts": attempt,
            }
        reason = [n for n in TABLES if before[n] != after[n]]
    lost = [f"{home(n, namespace)[0]}.{n} changed during the read" for n in reason]
    lost = lost or [f"{found} rows without a dimension row"]
    return {"inputs": None, "lost": lost, "orphans": found, "attempts": len(waits) + 1}


def rows(inputs: dict[str, pa.Table], concepts: set[str]) -> dict[str, pa.Table]:
    """One table per wanted KPI, with the rows and columns of its old gold.metrics_<kpi> table: total series,
    unmatched areas (`_X`) left out, the value normalised to the KPI's unit (D33). A KPI with no rows gives an
    empty table, as an empty metrics table did. Pure."""
    con = connect(inputs)
    con.register("wanted", pa.table({"kpi_key": pa.array(sorted(concepts), pa.string())}))
    rescale = rescale_sql("f.value", "b.ratio")
    table = con.sql(
        f"""
        select
            b.kpi_key as concept_key,
            f.source_system,
            f.measure_key,
            m.measure_name,
            b.definition,
            f.series_key,
            coalesce(t.breakdown_json, '{{}}') as breakdown_json,
            f.geography_key,
            g.name as geography_name,
            g.level_name as geography_level,
            g.country_key,
            g.wojewodztwo_key,
            f.date_key,
            c.year,
            c.month_label,
            f.frequency,
            case when b.ratio is null or b.ratio = 1 then f.value else {rescale} end as value,
            case when b.ratio is null then m.unit_key else b.target_unit_key end as unit,
            f.value as value_published,
            m.unit_key as unit_published,
            f.observation_status_key
        from facts as f
        inner join bridge as b on f.measure_key = b.measure_key
        inner join wanted as w on b.kpi_key = w.kpi_key
        inner join dim_series as s on f.series_key = s.series_key
        left join breakdown_text as t on s.breakdown_sk = t.breakdown_sk
        inner join dim_measure as m on f.measure_key = m.measure_key
        left join dim_geography as g on f.geography_key = g.geography_key
        left join dim_calendar as c on f.date_key = c.date_key
        where s.is_total and f.geography_key <> '_X'
        order by concept_key, f.series_key, f.date_key, f.frequency
        """
    ).to_arrow_table()
    keys = table.column("concept_key")
    return {concept: table.filter(pc.equal(keys, concept)) for concept in sorted(concepts)}
