{{ config(alias='dim_concept') }}
{# Gold PoC: cross-source concepts (warehouse/macros/poc_blocks.sql poc_concepts). concept_sk is the surrogate key of
   the Gold redesign (poc_sk, macros/poc_keys.sql); no special or inferred members (#3633 item 6). #}
select
    concept_key,
    any_value(name_en) as name_en,
    any_value(name_pl) as name_pl,
    any_value(unit) as unit,
    count(*) as measures,
    list(distinct source_system) as sources,
    {{ poc_sk('concept', ['concept_key']) }} as concept_sk,
    false as is_special,
    false as is_inferred
from ({{ poc_concepts() }})
group by concept_key
