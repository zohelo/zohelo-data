{# Snapshot history of an entity-snapshot Gold block whose Silver is latest-only (#2797; GLEIF and the MF white
   list). The block model stays a full-rebuild table: its final select is this macro, which returns the current
   snapshot's rows (the CTE `current`) plus the rows its own previous table holds (`this`, read while dbt-duckdb
   builds the new table beside it, before the swap) that match `keep` and are dated before the current snapshot.
   So each build adds the kept series of the newest snapshot and a rebuild after a code change does not lose the
   dates before it (an incremental model would: its full refresh rebuilds from Silver, which has one date).
   - `keep`: a predicate on the block's columns choosing the series whose history is kept (e.g. country totals);
     the other series hold the newest date only.
   - A snapshot date already held is replaced by the current one (a second build of the same day).
   - A current snapshot with no rows (Silver empty) keeps every held date, so an empty load never wipes the
     history.
   - The held rows are read by position (`union all`, the table's columns): a change of the block's columns fails
     the build until the change carries the old rows over, instead of filling them silently.
   - The history lives only in this table: dropping it (or a build into another namespace) starts from the
     current snapshot again. Silver and Bronze keep the newest file only, and the Archive keeps a few days.
   - Gold redesign P2 (#3633): the block models moved from the namespace gold to gold_stage by a rebuild. When the
     table does not exist in gold_stage yet, the held rows are read from the same table in gold (the copy before
     the move), so the first build in gold_stage keeps the history; once the old copy is dropped this reads
     nothing. Remove the fallback with the next deliberate full rebuild after the drop.
   At parse time and when neither table exists (first build, a Dev scratch namespace) only the current rows are
   selected. sqlfluff lints with plain Jinja, where `context` is not defined: current rows only. #}
{% macro poc_snapshot_history(current, keep) %}
    select * from {{ current }}
    {%- if context is defined and execute %}
        {%- set held = load_relation(this) %}
        {%- if held is none and this.schema == var('gold_stage_schema', 'gold_stage') %}
            {%- set held = load_relation(api.Relation.create(
                database=this.database, schema=var('gold_schema', 'gold'), identifier=this.identifier)) %}
        {%- endif %}
        {%- if held is not none %}
    union all
    select held.*
    from {{ held }} as held
    where
        ({{ keep }})
        and held.date_key < coalesce((select min(c.date_key) from {{ current }} as c), date '9999-12-31')
        {%- endif %}
    {%- endif %}
{% endmacro %}
