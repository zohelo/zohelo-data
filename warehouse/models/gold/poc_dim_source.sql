{{ config(alias='dim_source') }}
{# Gold PoC: the platform's sources, one row each, from the seed warehouse/seeds/source.csv. source_sk is the surrogate
   key of the Gold redesign (poc_sk, macros/poc_keys.sql). Besides the seed's rows: the special member '_U' (unknown
   source, is_special) and an inferred row (is_inferred, attributes null) for each source_system of an activated
   measure (gold.dim_measure) that source.csv does not list; none is expected, the row keeps such a source joinable
   until its source.csv row lands. A total over sources is never valid (D33), so there is no '_T' or '_Z'.
   catalog/dim_source.parquet takes the seed's rows and columns only (warehouse/publish.py). #}
with seeded as (
    select
        source_key as source_system,
        name_pl,
        name_en,
        publisher,
        family,
        block_kind,
        register_id,
        provider_type,
        licence_key,
        url,
        false as is_special,
        false as is_inferred
    from {{ ref('source') }}
),

inferred as (
    select distinct
        m.source_system,
        null as name_pl,
        null as name_en,
        null as publisher,
        null as family,
        null as block_kind,
        null as register_id,
        null as provider_type,
        null as licence_key,
        null as url,
        false as is_special,
        true as is_inferred
    from {{ ref('poc_dim_measure') }} as m
    left join seeded as s on m.source_system = s.source_system
    where m.activated and m.source_system is not null and s.source_system is null
),

specials as (
    select
        '_U' as source_system,
        'Nieznane źródło' as name_pl,
        'Unknown source' as name_en,
        null as publisher,
        null as family,
        null as block_kind,
        null as register_id,
        null as provider_type,
        null as licence_key,
        null as url,
        true as is_special,
        false as is_inferred
),

members as (
    select * from seeded
    union all
    select * from inferred
    union all
    select * from specials
)

select
    source_system,
    name_pl,
    name_en,
    publisher,
    family,
    block_kind,
    register_id,
    provider_type,
    licence_key,
    url,
    {{ poc_sk('source', ['source_system']) }} as source_sk,
    is_special,
    is_inferred
from members
