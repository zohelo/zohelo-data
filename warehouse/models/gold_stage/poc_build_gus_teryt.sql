{{ config(alias='build_gus_teryt', tags=['gold_block']) }}
{# Gold build stage (#1192): GUS TERYT, the national official register of the territorial division (register PLS-007),
   an entity snapshot of the newest catalogue state of each catalogue (silver.teryt_terc, silver.teryt_simc;
   latest-only: one state date per catalogue, the date the catalogue's XML names). The entities themselves stay where
   they are: TERC units are the Polish areas of dim_geography (keyed TERC:<code>); this stage only counts register
   records, it invents no observation.
   Block terc: measure gus_teryt:terc:territorial_units:count, the TERC records (voivodeships, powiats, gminas and the
   urban and rural parts and districts of gminas, as the register lists them) below an area, by unit_type (the
   register's NAZWA_DOD as published: województwo, powiat, miasto na prawach powiatu, gmina miejska, gmina wiejska,
   gmina miejsko-wiejska, miasto, obszar wiejski, dzielnica, delegatura). Areas: Poland (every record), each
   voivodeship (its powiats and gmina records, not itself) and each powiat (its gmina records, not itself).
   Block simc: measure gus_teryt:simc:localities:count, the SIMC (official variant) records of localities and their
   parts, by locality_type (the register's RM code as published: 01 wieś, 96 miasto, 00 część miejscowości, ...),
   in Poland and in each voivodeship, powiat and gmina (the record's own gmina code and its 4- and 2-digit parents).
   '_T' is every type (is_total); it adds records of different kinds (a gmina and its urban part, a village and its
   parts), so it is a register count, not a number of gminas or settlements. A code not in TERYT today maps to '_X'
   with the code kept. A record without a type keeps the published empty value as '_Z' and is counted in '_T'. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'gus_teryt'
),

terc as (
    select
        terc_code,
        unit_level,
        woj_code,
        pow_code,
        coalesce(nullif(trim(unit_type_pl), ''), '_Z') as code
    from {{ ref('teryt_terc') }}
),

simc as (
    select
        simc_code,
        gmina_terc_code,
        coalesce(nullif(trim(locality_type_code), ''), '_Z') as code
    from {{ ref('teryt_simc') }}
),

-- one row per block: a second catalogue state in Silver repeats every count row and fails the grain test
provenance as (
    select
        'terc' as block_id,
        catalogue_date,
        raw_sha256
    from {{ ref('teryt_terc') }}
    group by all
    union all
    select
        'simc' as block_id,
        catalogue_date,
        raw_sha256
    from {{ ref('teryt_simc') }}
    group by all
),

members as (
    select
        'terc' as block_id,
        'PL' as area_code,
        terc_code as member_id,
        code
    from terc
    union all
    select
        'terc' as block_id,
        woj_code as area_code,
        terc_code as member_id,
        code
    from terc
    where unit_level in ('powiat', 'gmina')
    union all
    select
        'terc' as block_id,
        woj_code || pow_code as area_code,
        terc_code as member_id,
        code
    from terc
    where unit_level = 'gmina'
    union all
    select
        'simc' as block_id,
        'PL' as area_code,
        simc_code as member_id,
        code
    from simc
    union all
    select
        'simc' as block_id,
        substr(gmina_terc_code, 1, 2) as area_code,
        simc_code as member_id,
        code
    from simc
    union all
    select
        'simc' as block_id,
        substr(gmina_terc_code, 1, 4) as area_code,
        simc_code as member_id,
        code
    from simc
    union all
    select
        'simc' as block_id,
        gmina_terc_code as area_code,
        simc_code as member_id,
        code
    from simc
),

counts as (
    select
        block_id,
        area_code,
        code,
        count(distinct member_id) as n
    from members
    group by block_id, area_code, code
    union all
    select
        block_id,
        area_code,
        '_T' as code,
        count(distinct member_id) as n
    from members
    group by block_id, area_code
)

select
    'gus_teryt' as source_system,
    c.block_id,
    case c.block_id
        when 'terc' then 'GUS TERYT TERC, territorial units (official register)'
        else 'GUS TERYT SIMC, localities (official register)'
    end as block_name,
    case c.block_id
        when 'terc' then 'gus_teryt:terc:territorial_units:count'
        else 'gus_teryt:simc:localities:count'
    end as measure_key,
    case c.block_id
        when 'terc' then 'Territorial units in the TERYT register (TERC)'
        else 'Localities in the TERYT register (SIMC)'
    end as measure_name,
    'count' as measure_codes,
    case c.block_id when 'terc' then 'territorial_units' else 'localities' end as unit_code,
    case c.block_id when 'terc' then 'territorial units' else 'localities' end as unit_name,
    c.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    p.catalogue_date as date_key,
    cast(p.catalogue_date as varchar) as period_label,
    cast(json_object(
        case c.block_id when 'terc' then 'unit_type' else 'locality_type' end, c.code
    ) as varchar) as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    c.code = '_T' as is_total,
    cast(c.n as double) as value,
    'ok' as observation_status_key,
    strftime(p.catalogue_date, '%Y%m%dT%H%M%SZ') as source_version,
    p.raw_sha256
from counts as c
inner join provenance as p on c.block_id = p.block_id
left join geo as g on c.area_code = g.source_code
