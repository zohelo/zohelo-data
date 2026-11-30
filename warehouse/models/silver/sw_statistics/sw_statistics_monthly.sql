{# Prison Service monthly statistics (register PLG-032, sw.gov.pl), Poland, monthly, from the newest copy of each
   landed monthly workbook (bronze.sw_statistics_cells; entity = report month YYYY-MM, a correction workbook being
   the month's newer copy). Grain: entity x table_code x measure_code x breakdown_code x sex_code.
   A table is found by its title in cell A1 of a sheet ("TABL. 1", "TABL. 2.", "TABL. 4 ..."), never by sheet
   position; a workbook with no sheet or several sheets of that title yields nothing for it (the completeness test
   fails). Every value is found by its row label and column header, never by a fixed cell:
     t1_population  "Tymczasowo aresztowani, skazani i ukarani": persons held on the last day of the month, rows
                    OGÓŁEM, Tymczasowo aresztowani (pre-trial detainees), Skazani (convicted), Ukarani (punished,
                    petty offences), each followed by "w tym kobiety" (of which women, sex F); the column under
                    "Stan w dniu" whose date (row 4) is the last day of the report month (the other date column is
                    the previous month, which that month's own workbook gives); the share columns are left out
     t2_districts   "Osadzeni przebywający w poszczególnych okręgach": persons held on the last day of the month by
                    prison-service district (okręg; 15 districts in 2020-2021, 11 later; not voivodeships), row
                    Ogółem = total; columns Razem, Tymczas. Areszt., Skazani, Ukarani; rows down to the chart
                    heading ("Wykres ...")
     t4_capacity    "Ogólne informacje o zaludnieniu": capacity (Pojemność), persons held (Liczba osadzonych) and the
                    occupancy rate in per cent as published (% zaludnienia, unit code pct) on the last day of the
                    month, rows Ewidencyjnie ogółem (registered), miejsca wyłączone z pojemności (places out of use), przebywający poza
                    terenem (held outside the units), Faktycznie ogółem (actual), oddziały mieszkalne (residential
                    wards), pozostałe oddziały (other wards); each column belongs to the row-3 heading at or left of
                    it; footnote rows below the table are left out. A column dated otherwise is not read: the
                    October 2021 workbook dates its capacity column 31.10.2010, so that month has no capacity rows
   Values as published: numbers only. A dash is status none with no value, 'x' not applicable with no value, any
   other text unparsed with no value (the accepted_values test on cell_status fails on it). Empty cells are no rows,
   never zeros. #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        value_text,
        cell_type,
        number_format,
        source_version,
        raw_sha256,
        trim(regexp_replace(replace(value_text, chr(160), ' '), '\s+', ' ', 'g')) as txt
    from ({{ xlsx_newest_cells(source('sw_statistics', 'sw_statistics_cells')) }})
),

months as (
    select distinct
        entity,
        cast(strptime(entity || '-01', '%Y-%m-%d') as date) as period_month,
        last_day(cast(strptime(entity || '-01', '%Y-%m-%d') as date)) as month_end
    from cells
    where regexp_matches(entity, '^20[0-9]{2}-(0[1-9]|1[0-2])$')
),

titled as (
    select
        entity,
        sheet_name,
        try_cast(regexp_extract(txt, '^TABL\.\s*([0-9]+)', 1) as integer) as table_no
    from cells
    where row_number = 1 and column_number = 1 and regexp_matches(txt, '^TABL\.\s*[0-9]+')
),

-- exactly one sheet per table and workbook (min() of one name); two sheets of one title is a choice between them,
-- so neither is read and the completeness test fails
table_sheets as (
    select
        entity,
        table_no,
        min(sheet_name) as sheet_name
    from titled
    where table_no in (1, 2, 4)
    group by entity, table_no
    having count(*) = 1
),

t as (
    select
        c.*,
        s.table_no,
        lower(regexp_replace(c.txt, '\s*[0-9]+\)$', '')) as label_l,
        regexp_replace(c.txt, '\s', '', 'g') as compact
    from cells as c
    inner join table_sheets as s on c.entity = s.entity and c.sheet_name = s.sheet_name
),

vals as (
    select
        *,
        case
            when regexp_matches(compact, '^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$') then cast(compact as double)
        end as value,
        case
            when regexp_matches(compact, '^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$') then 'ok'
            when compact in ('-', '–', '—') then 'none'
            when lower(compact) = 'x' then 'not_applicable'
            else 'unparsed'
        end as cell_status
    from t
),

-- row-4 dates of tables 1 and 4: an Excel serial number in a date format, or the text dd.mm.yyyy
header_dates as (
    select
        entity,
        table_no,
        column_number,
        case
            when regexp_matches(compact, '^[0-9]{5}$') and regexp_matches(lower(coalesce(number_format, '')), '[dmy]')
                then cast(date '1899-12-30' + to_days(cast(compact as integer)) as date)
            when regexp_matches(compact, '^[0-9]{2}\.[0-9]{2}\.[0-9]{4}$')
                then cast(strptime(compact, '%d.%m.%Y') as date)
        end as header_date
    from t
    where table_no in (1, 4) and row_number = 4
),

-- row-3 headings of tables 1, 2 and 4: each column belongs to the heading at or left of it
groups as (
    select
        entity,
        table_no,
        column_number,
        label_l
    from t
    where row_number = 3 and column_number >= 3
),

columns_of as (
    select
        h.entity,
        h.table_no,
        h.column_number,
        h.header_date,
        g.label_l as group_label
    from header_dates as h
    asof join groups as g
        on h.entity = g.entity and h.table_no = g.table_no and h.column_number >= g.column_number
),

month_columns as (
    select
        c.entity,
        c.table_no,
        c.column_number,
        case
            when c.table_no = 1 and c.group_label = 'stan w dniu' then 'stock'
            when c.table_no = 4 and c.group_label = 'pojemność w dniu' then 'capacity'
            when c.table_no = 4 and c.group_label = 'liczba osadzonych w dniu' then 'held'
            when c.table_no = 4 and c.group_label = '% zaludnienia w dniu' then 'occupancy'
        end as group_code
    from columns_of as c
    inner join months as m on c.entity = m.entity and c.header_date = m.month_end
),

t1_rows as (
    select
        entity,
        row_number,
        case label_l
            when 'ogółem' then 'total'
            when 'tymczasowo aresztowani' then 'pretrial'
            when 'skazani' then 'convicted'
            when 'ukarani' then 'punished'
        end as measure_code
    from t
    where
        table_no = 1 and column_number = 1 and row_number between 5 and 13
        and label_l in ('ogółem', 'tymczasowo aresztowani', 'skazani', 'ukarani')
),

-- "w tym kobiety" is the row right after its category, label in column B
t1_women as (
    select
        r.entity,
        w.row_number,
        r.measure_code
    from t1_rows as r
    inner join t as w
        on
            r.entity = w.entity and w.table_no = 1 and w.row_number = r.row_number + 1 and w.column_number = 2
            and w.label_l = 'w tym kobiety'
),

t1 as (
    select
        't1_population' as table_code,
        r.measure_code,
        'total' as breakdown_code,
        r.sex_code,
        'persons' as unit_code,
        v.*
    from (
        select
            *,
            'T' as sex_code
        from t1_rows
        union all
        select
            *,
            'F' as sex_code
        from t1_women
    ) as r
    inner join month_columns as mc on r.entity = mc.entity and mc.table_no = 1 and mc.group_code = 'stock'
    inner join vals as v
        on r.entity = v.entity and v.table_no = 1 and r.row_number = v.row_number and mc.column_number = v.column_number
),

t2_columns as (
    select
        entity,
        column_number,
        case label_l
            when 'razem' then 'total'
            when 'tymczas.' then 'pretrial'
            when 'skazani' then 'convicted'
            when 'ukarani' then 'punished'
        end as measure_code
    from groups
    where table_no = 2 and label_l in ('razem', 'tymczas.', 'skazani', 'ukarani')
),

t2_end as (
    select
        entity,
        min(row_number) as chart_row
    from t
    where table_no = 2 and column_number = 1 and starts_with(label_l, 'wykres')
    group by entity
),

t2_rows as (
    select
        d.entity,
        d.row_number,
        case when d.label_l = 'ogółem' then 'total' else d.txt end as breakdown_code
    from t as d
    inner join t2_end as e on d.entity = e.entity
    where d.table_no = 2 and d.column_number = 1 and d.row_number between 5 and e.chart_row - 1
),

t2 as (
    select
        't2_districts' as table_code,
        c.measure_code,
        r.breakdown_code,
        'T' as sex_code,
        'persons' as unit_code,
        v.*
    from t2_rows as r
    inner join t2_columns as c on r.entity = c.entity
    inner join vals as v
        on r.entity = v.entity and v.table_no = 2 and r.row_number = v.row_number and c.column_number = v.column_number
),

t4_rows as (
    select
        entity,
        row_number,
        case
            when label_l = 'ewidencyjnie ogółem' then 'registered'
            when starts_with(label_l, 'miejsca wyłączone z pojemno') then 'out_of_use'
            when starts_with(label_l, 'przebywający poza terenem') then 'held_outside'
            when label_l = 'faktycznie ogółem' then 'actual'
            when label_l = 'oddziały mieszkalne' then 'residential'
            when label_l = 'pozostałe oddziały' then 'other_wards'
        end as row_code
    from t
    where table_no = 4 and column_number in (2, 3) and row_number between 5 and 11
),

t4 as (
    select
        't4_capacity' as table_code,
        mc.group_code || '_' || r.row_code as measure_code,
        'total' as breakdown_code,
        'T' as sex_code,
        case mc.group_code when 'capacity' then 'places' when 'held' then 'persons' else 'pct' end as unit_code,
        v.*
    from t4_rows as r
    inner join month_columns as mc on r.entity = mc.entity and mc.table_no = 4 and mc.group_code is not null
    inner join vals as v
        on r.entity = v.entity and v.table_no = 4 and r.row_number = v.row_number and mc.column_number = v.column_number
    where r.row_code is not null
),

unioned as (
    select * from t1
    union all by name
    select * from t2
    union all by name
    select * from t4
)

select
    m.period_month,
    m.month_end as stock_date,
    u.table_code,
    u.measure_code,
    u.breakdown_code,
    u.sex_code,
    u.unit_code,
    u.value,
    u.value_text,
    u.cell_status,
    u.entity,
    u.sheet_name,
    u.row_number as source_row,
    u.column_number as source_column,
    u.source_version,
    u.raw_sha256
from unioned as u
inner join months as m on u.entity = m.entity
