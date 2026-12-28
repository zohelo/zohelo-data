"""Sources, tables and limits of the program that loads Gold.

Moved here from warehouse/observations.py by FACTS-001.
Holds, unchanged: ASSIGNMENT, TABLES, SLOTS, COMBINATIONS, DBW_YEAR_INSIDE, DBW_FILE_END, dbw_block,
EUROSTAT_PLACED, SOURCES, _area_map, DECLARED_KEYS, declared_entry, _declared, FACT_PARTITION, FACT_PREFIX,
FACT_COLUMNS, FACT_SORT, EMPTY.
"""

from __future__ import annotations

import re
from typing import Any

# A DBW file id is <indicator>_<cross-section>_<presentation>_<periodicity>[_<year>]_pl; 570 yearly files
# are named <indicator>_<cross-section>_<presentation>_<year>_282_pl instead (282 is the period "rok").
DBW_YEAR_INSIDE = re.compile(r"^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$")

DBW_FILE_END = re.compile(r"(_[0-9]{4})?_pl$")

# Subject facts (Gold redesign P4, #3665 choices 3 and 4): gold.fact_<subject_area>_<frequency>, one Iceberg table per
# statistical subject area of seeds/subject_area.csv and frequency word of ops/gold_shape.yaml subject_fact_frequencies,
# shared by every source and feed and partitioned by gold_block (rule:<source>:<block> here; curated:<block model> for
# the curated feed), so each feed replaces only its own blocks. The block's fact rows (gold_observations.sql) are split
# by the subject area of their measure (gold_measures.sql, gold_measure_assignment.sql): a measure with a subject area
# and a frequency word goes to its fact, any other stays in gold.<source>_observations; a row lives in one table.
FACT_PARTITION = "gold_block"

FACT_PREFIX = "rule"  # gold_block = rule:<source>:<block>

FACT_COLUMNS: list[tuple[str, str]] = [
    ("date_key", "DATE"),
    ("value", "DOUBLE"),
    ("unit_key", "VARCHAR"),
    ("observation_status_key", "VARCHAR"),
    ("series_key", "VARCHAR"),
    ("measure_key", "VARCHAR"),
    ("geography_key", "VARCHAR"),
    ("indicator_sk", "BIGINT"),
    ("geography_sk", "BIGINT"),
    ("breakdown_sk", "BIGINT"),
    ("source_sk", "BIGINT"),
    ("unit_sk", "BIGINT"),
    ("source_system", "VARCHAR"),
    ("block_id", "VARCHAR"),
    ("gold_block", "VARCHAR"),
    ("frequency", "VARCHAR"),
    ("period_label", "VARCHAR"),
    ("source_version", "VARCHAR"),
    ("raw_sha256", "VARCHAR"),
]

# Columns that come after FACT_COLUMNS, in a list of their own: a table written before a column is added here gets it
# on its next block, and no block is written again (FACTS-038). FACTS-005 fills loaded_at.
LATER_COLUMNS: list[tuple[str, str]] = [("loaded_at", "DATE")]

FACT_SORT = ("breakdown_sk", "measure_key", "geography_key", "series_key", "date_key")

ASSIGNMENT = "gold_measure_assignment"  # the subject area and additivity of each measure (prepared before measures)

# Columns of the Gold tables, in the order their models select them. A table written before a column was added keeps
# its columns and gets the new ones appended (ensure_table), so `observations` keeps its first twelve columns in place.
TABLES: dict[str, dict[str, Any]] = {
    "observations": {
        "model": "gold_observations",
        # split from the block's fact rows (gold_observations.sql): only the rows no subject fact takes, so a block
        # whose every measure has a subject area holds no file here
        "split": True,
        "may_be_empty": True,
        "relations": ("combinations", "measures", "subject_areas", "fact_frequency"),
        "unique_key": ("series_key", "date_key"),
        "not_null": (
            "series_key",
            "measure_key",
            "geography_key",
            "date_key",
            "frequency",
            "value",
            "breakdown_sk",
            "indicator_sk",
            "geography_sk",
            "source_sk",
            "unit_sk",
            "fact_table",
        ),
        # a rule key ends `@<frequency>` and a curated hand key never does, so the two feeds of one dataset never share
        # a series_key in a subject fact (cross-feed collision rule; tests/dim_measure_hand_key_feed.sql)
        "reject_if": "not ends_with(measure_key, '@' || frequency)",
        "columns": [
            ("series_key", "VARCHAR"),
            ("measure_key", "VARCHAR"),
            ("geography_key", "VARCHAR"),
            ("date_key", "DATE"),
            ("frequency", "VARCHAR"),
            ("value", "DOUBLE"),
            ("observation_status_key", "VARCHAR"),
            ("source_system", "VARCHAR"),
            ("block_id", "VARCHAR"),
            ("period_label", "VARCHAR"),
            ("source_version", "VARCHAR"),
            ("raw_sha256", "VARCHAR"),
            # P4 (#3665): the fact columns the table did not have, appended
            ("unit_key", "VARCHAR"),
            ("indicator_sk", "BIGINT"),
            ("geography_sk", "BIGINT"),
            ("breakdown_sk", "BIGINT"),
            ("source_sk", "BIGINT"),
            ("unit_sk", "BIGINT"),
            ("gold_block", "VARCHAR"),
        ],
    },
    "series": {
        "model": "gold_series",
        "relations": ("combinations",),
        "unique_key": ("series_key",),
        "not_null": ("series_key", "measure_key", "geography_key", "sex_key", "is_total", "breakdown_sk"),
        # breakdown_sk last: a table written before P3 (#3649) keeps its two JSON columns (LEGACY_COLUMNS) until
        # every block is rewritten, and gets breakdown_sk appended, so its columns without them are these
        "columns": [
            ("series_key", "VARCHAR"),
            ("measure_key", "VARCHAR"),
            ("geography_key", "VARCHAR"),
            ("source_system", "VARCHAR"),
            ("block_id", "VARCHAR"),
            ("frequency", "VARCHAR"),
            ("unit_key", "VARCHAR"),
            ("sex_key", "VARCHAR"),
            ("is_total", "BOOLEAN"),
            ("first_date", "DATE"),
            ("last_date", "DATE"),
            ("points", "BIGINT"),
            ("geography_source_code", "VARCHAR"),
            ("source_version", "VARCHAR"),
            ("raw_sha256", "VARCHAR"),
            ("breakdown_sk", "BIGINT"),
        ],
    },
    "measures": {
        "model": "gold_measures",
        "prepare": {"assignment": ASSIGNMENT},  # the subject area and additivity of each measure
        "relations": ("subject_rows", "domains", "additivity_rows", "unit_rows", "units"),
        "unique_key": ("measure_key",),
        "not_null": (
            "measure_key",
            "unit_key",
            "frequency",
            "indicator_sk",
            "source_sk",
            "unit_sk",
            "additivity",
            "additivity_basis",
            "domain_key",
            "subject_area",
        ),
        # two pattern rows of the same, longest length (the rule of the dbt tests *_pattern_ties for curated measures)
        "reject_if": "subject_area = '!tie' or additivity = '!tie'",
        "columns": [
            ("measure_key", "VARCHAR"),
            ("dataset_key", "VARCHAR"),
            ("source_system", "VARCHAR"),
            ("block_id", "VARCHAR"),
            ("block_name", "VARCHAR"),
            ("measure_name", "VARCHAR"),
            ("measure_codes", "VARCHAR"),
            ("unit_key", "VARCHAR"),
            ("unit_name", "VARCHAR"),
            ("frequency", "VARCHAR"),
            ("first_date", "DATE"),
            ("last_date", "DATE"),
            ("series", "BIGINT"),
            ("points", "BIGINT"),
            ("areas", "BIGINT"),
            ("points_geography_unmatched", "BIGINT"),
            ("points_total_series", "BIGINT"),
            ("source_version", "VARCHAR"),
            ("raw_sha256", "VARCHAR"),
            # P4 (#3665 choice 5): the indicator dimension's columns, as gold.dim_indicator; appended
            ("indicator_sk", "BIGINT"),
            ("source_sk", "BIGINT"),
            ("unit_sk", "BIGINT"),
            ("additivity", "VARCHAR"),
            ("additivity_basis", "VARCHAR"),
            ("domain_key", "VARCHAR"),
            ("subject_area", "VARCHAR"),
        ],
    },
}

TABLES["geography"] = {
    "model": "gold_geography",
    "unique_key": ("geography_source_code",),
    "not_null": ("block_id", "geography_key"),
    "reject_if": "geography_keys > 1",  # one source code mapped to two areas
    "columns": [
        ("block_id", "VARCHAR"),
        ("geography_source_code", "VARCHAR"),
        ("geography_key", "VARCHAR"),
        ("geography_keys", "BIGINT"),
        ("points", "BIGINT"),
    ],
}

# The source combination dimension of a block (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on
# subject facts"): one row per distinct breakdown, its slots, and the codes of its slots. They are made from the
# block's combinations (COMBINATIONS, a local file of the block), never from another block: no table unions them
# across datasets.
SLOTS = 8

TABLES["breakdown"] = {
    "model": "gold_breakdown",
    "input": "combinations",
    "unique_key": ("breakdown_sk",),
    "not_null": (
        "breakdown_sk",
        "source_system",
        "dataset_key",
        "block_id",
        "sex_key",
        "sex_sk",
        "age_key",
        "age_sk",
        "is_total",
    ),
    "columns": [
        ("breakdown_sk", "BIGINT"),
        ("source_system", "VARCHAR"),
        ("dataset_key", "VARCHAR"),
        ("block_id", "VARCHAR"),
        *((f"slot_{n}_{part}", "VARCHAR") for n in range(1, SLOTS + 1) for part in ("code", "label")),
        ("sex_key", "VARCHAR"),
        ("sex_sk", "BIGINT"),
        ("age_key", "VARCHAR"),
        ("age_sk", "BIGINT"),
        ("is_total", "BOOLEAN"),
    ],
}

TABLES["breakdown_slot"] = {
    "model": "gold_breakdown_slot",
    "input": "combinations",
    "labels": True,  # reads `breakdown_labels`, the source's names of dimensions and codes
    # a block without breakdown dimensions has no slot and no member: no file (an empty file names no block_id)
    "may_be_empty": True,
    "relations": ("promotion",),  # the maps name the promoted dimensions (combinations keep only codes)
    "unique_key": ("dataset_key", "slot"),
    "not_null": ("dataset_key", "slot", "dimension_id"),
    "reject_if": f"slot > {SLOTS}",
    "columns": [
        ("source_system", "VARCHAR"),
        ("dataset_key", "VARCHAR"),
        ("block_id", "VARCHAR"),
        ("slot", "BIGINT"),
        ("dimension_id", "VARCHAR"),
        ("dimension_label", "VARCHAR"),
        ("promoted_to", "VARCHAR"),
        ("codes", "BIGINT"),
    ],
}

TABLES["breakdown_member"] = {
    "model": "gold_breakdown_member",
    "input": "combinations",
    "labels": True,
    "may_be_empty": True,
    "relations": ("promotion", "qualifier"),
    "unique_key": ("dataset_key", "dimension_id", "code"),
    "not_null": ("member_sk", "dataset_key", "dimension_id", "code", "is_total"),
    "columns": [
        ("member_sk", "BIGINT"),
        ("source_system", "VARCHAR"),
        ("dataset_key", "VARCHAR"),
        ("block_id", "VARCHAR"),
        ("slot", "BIGINT"),
        ("dimension_id", "VARCHAR"),
        ("code", "VARCHAR"),
        ("label", "VARCHAR"),
        ("is_total", "BOOLEAN"),
        ("promoted_to", "VARCHAR"),
        ("conformed_key", "VARCHAR"),
        ("match_type", "VARCHAR"),
    ],
}

# The block's combinations: the input of gold_series.sql, gold_observations.sql and of the three tables above, made
# from the build stage. One row per dataset and breakdown text, so a repeated breakdown_sk is two breakdowns that one
# key cannot tell apart (the key must be as fine as series_key); with a pair without code or dimension id, a dimension
# id twice in one breakdown, more than SLOTS dimensions in a dataset, or a dataset key outside the block, the block is
# rejected.
COMBINATIONS = {
    "model": "gold_breakdown_combinations",
    "unique_key": ("breakdown_sk",),
    "not_null": ("breakdown_sk", "dataset_key", "canonical", "sex_key", "age_key", "is_total"),
    "reject_if": f"bad_pairs > 0 or repeated_dimensions > 0 or slots > {SLOTS} or bad_dataset",
}


def dbw_block(entity: str) -> str:
    """The block of a GUS DBW file: its id without the language and the year, wherever the year stands
    (the same two replacements as warehouse/entity/gold_gus_dbw_build.sql `block_id`)."""
    return DBW_FILE_END.sub("", DBW_YEAR_INSIDE.sub(r"\1\2_pl", entity))


EMPTY = "no row with a value and a period the calendar can place"

# The periods gold_eurostat_build.sql places: the conditions of its `date_key` case (keep the two in step).
EUROSTAT_PLACED = (
    "case freq_code"
    r" when 'A' then regexp_matches(time_period, '^\d{4}$')"
    r" when 'S' then regexp_matches(time_period, '^\d{4}-S[12]$')"
    r" when 'Q' then regexp_matches(time_period, '^\d{4}-Q[1-4]$')"
    r" when 'M' then regexp_matches(time_period, '^\d{4}-(0[1-9]|1[0-2])$')"
    r" when 'W' then regexp_matches(time_period, '^\d{4}-W\d{2}$')"
    " and try_strptime(time_period || '-1', '%G-W%V-%u') is not null"
    " when 'D' then try_cast(time_period as date) is not null"
    " else false end"
)

# Per source: the Silver entity table and how its entities group into blocks, the build stage, and the
# small tables the build stage reads (relation -> (namespace, table, columns, filter); the filter keeps
# the rows of one source: a value of `source_system`, or (column, value); the column is then dropped).
# Optional: `map_model` (a model run once per run over the lookups; its rows replace `geo_map`, so a
# source can map its codes by rule and the build stage and the changed-map check read the same map; `map_views`
# names models created as views for it, view -> model: a shared code list such as gold_iso3166_numeric.sql),
# `local_input` (the block's Silver files, and its files of the `with` tables, are downloaded once and
# every step reads the local copy: one GET per file instead of range requests from each step),
# `not_loaded` (a model that counts the Silver rows the build stage leaves out, by reason, for the run
# summary), `load_order` (lookup, block column, rank column, ranks: the load-order group of a block comes
# from this lookup instead of the geography codes of its Silver files, so nothing is read for it; `groups`
# names the three groups), `breakdown_labels` (a model over the lookups, the `with` files and `combinations` that
# names the block's breakdown dimensions and codes: kind, dimension_id, code, label; default LABELS, none),
# `map_scope: block` (the promotion maps name a dimension `<block>:<dimension>`), `breakdown_dataset` (DATASET_MARK),
# `unplaced` (how to tell, in the source's Silver rows, the value, whether the calendar places the period, and the
# period kind: {"value", "placed", "kind"}, SQL over the Silver columns; a block that builds no row and whose every
# row with a value sits on a period the calendar cannot place is an explained exclusion, EXCLUDED, not a rejection;
# without it such a block is a rejection).
SOURCES: dict[str, dict[str, Any]] = {
    "eurostat": {
        "silver": ("silver", "eurostat_observations"),
        "block_of": str.upper,  # Eurostat spells a dataset id in either case
        "build": "gold_eurostat_build",
        # steps before the build, each kept as a table it reads (table -> model)
        "prepare": {"dimension_sets": "gold_eurostat_dimension_sets", "measure_names": "gold_eurostat_measure_names"},
        "lookups": {
            "geo_map": ("gold_stage", "map_geography", ("source_system", "source_code", "geography_key"), "eurostat"),
            "flows": ("silver", "eurostat_dataflows", ("dataset_id", "name_en"), None),
            "dims": ("silver", "eurostat_dimensions", ("dataset_id", "dimension_id", "codelist_id"), None),
            "codes": ("silver", "eurostat_codes", ("codelist_id", "code", "name_en"), None),
        },
        "keyed_by": ("geo_map",),  # lookups that decide keys: their content is part of the recipe
        "geography_column": "geo_code",  # of the Silver table: decides the load order (O43)
        # lookup, block column, dimension column, the geography dimension: a block the structure gives no
        # geography dimension holds no area, and its Silver files are not read for the load order
        "geography_dimension": ("dims", "dataset_id", "dimension_id", "geo"),
        "polish_code": "PL",  # an unmatched code that starts with it and is longer is a Polish region
        "breakdown_labels": "gold_eurostat_breakdown_labels",  # names of the breakdown codes (P3, #3649)
        # the periods gold_eurostat_build.sql places (its `date_key`); any other (NAP `9999`) is not loaded (decision 6)
        "unplaced": {"value": "value", "placed": EUROSTAT_PLACED, "kind": "freq_code"},
    },
    "gus_bdl": {
        "silver": ("silver", "bdl_observations"),
        "block_of": str,  # a subgroup id (P####)
        "build": "gold_gus_bdl_build",
        # steps before the build, in this order
        "prepare": {
            "signs": "gold_gus_bdl_signs",
            "labels": "gold_gus_bdl_labels",
            "units": "gold_gus_bdl_units",
            "cells": "gold_gus_bdl_cells",
        },
        "lookups": {
            "geo_map": ("gold_stage", "map_geography", ("source_system", "source_code", "geography_key"), "gus_bdl"),
            "bdl_units": ("silver", "bdl_units", ("unit_id", "name", "level"), None),
            "names": ("gold", "coverage", ("source", "block_id", "block_name"), ("source", "gus_bdl")),
            "levels": ("silver", "bdl_variables", ("subgroup_id", "level"), None),
        },
        "keyed_by": ("geo_map",),
        "map_model": "gold_gus_bdl_map",  # unit ids by the TERYT code they carry
        "local_input": True,
        "not_loaded": "gold_gus_bdl_not_loaded",
        # O43: Poland and voivodeships first, then powiats, then gminas. A subgroup is built whole, so the
        # order is by the lowest territorial level its variables have (BDL levels 0–7: to 4 Poland,
        # macroregions, voivodeships, regions and subregions; 5 powiat; 6 gmina; 7 statistical locality).
        "load_order": ("levels", "subgroup_id", "level", ((4, 0), (5, 1), (7, 2))),
        "groups": ("to voivodeships and subregions", "to powiats", "to gminas and below, or level unknown"),
        # label positions have no dimension id: a promotion map row names `<subgroup>:n<k>` (P3, #3649)
        "map_scope": "block",
    },
    # GUS DBW: a block is indicator × cross-section × presentation × periodicity; its Silver files are one
    # per year (or one file), and each has its own dictionary file in Bronze (the labels of its ids).
    "gus_dbw": {
        "silver": ("silver", "dbw_observations"),
        "block_of": dbw_block,
        "build": "gold_gus_dbw_build",
        "prepare": {
            "labels": "gold_gus_dbw_labels",
            "periods": "gold_gus_dbw_periods",
            "areas": "gold_gus_dbw_areas",
            "shape": "gold_gus_dbw_shape",
            "twins": "gold_gus_dbw_twins",
        },
        "lookups": {
            "geo_map": ("gold_stage", "map_geography", ("source_system", "source_code", "geography_key"), "gus_dbw"),
        },
        "keyed_by": ("geo_map",),
        # the files of the block's entities in another table, read with the block (relation -> table)
        "with": {"dictionary": ("bronze", "dbw_dictionary_items")},
        # an area's source code is `<NAME> #<position id>`; the map is keyed by the name, and by the whole code for
        # a unit whose name is not one unit (seed dbw_area, D46), which is looked up first
        "map_code": lambda code: code.rsplit(" #", 1)[0],
        # several steps read the Silver and dictionary files: each is downloaded once, then read locally
        "local_input": True,
        "not_loaded": "gold_gus_dbw_not_loaded",
        "breakdown_labels": "gold_gus_dbw_breakdown_labels",  # names of dimensions and positions (P3, #3649)
    },
}


def _area_map(source: str) -> dict[str, tuple]:
    """The lookup of a source's rows of gold_stage.map_geography (source_code -> geography_key)."""
    return {"geo_map": ("gold_stage", "map_geography", ("source_system", "source_code", "geography_key"), source)}


# Sources whose Silver is dbt tables, not per-entity files (docs/gold-coverage.md, decision 2), declare their entry
# in their own ingestion/sources/<source>.yaml (`gold_observations:`, docs/source-registration.md), so a new source
# adds no line here. `tables` replaces `silver`, `block_of` and `build`. Each Silver table is one block (block id ->
# (table, build stage)): its files are the table's current data files, read from the table's file list, so the block
# is rebuilt when dbt rebuilt the table. A source's first table has the build stage gold_<source>_build.sql (run.py
# and ops/repo_check.py know the source by it); a further table of another shape has gold_<source>_build_<x>.sql.
# No `geography_column`: with a handful of blocks the load order needs no read.
DECLARED_KEYS = {"tables", "geo_map", "lookups", "map_model", "map_views", "breakdown_dataset"}


def declared_entry(source: str, spec: dict[str, Any]) -> dict[str, Any]:
    """The builder's entry of a source from its `gold_observations:` declaration:
    ``tables`` (Silver table = block id -> build stage), ``geo_map`` (true: the source's rows of
    gold_stage.map_geography decide the areas, as lookup ``geo_map``), ``lookups`` (name -> [namespace, table,
    [columns]]), ``map_model`` / ``map_views`` as above, and ``breakdown_dataset`` (a dataset of the combination
    dimension finer than the block, DATASET_MARK)."""
    unknown = set(spec) - DECLARED_KEYS
    if unknown or not spec.get("tables"):
        raise ValueError(f"{source}: gold_observations needs `tables` and takes only {sorted(DECLARED_KEYS)}")
    entry: dict[str, Any] = {
        "tables": {table: (("silver", table), str(stage)) for table, stage in spec["tables"].items()},
        "lookups": {
            **(_area_map(source) if spec.get("geo_map") else {}),
            **{
                name: (str(ns), str(table), tuple(columns), None)
                for name, (ns, table, columns) in (spec.get("lookups") or {}).items()
            },
        },
        "keyed_by": ("geo_map",) if spec.get("geo_map") else (),
    }
    if spec.get("map_model"):
        entry["map_model"] = str(spec["map_model"])
    if spec.get("map_views"):
        entry["map_views"] = dict(spec["map_views"])
    if spec.get("breakdown_dataset"):
        entry["breakdown_dataset"] = " ".join(str(spec["breakdown_dataset"]).split())
    return entry


def _declared() -> dict[str, dict[str, Any]]:
    """The entries the sources declare in their YAML files; a source both here and in its YAML is an error."""
    from warehouse import declared

    found = {
        source: declared_entry(source, config["gold_observations"])
        for source, config in declared.sources().items()
        if config.get("gold_observations")
    }
    twice = sorted(set(found) & set(SOURCES))
    if twice:
        raise ValueError(f"gold_observations declared in warehouse/observations.py and in the source YAML: {twice}")
    return found


SOURCES.update(_declared())
