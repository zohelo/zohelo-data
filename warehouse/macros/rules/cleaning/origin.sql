{#- CLEAN-003. The rule before_replace__origin for tables of silver (relation.schema is silver). A copy without the
    column raw_sha256 is refused with "silver.x has no raw_sha256", unless a table stands there already and has none
    either: that one is replaced as before and stays on the list of warehouse/clean_rules/origin_rule.py. -#}
{% macro before_replace__origin(relation, copy) %}
    {%- if execute and relation.schema == 'silver' -%}
        {%- set names = adapter.get_columns_in_relation(copy) | map(attribute='name') | list -%}
        {%- set old = adapter.get_relation(database=relation.database, schema=relation.schema,
            identifier=relation.identifier) -%}
        {%- set kept = old is not none and 'raw_sha256' not in (adapter.get_columns_in_relation(old)
            | map(attribute='name') | list) -%}
        {%- if 'raw_sha256' not in names and not kept -%}
            select reason from (values ('{{ relation.schema }}.{{ relation.identifier }} has no raw_sha256'))
            as reasons(reason)
        {%- endif -%}
    {%- endif -%}
{% endmacro %}
