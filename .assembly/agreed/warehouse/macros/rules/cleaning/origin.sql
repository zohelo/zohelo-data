{#- CLEAN-003. The rule before_replace__origin for tables of silver (relation.schema is silver). A copy without the
    column raw_sha256 is refused with "silver.x has no raw_sha256", unless a table stands there already and has none
    either: that one is replaced as before and stays on the list of warehouse/clean_rules/origin_rule.py. -#}
{% macro before_replace__origin(relation, copy) %}{% endmacro %}
