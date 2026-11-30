{{ config(alias='build_cez_open_data', tags=['gold_block']) }}
{# Gold build stage: Centrum e-Zdrowia open data (silver.cez_vaccinations, silver.cez_prescriptions; registers
   PLS-036, PLS-037). Block vaccinations: persons vaccinated against COVID-19 in pharmacies by powiat and day (D),
   against influenza by voivodeship and day (D), and vaccinations and vaccinating staff by staff type x provider type
   per year, Poland (A, breakdown {"staff_type", "provider_type"}). Block prescriptions: pharmaceutical prescriptions
   by voivodeship and month with the fulfilment status as breakdown ({"status"}) and by ATC code and month, Poland
   ({"atc"}; _EMPTY = the file's empty ATC field, prescriptions without an ATC code). measure_key cez_open_data:<block>:<unit>:<measure_code>, one frequency per measure. Values, units and
   scale as published (D33). Not loaded: "<5" cells (value_status suppressed_lt5: no value, never 0), the staff-table
   year not over at the file's date (partial_year), and prescriptions without a voivodeship (_BRAK_DANYCH). No total
   is derived: suppressed cells make sums of the published parts incomplete. #}
with vacc as (
    select
        measure_code,
        frequency,
        period_start,
        period_label,
        area_code,
        case
            when staff_type is null then '{}'
            else cast(to_json({ 'staff_type': staff_type, 'provider_type': provider_type }) as varchar)
        end as breakdown_json,
        value,
        raw_sha256,
        source_version
    from {{ ref('cez_vaccinations') }}
    where value_status = 'ok'
),

rx as (
    select
        measure_code,
        'M' as frequency,
        period_start,
        period_label,
        area_code,
        case
            when atc_code is not null then cast(to_json({ 'atc': atc_code }) as varchar)
            else cast(to_json({ 'status': status_code }) as varchar)
        end as breakdown_json,
        value,
        raw_sha256,
        source_version
    from {{ ref('cez_prescriptions') }}
    where value_status = 'ok' and area_code <> '_BRAK_DANYCH'
),

obs as (
    select * from vacc
    union all
    select * from rx
),

measures as ({{ poc_cez_open_data_measures() }}),

geo_map as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_open_data'
)

select
    'cez_open_data' as source_system,
    m.block_id,
    case m.block_id
        when 'vaccinations' then 'Centrum e-Zdrowia: vaccinations in pharmacies (COVID-19, influenza, staff types)'
        else 'Centrum e-Zdrowia: pharmaceutical prescriptions (voivodeship and status, ATC code)'
    end as block_name,
    'cez_open_data:' || m.block_id || ':' || m.unit_code || ':' || o.measure_code as measure_key,
    m.measure_name,
    o.measure_code as measure_codes,
    m.unit_code,
    m.unit_name,
    o.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    o.frequency,
    o.period_start as date_key,
    o.period_label,
    o.breakdown_json,
    o.breakdown_json as breakdown_label_json,
    cast(null as varchar) as sex_code,
    o.breakdown_json = '{}' as is_total,
    cast(o.value as double) as value,
    'ok' as observation_status_key,
    o.source_version,
    o.raw_sha256
from obs as o
inner join measures as m on o.measure_code = m.measure_code
left join geo_map as g on o.area_code = g.source_code
