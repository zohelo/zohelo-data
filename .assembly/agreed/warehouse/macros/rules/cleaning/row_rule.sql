{#- CLEAN-001. The rule before_replace__row_rule for tables of silver: double rows and empty keys, the key taken from the
    test "unique" of the model. Reasons "double: PL, 2024" and "empty area: 3 rows".
    row_rule_key(model) answers the list of the columns of the key; an empty list when the model has no such test. -#}
{% macro row_rule_key(model) %}{% endmacro %}
{% macro before_replace__row_rule(relation, copy) %}{% endmacro %}
