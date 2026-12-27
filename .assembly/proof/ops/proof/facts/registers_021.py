"""Scenario check of FACTS-021: events (supervision, elections, releases) get their final names.

Written by the architect before the change; ops/proof/renamed.py says how it is proven. The files keep their names. In
each .sql file only the line with `config` changes: `alias` becomes the new name, and `meta` says what the table is:

    meta={"table_type": "fact", "fact_type": "transaction", "grain": ["unid"]}   (the grain of each stands below)

Everything else of the line, the columns and the rows stay. A comment in these files that names a table by its old name
gets the new one.
"""

from __future__ import annotations

from ops.proof.renamed import Renamed, prove

PROVES = [
    "warehouse/models/gold/uokik_decision.sql",
    "warehouse/models/gold/knf_warning.sql",
    "warehouse/models/gold/pkw_elections.sql",
    "warehouse/models/gold/sdds_release.sql",
]
RENAMED = [
    Renamed(
        "uokik_decision",
        "fact_supervision_decision",
        (
            "unid, decision_number, department_code, date_key, decision_year, categories, category_count, "
            "is_concentration, link, source_system, source_version, raw_sha256"
        ),
        {"table_type": "fact", "fact_type": "transaction", "grain": ["unid"]},
    ),
    Renamed(
        "knf_warning",
        "fact_supervision_warning",
        (
            "section_key, lp, section_title, identifier_kind, krs_numbers, krs_count, prosecutor_office, "
            "prosecutor_level, final_ruling_mentioned, date_key, source_system, source_version, raw_sha256"
        ),
        {"table_type": "fact", "fact_type": "transaction", "grain": ["section_key", "lp"]},
    ),
    Renamed(
        "pkw_elections",
        "fact_election_result",
        (
            "election_key, election_type, election_round, election_date, name_pl, name_en, files, "
            "lists_or_candidates, source_version"
        ),
        {"table_type": "fact", "fact_type": "transaction", "grain": ["election_key", "election_round"]},
    ),
    Renamed(
        "sdds_release",
        "fact_data_release",
        (
            "release_key, release_date, publisher, sector, category, reference_period, period_frequency, "
            "period_start, period_end, column_month, last_update, check_status, calendar_year, copy_date, "
            "source_system, source_version, raw_sha256"
        ),
        {"table_type": "fact", "fact_type": "transaction", "grain": ["release_key"]},
    ),
]
# the clean tables the models read: the columns they use, and the values that matter to them
READS = {
    "uokik_decisions": (
        (
            "unid, decision_number, department_code, decision_date date, decision_year long, category, "
            "is_concentration flag, link, ingested_at time"
        ),
        {},
    ),
    "knf_warnings_entries": (
        (
            "snapshot_date date, section_key, section_title, lp int, identifier_kind, krs_numbers, krs_count long, "
            "prosecutor_office, prosecutor_level, final_ruling_mentioned flag, ingested_at time"
        ),
        {"ingested_at": "2026-01-01T06:00:00"},
    ),
    "pkw_results": (
        ("election_key, election_type, election_round int, election_date date, measure_code, breakdown_code, entity"),
        {"election_type": ["sejm", "pe", "prezydent"]},
    ),
    "sdds_calendar_releases": (
        (
            "calendar_year int, sector, category, publisher, last_update date, column_month date, release_date date, "
            "reference_period, period_frequency, period_start date, period_end date, check_status, ingested_at time"
        ),
        {"publisher": "nbp", "calendar_year": 2026},
    ),
}
RESULTS = [
    "fact_supervision_decision, same rows",
    "fact_supervision_warning, same rows",
    "fact_election_result, same rows",
    "fact_data_release, same rows",
    "0 readers",
    "listed, 0 deleted",
]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-021", RENAMED, READS, RESULTS))
