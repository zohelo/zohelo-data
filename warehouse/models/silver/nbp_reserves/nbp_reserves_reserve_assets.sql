{# NBP official reserve assets (register PLG-046): every value of the sheets PLN, EUR and USD of rez_m.xlsx (entity
   reserve_assets_monthly) and rez_y.xlsx (reserve_assets_annual) in bronze.nbp_reserves_cells
   (ingestion/to_bronze/nbp_reserves/load.py), newest Landing copy.
   Grain: entity x sheet_name x component_code x period_date (one frequency per entity: M or A).
   Layout (layout probe 46549148928, files of 19 Nov 2026 and 7 Jan 2026), the same on the three currency sheets:
   - rez_m: months across the columns from column 2 (January 1998). The month row names each month 'Polish /
     English' (column 2 'Styczeń / January'; the slash and spaces vary, 'Grudzień December'); a '*' marks
     preliminary data ('Listopad*/ November*'). The row above it holds the year at the first column of its twelve
     months (a number, 1998 to 2026); above each year's last column, the unit 'w mln PLN / mn PLN'. Below, one row
     per component, its name 'Polish / English' in column 1 with footnote marks ('Official Reserve Assets 1/, 2/',
     'Monetary Gold', 'SDRs 3/', 'Reserve Position in the IMF', 'Other reserve assets'); under the data, the
     notes (text in column 1 only). The month of a column is its month name, checked against its place in the
     year (12 columns from the year's first column): a column whose name and place disagree gets no period and
     fails not_null.
   - rez_y: column 1 'Grudzień 1993 / December 1993' (a '*' marks preliminary data) and column 2 the official
     reserve assets at the year end, under the header row 'Miesiąc/rok / Month/Year' whose column 2 names them; the
     unit 'mln PLN / mn PLN' above it.
   The unit text of each sheet must name the sheet's own currency, once (currency_code, else null: not_null fails).
   component_code comes from the English name by a closed list (a renamed or new row gives null and fails
   not_null). Values as stored (million units of the sheet's currency), never converted or rescaled; an empty cell
   is no row (never 0). cell_status 'ok' (a number) or 'unparsed' (text in a value cell, fails accepted_values). #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_reserves', 'nbp_reserves_cells')) }})
    where entity in ('reserve_assets_monthly', 'reserve_assets_annual')
),

units as (  -- 'w mln PLN / mn PLN' (rez_m, above each year) or 'mln PLN / mn PLN' (rez_y)
    select
        entity,
        sheet_name,
        count(distinct regexp_extract(txt, '^(w )?mln ([A-Z]{3}) ?/ ?mn ([A-Z]{3})$', 3)) as unit_texts,
        min(regexp_extract(txt, '^(w )?mln ([A-Z]{3}) ?/ ?mn ([A-Z]{3})$', 3)) as unit_currency
    from cells
    where regexp_full_match(txt, '(w )?mln [A-Z]{3} ?/ ?mn [A-Z]{3}')
    group by all
),

month_rows as (  -- rez_m: the row whose column 2 names January
    select
        sheet_name,
        min(row_number) as month_row
    from cells
    where entity = 'reserve_assets_monthly' and column_number = 2 and contains(lower(txt), 'january')
    group by all
),

years as (  -- rez_m: the year at the first column of its months, one row above the month names
    select
        c.sheet_name,
        c.column_number as year_column,
        cast(c.number_value as integer) as year_number
    from cells as c
    inner join month_rows as m on c.sheet_name = m.sheet_name and c.row_number = m.month_row - 1
    where
        c.entity = 'reserve_assets_monthly'
        and c.column_number > 1
        and c.number_value between 1990 and 2100
        and c.number_value = round(c.number_value)
),

months as (
    select
        c.sheet_name,
        c.column_number,
        c.txt as month_text,
        list_position(
            [
                'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september',
                'october', 'november', 'december'
            ],
            regexp_extract(
                lower(c.txt),
                '(january|february|march|april|may|june|july|august|september|october|november|december)'
            )
        ) as month_number,
        contains(c.txt, '*') as is_preliminary,
        (
            select arg_max(y.year_number, y.year_column)
            from years as y
            where y.sheet_name = c.sheet_name and y.year_column <= c.column_number
        ) as year_number,
        (
            select max(y.year_column)
            from years as y
            where y.sheet_name = c.sheet_name and y.year_column <= c.column_number
        ) as year_column
    from cells as c
    inner join month_rows as m on c.sheet_name = m.sheet_name and c.row_number = m.month_row
    where c.entity = 'reserve_assets_monthly' and c.column_number > 1
),

monthly as (
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        'M' as frequency,
        case
            when mo.month_number = mo.column_number - mo.year_column + 1
                then make_date(mo.year_number, mo.month_number, 1)
        end as period_date,
        coalesce(mo.is_preliminary, false) as is_preliminary,
        l.txt as component_text
    from cells as c
    inner join month_rows as m on c.sheet_name = m.sheet_name and c.row_number > m.month_row
    left join months as mo on c.sheet_name = mo.sheet_name and c.column_number = mo.column_number
    left join cells as l
        on
            c.entity = l.entity
            and c.sheet_name = l.sheet_name
            and c.row_number = l.row_number
            and l.column_number = 1
    where c.entity = 'reserve_assets_monthly' and c.column_number > 1 and c.txt <> ''
),

annual_header as (  -- rez_y: 'Miesiąc/rok / Month/Year' in column 1, the measure's name in column 2
    select
        h.sheet_name,
        min(h.row_number) as header_row
    from cells as h
    where h.entity = 'reserve_assets_annual' and h.column_number = 1 and contains(lower(h.txt), 'month/year')
    group by all
),

annual as (
    select
        c.entity,
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        'A' as frequency,
        make_date(cast(regexp_extract(p.txt, 'December\*? *((19|20)[0-9]{2})', 1) as integer), 1, 1) as period_date,
        contains(p.txt, '*') as is_preliminary,
        n.txt as component_text
    from cells as c
    inner join annual_header as h on c.sheet_name = h.sheet_name and c.row_number > h.header_row
    left join cells as p
        on
            c.entity = p.entity
            and c.sheet_name = p.sheet_name
            and c.row_number = p.row_number
            and p.column_number = 1
            and regexp_matches(p.txt, 'December\*? *(19|20)[0-9]{2}$')
    left join cells as n
        on
            c.entity = n.entity
            and c.sheet_name = n.sheet_name
            and h.header_row = n.row_number
            and c.column_number = n.column_number
    where c.entity = 'reserve_assets_annual' and c.column_number > 1 and c.txt <> ''
),

data_cells as (
    select * from monthly
    union all
    select * from annual
),

labelled as (
    select
        d.*,
        -- the English name: after the slash, without the footnote marks ('Official Reserve Assets 1/, 2/')
        lower(regexp_extract(d.component_text, '/ *([A-Za-z][A-Za-z ]*[A-Za-z])( +[0-9]+/,?)* *$', 1))
            as component_english
    from data_cells as d
)

select
    l.entity,
    l.sheet_name,
    case when u.unit_texts = 1 and u.unit_currency = l.sheet_name then l.sheet_name end as currency_code,
    case l.component_english
        when 'official reserve assets' then 'total'
        when 'monetary gold' then 'gold'
        when 'sdrs' then 'sdr'
        when 'reserve position in the imf' then 'imf_reserve_position'
        when 'other reserve assets' then 'other'
    end as component_code,
    l.component_text,
    l.frequency,
    l.period_date,
    case l.frequency when 'M' then strftime(l.period_date, '%Y-%m') else strftime(l.period_date, '%Y') end
        as period_label,
    'mln_' || lower(u.unit_currency) as unit_code,
    l.number_value as value,
    l.is_preliminary,
    case when l.number_value is not null then 'ok' else 'unparsed' end as cell_status,
    l.txt as value_text,
    l.row_number as source_row,
    l.column_number as source_column,
    l.source_version,
    l.raw_sha256
from labelled as l
left join units as u on l.entity = u.entity and l.sheet_name = u.sheet_name
