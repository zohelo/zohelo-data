{{ config(alias='build_cez_registers', tags=['gold_block']) }}
{# Gold build stage (registers PLS-041, PLS-042, PLS-043; #3499, #3500, #3501): counts of the newest daily export of
   three Centrum e-Zdrowia registers, an entity snapshot each: one date = the register's day (from the export's file
   name), frequency D as other register snapshots (GLEIF, NID). Three blocks, one measure each:
   - pharmacies: cez_registers:pharmacies:facilities:active_pharmacies, pharmacies with status AKTYWNA, total and by
     pharmacy type as published; areas Poland, voivodeship (code from the printed name) and powiat (printed name
     matched within its voivodeship, macros/sources/cez_registers.sql); each pharmacy counts once per level, so each
     level adds up to Poland;
   - medicinal_products: cez_registers:medicinal_products:medicinal_products:listed, every product in the register,
     total and, one breakdown at a time, by product type (human or veterinary), procedure type and ATC group (the
     first level: the anatomical main group of a human code, 'Q' and the group of a veterinary code; '_Z' = no ATC
     code or none of that shape). A product with codes in two groups counts in each, so the ATC groups do not add up
     to the total (66 of 23,040 products had several codes on 29 Nov 2026); Poland only;
   - wholesalers: cez_registers:wholesalers:facilities:active_wholesalers, wholesalers with status Aktywna, total and
     by type (wholesaler, consignment or customs warehouse); Poland and voivodeship.
   Values are counts of records as published, never filled: a combination without records has no row. #}
with pharmacies as (
    select * from {{ ref('cez_pharmacies') }}
    where is_active
),

products as (
    select * from {{ ref('cez_medicinal_products') }}
),

wholesalers as (
    select * from {{ ref('cez_wholesalers') }}
    where is_active
),

geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_registers'
),

pharmacy_areas as (
    select
        p.*,
        unnest(['PL', 'woj:' || p.voivodeship_code, p.powiat_key]) as area_code
    from pharmacies as p
),

pharmacy_counts as (
    select
        'pharmacies' as block_id,
        area_code,
        unnest([
            struct_pack(dimension := '_T', code := '_T'),
            struct_pack(dimension := 'pharmacy_type', code := pharmacy_type)
        ]) as cut,
        state_date,
        source_version,
        raw_sha256
    from pharmacy_areas
),

product_atc as (  -- the ATC groups of each product (codes of the shape letter, two digits, or Q, letter, two digits)
    select distinct
        product_id,
        regexp_extract(atc_code, '^(Q?[A-Z])[0-9]{2}', 1) as atc_group
    from (
        select
            product_id,
            unnest(atc_codes) as atc_code
        from products
    ) as c
    where regexp_matches(atc_code, '^Q?[A-Z][0-9]{2}')
),

product_groups as (  -- '_Z' for a product without a code of that shape
    select
        product_id,
        atc_group
    from product_atc
    union all
    select
        p.product_id,
        '_Z' as atc_group
    from products as p
    where not exists (
        select 1
        from product_atc as a
        where a.product_id = p.product_id
    )
),

product_cuts as (
    select
        'medicinal_products' as block_id,
        'PL' as area_code,
        unnest([
            struct_pack(dimension := '_T', code := '_T'),
            struct_pack(dimension := 'product_type', code := product_type),
            struct_pack(dimension := 'procedure_type', code := procedure_type)
        ]) as cut,
        state_date,
        source_version,
        raw_sha256
    from products
    union all
    select
        'medicinal_products' as block_id,
        'PL' as area_code,
        struct_pack(dimension := 'atc_group', code := g.atc_group) as cut,
        p.state_date,
        p.source_version,
        p.raw_sha256
    from product_groups as g
    inner join products as p on g.product_id = p.product_id
),

wholesaler_areas as (
    select
        w.*,
        unnest(['PL', 'woj:' || w.voivodeship_code]) as area_code
    from wholesalers as w
),

wholesaler_counts as (
    select
        'wholesalers' as block_id,
        area_code,
        unnest([
            struct_pack(dimension := '_T', code := '_T'),
            struct_pack(dimension := 'wholesaler_type', code := wholesaler_type)
        ]) as cut,
        state_date,
        source_version,
        raw_sha256
    from wholesaler_areas
),

flat as (
    select
        block_id,
        area_code,
        struct_extract(cut, 'dimension') as dimension,
        struct_extract(cut, 'code') as code,
        state_date,
        source_version,
        raw_sha256
    from (
        select * from pharmacy_counts
        union all
        select * from product_cuts
        union all
        select * from wholesaler_counts
    ) as u
),

counted as (
    select
        block_id,
        area_code,
        dimension,
        code,
        state_date,
        count(*) as value,
        max(source_version) as source_version,
        min(raw_sha256) as raw_sha256
    from flat
    group by block_id, area_code, dimension, code, state_date
)

select
    'cez_registers' as source_system,
    c.block_id,
    case c.block_id
        when 'pharmacies' then 'Register of pharmacies (active pharmacies)'
        when 'medicinal_products' then 'Register of medicinal products (products listed)'
        when 'wholesalers' then 'Register of pharmaceutical wholesalers (active wholesalers)'
    end as block_name,
    case c.block_id
        when 'pharmacies' then 'cez_registers:pharmacies:facilities:active_pharmacies'
        when 'medicinal_products' then 'cez_registers:medicinal_products:medicinal_products:listed'
        when 'wholesalers' then 'cez_registers:wholesalers:facilities:active_wholesalers'
    end as measure_key,
    case c.block_id
        when 'pharmacies' then 'Active pharmacies and pharmacy points in the register of pharmacies'
        when 'medicinal_products' then 'Medicinal products in the register of medicinal products'
        when 'wholesalers' then 'Active pharmaceutical wholesalers in the register of wholesalers'
    end as measure_name,
    case c.block_id
        when 'pharmacies' then 'active_pharmacies'
        when 'medicinal_products' then 'listed'
        when 'wholesalers' then 'active_wholesalers'
    end as measure_codes,
    case c.block_id when 'medicinal_products' then 'medicinal_products' else 'facilities' end as unit_code,
    case c.block_id when 'medicinal_products' then 'medicinal products' else 'facilities' end as unit_name,
    c.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    c.state_date as date_key,
    cast(c.state_date as varchar) as period_label,
    case when c.dimension = '_T' then '{}' else cast(json_object(c.dimension, c.code) as varchar) end as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    c.dimension = '_T' as is_total,
    cast(c.value as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from counted as c
left join geo as g on c.area_code = g.source_code
