{# NBP core inflation indices (register PLG-035): every value of the three sheets of core.xlsx in
   bronze.nbp_prices_cells (ingestion/to_bronze/nbp_prices/load.py), newest Landing copy.
   Grain: sheet_name x index_code x base_code x period_date (one frequency per sheet).
   Layout (layout probes 46538497566 and 46538939416, file of 14 Oct 2026), the same on the three sheets:
   - column 1 holds the period: monthly_data a date-formatted serial (the month's first day, from January 2001),
     quarterly_data the text 'YYYYQn' (from 2001Q1), annual_data the year as a number (from 2001); the first row
     with a period is the first data row;
   - two rows above it, each value column names its index ('CPI', 'net of administered prices', 'net of most
     volatile prices', 'net of food and energy prices', '15% trimmed mean'); one row above it, the base: one text at
     the first column of its group, covering the columns to its right up to the next base ('corresponding month of
     previous year = 100' and 'previous month = 100'; the quarterly pair; 'annual average' on annual_data, the
     annual average index with the previous year = 100);
   - row 1 holds the title 'Core inflation indices', a row under the data the source note (no period: not a value).
   index_code and base_code come from these texts by a closed list; a text outside it gives null and fails
   not_null, so a renamed or moved heading stops the build instead of feeding another series. Values as stored
   (index, base period = 100), never rescaled; an empty cell is no row (never 0). cell_status 'ok' (a number) or
   'unparsed' (text in a value cell, fails accepted_values). #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        cell_type,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        cell_type = 'n'
        and contains(lower(coalesce(number_format, '')), 'yy')
        and not contains(coalesce(number_format, ''), '#') as is_date,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_prices', 'nbp_prices_cells')) }})
    where entity = 'core_inflation'
),

periods as (  -- column 1: one row per period
    select
        sheet_name,
        row_number,
        case sheet_name
            when 'monthly_data' then 'M'
            when 'quarterly_data' then 'Q'
            when 'annual_data' then 'A'
        end as frequency,
        case
            when sheet_name = 'monthly_data' and is_date and number_value between 1 and 2958465
                then cast(date_trunc('month', date '1899-12-30' + cast(round(number_value) as integer)) as date)
            when sheet_name = 'quarterly_data' and regexp_full_match(txt, '(19|20)[0-9]{2}Q[1-4]')
                then make_date(
                    cast(left(txt, 4) as integer), (cast(right(txt, 1) as integer) - 1) * 3 + 1, 1
                )
            when sheet_name = 'annual_data' and not is_date and regexp_full_match(txt, '(19|20)[0-9]{2}(\.0+)?')
                then make_date(cast(left(txt, 4) as integer), 1, 1)
        end as period_date
    from cells
    where column_number = 1
),

data_rows as (
    select *
    from periods
    where period_date is not null
),

sheets as (
    select
        sheet_name,
        min(row_number) as first_row
    from data_rows
    group by all
),

index_labels as (  -- two rows above the first data row
    select
        c.sheet_name,
        c.column_number,
        c.txt as index_label
    from cells as c
    inner join sheets as s on c.sheet_name = s.sheet_name and c.row_number = s.first_row - 2
    where c.column_number > 1 and c.txt <> ''
),

base_starts as (  -- one row above the first data row: a base text at the first column of its group
    select
        c.sheet_name,
        c.column_number,
        c.txt as base_label
    from cells as c
    inner join sheets as s on c.sheet_name = s.sheet_name and c.row_number = s.first_row - 1
    where c.column_number > 1 and c.txt <> ''
),

columns_labelled as (
    select
        i.sheet_name,
        i.column_number,
        i.index_label,
        (
            select arg_max(b.base_label, b.column_number)
            from base_starts as b
            where b.sheet_name = i.sheet_name and b.column_number <= i.column_number
        ) as base_label
    from index_labels as i
),

data_cells as (
    select
        c.sheet_name,
        c.column_number,
        c.row_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        d.frequency,
        d.period_date
    from cells as c
    inner join data_rows as d on c.sheet_name = d.sheet_name and c.row_number = d.row_number
    where c.column_number > 1 and c.txt <> ''
)

select
    d.sheet_name,
    case lower(l.index_label)
        when 'cpi' then 'cpi'
        when 'net of administered prices' then 'excl_administered'
        when 'net of most volatile prices' then 'excl_volatile'
        when 'net of food and energy prices' then 'excl_food_energy'
        when '15% trimmed mean' then 'trimmed_mean_15'
    end as index_code,
    l.index_label,
    case
        when lower(l.base_label) in (
            'corresponding month of previous year = 100', 'corresponding quarter of previous year = 100'
        ) and d.frequency in ('M', 'Q') then 'py'
        when lower(l.base_label) = 'annual average' and d.frequency = 'A' then 'py'
        when lower(l.base_label) = 'previous month = 100' and d.frequency = 'M' then 'pp'
        when lower(l.base_label) = 'previous quarter = 100' and d.frequency = 'Q' then 'pp'
    end as base_code,
    l.base_label,
    case
        when lower(l.base_label) like 'previous%' then 'index_pp_100'
        when l.base_label is not null then 'index_py_100'
    end as unit_code,
    d.frequency,
    d.period_date,
    case d.frequency
        when 'M' then strftime(d.period_date, '%Y-%m')
        when 'Q' then strftime(d.period_date, '%Y') || 'Q' || cast(quarter(d.period_date) as varchar)
        else strftime(d.period_date, '%Y')
    end as period_label,
    d.number_value as value,
    case when d.number_value is not null then 'ok' else 'unparsed' end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join columns_labelled as l on d.sheet_name = l.sheet_name and d.column_number = l.column_number
