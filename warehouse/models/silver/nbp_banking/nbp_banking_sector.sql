{# NBP banking sector financial data (register PLG-037): every value of the banking-sector and OTC derivatives
   workbooks (2018-01 on, monthly) and of the four frozen workbooks of 13 Aug 2018 (2009/2010-2017), newest Landing
   copy in bronze.nbp_banking_cells. Grain: entity x sheet_name x item_path x period_date (one value a period).
   Layout (header dump 46585355090), the same in all 55 data sheets:
   - one cell 'Period' heads the period column (column 1 in the current workbooks, 2 in the frozen ones); below it,
     one row per period 'YYYY-MM', with a trailing '*'...'*****' where the sheet's footnote (the rows under the last
     period, the same marks in the period column) reports a significant change against the period before, i.e. a
     break: kept as period_marker and period_note;
   - the row just above the first period holds the unit ('Stocks in PLN million', also for the income statement, whose
     values are cumulated from January); the rows from 'Period' down to it hold the column headings, nested in merged
     areas (Bronze rows of cell_type 'merge'), whose text stands in the top-left cell only.
   A column's item_path joins its heading in each heading row, top to bottom, with ' > ':
   - the heading of a row at a column is the text of the merged area anchored in that row that covers the column, or
     of the cell itself; an area anchored in a higher row (a heading merged downwards) gives nothing in the rows below;
   - an area without text continues the heading on its left in the same row (NBP leaves 'Large corporations' in
     D3:E4 and its loan types under the empty F3:J3; the frozen sheets do the same with 'At amortised cost');
   - 'of which:' is read with the heading on its left: 'Assets, total, of which', 'Loans and advances, of which';
   - the unit is the nearest unit at or left of the column in the unit row, or the row's only unit.
   item_code = a slug of the sheet ('hist_' for the frozen workbooks) and the first 8 hex digits of the md5 of entity,
   sheet and item_path: a renamed or moved heading gives a new code, never another series' code; unique tests on
   (entity, sheet, item_path, period) and (item_code, period) fail a path that two columns share. frequency per sheet:
   'Q' when every period is a quarter-end month (the frozen sheets Loans-19 to Loans-22), else 'M'. An empty cell is no row (statistical confidentiality,
   the sheets' note; never 0). Values as stored (PLN million), never rescaled. cell_status 'ok', 'unparsed' (text in a
   value cell) or 'unplaced' (a number in a column without heading or unit): the last two fail accepted_values. #}
with newest as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        cell_type,
        value_text,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_banking', 'nbp_banking_cells')) }})
    where entity in (
        'banking_sector', 'otc_derivatives', 'loans_1995', 'liabilities_1995', 'income_1995', 'derivatives_1995'
    )
),

cells as (
    select * exclude (cell_type)
    from newest
    where cell_type <> 'merge' and txt <> ''
),

merged as (  -- every merged range with its top-left text (null when the area holds none)
    select
        m.entity,
        m.sheet_name,
        m.row_number as r1,
        m.column_number as c1,
        cast(regexp_extract(m.value_text, ':[A-Z]+([0-9]+)$', 1) as integer) as r2,
        case length(m.c2_letters)  -- column letters of the range's end ('L' = 12, 'AB' = 28)
            when 1 then ascii(m.c2_letters) - 64
            when 2 then (ascii(m.c2_letters[1]) - 64) * 26 + ascii(m.c2_letters[2]) - 64
            when 3
                then
                    ((ascii(m.c2_letters[1]) - 64) * 26 + ascii(m.c2_letters[2]) - 64) * 26
                    + ascii(m.c2_letters[3]) - 64
        end as c2,
        c.txt
    from (
        select
            *,
            regexp_extract(value_text, ':([A-Z]+)[0-9]+$', 1) as c2_letters
        from newest
        where cell_type = 'merge'
    ) as m
    left join cells as c
        on
            m.entity = c.entity and m.sheet_name = c.sheet_name and m.row_number = c.row_number
            and m.column_number = c.column_number
),

anchor as (  -- the 'Period' cell of each data sheet
    select
        entity,
        sheet_name,
        min(row_number) as period_row,
        min(column_number) as period_col,
        count(*) as n_period_cells
    from cells
    where lower(txt) = 'period'
    group by all
),

period_rows as (
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        regexp_extract(c.txt, '^((19|20)[0-9]{2}-[0-9]{2})', 1) as period_text,
        nullif(regexp_extract(c.txt, '(\*+)$', 1), '') as period_marker
    from cells as c
    inner join anchor as a
        on
            c.entity = a.entity and c.sheet_name = a.sheet_name and c.column_number = a.period_col
            and c.row_number > a.period_row
    where regexp_full_match(c.txt, '(19|20)[0-9]{2}-[0-9]{2}\**')
),

geometry as (
    select
        a.entity,
        a.sheet_name,
        a.period_row,
        a.period_col,
        min(p.row_number) as first_data_row,
        max(p.row_number) as last_data_row,
        min(p.row_number) - 1 as unit_row,
        bool_and(month(strptime(p.period_text || '-01', '%Y-%m-%d')) in (3, 6, 9, 12)) as quarterly
    from anchor as a
    inner join period_rows as p on a.entity = p.entity and a.sheet_name = p.sheet_name
    group by all
),

notes as (  -- the footnotes under the last period: a mark in the period column, its text to the right
    select
        g.entity,
        g.sheet_name,
        c.txt as period_marker,
        any_value(n.txt) as period_note
    from geometry as g
    inner join cells as c
        on
            g.entity = c.entity and g.sheet_name = c.sheet_name and g.period_col = c.column_number
            and g.last_data_row < c.row_number and regexp_full_match(c.txt, '\*+')
    left join cells as n
        on
            c.entity = n.entity and c.sheet_name = n.sheet_name and c.row_number = n.row_number
            and n.column_number = g.period_col + 1
    group by all
),

titles as (  -- the sheet title: the first text above 'Period' that is not the frozen sheets' navigation link
    select
        g.entity,
        g.sheet_name,
        arg_min(c.txt, c.row_number * 1000 + c.column_number) as sheet_title
    from geometry as g
    inner join cells as c
        on g.entity = c.entity and g.sheet_name = c.sheet_name and g.period_row > c.row_number
    where not regexp_matches(lower(c.txt), '^return to navi')
    group by all
),

slots as (  -- per heading or unit row: the merged areas anchored in it and the cells outside any merged area
    select
        m.entity,
        m.sheet_name,
        m.r1 as row_number,
        m.c1,
        m.c2,
        m.txt,
        true as is_merge
    from merged as m
    inner join geometry as g on m.entity = g.entity and m.sheet_name = g.sheet_name
    where m.r1 between g.period_row and g.unit_row and m.c2 > g.period_col
    union all
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number as c1,
        c.column_number as c2,
        c.txt,
        false as is_merge
    from cells as c
    inner join geometry as g on c.entity = g.entity and c.sheet_name = g.sheet_name
    where
        c.row_number between g.period_row and g.unit_row and c.column_number > g.period_col
        and not exists (
            select 1 from merged as m
            where
                m.entity = c.entity and m.sheet_name = c.sheet_name and c.row_number between m.r1 and m.r2
                and c.column_number between m.c1 and m.c2
        )
),

slots_left as (  -- the slot that ends right before each slot in the same row
    select
        s.*,
        l.txt as left_txt
    from slots as s
    left join slots as l
        on s.entity = l.entity and s.sheet_name = l.sheet_name and s.row_number = l.row_number and l.c2 = s.c1 - 1
),

slots_read as (
    select
        *,
        case
            when
                txt is not null and regexp_matches(lower(txt), '^of which') and left_txt is not null
                and not regexp_matches(lower(left_txt), '^of which')
                then left_txt || ', of which'
            else txt
        end as heading
    from slots_left
),

slots_final as (  -- an area without text continues the heading on its left
    select
        s.entity,
        s.sheet_name,
        s.row_number,
        s.c1,
        s.c2,
        coalesce(s.heading, case when s.is_merge then l.heading end) as heading
    from slots_read as s
    left join slots_read as l
        on s.entity = l.entity and s.sheet_name = l.sheet_name and s.row_number = l.row_number and l.c2 = s.c1 - 1
),

value_columns as (
    select distinct
        c.entity,
        c.sheet_name,
        c.column_number
    from cells as c
    inner join period_rows as p
        on c.entity = p.entity and c.sheet_name = p.sheet_name and c.row_number = p.row_number
    inner join geometry as g on c.entity = g.entity and c.sheet_name = g.sheet_name
    where c.column_number > g.period_col
),

paths as (
    select
        v.entity,
        v.sheet_name,
        v.column_number,
        string_agg(s.heading, ' > ' order by s.row_number) as item_path
    from value_columns as v
    inner join geometry as g on v.entity = g.entity and v.sheet_name = g.sheet_name
    inner join slots_final as s
        on
            v.entity = s.entity and v.sheet_name = s.sheet_name and v.column_number between s.c1 and s.c2
            and g.unit_row > s.row_number and s.heading is not null
    group by all
),

unit_slots as (
    select s.*
    from slots_final as s
    inner join geometry as g on s.entity = g.entity and s.sheet_name = g.sheet_name and s.row_number = g.unit_row
    where s.heading is not null
),

units as (
    select
        v.entity,
        v.sheet_name,
        v.column_number,
        coalesce(
            arg_max(u.heading, u.c1) filter (where u.c1 <= v.column_number),
            case when count(distinct u.heading) = 1 then any_value(u.heading) end
        ) as unit_text
    from value_columns as v
    left join unit_slots as u on v.entity = u.entity and v.sheet_name = u.sheet_name
    group by all
),

items as (
    select
        p.entity,
        p.sheet_name,
        p.column_number,
        p.item_path,
        case when p.entity like '%\_1995' escape '\' then 'hist_' else '' end
        || trim(regexp_replace(lower(p.sheet_name), '[^a-z0-9]+', '_', 'g'), '_')
        || '_' || left(md5(p.entity || '|' || p.sheet_name || '|' || p.item_path), 8) as item_code,
        case lower(u.unit_text) when 'stocks in pln million' then 'mln_pln' end as unit_code
    from paths as p
    inner join units as u
        on p.entity = u.entity and p.sheet_name = u.sheet_name and p.column_number = u.column_number
),

data_cells as (
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        try_cast(c.txt as double) as number_value,
        c.source_version,
        c.raw_sha256,
        p.period_text,
        p.period_marker,
        g.quarterly
    from cells as c
    inner join period_rows as p
        on c.entity = p.entity and c.sheet_name = p.sheet_name and c.row_number = p.row_number
    inner join geometry as g on c.entity = g.entity and c.sheet_name = g.sheet_name
    where c.column_number > g.period_col
)

select
    d.entity,
    d.sheet_name,
    t.sheet_title,
    i.item_code,
    i.item_path,
    i.unit_code,
    case when d.quarterly then 'Q' else 'M' end as frequency,
    case
        when d.quarterly then cast(date_trunc('quarter', strptime(d.period_text || '-01', '%Y-%m-%d')) as date)
        else cast(strptime(d.period_text || '-01', '%Y-%m-%d') as date)
    end as period_date,
    case
        when d.quarterly
            then left(d.period_text, 4) || 'Q' || cast(quarter(strptime(d.period_text || '-01', '%Y-%m-%d')) as varchar)
        else d.period_text
    end as period_label,
    d.period_text,
    d.period_marker,
    n.period_note,
    d.number_value as value,
    case
        when i.item_code is null or i.unit_code is null then 'unplaced'
        when d.number_value is not null then 'ok'
        else 'unparsed'
    end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join items as i
    on d.entity = i.entity and d.sheet_name = i.sheet_name and d.column_number = i.column_number
left join titles as t on d.entity = t.entity and d.sheet_name = t.sheet_name
left join notes as n
    on d.entity = n.entity and d.sheet_name = n.sheet_name and d.period_marker = n.period_marker
