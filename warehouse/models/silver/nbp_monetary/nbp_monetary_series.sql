{# NBP monetary and banking statistics (registers PLG-004, PLG-005): every value of the eight workbooks of
   bronze.nbp_monetary_cells (ingestion/to_bronze/nbp_monetary/load.py), newest Landing copy of each.
   Grain: entity x sheet_name x table_no x item_code x item_label x period_date.
   Layout (Dev probes 46403910860, 46404337830, 46404969750; files of 18-23 Nov 2026), the same on every data sheet:
   - column 1 holds the month (a date-formatted serial, the month's last day), one row per month from December
     1996 (the growth and change sheets from 2004 and 2005); the first such row is the first data row;
   - the row right above it numbers the item columns as NBP publishes them (1, 2, 3, ...; the Divisia sheet writes
     M0 ... M3): that text is item_code, the item's identifier, never the column position. NBP repeats a number
     in five bank sheets (B_N_GD, B_N_OP, B_N_PI, B_N_INIEK: the totals numbered 3-5 again after 'Loans' 1-3 and
     'Other claims' 4; B_N_SK likewise), so an item is its code and its label together, and code_repeated marks
     the codes printed on more than one column of a table (kept as published, never renumbered);
   - some sheets hold a second table (accrued interest) with its own title in rows 1-2, its own 'Period' column of
     the same months (left or right of its items) and its own numbering, which may repeat the first table's codes:
     table_no counts the title columns at or left of the item column (1 or 2), table_title is the nearest title at
     or left of it ("... - stocks in PLN million", "... - monthly changes in PLN million", "... - annual growth
     rates"); unit_code: 'mln_pln' or 'pct';
   - item_label: the headings of the rows between the title and the numbering row that cover the column, top to
     bottom, joined with ' > ' (a heading covers the columns of its merged area, Bronze rows of cell_type 'merge').
     Labels are descriptive: a total and its components can share words, item_code keeps them apart. A sheet
     without heading rows (the M0-M3 sheet) is labelled by its codes.
   Values as stored (PLN million or per cent, no rescaling). cell_status: 'ok' (a number), 'not_available' (the
   published 'n/a'), 'unparsed' (other text), 'unplaced' (a value cell under no numbered column) or
   'period_mismatch' (a side table's month differs from column 1): the last three fail accepted_values, so a
   changed layout stops the build instead of loading or dropping values silently. A side table's period column
   (equal to column 1) and the footnote 'n/a - category not available' are layout, not values. #}
with raw as (
    select *
    from ({{ xlsx_newest_cells(source('nbp_monetary', 'nbp_monetary_cells')) }})
),

cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        cell_type,
        value_text,
        number_format,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        cell_type = 'n'
        and contains(lower(coalesce(number_format, '')), 'yy')
        and not contains(coalesce(number_format, ''), '#') as is_date,
        source_version,
        raw_sha256
    from raw
    where cell_type <> 'merge'
),

merged_areas as (  -- 'B5:K5' at its top-left cell: the columns and rows it covers
    select
        entity,
        sheet_name,
        row_number as top_row,
        column_number as left_column,
        cast(regexp_extract(value_text, ':[A-Z]+([0-9]+)$', 1) as integer) as bottom_row,
        regexp_extract(value_text, ':([A-Z]+)[0-9]+$', 1) as letters
    from raw
    where cell_type = 'merge'
),

merged_spans as (
    select
        entity,
        sheet_name,
        top_row,
        left_column,
        bottom_row,
        case
            when length(letters) = 1 then ascii(letters) - 64
            when length(letters) = 2 then (ascii(substr(letters, 1, 1)) - 64) * 26 + ascii(substr(letters, 2, 1)) - 64
            else
                (ascii(substr(letters, 1, 1)) - 64) * 676 + (ascii(substr(letters, 2, 1)) - 64) * 26
                + ascii(substr(letters, 3, 1)) - 64
        end as right_column
    from merged_areas
),

months as (  -- column 1: one row per month
    select
        entity,
        sheet_name,
        row_number,
        cast(date '1899-12-30' + cast(round(number_value) as integer) as date) as period_end
    from cells
    where column_number = 1 and is_date and number_value between 1 and 2958465
),

sheets as (
    select
        entity,
        sheet_name,
        min(row_number) as first_row
    from months
    group by all
),

period_columns as (  -- a side table's 'Period' column: a date in the first data row right of column 1
    select
        c.entity,
        c.sheet_name,
        c.column_number
    from cells as c
    inner join sheets as s on c.entity = s.entity and c.sheet_name = s.sheet_name and c.row_number = s.first_row
    where c.column_number > 1 and c.is_date
),

titles as (  -- rows 1-2: one title per table, at the table's first column
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        txt
    from cells
    where row_number <= 2 and txt <> '' and number_value is null
),

items as (  -- the numbering row; table_no counts the title columns at or left of the item column
    select
        c.entity,
        c.sheet_name,
        c.column_number,
        regexp_replace(c.txt, '\.0+$', '') as item_code,
        (
            select count(distinct t.column_number)
            from titles as t
            where t.entity = c.entity and t.sheet_name = c.sheet_name and t.column_number <= c.column_number
        ) as table_no
    from cells as c
    inner join sheets as s on c.entity = s.entity and c.sheet_name = s.sheet_name and c.row_number = s.first_row - 1
    where c.column_number > 1 and c.txt <> ''
),

item_titles as (
    select
        i.entity,
        i.sheet_name,
        i.column_number,
        arg_max(t.txt, t.column_number * 10 + t.row_number) as table_title
    from items as i
    inner join titles as t
        on i.entity = t.entity and i.sheet_name = t.sheet_name and i.column_number >= t.column_number
    group by all
),

headings as (  -- heading cells between the titles and the numbering row, with the columns they cover
    select
        h.entity,
        h.sheet_name,
        h.row_number,
        h.column_number,
        h.txt,
        coalesce(m.right_column, h.column_number) as right_column
    from cells as h
    inner join sheets as s on h.entity = s.entity and h.sheet_name = s.sheet_name
    left join merged_spans as m
        on
            h.entity = m.entity and h.sheet_name = m.sheet_name
            and h.row_number = m.top_row and h.column_number = m.left_column
    where
        h.row_number > 2 and h.row_number < s.first_row - 1
        and h.txt <> '' and lower(h.txt) not in ('period', 'okres')
),

item_labels as (
    select
        i.entity,
        i.sheet_name,
        i.column_number,
        string_agg(h.txt, ' > ' order by h.row_number, h.column_number) as item_label
    from items as i
    inner join headings as h
        on
            i.entity = h.entity and i.sheet_name = h.sheet_name
            and i.column_number between h.column_number and h.right_column
    group by all
),

data_cells as (  -- every cell right of column 1 in a month row
    select
        c.*,
        m.period_end
    from cells as c
    inner join months as m on c.entity = m.entity and c.sheet_name = m.sheet_name and c.row_number = m.row_number
    where c.column_number > 1
),

placed as (
    select
        d.entity,
        d.sheet_name,
        coalesce(i.table_no, 0) as table_no,
        coalesce(i.item_code, 'column ' || d.column_number) as item_code,
        d.period_end,
        d.row_number as source_row,
        d.column_number as source_column,
        d.number_value,
        d.value_text,
        d.source_version,
        d.raw_sha256,
        case
            when i.item_code is null and p.column_number is not null then 'period_mismatch'
            when i.item_code is null then 'unplaced'
            when d.number_value is not null then 'ok'
            when lower(d.txt) = 'n/a' then 'not_available'
            else 'unparsed'
        end as cell_status
    from data_cells as d
    left join items as i
        on d.entity = i.entity and d.sheet_name = i.sheet_name and d.column_number = i.column_number
    left join period_columns as p
        on d.entity = p.entity and d.sheet_name = p.sheet_name and d.column_number = p.column_number
    where
        not (  -- a side table's period column showing the row's month is layout
            p.column_number is not null and d.is_date
            and cast(date '1899-12-30' + cast(round(d.number_value) as integer) as date) = d.period_end
        )
        and not starts_with(lower(d.txt), 'n/a - ')  -- the legend of the 'n/a' marker
)

select
    f.entity,
    f.sheet_name,
    f.table_no,
    f.item_code,
    count(distinct f.source_column) over (
        partition by f.entity, f.sheet_name, f.table_no, f.item_code
    ) > 1 as code_repeated,
    t.table_title,
    coalesce(l.item_label, f.item_code) as item_label,
    case
        when regexp_matches(t.table_title, 'PLN mil') then 'mln_pln'
        when regexp_matches(lower(t.table_title), 'growth rate') then 'pct'
    end as unit_code,
    'M' as frequency,
    f.period_end,
    cast(date_trunc('month', f.period_end) as date) as period_date,
    f.number_value as value,
    f.cell_status,
    f.value_text,
    f.source_row,
    f.source_column,
    f.source_version,
    f.raw_sha256
from placed as f
left join item_titles as t
    on f.entity = t.entity and f.sheet_name = t.sheet_name and f.source_column = t.column_number
left join item_labels as l
    on f.entity = l.entity and f.sheet_name = l.sheet_name and f.source_column = l.column_number
