{# Centrum e-Zdrowia, MZ-06 and MZ-11 statements (register PLS-040; bronze.cez_care_reports_cells, newest file of each
   entity): one row per published value of the thirteen tables, typed. Entity = <table_code>_d<dataset_id> (one
   dane.gov.pl dataset per report year).

   Each file is a report table (ingestion/to_bronze/cez_care_reports/load.py): the heading row is the row whose first
   cell reads "Kod powiatu", "Powiat" or "Województwo" (after '_' → ' ' and white space collapsed, any case; exactly
   one per file, tested); an area row is a row below it whose first cell is POLSKA (area_code PL), a TERYT powiat code
   of three or four digits (area_code = the code padded to four digits; the 2019 and 2022 CSV files drop the leading
   zero) or one of the 16 voivodeship names (area_code = the name in capitals as published). Any other row below the
   heading row may hold only its first cell (the notes some files repeat at the end); a row with more is
   'unexpected_row' and fails the completeness test, never guessed. Rows above the heading row (title, notes, the
   source line, a group heading) are not values.

   Report year: the year of the MZ-11 source line ("Źródło: sprawozdania MZ-11 2023") of the dataset's files, which
   must all name the same year; when none names one (dataset 2108, 2019), the first year of the MZ-06 school year
   ("za rok szkolny 2019/2020") of its files, again one. The dataset title is not used: dataset 20654 is titled
   "w 2025 roku" while its files say MZ-11 2023 and school year 2023/2024, and one file of dataset 4610 (2022) says
   school year 2021/2022 while its values differ from that year's file of dataset 3400 (Dev probe 46620761972), so
   the MZ-06 tables take the dataset's year: period_label 'Y/Y+1' (school year starting in the report year), MZ-11
   'Y'. source_note keeps the file's own source line.

   Column: column_number as published and column_heading = the heading row's text in that column, as published (the
   spelling changed between years, e.g. 'Liczba_ucznów_ogółem' and 'Liczba_uczniów_ogółem'; heading_key is the
   heading without case, accents and punctuation, with the publisher's re-spellings unified, and the test
   cez_care_values_complete checks that a table's column_number has one heading_key in every year, so the position
   is a guarded key). Values: numbers as published (value_status 'ok'); an empty field is no cell in Bronze and no
   row here, never 0; any other text is 'unparsed' and fails the accepted_values test. Grain: entity x area_code x
   column_number. #}
with newest as (
    select *
    from {{ source('cez_care_reports', 'cez_care_reports_cells') }}
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

cells as (
    select
        entity,
        regexp_extract(entity, '^(.+)_d([0-9]+)$', 1) as table_code,
        regexp_extract(entity, '^(.+)_d([0-9]+)$', 2) as dataset_id,
        row_number,
        column_number,
        value_text,
        trim(value_text) as v,
        lower(trim(regexp_replace(replace(value_text, '_', ' '), '\s+', ' ', 'g'))) as norm,
        raw_sha256,
        source_version
    from newest
),

heading_row as (
    select
        entity,
        row_number as heading_row_number,
        count(*) over (partition by entity) as heading_rows
    from cells
    where column_number = 1 and norm in ('kod powiatu', 'powiat', 'województwo')
),

source_line as (
    select
        c.entity,
        c.dataset_id,
        c.v as source_note,
        nullif(regexp_extract(c.v, 'MZ-11\s+([0-9]{4})', 1), '') as mz11_year,
        nullif(regexp_extract(c.v, 'rok szkolny\s+([0-9]{4})/[0-9]{4}', 1), '') as school_year_from
    from cells as c
    inner join heading_row as h on c.entity = h.entity and h.heading_rows = 1
    where c.column_number = 1 and c.norm like 'źródło%' and c.row_number < h.heading_row_number
),

dataset_year as (
    select
        dataset_id,
        cast(
            case
                when count(distinct mz11_year) = 1 then min(mz11_year)
                when count(distinct mz11_year) = 0 and count(distinct school_year_from) = 1 then min(school_year_from)
            end as integer
        ) as report_year
    from source_line
    group by dataset_id
),

rows_below as (
    select
        c.*,
        h.heading_row_number
    from cells as c
    inner join heading_row as h on c.entity = h.entity and h.heading_rows = 1
    where c.row_number > h.heading_row_number
),

area_rows as (
    select
        entity,
        row_number,
        case
            when norm = 'polska' then 'PL'
            when regexp_full_match(v, '[0-9]{3,4}') then lpad(v, 4, '0')
            when norm in (
                'dolnośląskie', 'kujawsko-pomorskie', 'lubelskie', 'lubuskie', 'łódzkie', 'małopolskie',
                'mazowieckie', 'opolskie', 'podkarpackie', 'podlaskie', 'pomorskie', 'śląskie', 'świętokrzyskie',
                'warmińsko-mazurskie', 'wielkopolskie', 'zachodniopomorskie'
            ) then upper(v)
        end as area_code,
        v as area_label
    from rows_below
    where column_number = 1
),

heading_text as (
    select
        c.entity,
        c.column_number,
        c.value_text as column_heading,
        lower(strip_accents(replace(replace(c.value_text, 'ł', 'l'), 'Ł', 'L'))) as k0
    from cells as c
    inner join heading_row as h on c.entity = h.entity and c.row_number = h.heading_row_number and h.heading_rows = 1
    where c.column_number > 1
),

heading_fixed as (
    select
        entity,
        column_number,
        column_heading,
        trim(regexp_replace(
            replace(
                replace(replace(replace(k0, 'ucznow', 'uczniow'), 'oporad', 'porad'), 'kyore', 'ktore'),
                'zbiegow', 'zabiegow'
            ),
            '[^a-z0-9]+', ' ', 'g'
        )) as k1
    from heading_text
),

headings as (
    select
        entity,
        column_number,
        column_heading,
        regexp_replace(
            replace(
                replace(replace(k1, 'osobodno', 'osobodni'), 'osobo dni', 'osobodni'),
                'oddziale701', 'oddziale 2701'
            ),
            '([a-z])[0-9]$', '\1'
        ) as heading_key
    from heading_fixed
),

values_ as (
    select
        b.entity,
        b.table_code,
        b.dataset_id,
        b.row_number,
        b.column_number,
        b.v as value_text,
        a.area_code,
        a.area_label,
        b.raw_sha256,
        b.source_version
    from rows_below as b
    left join area_rows as a on b.entity = a.entity and b.row_number = a.row_number
    where b.column_number > 1
)

select
    v.entity,
    v.table_code,
    case when v.table_code like 'school_nurses_%' then 'MZ-06' else 'MZ-11' end as report_form,
    cast(v.dataset_id as integer) as dataset_id,
    y.report_year,
    case
        when v.table_code like 'school_nurses_%' then y.report_year || '/' || (y.report_year + 1)
        else cast(y.report_year as varchar)
    end as period_label,
    s.source_note,
    coalesce(v.area_code, '_UNEXPECTED_ROW_' || v.row_number) as area_code,
    v.area_label,
    case
        when v.area_code = 'PL' then 'country'
        when regexp_full_match(v.area_code, '[0-9]{4}') then 'powiat'
        when v.area_code is not null then 'wojewodztwo'
    end as area_level,
    v.column_number,
    h.column_heading,
    h.heading_key,
    v.value_text,
    case
        when regexp_full_match(v.value_text, '-?[0-9]+([.,][0-9]+)?')
            then cast(replace(v.value_text, ',', '.') as double)
    end as value,
    case
        when v.area_code is null then 'unexpected_row'
        when regexp_full_match(v.value_text, '-?[0-9]+([.,][0-9]+)?') then 'ok'
        else 'unparsed'
    end as value_status,
    v.row_number as source_row_number,
    v.raw_sha256,
    v.source_version
from values_ as v
left join headings as h on v.entity = h.entity and v.column_number = h.column_number
left join dataset_year as y on v.dataset_id = y.dataset_id
left join source_line as s on v.entity = s.entity
