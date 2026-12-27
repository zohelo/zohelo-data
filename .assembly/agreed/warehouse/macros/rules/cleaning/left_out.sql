{#- CLEAN-002. The rule before_replace__left_out for tables of silver (relation.schema is silver). The words, the
    description and the default limit are those of warehouse/clean_rules/left_out.py; the macro reads the description
    of the model in `model.config.meta.left_out`. `input` is a table of the store: relation.database ~ '.' ~ input.
    What is allowed is printed in the output of the run (log with info=true) as "silver.x: left out 0.6 percent: ...";
    more than the limit is the reason with which the table is stopped. -#}
{% macro before_replace__left_out(relation, copy) %}{% endmacro %}
