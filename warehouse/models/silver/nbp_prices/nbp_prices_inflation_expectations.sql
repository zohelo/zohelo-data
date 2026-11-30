{# NBP inflation expectations of enterprises (register PLG-036, NBP Quick Monitoring survey): every value of the sheet
   'Data' of the expectations workbook in bronze.nbp_prices_cells, newest Landing copy.
   Grain: answer_code x period_date (one survey a quarter).
   Layout (layout probes 46538497566 and 46538939416, file of 27 Oct 2026):
   - the header row has 'Survey date' in column 1; in it, column 2 holds the question ("In firm's opinion, during
     the next 12 months prices will:") over the six answers named in the row below ('rise faster than currently*',
     'rise at silmilar pace*' [sic], 'rise at slower pace*', 'stay the same', 'fall', "don't know"), and column 8
     'Balance statistic'; the row after that numbers the columns 1 to 8 (item_code, the published number, never the
     position);
   - below it, one row per survey: column 1 the survey month (a date-formatted serial, the month's first day: March,
     June, September and December, from September 2008), columns 2-7 the per cent of firms giving each answer,
     column 8 the balance B = (E1 + 1/2 E2) - (1/2 E4 + E5) as defined in the sheet's notes;
   - columns 9 and 10 hold the notes (the question's wording, which changed in 2014Q3-2016Q4 and before 2014Q3:
     docs/sources/nbp_prices.md) and, in the last survey row, 'Source:' 'NBP Quick Monitoring Survey.': text
     outside the numbered columns is notes, a number there is 'unplaced'.
   answer_code comes from the answer text by a closed list (null fails not_null). The survey month gives the quarter
   (period_date = the quarter's first day, survey_month kept); a survey month that is not the quarter's last month
   fails accepted_values on survey_month. Values as stored (per cent of firms, balance), never rescaled; an empty
   cell is no row (never 0). cell_status 'ok', 'unparsed' (text in a value cell) or 'unplaced'; the last two fail
   accepted_values. #}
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
    where entity = 'inflation_expectations' and sheet_name = 'Data'
),

header as (
    select min(row_number) as header_row
    from cells
    where column_number = 1 and lower(txt) = 'survey date'
),

items as (  -- the numbering row, two rows under the header row
    select
        c.column_number,
        regexp_replace(c.txt, '\.0+$', '') as item_code
    from cells as c
    inner join header as h on c.row_number = h.header_row + 2
    where c.column_number > 1 and c.txt <> ''
),

labels as (  -- the answer in the row under the header, else the header row's own text (the balance)
    select
        i.column_number,
        i.item_code,
        coalesce(
            max(case when c.row_number = h.header_row + 1 then c.txt end),
            max(case when c.row_number = h.header_row then c.txt end)
        ) as item_label
    from items as i
    cross join header as h
    left join cells as c
        on i.column_number = c.column_number and c.row_number in (h.header_row, h.header_row + 1) and c.txt <> ''
    group by all
),

surveys as (
    select
        c.row_number,
        cast(date '1899-12-30' + cast(round(c.number_value) as integer) as date) as survey_date
    from cells as c
    cross join header as h
    where c.row_number > h.header_row + 2 and c.column_number = 1 and c.is_date and c.number_value between 1 and 2958465
),

data_cells as (
    select
        c.column_number,
        c.row_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256,
        s.survey_date
    from cells as c
    inner join surveys as s on c.row_number = s.row_number
    where c.column_number > 1 and c.txt <> ''
),

placed as (
    select
        d.*,
        l.item_code,
        l.item_label,
        case
            when l.item_code is null then 'unplaced'
            when d.number_value is not null then 'ok'
            else 'unparsed'
        end as cell_status
    from data_cells as d
    left join labels as l on d.column_number = l.column_number
    where not (l.item_code is null and d.number_value is null)  -- notes and the source line outside numbered columns
)

select
    coalesce(item_code, 'column ' || column_number) as item_code,
    case
        when starts_with(lower(item_label), 'rise faster') then 'rise_faster'
        when starts_with(lower(item_label), 'rise at si') then 'rise_similar'
        when starts_with(lower(item_label), 'rise at slower') then 'rise_slower'
        when lower(item_label) = 'stay the same' then 'unchanged'
        when lower(item_label) = 'fall' then 'fall'
        when lower(item_label) in ('don''t know', 'don’t know') then 'dont_know'
        when lower(item_label) = 'balance statistic' then 'balance'
    end as answer_code,
    item_label,
    case when lower(item_label) = 'balance statistic' then 'balance' when item_label is not null then 'pct_firms' end
        as unit_code,
    'Q' as frequency,
    survey_date,
    month(survey_date) as survey_month,
    cast(date_trunc('quarter', survey_date) as date) as period_date,
    strftime(survey_date, '%Y') || 'Q' || cast(quarter(survey_date) as varchar) as period_label,
    number_value as value,
    cell_status,
    txt as value_text,
    row_number as source_row,
    column_number as source_column,
    source_version,
    raw_sha256
from placed
