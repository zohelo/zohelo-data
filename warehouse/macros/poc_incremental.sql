{# Incremental models. Per-block Gold (#3204 PR B, decision D39): poc_dim_series and poc_dim_breakdown, _slot, _member
   (the five frequency facts until P4 PR 7, #3665); per-unit Silver
   (decision D44, strategy silver_units at the end of this file): silver.ilostat_observations.
   Per-block Gold models: each row carries its block model in `gold_block` (poc_observations). In the changed-only build warehouse/changed.py lists the
   blocks to replace (`changed_blocks`) and warehouse/build.py passes them as a dbt var; the model reads only those
   blocks (poc_observations(is_incremental())) and this strategy replaces them in its table. #}

{# The `full_refresh` config of an incremental model (per-block Gold, or per-unit Silver, D44): true when the plan
   lists the model under `full_refresh` (code changed, no build properties, table missing, too many position deletes, file growth) or
   when the build is not the changed-only plan (no var `changed_blocks`: an explicit filter or "fqn:*" rebuilds it
   in full, as a table was); else none, so dbt's own --full-refresh flag still applies. #}
{% macro poc_block_full_refresh(model_name) %}
    {%- if model_name in var('full_refresh_models', []) or var('changed_blocks', none) is none -%}
        {{- return(true) -}}
    {%- endif -%}
    {{- return(none) -}}
{% endmacro %}

{# incremental_strategy='gold_blocks': delete the rows of the changed blocks and of every block that is no longer
   registered (poc_block_models), then insert the new rows (the temp relation holds the changed blocks only).
   One explicit transaction: the profile disables dbt's transactions (Iceberg tables cannot be renamed inside the
   transaction that created them), and without one the delete and the insert are two catalog commits, the first
   leaving the blocks empty (Dev trial 45750296222). adapter.ensure_transaction() opens a transaction dbt tracks:
   the materialization's adapter.commit() commits both statements as one Iceberg commit, and a failure rolls back. #}
{% macro get_incremental_gold_blocks_sql(arg_dict) %}
    {%- set target = arg_dict['target_relation'] -%}
    {%- set columns = arg_dict['dest_columns'] | map(attribute='quoted') | join(', ') -%}
    {%- set changed = var('changed_blocks', []) -%}
    {%- set registered = [] -%}
    {%- for entry in poc_block_models().split() -%}{%- do registered.append(entry.split(':')[0]) -%}{%- endfor -%}
    {%- do adapter.ensure_transaction() -%}
    delete from {{ target }}
    where
        gold_block not in ({{ poc_quoted(registered) }})
        {%- if changed %}
        or gold_block in ({{ poc_quoted(changed) }})
        {%- endif %};
    insert into {{ target }} ({{ columns }})
    select {{ columns }} from {{ arg_dict['temp_relation'] }}
{% endmacro %}

{# 'a', 'b' from a list of names. #}
{% macro poc_quoted(names) %}
    {%- for name in names -%}'{{ name | replace("'", "''") }}'{{ ', ' if not loop.last }}{%- endfor -%}
{% endmacro %}

{# incremental_strategy='silver_units' (decision D44, #2832): a Silver model whose rows each come from one unit (the
   config `unique_key`, one column, e.g. the Bronze entity) and that, in an incremental run, selects every row of
   the units it rebuilds (only those). Deletes the target's rows of the units in the temp relation, then inserts
   the temp relation: the units read are replaced whole and the others are left as they are. One explicit
   transaction, one Iceberg commit, as gold_blocks above. A unit that left Bronze altogether is not seen by an
   incremental run; the full refresh (every build that is not the changed-only plan) removes it. #}
{% macro get_incremental_silver_units_sql(arg_dict) %}
    {%- set target = arg_dict['target_relation'] -%}
    {%- set unit = arg_dict['unique_key'] -%}
    {%- if unit is none or unit is not string -%}
        {{ exceptions.raise_compiler_error("silver_units needs unique_key: one column naming the unit") }}
    {%- endif -%}
    {%- set columns = arg_dict['dest_columns'] | map(attribute='quoted') | join(', ') -%}
    {%- do adapter.ensure_transaction() -%}
    delete from {{ target }}
    where {{ unit }} in (select {{ unit }} from {{ arg_dict['temp_relation'] }});
    insert into {{ target }} ({{ columns }})
    select {{ columns }} from {{ arg_dict['temp_relation'] }}
{% endmacro %}

{# The filter of a silver_units model's Bronze rows: in an incremental run, the units whose newest copy in
   `source_relation` (max of `version_column`, two columns read) is not the copy the model's table holds, or that it
   does not hold yet; otherwise (a full build) true. #}
{% macro poc_changed_units(unit, source_relation, version_column='ingested_at') %}
    {%- if is_incremental() -%}
    {{ unit }} in (
        select bronze.{{ unit }}
        from (
            select {{ unit }}, max({{ version_column }}) as copy_at from {{ source_relation }} group by 1
        ) as bronze
        left join (
            select {{ unit }}, max({{ version_column }}) as copy_at from {{ this }} group by 1
        ) as held on bronze.{{ unit }} = held.{{ unit }}
        where held.copy_at is distinct from bronze.copy_at
    )
    {%- else -%}
    true
    {%- endif -%}
{% endmacro %}
