{{ config(alias='build_cez_open_data', tags=['gold_block']) }}
{# Gold build stage: Centrum e-Zdrowia open data (silver.cez_vaccinations, silver.cez_prescriptions,
   silver.cez_covid_daily, silver.cez_vaccination_coverage; registers PLS-036, PLS-037, PLS-038). Block vaccinations: persons vaccinated against COVID-19 in pharmacies by powiat and day (D),
   against influenza by voivodeship and day (D), and vaccinations and vaccinating staff by staff type x provider type
   per year, Poland (A, breakdown {"staff_type", "provider_type"}). Block prescriptions: pharmaceutical prescriptions
   by voivodeship and month with the fulfilment status as breakdown ({"status"}) and by ATC code and month, Poland
   ({"atc"}; _EMPTY = the file's empty ATC field, prescriptions without an ATC code). measure_key cez_open_data:<block>:<unit>:<measure_code>, one frequency per measure. Values, units and
   scale as published (D33). Not loaded: "<5" cells (value_status suppressed_lt5: no value, never 0), the staff-table
   year not over at the file's date (partial_year), and prescriptions without a voivodeship (_BRAK_DANYCH). No total
   is derived: suppressed cells make sums of the published parts incomplete.
   Block covid (PLS-038, frozen): COVID-19 cases and deaths by report day (D) per powiat (powiat archive), per
   voivodeship and Poland (voivodeship archive; the powiat archive's own Poland row is not loaded, so Poland comes
   from one file), and Poland from 3 Mar to 23 Nov 2020 (national history; the archives start on 24 Nov 2020, so the
   two are one series without overlap, checked by the grain test); empty fields are not loaded. Vaccination coverage
   per gmina on the newest report day (29 Mar 2022, D): population, first-dose and fully vaccinated persons (all ages,
   and by age band as breakdown {"age_group"}), and the two shares in % of the population as published; a gmina is
   matched by its first six TERYT digits (voivodeship, powiat, gmina number), because the seventh, the gmina type,
   changed for gminas that became urban-rural after 2022 (geography_source_code keeps the published code). The other
   report fields (tests, quarantine, recoveries) stay in Silver. #}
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

covid as (
    select
        m.measure_code,
        'D' as frequency,
        c.report_date as period_start,
        c.period_label,
        c.area_code,
        '{}' as breakdown_json,
        case m.measure_code when 'covid_cases' then c.cases else c.deaths end as value,
        c.raw_sha256,
        c.source_version
    from {{ ref('cez_covid_daily') }} as c
    cross join (values ('covid_cases'), ('covid_deaths')) as m (measure_code)
    where
        (c.entity = 'covid_powiat_archive' and c.area_level = 'powiat')
        or c.entity in ('covid_voivodeship_archive', 'covid_national_history')
),

coverage as (
    select
        measure_code,
        'D' as frequency,
        snapshot_date as period_start,
        period_label,
        gmina_code as area_code,
        case
            when age_group = 'total' then '{}'
            else cast(to_json({ 'age_group': age_group }) as varchar)
        end as breakdown_json,
        value,
        raw_sha256,
        source_version
    from {{ ref('cez_vaccination_coverage') }}
    where value_status = 'ok'
),

obs as (
    select * from vacc
    union all
    select * from rx
    union all
    select * from covid
    where value is not null
    union all
    select * from coverage
),

keyed as (
    select
        *,
        case
            when regexp_full_match(area_code, '[0-9]{7}') then 'g' || left(area_code, 6)
            else area_code
        end as geo_code
    from obs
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
        when 'covid' then 'Centrum e-Zdrowia: COVID-19 archive (cases and deaths by day, vaccination coverage by gmina)'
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
from keyed as o
inner join measures as m on o.measure_code = m.measure_code
left join geo_map as g on o.geo_code = g.source_code
