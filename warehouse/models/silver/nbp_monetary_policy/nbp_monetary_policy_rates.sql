{# NBP central bank interest rates by month (register PLG-042): every value of the table "Central bank interest
   rates" of the yearly workbooks Instrumenty<yy>a.xlsx (2022-2026) in bronze.nbp_monetary_policy_cells, newest
   Landing copy of each year. Grain: item_code x period_date (one value a month).
   Layout (layout probe 46580959728, header dump 46585355090; the same in all five files, one sheet):
   - a row with 'Item' in column 1 and the year in column 2 (merged over the twelve month columns);
   - the row below: the months as Roman numerals I to XII in columns 2 to 13;
   - below, one row per item: its name in column 1 with a footnote number '(1)'...'(5)' (the footnotes under the table
     list the dates the rates changed), its value in per cent per annum for each month that has one; the reserve
     requirement ratios stand under a heading row 'Reserve requirement:' without values, as two items starting '-'
     (item_label 'Reserve requirement on zloty funds ...');
   - the rows 'Interest rates are presented per annum.' and the footnotes have no values.
   A month's value is the rate in force at the end of the month (a change effective on 5 March 2026 shows in March:
   the 2026 file, checked against its footnotes). item_code comes from the item's name by a closed list (null fails
   not_null), never from the row position; the year of the file must equal the year in its entity name, and a month
   heading must be a Roman numeral, or cell_status is not 'ok'. A month not yet published (the rest of the current year)
   is an empty cell, so no row (never 0). The reserve ratio on repo funds is a published 0 (per cent), kept. Values as
   stored (per cent), never rescaled. #}
with cells as (
    select
        entity,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_monetary_policy', 'nbp_monetary_policy_cells')) }})
),

header as (  -- the 'Item' row and its year
    select
        i.entity,
        i.row_number as item_row,
        try_cast(y.txt as integer) as file_year,
        try_cast(regexp_extract(i.entity, '^rates_([0-9]{4})$', 1) as integer) as entity_year
    from cells as i
    left join cells as y on i.entity = y.entity and i.row_number = y.row_number and y.column_number = 2
    where i.column_number = 1 and lower(i.txt) = 'item'
),

months as (
    select
        c.entity,
        c.column_number,
        c.txt as month_text,
        list_position(['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'], c.txt) as month_no
    from cells as c
    inner join header as h on c.entity = h.entity and c.row_number = h.item_row + 1
    where c.column_number between 2 and 13
),

labels as (
    select
        c.entity,
        c.row_number,
        case when regexp_matches(c.txt, '^\s*-') then 'Reserve requirement ' else '' end
        || trim(regexp_replace(regexp_replace(c.txt, '^\s*-\s*', ''), '\s*\(\d\)\s*$', '')) as item_label,
        lower(trim(regexp_replace(regexp_replace(c.txt, '^\s*-\s*', ''), '\s*\(\d\)\s*$', ''))) as label_key
    from cells as c
    inner join header as h on c.entity = h.entity and c.row_number > h.item_row + 1
    where c.column_number = 1
),

items as (
    select
        l.*,
        case
            when l.label_key = 'refinancing rate' then 'refinancing_rate'
            when l.label_key = 'rediscount rate' then 'rediscount_rate'
            when l.label_key = 'lombard rate' then 'lombard_rate'
            when l.label_key = 'deposit rate' then 'deposit_rate'
            when l.label_key = 'discount rate' then 'discount_rate'
            when l.label_key like 'on zloty funds and foreign currency funds held in bank accounts%'
                then 'reserve_ratio_deposits'
            when l.label_key like 'on funds received from repo and sell-buy-back operations%' then 'reserve_ratio_repo'
            when l.label_key = 'interest rate on reserve requirement' then 'required_reserves_rate'
            when l.label_key like 'reference rate%' then 'reference_rate'
        end as item_code
    from labels as l
),

data_cells as (
    select
        c.entity,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256
    from cells as c
    inner join header as h on c.entity = h.entity and c.row_number > h.item_row + 1
    where c.column_number between 2 and 13
)

select
    d.entity,
    i.item_code,
    i.item_label,
    'pct' as unit_code,
    'M' as frequency,
    make_date(h.file_year, m.month_no, 1) as period_date,
    strftime(make_date(h.file_year, m.month_no, 1), '%Y-%m') as period_label,
    d.number_value as value,
    case
        when h.file_year is null or h.file_year <> h.entity_year then 'year_mismatch'
        when m.month_no is null or m.month_no = 0 then 'month_unknown'
        when i.item_code is null then 'unplaced'
        when d.number_value is not null then 'ok'
        else 'unparsed'
    end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
inner join header as h on d.entity = h.entity
left join months as m on d.entity = m.entity and d.column_number = m.column_number
left join items as i on d.entity = i.entity and d.row_number = i.row_number
