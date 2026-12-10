{# Spike (P4 PR 3, #3665 choice 8; dev only, injected into warehouse/macros/ by dev/p4_spike.py at run time, never
   committed there): the no-op materialization of a Gold table that warehouse/observations.py writes (a subject fact
   gold.fact_<subject_area>_<frequency>, per-block files). dbt never writes it: the materialization checks that the
   relation exists and holds exactly the columns of the model's properties file (name and, where declared, data type),
   and that the properties declare meta grain and fact_type; then it runs one read-only statement and returns. Tests,
   docs, lineage and the semantic layer treat it as any model. #}
{% materialization gold_external, adapter='duckdb' %}
    {%- set meta = config.get('meta') or {} -%}
    {%- if not meta.get('grain') or not meta.get('fact_type') -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": its properties declare no meta grain and fact_type") }}
    {%- endif -%}
    {%- set existing = adapter.get_relation(database=this.database, schema=this.schema, identifier=this.identifier) -%}
    {%- if existing is none -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": the table does not exist (warehouse/observations.py writes it; dbt never creates it)") }}
    {%- endif -%}
    {%- set held = {} -%}
    {%- for column in adapter.get_columns_in_relation(existing) -%}
        {%- do held.update({column.name | lower: column.dtype | lower}) -%}
    {%- endfor -%}
    {%- set problems = [] -%}
    {%- for name, column in model['columns'].items() -%}
        {%- if name | lower not in held -%}
            {%- do problems.append(name ~ ': not in the table') -%}
        {%- elif column.get('data_type') and (column['data_type'] | lower) != held[name | lower] -%}
            {%- do problems.append(name ~ ': ' ~ held[name | lower] ~ ', declared ' ~ column['data_type']) -%}
        {%- endif -%}
    {%- endfor -%}
    {%- set declared = model['columns'].keys() | map('lower') | list -%}
    {%- for name in held if name not in declared -%}
        {%- do problems.append(name ~ ': in the table, not in the properties file') -%}
    {%- endfor -%}
    {%- if problems -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": " ~ problems | join('; ')) }}
    {%- endif -%}
    {%- call statement('main') -%}
        select count(*) as columns_checked from (describe {{ existing }})
    {%- endcall -%}
    {{ return({'relations': [existing]}) }}
{% endmaterialization %}
