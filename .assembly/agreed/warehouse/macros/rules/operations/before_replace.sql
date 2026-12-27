{#- OPER-030. Every macro whose name begins with before_replace__ is asked before a new copy replaces a table.

    A rule:   {% macro before_replace__<name>(relation, copy) %} select '<reason>' as reason from {{ copy }} ... {% endmacro %}
              relation: the table to be replaced (relation.schema, relation.identifier); it may not exist yet.
              copy: the name of the local table with the new rows. A query with one column `reason`, no row when all is well.

    before_replace(relation, copy) runs all rules in the order of their names and ends the build of the table with
    their reasons joined by "; " when there is one. Used by materializations/table.sql and materializations/incremental.sql. -#}
{% macro before_replace(relation, copy) %}{% endmacro %}
