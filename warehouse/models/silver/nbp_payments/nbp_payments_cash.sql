{# NBP banknotes and coins in circulation (register PLG-041): every value of the three cash-circulation workbooks in
   bronze.nbp_payments_cells, newest Landing copy. Grain: entity x item_code x period_date (one frequency per entity).
   Layout (layout probe 46562110939, files of 4 Nov, 6 Oct and 7 Oct 2026):
   - cash_structure, sheet '1-structure': circulation at the end of the month. The header row has 'At the end of the
     month' in column 2; the group (Banknotes, Coins, Banknotes and coins) stands in that row at or left of each
     column, the unit 'million pcs' one row below, the denomination two rows below (a number formatted as zł: 500,
     200 ... 1; or text: '2 zł Nordic Gold alloy', '50 gr' ... '1 gr', 'Banknotes (total)', 'Coins (total)', 'Value
     (million zł)'), and a row of column numbers three rows below. Then one row per month, column 2 'Jan 07' to
     'Oct 26' (frequency M);
   - cash_flows, sheet '2-lodgements, withdrawals': two tables, '2.1. Volume ... (million pcs)' and '2.2. Value ...
     (million zł)' (the unit from the table's heading); each with a header row ('At end of quarter' / 'End of
     quarter') carrying the group (Banknotes, Coins) at or left of the column, the flow (lodgements, withdrawals) one
     row below, then one row per quarter, column 2 'I Q  07' to 'III Q 26' (frequency Q, quarter flows);
   - cash_return_rate, sheet '3-FRoR': one table, the header row 'At end of quarter *)' with the group, the measure
     one row below ('FRoR by cycles 1)': returns per banknote or coin over the last four quarters, unit times; 'FRoR
     by days 2)': days between returns), then one row per quarter from 'IV Q  07' (frequency Q, rolling four
     quarters as the sheet's note states).
   item_code comes from the closed list below by the printed group and measure text (never from a column position);
   text outside the list leaves item_code null and fails not_null. Quarter labels are read by their Roman numeral;
   the 2.2 table prints 2020Q4 as 'VI Q  20' (between 'III Q  20' and 'I Q  21'): that one label is corrected by name,
   and nbp_payments_cash_complete fails on any gap or repeat in a table's quarters. '-' (a denomination not yet or no
   longer issued, e.g. 500 zł before 2017) is no row, never 0. Values as stored (million pieces, million zł, times,
   days), never rescaled. cell_status 'ok', 'unparsed' (other text in a value cell) or 'unplaced' (a number in a column
   without an item); the last two fail accepted_values. #}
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
    from ({{ xlsx_newest_cells(source('nbp_payments', 'nbp_payments_cells')) }})
    where
        (entity = 'cash_structure' and sheet_name = '1-structure')
        or (entity = 'cash_flows' and sheet_name = '2-lodgements, withdrawals')
        or (entity = 'cash_return_rate' and sheet_name = '3-FRoR')
),

-- one header row per table: the structure sheet's month table, the flow tables, the return-rate table
headers as (
    select
        entity,
        row_number as header_row,
        coalesce(lead(row_number) over (partition by entity order by row_number), 1000000) as next_header_row
    from cells
    where
        column_number = 2
        and (
            (entity = 'cash_structure' and lower(txt) = 'at the end of the month')
            or (entity <> 'cash_structure' and regexp_full_match(lower(txt), '(at )?end of quarter( \*\))?'))
        )
),

-- the heading of each flow table (2.1 volume, 2.2 value) and the unit it names
sections as (
    select
        h.entity,
        h.header_row,
        arg_max(c.txt, c.row_number) as heading
    from headers as h
    inner join cells as c
        on
            h.entity = c.entity
            and c.column_number = 2
            and h.header_row > c.row_number
            and regexp_matches(c.txt, '^\d\.\d\.')
    group by all
),

heading_cells as (  -- the rows under each header that name the columns, value columns only
    select
        h.entity,
        h.header_row,
        c.column_number,
        c.row_number - h.header_row as level,
        c.txt,
        c.number_value
    from headers as h
    inner join cells as c on h.entity = c.entity and c.row_number between h.header_row and h.header_row + 2
    where c.column_number > 2 and c.txt <> ''
),

value_columns as (  -- the columns with a measure: a denomination (structure) or a flow / rate row (the others)
    select distinct
        entity,
        header_row,
        column_number
    from heading_cells
    where level = case when entity = 'cash_structure' then 2 else 1 end
),

columns_ as (
    select
        h.entity,
        h.header_row,
        k.column_number,
        arg_max(h.txt, h.column_number) filter (where h.level = 0 and h.column_number <= k.column_number) as group_text,
        arg_max(h.txt, h.column_number) filter (
            where h.level = 1 and h.column_number <= k.column_number
        ) as level_1_left,
        max(h.txt) filter (where h.level = 1 and h.column_number = k.column_number) as level_1,
        max(
            case
                when h.number_value is not null then h.txt || ' zł'  -- a denomination printed as a number in zł
                else h.txt
            end
        ) filter (where h.level = 2 and h.column_number = k.column_number) as level_2
    from heading_cells as h
    inner join value_columns as k on h.entity = k.entity and h.header_row = k.header_row
    group by all
),

labels as (
    select
        c.entity,
        c.header_row,
        c.column_number,
        lower(c.group_text) as group_text,
        lower(trim(regexp_replace(
            case when c.entity = 'cash_structure' then c.level_2 else c.level_1 end, '\s*\d\)$', ''
        ))) as measure_text,
        case
            when c.entity = 'cash_structure' then c.level_1_left  -- 'million pcs' over the denominations
            else s.heading
        end as unit_text
    from columns_ as c
    left join sections as s on c.entity = s.entity and c.header_row = s.header_row
),

item_list as (  -- the closed list: entity, table (2.1 / 2.2 for the flows), group, measure as printed (lower case)
    select * from (
        values
        ('cash_structure', '', 'banknotes', '500 zł', 'banknotes_500_zl'),
        ('cash_structure', '', 'banknotes', '200 zł', 'banknotes_200_zl'),
        ('cash_structure', '', 'banknotes', '100 zł', 'banknotes_100_zl'),
        ('cash_structure', '', 'banknotes', '50 zł', 'banknotes_50_zl'),
        ('cash_structure', '', 'banknotes', '20 zł', 'banknotes_20_zl'),
        ('cash_structure', '', 'banknotes', '10 zł', 'banknotes_10_zl'),
        ('cash_structure', '', 'banknotes', 'banknotes (total)', 'banknotes_total'),
        ('cash_structure', '', 'banknotes', 'value (million zł)', 'banknotes_value'),
        ('cash_structure', '', 'coins', '5 zł', 'coins_5_zl'),
        ('cash_structure', '', 'coins', '2 zł', 'coins_2_zl'),
        ('cash_structure', '', 'coins', '2 zł nordic gold alloy', 'coins_2_zl_nordic_gold'),
        ('cash_structure', '', 'coins', '1 zł', 'coins_1_zl'),
        ('cash_structure', '', 'coins', '50 gr', 'coins_50_gr'),
        ('cash_structure', '', 'coins', '20 gr', 'coins_20_gr'),
        ('cash_structure', '', 'coins', '10 gr', 'coins_10_gr'),
        ('cash_structure', '', 'coins', '5 gr', 'coins_5_gr'),
        ('cash_structure', '', 'coins', '2 gr', 'coins_2_gr'),
        ('cash_structure', '', 'coins', '1 gr', 'coins_1_gr'),
        ('cash_structure', '', 'coins', 'coins (total)', 'coins_total'),
        ('cash_structure', '', 'coins', 'value (million zł)', 'coins_value'),
        ('cash_structure', '', 'banknotes and coins', 'value (million zł)', 'total_value'),
        ('cash_flows', '2.1', 'banknotes', 'lodgements', 'volume_banknotes_lodgements'),
        ('cash_flows', '2.1', 'banknotes', 'withdrawals', 'volume_banknotes_withdrawals'),
        ('cash_flows', '2.1', 'coins', 'lodgements', 'volume_coins_lodgements'),
        ('cash_flows', '2.1', 'coins', 'withdrawals', 'volume_coins_withdrawals'),
        ('cash_flows', '2.2', 'banknotes', 'lodgements', 'value_banknotes_lodgements'),
        ('cash_flows', '2.2', 'banknotes', 'withdrawals', 'value_banknotes_withdrawals'),
        ('cash_flows', '2.2', 'coins', 'lodgements', 'value_coins_lodgements'),
        ('cash_flows', '2.2', 'coins', 'withdrawals', 'value_coins_withdrawals'),
        ('cash_return_rate', '', 'banknotes', 'fror by cycles', 'banknotes_return_cycles'),
        ('cash_return_rate', '', 'banknotes', 'fror by days', 'banknotes_return_days'),
        ('cash_return_rate', '', 'coins', 'fror by cycles', 'coins_return_cycles'),
        ('cash_return_rate', '', 'coins', 'fror by days', 'coins_return_days')
    ) as t (entity, table_no, group_text, measure_text, item_code)
),

items as (
    select
        b.entity,
        b.header_row,
        b.column_number,
        b.group_text || ' / ' || b.measure_text as item_label,
        l.item_code,
        case
            when b.measure_text like '%(million zł)%' then 'mln_pln'
            when b.entity = 'cash_structure' and lower(b.unit_text) = 'million pcs' then 'mln_pieces'
            when b.entity = 'cash_flows' and b.unit_text like '%(million pcs)%' then 'mln_pieces'
            when b.entity = 'cash_flows' and b.unit_text like '%(million zł)%' then 'mln_pln'
            when b.entity = 'cash_return_rate' and b.measure_text = 'fror by cycles' then 'times'
            when b.entity = 'cash_return_rate' and b.measure_text = 'fror by days' then 'days'
        end as unit_code
    from labels as b
    left join item_list as l
        on
            b.entity = l.entity
            and coalesce(regexp_extract(b.unit_text, '^(\d\.\d)\.', 1), '') = l.table_no
            and b.group_text = l.group_text
            and b.measure_text = l.measure_text
),

period_rows as (
    select
        c.entity,
        h.header_row,
        c.row_number,
        c.txt as period_text,
        -- the one misprinted label of the 2.2 table (2020Q4 printed 'VI Q  20'), corrected by name
        case when c.entity = 'cash_flows' and c.txt = 'VI Q 20' then 'IV Q 20' else c.txt end as label
    from cells as c
    inner join headers as h
        on c.entity = h.entity and c.row_number > h.header_row + 1 and c.row_number < h.next_header_row
    where
        c.column_number = 2
        and (
            (c.entity = 'cash_structure' and regexp_full_match(c.txt, '[A-Z][a-z]{2} \d{2}'))
            or (c.entity <> 'cash_structure' and regexp_full_match(c.txt, '[IV]+ Q \d{2}'))
        )
),

periods as (
    select
        entity,
        header_row,
        row_number,
        period_text,
        case
            when entity = 'cash_structure'
                then cast(try_strptime(label, '%b %y') as date)
            else make_date(
                2000 + cast(regexp_extract(label, '(\d{2})$', 1) as integer),
                3 * case regexp_extract(label, '^([IV]+) Q', 1)
                    when 'I' then 1 when 'II' then 2 when 'III' then 3 when 'IV' then 4
                end - 2,
                1
            )
        end as period_date
    from period_rows
),

data_cells as (
    select
        c.entity,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        p.header_row,
        p.period_text,
        p.period_date
    from cells as c
    inner join periods as p on c.entity = p.entity and c.row_number = p.row_number
    where c.column_number > 2 and c.txt not in ('', '-')
)

select
    d.entity,
    i.item_code,
    i.item_label,
    i.unit_code,
    case d.entity when 'cash_structure' then 'M' else 'Q' end as frequency,
    d.period_date,
    case
        when d.entity = 'cash_structure' then strftime(d.period_date, '%Y-%m')
        else strftime(d.period_date, '%Y') || 'Q' || cast(quarter(d.period_date) as varchar)
    end as period_label,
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
left join items as i on d.entity = i.entity and d.header_row = i.header_row and d.column_number = i.column_number
