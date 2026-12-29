{{ config(alias='dim_geography', pre_hook="install spatial; load spatial") }}
{# Gold PoC: geography keyed by AREA, not by scheme (design draft 2, scenario 1). One row per
   area; the codes every source uses for it are attributes (iso2, nuts_code, terc_code,
   bdl_unit_id, wb_code), so a GUS series and a Eurostat series of Małopolskie share one key.
   Natural keys: 'PL' (country iso2), 'TERC:<code>' (Polish units), 'NUTS:<code>' (NUTS areas
   without a TERC unit), 'BDL:<id>' (BDL podregiony), 'EUROSTAT:<code>' / 'WB:<code>' / 'OECD:<code>'
   (aggregates), and the special members '_T' (all areas), '_Z' (not applicable), '_U' (unknown: the source states no
   area) and '_X' (unmatched: the source's code maps to no area), with is_special = true. geography_sk is the surrogate
   key of the Gold redesign (poc_sk, macros/poc_keys.sql); is_inferred is true for a row added for a key a fact holds
   and the dimension does not (none yet: an unmatched code stays '_X'). Hierarchy for Poland: Polska → makroregion →
   województwo → region (only Mazowieckie splits) → podregion → powiat → gmina. Polish NUTS codes of earlier NUTS
   versions (seed nuts_pl, D47) are areas of their own, 'NUTS:<code>', outside the hierarchy (no parent_key): they
   are linked to today's areas by the attributes nuts_relation and nuts_related_keys only, never restated. #}
with nuts_pl as ({{ poc_nuts_pl() }}),

nuts_codes as (select * from {{ ref('nuts_pl') }}),

oecd_areas as ({{ poc_oecd_areas() }}),

woj_makro as ({{ poc_woj_makroregion() }}),

terc as (select * from {{ ref('teryt_terc') }}),

-- Official start of the Polish units in the register (prg_units): Poland is 'PL', every other unit its TERC key.
prg_starts as (
    select
        case when unit_level = 'kraj' then 'PL' else 'TERC:' || teryt_code end as geography_key,
        min(valid_from) as valid_from
    from {{ ref('prg_units') }}
    where unit_level in ('kraj', 'wojewodztwo', 'powiat', 'gmina')
    group by unit_level, teryt_code
),

geo_codes as (
    select
        code,
        any_value(name_en) as name_en
    from {{ ref('eurostat_codes') }}
    where codelist_id = 'GEO'
    group by code
),

-- NUTS regions (#2775): a GEO code of 3 to 5 characters is a NUTS region only when its first two characters are a
-- country with NUTS or statistical regions (EU members, EL and UK, EFTA, and the candidate and neighbouring countries
-- Eurostat gives regions: AL, BA, ME, MK, RS, TR, UA, XK) and its third character is a NUTS 1 character of that
-- country: a digit, Z (extra-regio), X (not regionalised), or the letters some countries use (DE A–G; EL S, the
-- self-governed region ELS; FR A–M and Y; IT C–I; UK A–N, with Scotland UKA and Northern Ireland UKB of NUTS 1995;
-- TR A–C). Every other GEO code is an aggregate: the euro areas (EA11 … EA21), the EU of a past composition (EU15,
-- EU28), EFTA, world regions (AFR, ASI, MEL), institutions (ECB, EIB, ESTAT), and the codes that only begin like a
-- country: the European Economic Area (EEA, EEA31), Baltic countries (BAL), Mediterranean Basin (MED), non-OECD
-- countries (NOECD), transit country (TRS), the former territory of the FRG (DEW), southern polar regions (PLR).
geo_shapes as (
    select
        code,
        name_en,
        length(code) between 3 and 5
        and regexp_matches(code, '^[A-Z]{2}[A-Z0-9]{1,3}$')
        and substr(code, 1, 2) in (
            'AT', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'EL', 'ES', 'FI', 'FR', 'HR', 'HU', 'IE', 'IT', 'LT',
            'LU', 'LV', 'MT', 'NL', 'PL', 'PT', 'RO', 'SE', 'SI', 'SK', 'UK', 'CH', 'IS', 'LI', 'NO', 'AL', 'BA',
            'ME', 'MK', 'RS', 'TR', 'UA', 'XK'
        )
        and (
            regexp_matches(substr(code, 3, 1), '^[0-9XZ]$')
            or (substr(code, 1, 2) = 'DE' and substr(code, 3, 1) between 'A' and 'G')
            or (substr(code, 1, 2) = 'EL' and substr(code, 3, 1) = 'S')
            or (substr(code, 1, 2) = 'FR' and (substr(code, 3, 1) between 'A' and 'M' or substr(code, 3, 1) = 'Y'))
            or (substr(code, 1, 2) = 'IT' and substr(code, 3, 1) between 'C' and 'I')
            or (substr(code, 1, 2) = 'UK' and substr(code, 3, 1) between 'A' and 'N')
            or (substr(code, 1, 2) = 'TR' and substr(code, 3, 1) between 'A' and 'C')
        ) as is_nuts
    from geo_codes
),

wdi as (select * from {{ ref('wdi_countries') }}),

bdl_units as (select * from {{ ref('bdl_units') }}),

-- Facts of the areas (DIM-017): area and centre from the PRG borders; the country's area takes in the sea.
prg_areas as (
    select
        case when unit_level = 'kraj' then 'PL' else 'TERC:' || teryt_code end as geography_key,
        cast(area_ha as double) / 100 as area_km2,
        unit_level = 'kraj' as area_includes_sea,
        st_x(st_centroid(st_geomfromwkb(geometry_wkb))) as centroid_lon,
        st_y(st_centroid(st_geomfromwkb(geometry_wkb))) as centroid_lat
    from {{ ref('prg_units') }}
    where unit_level in ('kraj', 'wojewodztwo', 'powiat', 'gmina')
),

-- Facts of Polish units from Wikidata, by the TERYT code.
wikidata_facts as (
    select
        terc_code,
        max(case when property = 'qid' then value_text end) as wikidata_qid,
        max(case when property = 'population' then value_number end) as population,
        max(case when property = 'population' then point_in_time end) as population_date,
        max(case when property = 'website' then value_text end) as website,
        max(case when property = 'wikipedia_pl' then value_text end) as wikipedia_pl,
        max(case when property = 'wikipedia_en' then value_text end) as wikipedia_en
    from {{ ref('wikidata_terc_attributes') }}
    group by terc_code
),

-- Countries: Eurostat GEO two-letter codes (EL → GR, UK → GB) and World Bank economies with an ISO-2.
eurostat_countries as (
    select
        case code when 'EL' then 'GR' when 'UK' then 'GB' else code end as iso2,
        name_en
    from geo_codes
    where length(code) = 2 and code not in ('EU', 'EA')
),

wb_countries as (
    select
        iso2_code as iso2,
        short_name as name_en,
        economy_code as iso3,
        region,
        income_group
    from wdi
    where iso2_code is not null and length(iso2_code) = 2 and region is not null
),

-- OECD aggregates (#2738): only the codes listed in poc_oecd_areas that are not a Eurostat aggregate; any other
-- OECD code without an ISO 3166 alpha-3 country stays unmatched (_X) and build_check reports it.
oecd_aggregates as (
    select
        ref_area,
        name_en
    from oecd_areas
    where eurostat_code = ''
),

countries as (
    select
        coalesce(w.iso2, e.iso2) as geography_key,
        coalesce(w.name_en, e.name_en) as name_en,
        case coalesce(w.iso2, e.iso2) when 'PL' then 'Polska' end as name_pl,
        1 as level,
        'country' as level_name,
        cast(null as varchar) as parent_key,
        coalesce(w.iso2, e.iso2) as iso2,
        w.iso3,
        cast(null as varchar) as nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        w.iso3 as wb_code,
        false as is_aggregate
    from wb_countries as w
    full outer join eurostat_countries as e on w.iso2 = e.iso2
),

-- Polish administrative units from TERYT; a voivodeship carries its NUTS code (PL9 for Mazowieckie).
wojewodztwa as (
    select
        'TERC:' || t.terc_code as geography_key,
        n.name_pl as name_en,
        t.name_pl,
        3 as level,
        'wojewodztwo' as level_name,
        coalesce('NUTS:' || m.nuts1_code, 'PL') as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        n.nuts_code,
        t.terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from terc as t
    left join nuts_pl as n on t.terc_code = n.woj_code and n.level_name = 'wojewodztwo'
    left join woj_makro as m on t.terc_code = m.woj_code
    where t.unit_level = 'wojewodztwo'
),

powiaty as (
    select
        'TERC:' || terc_code as geography_key,
        name_pl as name_en,
        name_pl,
        6 as level,
        'powiat' as level_name,
        'TERC:' || woj_code as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        cast(null as varchar) as nuts_code,
        terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from terc
    where unit_level = 'powiat'
),

gminy as (
    select
        'TERC:' || terc_code as geography_key,
        name_pl as name_en,
        name_pl,
        7 as level,
        'gmina' as level_name,
        'TERC:' || woj_code || pow_code as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        cast(null as varchar) as nuts_code,
        terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from terc
    where unit_level = 'gmina'
),

makroregiony as (
    select
        'NUTS:' || nuts_code as geography_key,
        name_pl as name_en,
        name_pl,
        2 as level,
        'makroregion' as level_name,
        'PL' as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from nuts_pl
    where level_name = 'makroregion'
),

regiony as (
    select
        'NUTS:' || nuts_code as geography_key,
        name_pl as name_en,
        name_pl,
        4 as level,
        'region' as level_name,
        'TERC:' || woj_code as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from nuts_pl
    where level_name = 'region'
),

-- BDL podregiony (level 4): no TERC code; the parent voivodeship is in the unit id (characters 3–4); the NUTS 3
-- code from seed nuts_pl (D47).
podregiony as (
    select
        'BDL:' || u.unit_id as geography_key,
        u.name as name_en,
        u.name as name_pl,
        5 as level,
        'podregion' as level_name,
        'TERC:' || substr(u.unit_id, 3, 2) as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        n.nuts_code,
        cast(null as varchar) as terc_code,
        u.unit_id as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from bdl_units as u
    left join nuts_codes as n on n.geography_key = 'BDL:' || u.unit_id and n.relation = 'current'
    where u.level = 4
),

-- Polish NUTS codes of earlier NUTS versions (and of the statistical regions of 2001), and the extra-regio and
-- not-regionalised codes (seed nuts_pl, D47): each its own area, level by the code's NUTS level, no parent (the
-- attributes nuts_relation and nuts_related_keys say how it relates to today's areas; nothing is aggregated or
-- restated through them).
former_nuts_pl as (
    select
        'NUTS:' || nuts_code as geography_key,
        name_en,
        cast(null as varchar) as name_pl,
        case nuts_level when 1 then 2 when 2 then 3 else 5 end as level,
        case
            when relation in ('extra_regio', 'not_regionalised') then relation
            when relation = 'from_2027' then 'nuts' || nuts_level || '_2027'
            else 'former_nuts' || nuts_level
        end as level_name,
        cast(null as varchar) as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from nuts_codes
    where relation <> 'current'
),

-- NUTS regions of other countries, from the Eurostat GEO code list (geo_shapes): level by code length.
foreign_nuts as (
    select
        'NUTS:' || code as geography_key,
        name_en,
        cast(null as varchar) as name_pl,
        case length(code) when 3 then 2 when 4 then 3 else 5 end as level,
        case length(code) when 3 then 'nuts1' when 4 then 'nuts2' else 'nuts3' end as level_name,
        case substr(code, 1, 2) when 'EL' then 'GR' when 'UK' then 'GB' else substr(code, 1, 2) end as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        code as nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        false as is_aggregate
    from geo_shapes
    where is_nuts and substr(code, 1, 2) <> 'PL'
),

aggregates as (
    select
        'EUROSTAT:' || code as geography_key,
        name_en,
        cast(null as varchar) as name_pl,
        0 as level,
        'aggregate' as level_name,
        cast(null as varchar) as parent_key,
        cast(null as varchar) as iso2,
        cast(null as varchar) as iso3,
        cast(null as varchar) as nuts_code,
        cast(null as varchar) as terc_code,
        cast(null as varchar) as bdl_unit_id,
        cast(null as varchar) as wb_code,
        true as is_aggregate
    from geo_shapes
    where code in ('EU', 'EA') or (length(code) > 2 and not is_nuts)
    union all
    select
        'WB:' || economy_code as geography_key,
        short_name as name_en,
        null as name_pl,
        0 as level,
        'aggregate' as level_name,
        null as parent_key,
        null as iso2,
        null as iso3,
        null as nuts_code,
        null as terc_code,
        null as bdl_unit_id,
        economy_code as wb_code,
        true as is_aggregate
    from wdi
    where region is null or iso2_code is null or length(iso2_code) <> 2
    union all
    select
        'OECD:' || ref_area as geography_key,
        name_en,
        null as name_pl,
        0 as level,
        'aggregate' as level_name,
        null as parent_key,
        null as iso2,
        null as iso3,
        null as nuts_code,
        null as terc_code,
        null as bdl_unit_id,
        null as wb_code,
        true as is_aggregate
    from oecd_aggregates
),

specials as (
    select * from (
        values
        ('_T', 'All areas', 'Wszystkie obszary', -1, 'special', null, null, null, null, null, null, null, true),
        ('_Z', 'Not applicable', 'Nie dotyczy', -1, 'special', null, null, null, null, null, null, null, false),
        (
            '_X',
            'Unknown or unmatched',
            'Nieznany / niedopasowany',
            -1,
            'special',
            null,
            null,
            null,
            null,
            null,
            null,
            null,
            false
        ),
        ('_U', 'Unknown', 'Nieznany', -1, 'special', null, null, null, null, null, null, null, false)
    )
        as t (
            geography_key,
            name_en,
            name_pl,
            level,
            level_name,
            parent_key,
            iso2,
            iso3,
            nuts_code,
            terc_code,
            bdl_unit_id,
            wb_code,
            is_aggregate
        )
),

members as (
    select * from countries
    union all
    select * from wojewodztwa
    union all
    select * from powiaty
    union all
    select * from gminy
    union all
    select * from makroregiony
    union all
    select * from regiony
    union all
    select * from podregiony
    union all
    select * from former_nuts_pl
    union all
    select * from foreign_nuts
    union all
    select * from aggregates
    union all
    select * from specials
)

select
    m.geography_key,
    m.name_en,
    m.name_pl,
    coalesce(m.name_pl, m.name_en) as name,
    m.level,
    m.level_name,
    m.parent_key,
    m.iso2,
    m.iso3,
    m.nuts_code,
    m.terc_code,
    m.bdl_unit_id,
    m.wb_code,
    m.is_aggregate,
    -- how a Polish NUTS code relates to today's areas (seed nuts_pl, D47): current, same_area, within, union,
    -- extra_regio or not_regionalised, and the keys it relates to (space-separated); null for areas without a
    -- Polish NUTS code
    n.relation as nuts_relation,
    n.related_keys as nuts_related_keys,
    -- flattened Polish hierarchy for drill-down: country → województwo → powiat
    case
        when m.level >= 1 and m.terc_code is not null then 'PL'
        when m.level_name in ('makroregion', 'region', 'podregion', 'extra_regio', 'not_regionalised') then 'PL'
        when m.level_name like 'former_nuts%' then 'PL'
        when m.level_name in ('nuts1_2027', 'nuts2_2027', 'nuts3_2027') then 'PL'
        when m.level_name like 'nuts%' then m.parent_key
        else m.geography_key
    end as country_key,
    case
        when m.level_name = 'wojewodztwo' then m.geography_key
        when m.level_name in ('powiat', 'gmina') then 'TERC:' || substr(m.terc_code, 1, 2)
        when m.level_name in ('region', 'podregion') then m.parent_key
    end as wojewodztwo_key,
    case
        when m.level_name = 'powiat' then m.geography_key
        when m.level_name = 'gmina' then 'TERC:' || substr(m.terc_code, 1, 4)
    end as powiat_key,
    -- TERYT attributes of Polish units (#2739): unit type as TERYT names it (powiat, miasto na prawach
    -- powiatu, gmina miejska/wiejska/miejsko-wiejska, miasto, obszar wiejski, dzielnica, delegatura), the
    -- gmina type digit (RODZ), ISO 3166-2 for voivodeships (PL-<TERC>) and the TERYT state date.
    t.unit_type_pl as teryt_unit_type,
    t.gmina_type_code,
    case when m.level_name = 'wojewodztwo' then 'PL-' || m.terc_code end as iso_3166_2,
    t.state_date as teryt_state_date,
    {{ poc_sk('geography', ['m.geography_key']) }} as geography_sk,
    m.level_name = 'special' as is_special,
    false as is_inferred,
    -- official start of the area: the register (prg_units); a region of NUTS from 2027 starts 2027-01-01; else empty
    case
        when m.level_name = 'region' and n.relation = 'from_2027' then date '2027-01-01'
        else s.valid_from
    end as valid_from,
    p.area_km2,
    p.area_includes_sea,
    p.centroid_lon,
    p.centroid_lat,
    f.wikidata_qid,
    f.population,
    f.population_date,
    f.website,
    f.wikipedia_pl,
    f.wikipedia_en
from members as m
left join terc as t on m.terc_code = t.terc_code
left join nuts_codes as n on m.nuts_code = n.nuts_code and m.geography_key = n.geography_key
left join prg_starts as s on m.geography_key = s.geography_key
left join prg_areas as p on m.geography_key = p.geography_key
left join wikidata_facts as f on m.terc_code = f.terc_code
qualify row_number() over (partition by m.geography_key order by m.name_en) = 1
