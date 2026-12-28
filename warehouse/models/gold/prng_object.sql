{{ config(alias='dim_gugik_prng_object', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; #3531): one row per named object of the GUGiK state register
   of geographical names (PRNG, register PL-ENV-002), national part, keyed by the register's own identifier prng_id (one
   sequence over both parts), at the newest copy of each package (silver.prng_objects is latest-only): localities
   (entity miejscowosci) and physiographic objects (entity obiekty_fizjograficzne). Every Silver attribute as published:
   names and their forms, name status, category and kind, parent locality, SIMC id, source document, the territory names
   and gmina codes as published, coordinates (text and the decimal main point), version and validity dates. Geographic
   names are the register's content; it holds no data on persons.
   Areas from the gmina codes the register publishes for the object's points (silver.prng_object_gminas: the main point,
   or the start and end points of a linear object), the build stage's membership: a level gets a code only when every
   published point agrees on it (a linear object whose ends lie in two gminas gets no gmina, possibly still one powiat);
   a level without one agreeing code, and every level of an object without a gmina code (e.g. an area of the sea), is
   '_Z'; gmina_count tells the two apart. Codes are mapped through poc_map_geography source gugik_prng (TERC keys of
   dim_geography); a code the map does not hold stays '_X', with the code kept in gmina_code. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'gugik_prng'
),

placed as (  -- one row per object with at least one published gmina code; a code only when all its points agree
    select
        prng_id,
        case when count(distinct gmina_code) = 1 then min(gmina_code) end as gmina_code,
        case when count(distinct powiat_code) = 1 then min(powiat_code) end as powiat_code,
        case when count(distinct voivodeship_code) = 1 then min(voivodeship_code) end as voivodeship_code
    from {{ ref('prng_object_gminas') }}
    group by prng_id
)

select
    o.prng_id,
    o.entity,
    o.iip_id,
    o.name,
    o.name_specific,
    o.name_generic,
    o.name_genitive,
    o.name_adjective,
    o.name_status,
    o.object_category,
    o.object_kind,
    o.parent_locality_name,
    o.parent_locality_prng_id,
    o.additional_info,
    o.external_system,
    o.external_id,
    o.simc_id,
    o.source_document_title,
    o.source_document_date,
    o.source_document_publisher,
    o.historical_name,
    o.variant_name,
    o.additional_name,
    o.additional_name_language,
    o.additional_name_latin,
    o.endonym,
    o.endonym_language,
    o.endonym_latin,
    o.exonym,
    o.exonym_language,
    o.exonym_latin,
    o.representation_kind,
    o.coordinates_wgs84,
    o.coordinates_pl1992_xy,
    o.latitude,
    o.longitude,
    o.voivodeship_names,
    o.powiat_names,
    o.gmina_names,
    o.gmina_codes,
    o.gmina_count,
    p.gmina_code,
    case when p.gmina_code is null then '_Z' else coalesce(gm.geography_key, '_X') end as gmina_key,
    case when p.powiat_code is null then '_Z' else coalesce(pw.geography_key, '_X') end as powiat_key,
    case when p.voivodeship_code is null then '_Z' else coalesce(wo.geography_key, '_X') end as voivodeship_key,
    o.version_start_at,
    o.version_at,
    o.valid_from,
    o.export_date,
    o.source_version,
    o.raw_sha256
from {{ ref('prng_objects') }} as o
left join placed as p on o.prng_id = p.prng_id
left join geo as gm on p.gmina_code = gm.source_code
left join geo as pw on p.powiat_code = pw.source_code
left join geo as wo on p.voivodeship_code = wo.source_code
