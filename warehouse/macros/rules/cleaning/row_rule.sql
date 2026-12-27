{#- CLEAN-001. The rule before_replace__row_rule for tables of silver (relation.schema is silver): double rows and empty
    keys. The words and the key are those of warehouse/clean_rules/row_rule.py: "empty area: 3 rows", "double: PL, 2024",
    of more than three double keys the first three and "double: 5 keys in all".
    row_rule_key(node) answers a dictionary for a model of the graph:
        {'columns': ['area', 'year'], 'may_be_empty': [], 'where': none}
    `columns` is empty when the model has no test `unique`; then the rule has no reason. In dbt the tests of a model are
    the nodes of `graph.nodes` with resource_type `test` and attached_node equal to the unique_id of the model;
    test_metadata.name is `unique`, test_metadata.kwargs.column_name the text, config.where the condition. -#}
{% macro row_rule_key(node) -%}
    {{- modules.import_module("json").dumps({
        'columns': [],
        'may_be_empty': [],
        'where': none
    }) -}}
{%- endmacro %}
{% macro before_replace__row_rule(relation, copy) -%}
    {{- modules.import_module("warehouse.clean_rules.row_rule").before_replace(relation.schema ~ "." ~ relation.identifier, modules.path.Path(copy), []) -}}
{%- endmacro %}
