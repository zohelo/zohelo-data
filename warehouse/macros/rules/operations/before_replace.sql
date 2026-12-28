{#- OPER-030. Every macro whose name begins with before_replace__ is asked before a new copy replaces a table.

    A rule:   {% macro before_replace__<name>(relation, copy) %} select '<reason>' as reason from {{ copy }} ... {% endmacro %}
              relation: the table to be replaced (relation.schema, relation.identifier); it may not exist yet.
              copy: the name of the local table with the new rows. A query with one column `reason`, no row when all is well.

    before_replace(relation, copy) runs all rules in the order of their names and ends the build of the table with
    their reasons joined by "; " when there is one. Used by materializations/table.sql and materializations/incremental.sql. -#}
{% macro before_replace(relation, copy) %}
  {%- if execute -%}
    {%- set rules, reasons = [], [] -%}
    {%- for name in context.keys() if name.startswith('before_replace__') -%}{%- do rules.append(name) -%}{%- endfor -%}
    {%- for name in rules | sort -%}
      {%- set asked = context[name](relation, copy) | trim -%}
      {%- if asked -%}
        {%- for row in run_query(asked).rows -%}{%- do reasons.append(row[0]) -%}{%- endfor -%}
      {%- endif -%}
    {%- endfor -%}
    {%- if reasons -%}
      {%- do drop_relation_if_exists(copy) -%}
      {{ exceptions.raise_compiler_error(reasons | join('; ')) }}
    {%- endif -%}
  {%- endif -%}
{% endmacro %}
