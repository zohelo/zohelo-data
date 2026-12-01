{# Centrum e-Zdrowia, residents vaccinated against COVID-19 per gmina (register PLS-038, dane.gov.pl dataset 2476;
   bronze.cez_open_data_wide_rows, entity vaccination_gmina_coverage, the newest daily report: 29 Mar 2022). One row
   per published value: population (liczba_ludnosci, the report's denominator), persons vaccinated with a first dose
   (w1) and fully (w3), in all and by age band (0_11, 12_19, 20_39, 40_59, 60_69, 70plus; age_group 'total' for all
   ages), and the two shares in % of the population as published (comma decimals). snapshot_date = the date in the
   file name ("w_dniu_<yyyymmdd>"). TERYT codes as published lost their leading zero (862011): padded to 7 digits
   (gmina), 4 (powiat) and 2 (voivodeship) when they have one digit less. Names are not carried: the file's names are
   doubly encoded text (UTF-8 read as Windows-1250), the codes identify the areas. Grain: gmina_code x measure_code x
   age_group x snapshot_date. value_status: 'ok'; an empty field is 'empty' (no value, never 0); anything else
   'unparsed' (fails the accepted_values test). #}
with newest as (
    select *
    from {{ source('cez_open_data', 'cez_open_data_wide_rows') }}
    where entity = 'vaccination_gmina_coverage'
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

long as (
    unpivot newest
    on col_8, col_9, col_10, col_11, col_12, col_13, col_14, col_15, col_16, col_17, col_18, col_19, col_20, col_21,
    col_22, col_23, col_24
    into name column_id value value_text
),

columns_map as (
    select * from (
        values
        ('col_8', 'coverage_population', 'total'),
        ('col_9', 'first_dose_persons', 'total'),
        ('col_10', 'full_persons', 'total'),
        ('col_11', 'first_dose_share', 'total'),
        ('col_12', 'full_share', 'total'),
        ('col_13', 'first_dose_persons', '0_11'),
        ('col_14', 'first_dose_persons', '12_19'),
        ('col_15', 'first_dose_persons', '20_39'),
        ('col_16', 'first_dose_persons', '40_59'),
        ('col_17', 'first_dose_persons', '60_69'),
        ('col_18', 'first_dose_persons', '70plus'),
        ('col_19', 'full_persons', '0_11'),
        ('col_20', 'full_persons', '12_19'),
        ('col_21', 'full_persons', '20_39'),
        ('col_22', 'full_persons', '40_59'),
        ('col_23', 'full_persons', '60_69'),
        ('col_24', 'full_persons', '70plus')
    ) as t (column_id, measure_code, age_group)
),

typed as (
    select
        l.entity,
        cast(try_strptime(regexp_extract(l.member, 'w_dniu_([0-9]{8})', 1), '%Y%m%d') as date) as snapshot_date,
        case when regexp_full_match(trim(l.col_1), '[0-9]') then '0' || trim(l.col_1) else trim(l.col_1) end
            as voivodeship_code,
        case when regexp_full_match(trim(l.col_3), '[0-9]{3}') then '0' || trim(l.col_3) else trim(l.col_3) end
            as powiat_code,
        case when regexp_full_match(trim(l.col_5), '[0-9]{6}') then '0' || trim(l.col_5) else trim(l.col_5) end
            as gmina_code,
        m.measure_code,
        m.age_group,
        trim(l.value_text) as value_text,
        l.source_row_number,
        l.raw_sha256,
        l.source_version,
        l.ingested_at
    from long as l
    inner join columns_map as m on l.column_id = m.column_id
)

select
    entity,
    snapshot_date,
    strftime(snapshot_date, '%Y-%m-%d') as period_label,
    voivodeship_code,
    powiat_code,
    gmina_code,
    measure_code,
    case when measure_code like '%_share' then 'pct_population' else 'persons' end as unit_code,
    age_group,
    case
        when measure_code like '%_share' and regexp_full_match(value_text, '[0-9]+(,[0-9]+)?')
            then cast(replace(value_text, ',', '.') as double)
        when measure_code not like '%_share' and regexp_full_match(value_text, '[0-9]+') then cast(value_text as double)
    end as value,
    value_text,
    case
        when value_text = '' then 'empty'
        when measure_code like '%_share' and regexp_full_match(value_text, '[0-9]+(,[0-9]+)?') then 'ok'
        when measure_code not like '%_share' and regexp_full_match(value_text, '[0-9]+') then 'ok'
        else 'unparsed'
    end as value_status,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from typed
