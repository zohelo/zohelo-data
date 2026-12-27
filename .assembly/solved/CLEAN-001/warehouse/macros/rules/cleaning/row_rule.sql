{#- CLEAN-001. The rule before_replace__row_rule for tables of silver (relation.schema is silver): double rows and empty
    keys. The words and the key are those of warehouse/clean_rules/row_rule.py: "empty area: 3 rows", "double: PL, 2024",
    of more than three double keys the first three and "double: 5 keys in all".
    row_rule_key(node) answers a dictionary for a model of the graph:
        {'columns': ['area', 'year'], 'may_be_empty': [], 'where': none}
    `columns` is empty when the model has no test `unique`; then the rule has no reason. In dbt the tests of a model are
    the nodes of `graph.nodes` with resource_type `test` and attached_node equal to the unique_id of the model;
    test_metadata.name is `unique`, test_metadata.kwargs.column_name the text, config.where the condition. -#}
{% macro row_rule_key(node) %}
    {%- set found = [] -%}
    {%- for test in graph.nodes.values() | sort(attribute='unique_id')
        if test.resource_type == 'test' and test.attached_node == node.unique_id
        and (test.test_metadata or {}).get('name') == 'unique' -%}
        {%- set text = test.test_metadata.kwargs.column_name -%}
        {%- do found.append({
            'text': text, 'where': test.config.where,
            'order': [1 if test.config.where else 0, 1 if test.column_name else 0]
        }) -%}
    {%- endfor -%}
    {%- set key = {'columns': [], 'may_be_empty': [], 'where': none} -%}
    {%- if found -%}
        {%- set test = (found | sort(attribute='order'))[0] -%}
        {%- set words = ['cast', 'as', 'date', 'varchar', 'coalesce', 'concat_ws', 'row'] -%}
        {%- set at = namespace(depth=0, inside=0, last='') -%}
        {%- for token in modules.re.findall("'(?:[^']|'')*'|[A-Za-z_]\\w*|[()]", test.text) -%}
            {%- if token == '(' -%}
                {%- set at.depth = at.depth + 1 -%}
                {%- if at.last == 'coalesce' and not at.inside -%}{%- set at.inside = at.depth -%}{%- endif -%}
            {%- elif token == ')' -%}
                {%- if at.inside == at.depth -%}{%- set at.inside = 0 -%}{%- endif -%}
                {%- set at.depth = at.depth - 1 -%}
            {%- elif token[0] != "'" and token | lower not in words -%}
                {%- if token not in key['columns'] -%}{%- do key['columns'].append(token) -%}{%- endif -%}
                {%- if at.inside and token not in key['may_be_empty'] -%}
                    {%- do key['may_be_empty'].append(token) -%}
                {%- endif -%}
            {%- endif -%}
            {%- set at.last = token | lower -%}
        {%- endfor -%}
        {%- do key.update({'where': test.where}) -%}
    {%- endif -%}
    {{ return(key) }}
{% endmacro %}

{% macro before_replace__row_rule(relation, copy) %}
    {%- set key = row_rule_key(model) if relation.schema == 'silver' else {'columns': []} -%}
    {%- if key['columns'] -%}
        {%- set needed = key['columns'] | reject('in', key['may_be_empty']) | list -%}
        {%- set shown = [] -%}
        {%- for name in key['columns'] -%}
            {%- do shown.append("coalesce(cast(" ~ name ~ " as varchar), '')") -%}
        {%- endfor -%}
        {%- set names = key['columns'] | join(', ') -%}
        with looked_at as (select {{ names }} from {{ copy }} where {{ key['where'] or 'true' }}),

        double_keys as (
            select
                {{ shown | join(" || ', ' || ") }} as shown,
                row_number() over (order by {{ names }}) as place,
                count(*) over () as many
            from looked_at
            where true {%- for name in needed %} and {{ name }} is not null {%- endfor %}
            group by {{ names }}
            having count(*) > 1
        ),

        reasons as (
            {%- for name in needed %}
            select {{ loop.index }} as place, 'empty {{ name }}: ' || count(*) || ' rows' as reason
            from looked_at where {{ name }} is null having count(*) > 0
            union all
            {%- endfor %}
            select 1000 + place as place, 'double: ' || shown as reason from double_keys where place <= 3
            union all
            select 1004 as place, 'double: ' || max(many) || ' keys in all' as reason
            from double_keys having max(many) > 3
        )

        select reason from reasons order by place
    {%- endif -%}
{% endmacro %}
