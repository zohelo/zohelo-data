{#- CLEAN-005. The rule before_replace__value_codes for tables of silver (relation.schema is silver) whose description
    has `value_codes` (model.config.meta.value_codes, the form in warehouse/clean_rules/value_codes.py). A sign that is
    not in the list is the reason "unknown code q in nbp: 3 rows, for example PL, 2024", one row for each such sign.
    An empty value without a sign is no reason. dbt runs in the folder warehouse/, so the list is
    read_csv('clean_rules/value_codes.csv', header = true, all_varchar = true). -#}
{% macro before_replace__value_codes(relation, copy) %}{% endmacro %}
