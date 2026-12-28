{#- CLEAN-002. The rule before_replace__left_out for tables of silver (relation.schema is silver). The words, the
    description and the default limit are those of warehouse/clean_rules/left_out.py; the macro reads the description
    of the model in `model.config.meta.left_out`. `input` is a table of the store: relation.database ~ '.' ~ input.
    What is allowed is printed in the output of the run (log with info=true) as "silver.x: left out 0.6 percent: ...";
    more than the limit is the reason with which the table is stopped. -#}
{% macro before_replace__left_out(relation, copy) %}
    {%- set said = ((model.config.get('meta') or {}).get('left_out') or {}) if relation.schema == 'silver' else {} -%}
    {%- set limit = said.get('left_out_limit', 1) -%}
    {%- set reason = none -%}
    {%- if said.get('reasons') and 'left_out_limit' in said and not said.get('reason') -%}
        {%- set reason = 'left_out_limit without a reason' -%}
    {%- elif said.get('reasons') -%}
        {%- set counted -%}
            select count(*) as total
                {%- for name in said.reasons %}, count(*) filter (where place = {{ loop.index }}) {%- endfor %}
            from (
                select case
                    {%- for condition in said.reasons.values() %} when {{ condition }} then {{ loop.index }} {%- endfor %}
                    end as place
                from {{ relation.database ~ '.' ~ said.input }}
            )
        {%- endset -%}
        {%- set counts = run_query(counted).rows[0].values() | map('int') | list -%}
        {%- set total, left, named = counts[0], counts[1:] | sum, [] -%}
        {%- for name in said.reasons -%}
            {%- if counts[loop.index] -%}{%- do named.append(name ~ ' ' ~ counts[loop.index]) -%}{%- endif -%}
        {%- endfor -%}
        {%- if left -%}
            {%- set share = ('%.2f' % (100 * left / total)).rstrip('0').rstrip('.') -%}
            {%- if 100 * left > limit * total -%}
                {%- set reason = 'left out ' ~ share ~ ' percent, the limit is ' ~ limit ~ ': ' ~ named | join(', ') -%}
            {%- else -%}
                {%- set own = ' (the limit is ' ~ limit ~ ': ' ~ said.reason ~ ')' if 'left_out_limit' in said else '' -%}
                {%- do log(
                    'silver.' ~ relation.identifier ~ ': left out ' ~ share ~ ' percent: ' ~ named | join(', ') ~ own,
                    info=true
                ) -%}
            {%- endif -%}
        {%- endif -%}
    {%- endif -%}
    {%- if reason -%}select '{{ reason | replace("'", "''") }}' as reason{%- endif -%}
{% endmacro %}
