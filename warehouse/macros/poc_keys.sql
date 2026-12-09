{# The surrogate key <dim>_sk of a Gold dimension (Gold redesign P2, #3633 item 4): a BIGINT, the first 64 bits of the
   md5 of '<dim>|<part 1>|<part 2>…', read as a signed integer. `parts` are SQL expressions (column names or quoted
   literals) joined by '|'; a NULL part is not coalesced, so the key is NULL and the column's not_null test catches it.
   Facts compute the key from their natural key with this macro and never join the dimension for it. The same
   expression is the HASH of ops/gold_keys.py. #}
{% macro poc_sk(dim, parts) -%}
    cast(cast(cast('0x' || substr(md5('{{ dim }}|' || {{ parts | join(" || '|' || ") }}), 1, 16) as ubigint) as bit) as bigint)
{%- endmacro %}
