{# The surrogate key <dim>_sk of a Gold dimension (Gold redesign P2, #3633 item 4): a BIGINT, the first 64 bits of the
   md5 of '<dim>|<part 1>|<part 2>…', read as a signed integer. `parts` are SQL expressions (column names or quoted
   literals) joined by '|'; a NULL part is not coalesced, so the key is NULL and the column's not_null test catches it.
   Facts compute the key from their natural key with this macro and never join the dimension for it. The same
   expression is the HASH of ops/gold_keys.py. #}
{% macro poc_sk(dim, parts) -%}
    cast(cast(cast('0x' || substr(md5('{{ dim }}|' || {{ parts | join(" || '|' || ") }}), 1, 16) as ubigint) as bit) as bigint)
{%- endmacro %}

{# The source combination dimension's key (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions on
   subject facts", rule 1), the same definition as the per-block tables (warehouse/entity/
   gold_breakdown_combinations.sql, P3 PR 4):
   - poc_breakdown_pairs(text): a breakdown text of the build stages (the common observation shape) as a list of
     {'d': dimension id, 'c': code} in the order the text names them ('{}' gives []). Every code is text (start-of-P3
     probe B); a dimension named twice makes the cast return NULL in DuckDB (so [] here): the
     test breakdown_text_repeated_dimension fails on such a text, as the per-block build rejects it.
   - poc_breakdown_canonical(pairs): the pairs sorted by dimension id (then code), written `dim=code`, joined by `;`,
     with `\`, `;` and `=` escaped by a backslash; '' for no pairs (the "none" combination).
   - poc_breakdown_key(source_system, dataset_key, canonical): poc_sk('breakdown', [source_system, dataset_key,
     canonical]); dataset_key is `<source_system>:<block_id>`, or the finer dataset a source declares in its
     registration ('breakdown_dataset', poc_breakdown_dataset_key(), macros/source_registration.sql: un_sdg's
     measure_key), as the per-block tables use `<source_system>:<block_id>`.
   - poc_breakdown_sk(aggregate): the key of an observation-shaped row from its columns source_system, its dataset
     key (poc_breakdown_dataset_key() over its columns) and its breakdown text; with an aggregate ('any_value'), of a
     group of rows that share them (dim_series: one series, so one measure and one block).
   series_key keeps the breakdown text itself (poc_series_key()); within a dataset two texts never share a key
   (tests: dim_breakdown unique breakdown_sk, dim_series grain both ways). #}
{% macro poc_breakdown_pairs(text) -%}
    coalesce(
        list_transform(
            map_entries(json_transform({{ text }}, '"MAP(VARCHAR, VARCHAR)"')),
            lambda e: {'d': e['key'], 'c': e['value']}
        ),
        []
    )
{%- endmacro %}

{% macro poc_breakdown_escape(value) -%}
    replace(replace(replace({{ value }}, '\', '\\'), ';', '\;'), '=', '\=')
{%- endmacro %}

{% macro poc_breakdown_canonical(pairs) -%}
    coalesce(
        array_to_string(
            list_transform(
                list_sort({{ pairs }}),
                lambda x: {{ poc_breakdown_escape("x['d']") }} || '=' || {{ poc_breakdown_escape("x['c']") }}
            ),
            ';'
        ),
        ''
    )
{%- endmacro %}

{% macro poc_breakdown_key(source_system, dataset_key, canonical) -%}
    {{ poc_sk('breakdown', [source_system, dataset_key, canonical]) }}
{%- endmacro %}

{% macro poc_breakdown_sk(aggregate=none) -%}
    {%- set wrap = (aggregate ~ '(') if aggregate else '(' -%}
    {{ poc_breakdown_key(
        wrap ~ 'source_system)',
        wrap ~ poc_breakdown_dataset_key() ~ ')',
        poc_breakdown_canonical(poc_breakdown_pairs(wrap ~ 'breakdown_json)'))
    ) }}
{%- endmacro %}
