{# NBP capital adequacy of the banking sector (register PLG-038, COREP ITS): every value of the sheets Capital_Ratio
   and Own_Funds of capital_adequacy_corep_its.xlsx in bronze.nbp_banking_cells, newest Landing copy.
   Grain: sheet_name x item_code x period_date (one value a quarter).
   Layout (layout probe 46553206750, file of 7 Sep 2026):
   - the header row has 'Period' in column 2; the item names stand in it and in the two rows below: a top-level item
     in the header row, an item under 'of which:' one row below, and its components ('of which:' again) two rows
     below, under the nearest item one row below at or left of their column (Standardised approach and Internal
     ratings based approach under the credit-risk exposure, Basic indicator approach under operational risk, ...);
   - the row after that holds the unit for its column and the columns to its right up to the next unit: 'Stocks in
     PLN million' (column 3) and '%' (the three ratios, column 14);
   - below, one row per quarter: column 2 the quarter-end month as text 'YYYY-MM' (from 2014-03), the values in the
     item columns; under the Own_Funds sheet a note 'Statistical confidentiality ...': a cell left empty for
     confidentiality is no row (never 0). The basic indicator approach prints 0 from 2025-03 (CRR3 abolished it): a
     published zero, kept.
   item_code comes from the item's path text by a closed list per sheet (null fails not_null), never from the column
   position; an item text outside the list, or a number in a column without one, leaves item_code null and fails
   not_null. Own_Funds repeats the CET1 total of Capital_Ratio as its first column; both are kept, one per sheet.
   Values as stored (PLN million, per cent), never rescaled. cell_status 'ok', 'unparsed' (text in a value cell) or
   'unplaced' (a number in a column without an item); the last two fail accepted_values. #}
{%- set credit_risk = 'risk weighted exposure amounts for credit, counterparty credit and dilution risks and free'
    ~ ' deliveries' -%}
{%- set market_risk = 'total risk exposure amount for position, foreign exchange and commodities risks' -%}
with cells as (
    select
        sheet_name,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_banking', 'nbp_banking_cells')) }})
    where entity = 'capital_adequacy' and sheet_name in ('Capital_Ratio', 'Own_Funds')
),

header as (
    select
        sheet_name,
        min(row_number) as header_row
    from cells
    where column_number = 2 and lower(txt) = 'period'
    group by all
),

heading_cells as (  -- the three item rows and the unit row under the header, item columns only
    select
        c.sheet_name,
        c.column_number,
        c.row_number - h.header_row as level,
        c.txt
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name
    where c.row_number between h.header_row and h.header_row + 3 and c.column_number > 2 and c.txt <> ''
),

columns_ as (
    select distinct
        sheet_name,
        column_number
    from heading_cells
    where level <= 2
),

labels as (
    select
        k.sheet_name,
        k.column_number,
        max(case when h.level = 0 and h.column_number = k.column_number then h.txt end) as level_0,
        max(case when h.level = 1 and h.column_number = k.column_number then h.txt end) as level_1,
        max(case when h.level = 2 and h.column_number = k.column_number then h.txt end) as level_2,
        -- the item one row below the header at or left of the column (the parent of a level-2 component)
        arg_max(h.txt, h.column_number) filter (
            where h.level = 1 and h.column_number <= k.column_number and lower(h.txt) <> 'of which:'
        ) as parent_1,
        arg_max(h.txt, h.column_number) filter (where h.level = 3 and h.column_number <= k.column_number) as unit_text
    from columns_ as k
    inner join heading_cells as h on k.sheet_name = h.sheet_name
    group by all
),

paths as (
    select
        sheet_name,
        column_number,
        case
            when level_2 is not null then parent_1 || ' / ' || level_2
            when level_1 is not null and lower(level_1) <> 'of which:' then level_1
            else level_0
        end as item_path,
        unit_text
    from labels
),

item_list as (  -- the closed list: sheet, item path as printed (lower case), item_code
    select * from (
        values
        ('Capital_Ratio', 'own funds', 'own_funds'),
        ('Capital_Ratio', 'common equity tier 1 capital (cet1)', 'cet1_capital'),
        ('Capital_Ratio', 'tier 1 capital (t1)', 'tier1_capital'),
        ('Capital_Ratio', 'total risk exposure amount', 'total_risk_exposure'),
        ('Capital_Ratio', '{{ credit_risk }}', 'rwea_credit'),
        ('Capital_Ratio', '{{ credit_risk }} / standardised approach', 'rwea_credit_sa'),
        ('Capital_Ratio', '{{ credit_risk }} / internal ratings based approach', 'rwea_credit_irb'),
        ('Capital_Ratio', 'total risk exposure amount for operational risk', 'rea_operational'),
        (
            'Capital_Ratio', 'total risk exposure amount for operational risk / basic indicator approach (bia)',
            'rea_operational_bia'
        ),
        ('Capital_Ratio', '{{ market_risk }}', 'rea_market'),
        ('Capital_Ratio', '{{ market_risk }} / standardised approaches', 'rea_market_sa'),
        ('Capital_Ratio', 'total capital ratio', 'total_capital_ratio'),
        ('Capital_Ratio', 'cet1 capital ratio', 'cet1_ratio'),
        ('Capital_Ratio', 't1 capital ratio', 'tier1_ratio'),
        ('Own_Funds', 'common equity tier 1 capital', 'cet1_capital'),
        ('Own_Funds', 'capital instrument eligible as cet 1 capital', 'cet1_instruments'),
        ('Own_Funds', 'retained earnings', 'retained_earnings'),
        ('Own_Funds', 'retained earnings / previous years retainmed earnings', 'retained_earnings_previous_years'),
        ('Own_Funds', 'retained earnings / eligible profit', 'eligible_profit'),
        ('Own_Funds', 'retained earnings / eligible loss', 'eligible_loss'),
        ('Own_Funds', 'other reserves', 'other_reserves'),
        ('Own_Funds', 'funds for general banking risk', 'general_banking_risk_funds'),
        ('Own_Funds', 'additional tier 1 capital', 'at1_capital'),
        ('Own_Funds', 'tier 2 capital', 'tier2_capital')
    ) as t (sheet_name, item_path, item_code)
),

items as (
    select
        p.sheet_name,
        p.column_number,
        p.item_path,
        l.item_code,
        case lower(p.unit_text) when 'stocks in pln million' then 'mln_pln' when '%' then 'pct' end as unit_code
    from paths as p
    left join item_list as l on p.sheet_name = l.sheet_name and lower(p.item_path) = l.item_path
),

periods as (
    select
        c.sheet_name,
        c.row_number,
        c.txt as period_text,
        cast(strptime(c.txt || '-01', '%Y-%m-%d') as date) as period_end_month
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name
    where c.row_number > h.header_row + 3 and c.column_number = 2 and regexp_full_match(c.txt, '\d{4}-\d{2}')
),

data_cells as (
    select
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        p.period_text,
        p.period_end_month
    from cells as c
    inner join periods as p on c.sheet_name = p.sheet_name and c.row_number = p.row_number
    where c.column_number > 2 and c.txt <> ''
)

select
    d.sheet_name,
    i.item_code,
    i.item_path as item_label,
    i.unit_code,
    'Q' as frequency,
    month(d.period_end_month) as period_month,
    cast(date_trunc('quarter', d.period_end_month) as date) as period_date,
    strftime(d.period_end_month, '%Y') || 'Q' || cast(quarter(d.period_end_month) as varchar) as period_label,
    d.period_text,
    d.number_value as value,
    case
        when i.column_number is null then 'unplaced'
        when d.number_value is not null then 'ok'
        else 'unparsed'
    end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join items as i on d.sheet_name = i.sheet_name and d.column_number = i.column_number
