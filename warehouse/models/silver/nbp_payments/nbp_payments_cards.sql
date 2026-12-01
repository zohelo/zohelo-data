{# NBP payment cards, card transactions, ATMs and acquiring (register PLG-045): every value of the five payment-card
   workbooks in bronze.nbp_payments_cells, newest Landing copy, quarterly and annual sheets.
   Grain: entity x frequency x item_code x period_date.
   Layout (layout probe 46562110939, files of 4 Nov and 17 Sep 2026): every sheet is wide. The header row is the first
   row with period labels ('1998 Q4' ... in a quarterly sheet, '1998' ... in an annual one); the columns left of the
   first period hold the item text, one outline level per column (column 1, 2, 3), plus, in some sheets, the unit of
   the row ('in PLN' or '%') and a numbering ('1.', '2.') that is not an item. A row's item is its deepest text; its
   parent is the nearest item at or above it with a lower level (the ATM sheets print the parent and the first child
   in one row). Two kinds of rows hang off the row above instead:
   - 'Inside / Outside the territory of Poland' (transactions): under the nearest item above at any level;
   - 'Share in %' / 'in %': the share of the row above in its parent, unit per cent.
   Item texts are read lower case without footnote markers ('4)', '***'), notes after a line break and trailing ':'.
   item_code is a slug of the item path ('debit_cards__cash_transactions__domestic'), checked against a closed list
   (accepted_values), so a renamed or new row fails instead of loading under a new code; never from a row position.
   The acquiring sheet's 2023Q2 cell for merchants with POS terminals for mobile payments holds a stray '`' instead
   of a number: like ' - ', no row.
   Units: 'in PLN' rows pln (zloty, as published, not millions), share rows and '%' rows pct, the ATM value rows pln
   (the ATM workbook prints no unit; the values, PLN 37.3 billion of withdrawals in 2004Q4 for 117.6 million
   withdrawals, are zloty), every other row a count (number). ' - ' (not collected for that period) is no row, never 0.
   Values as stored, never rescaled; the float noise of the sheets (8290037.9999999991) is kept as stored. The ATM
   counts from 2024Q1 are not comparable with earlier ones (the sheet's note 3: a new reporting obligation removed
   double counting; 20,875 ATMs at the end of 2023 on the new basis). cell_status 'ok', 'unparsed' (other text in a
   value cell) or 'unplaced' (a number in a row without an item); the last two fail accepted_values. #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        trim(split_part(value_text, chr(10), 1)) as first_line,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_payments', 'nbp_payments_cells')) }})
    where entity in ('cards', 'card_transactions_number', 'card_transactions_value', 'atms', 'acquiring')
),

period_cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        txt
    from cells
    where regexp_full_match(txt, '(19|20)\d{2}( Q[1-4])?')
),

headers as (  -- the first row of a sheet with period labels
    select
        entity,
        sheet_name,
        min(row_number) as header_row
    from period_cells
    group by all
),

period_columns as (
    select
        p.entity,
        p.sheet_name,
        p.column_number,
        p.txt as period_text,
        case when p.txt like '% Q%' then 'Q' else 'A' end as frequency,
        make_date(
            cast(left(p.txt, 4) as integer),
            case when p.txt like '% Q%' then 3 * cast(right(p.txt, 1) as integer) - 2 else 1 end,
            1
        ) as period_date
    from period_cells as p
    inner join headers as h on p.entity = h.entity and p.sheet_name = h.sheet_name and p.row_number = h.header_row
),

first_period as (
    select
        entity,
        sheet_name,
        min(column_number) as first_column
    from period_columns
    group by all
),

label_cells as (  -- text left of the first period column under the header: items, units, numbering
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        lower(trim(regexp_replace(regexp_replace(regexp_replace(
            c.first_line, '(\s*\d\))+\s*$|\*+\s*$', ''
        ), ':\s*$', ''), '^-\s*', ''))) as label
    from cells as c
    inner join headers as h on c.entity = h.entity and c.sheet_name = h.sheet_name and c.row_number > h.header_row
    inner join first_period as f on c.entity = f.entity and c.sheet_name = f.sheet_name
    where c.column_number < f.first_column and c.txt <> ''
),

row_units as (
    select
        entity,
        sheet_name,
        row_number,
        max(case txt when 'in PLN' then 'pln' when '%' then 'pct' end) as unit_marker
    from label_cells
    where txt in ('in PLN', '%')
    group by all
),

texts as (  -- item texts, one per row and level
    select
        entity,
        sheet_name,
        row_number,
        column_number - 1 as level,
        label,
        case
            when label in ('share in %', 'in %') then 'share'
            when regexp_matches(label, '^(inside|outside) the territory of poland') then 'territory'
            else 'item'
        end as kind
    from label_cells
    where txt not in ('in PLN', '%') and not regexp_full_match(txt, '\d+\.') and label <> ''
),

own as (  -- each row's own text: the deepest one
    select
        entity,
        sheet_name,
        row_number,
        arg_max(label, level) as label,
        arg_max(kind, level) as kind,
        max(level) as level
    from texts
    group by all
),

level_0 as (
    select
        *,
        label as item_path
    from own
    where kind = 'item' and level = 0
),

level_1_parent as (
    select
        o.entity,
        o.sheet_name,
        o.row_number,
        arg_max(t.label, t.row_number) as parent_path
    from own as o
    inner join texts as t
        on
            o.entity = t.entity
            and o.sheet_name = t.sheet_name
            and o.row_number >= t.row_number
            and t.level = 0
            and t.kind = 'item'
    where o.kind = 'item' and o.level = 1
    group by all
),

level_1 as (
    select
        o.*,
        coalesce(p.parent_path || ' / ', '') || o.label as item_path
    from own as o
    left join level_1_parent as p
        on o.entity = p.entity and o.sheet_name = p.sheet_name and o.row_number = p.row_number
    where o.kind = 'item' and o.level = 1
),

upper_items as (
    select * from level_0
    union all
    select * from level_1
),

level_2_parent as (
    select
        o.entity,
        o.sheet_name,
        o.row_number,
        arg_max(u.item_path, u.row_number) as parent_path
    from own as o
    inner join upper_items as u
        on o.entity = u.entity and o.sheet_name = u.sheet_name and o.row_number >= u.row_number
    where o.kind = 'item' and o.level = 2
    group by all
),

level_2 as (
    select
        o.*,
        coalesce(p.parent_path || ' / ', '') || o.label as item_path
    from own as o
    left join level_2_parent as p
        on o.entity = p.entity and o.sheet_name = p.sheet_name and o.row_number = p.row_number
    where o.kind = 'item' and o.level = 2
),

items as (
    select * from upper_items
    union all
    select * from level_2
),

territory_parent as (  -- under the nearest item above
    select
        o.entity,
        o.sheet_name,
        o.row_number,
        arg_max(i.item_path, i.row_number) as parent_path
    from own as o
    inner join items as i on o.entity = i.entity and o.sheet_name = i.sheet_name and o.row_number > i.row_number
    where o.kind = 'territory'
    group by all
),

placed as (
    select * from items
    union all
    select
        o.*,
        p.parent_path || ' / ' || o.label as item_path
    from own as o
    inner join territory_parent as p
        on o.entity = p.entity and o.sheet_name = p.sheet_name and o.row_number = p.row_number
),

share_parent as (  -- the share of the row directly above
    select
        o.entity,
        o.sheet_name,
        o.row_number,
        arg_max(p.item_path, p.row_number) as parent_path
    from own as o
    inner join placed as p on o.entity = p.entity and o.sheet_name = p.sheet_name and o.row_number > p.row_number
    where o.kind = 'share'
    group by all
),

outline as (
    select * from placed
    union all
    select
        o.*,
        p.parent_path || ' / share' as item_path
    from own as o
    inner join share_parent as p
        on o.entity = p.entity and o.sheet_name = p.sheet_name and o.row_number = p.row_number
),

paths as (
    select
        a.entity,
        a.sheet_name,
        a.row_number,
        a.kind,
        a.item_path,
        u.unit_marker,
        trim(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
            a.item_path,
            'goods / services', 'goods and services'
        ),
        'inside the territory of poland', 'domestic', 'g'),
        'outside the territory of poland', 'abroad', 'g'),
        '\s*\((automated teller machine|cash deposit machine|e\.g\. balance request|cnp)\)', '', 'g'),
        'terminale pos', 'pos terminals'),
        ' / ', '__', 'g'), '_') as path_text
    from outline as a
    left join row_units as u on a.entity = u.entity and a.sheet_name = u.sheet_name and a.row_number = u.row_number
),

rows_ as (
    select
        entity,
        sheet_name,
        row_number,
        item_path,
        trim(regexp_replace(regexp_replace(lower(path_text), '[^a-z0-9_]+', '_', 'g'), '_{3,}', '__', 'g'), '_')
            as item_code,
        case
            when kind = 'share' or unit_marker = 'pct' then 'pct'
            when unit_marker = 'pln' then 'pln'
            when entity = 'atms' and item_path like 'value of transactions /%' then 'pln'
            when entity = 'card_transactions_value' then null  -- every row prints its unit: none is a gap
            when entity = 'acquiring' and item_path like 'value of transactions%' then null
            else 'number'
        end as unit_code
    from paths
),

data_cells as (
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        p.frequency,
        p.period_text,
        p.period_date
    from cells as c
    inner join period_columns as p
        on c.entity = p.entity and c.sheet_name = p.sheet_name and c.column_number = p.column_number
    inner join headers as h on c.entity = h.entity and c.sheet_name = h.sheet_name and c.row_number > h.header_row
    where c.txt not in ('', '-', '`')
)

select
    d.entity,
    d.sheet_name,
    d.frequency,
    r.item_code,
    r.item_path as item_label,
    r.unit_code,
    d.period_date,
    case
        when d.frequency = 'Q' then strftime(d.period_date, '%Y') || 'Q' || cast(quarter(d.period_date) as varchar)
        else strftime(d.period_date, '%Y')
    end as period_label,
    d.period_text,
    d.number_value as value,
    case
        when r.row_number is null then 'unplaced'
        when d.number_value is not null then 'ok'
        else 'unparsed'
    end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join rows_ as r on d.entity = r.entity and d.sheet_name = r.sheet_name and d.row_number = r.row_number
