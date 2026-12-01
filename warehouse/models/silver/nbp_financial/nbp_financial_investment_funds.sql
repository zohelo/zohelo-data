{# NBP investment funds statistics (register PLG-040): every value cell of the sheets Tab.1 to Tab.6 of
   investment-funds-statistics-quaterly-data.xlsx (entity investment_funds) in bronze.nbp_financial_cells
   (ingestion/to_bronze/nbp_financial/load.py), newest Landing copy.
   Grain: sheet_name x item_code x period_date (frequency Q).
   Layout (layout probe 46557689077, file of 16 Nov 2026), the same on the six sheets: a title row; above the header,
   the unit 'mn PLN' (Tab.2 to Tab.6; Tab.1 counts entities and has none); the header row 'SPECIFICATION' with the
   year at the first column of its quarters (2010 at column 2), and below it the quarter of each column ('2Q', '3Q',
   '4Q', '1Q', ...); then one row per item, its label in column 1, nested by indentation ('TOTAL ASSETS, of which:'
   / '   Equity, of which:' / '          Shares and rights to shares of domestic issuers, of which:' / ...); under
   the data, notes. Labels repeat under different parents ('Households' under each fund type), so an item is named by
   its path: the labels of its parents and its own. The parent of a row is the nearest row above it at a lower level;
   the level is the label's indentation in bands (0-2 spaces: 0, 3-6: 1, 7-12: 2, 13-17: 3, 18 and more: 4), because
   NBP indents siblings by 3 to 6 or 9 to 11 spaces; a label 'of which: X' is level 1 (Tab.6 'of which: Equity
   funds:' is the sibling of '     Bond funds:'). item_code = the sheet and the path, lower case, the first eight words
   of each label joined by '_', levels by '.' (two items that would share a code fail the unique test); a relabelled or re-indented row gives a new code, so its old series stops early and the
   completeness test fails.
   The period of a column is its year (the nearest year cell at or left of it) and its quarter, checked against its
   place: the quarter must equal the quarter of the year's first column plus the columns between them, else no period
   (not_null fails). Markers (the sheets' own notes): '*' values do not meet the criterion of statistical
   confidentiality (cell_status 'confidential'), '(.)' no information or no reliable information (cell_status
   'not_available'); both have value null, never 0. Any other text fails accepted_values ('unparsed'). Values as
   stored (million PLN, or a count of entities on Tab.1), never rescaled; NBP's printed zeros kept; an empty cell is
   no row. is_estimated where a sheet's note says '**Agregated data for Q2 2022 includes estimated values' (Tab.2,
   Tab.5), for that quarter. #}
with cells as (
    select
        sheet_name,
        row_number,
        column_number,
        value_text,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_financial', 'nbp_financial_cells')) }})
    where entity = 'investment_funds' and regexp_full_match(sheet_name, 'Tab\.[1-6]')
),

header_rows as (
    select
        sheet_name,
        min(row_number) as header_row
    from cells
    where column_number = 1 and txt = 'SPECIFICATION'
    group by all
),

units as (  -- 'mn PLN' above the header (Tab.2 to Tab.6); Tab.1 counts entities
    select
        h.sheet_name,
        count(c.txt) as unit_texts
    from header_rows as h
    left join cells as c on h.sheet_name = c.sheet_name and h.header_row > c.row_number and c.txt = 'mn PLN'
    group by all
),

estimated as (
    select distinct sheet_name
    from cells
    where column_number = 1 and starts_with(txt, '**Agregated data for Q2 2022 includes estimated values')
),

years as (
    select
        c.sheet_name,
        c.column_number as year_column,
        cast(c.number_value as integer) as year_number
    from cells as c
    inner join header_rows as h on c.sheet_name = h.sheet_name and c.row_number = h.header_row
    where c.column_number > 1 and c.number_value between 1990 and 2100 and c.number_value = round(c.number_value)
),

quarters as (
    select
        c.sheet_name,
        c.column_number,
        cast(left(c.txt, 1) as integer) as quarter_number
    from cells as c
    inner join header_rows as h on c.sheet_name = h.sheet_name and c.row_number = h.header_row + 1
    where c.column_number > 1 and regexp_full_match(c.txt, '[1-4]Q')
),

column_years as (
    select
        q.sheet_name,
        q.column_number,
        q.quarter_number,
        (
            select max(y.year_column)
            from years as y
            where y.sheet_name = q.sheet_name and y.year_column <= q.column_number
        ) as year_column
    from quarters as q
),

periods as (
    select
        cy.sheet_name,
        cy.column_number,
        case
            when cy.quarter_number = fq.quarter_number + (cy.column_number - cy.year_column)
                then make_date(y.year_number, cy.quarter_number * 3 - 2, 1)
        end as period_date
    from column_years as cy
    left join years as y on cy.sheet_name = y.sheet_name and cy.year_column = y.year_column
    left join quarters as fq on cy.sheet_name = fq.sheet_name and cy.year_column = fq.column_number
),

labels as (
    select
        c.sheet_name,
        c.row_number,
        c.txt,
        case
            when starts_with(lower(c.txt), 'of which:') then 1
            when length(c.value_text) - length(ltrim(c.value_text)) <= 2 then 0
            when length(c.value_text) - length(ltrim(c.value_text)) <= 6 then 1
            when length(c.value_text) - length(ltrim(c.value_text)) <= 12 then 2
            when length(c.value_text) - length(ltrim(c.value_text)) <= 17 then 3
            else 4
        end as label_level,
        array_to_string(
            list_slice(
                string_split(
                    trim(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(lower(c.txt), '^of which: *', ''),
                                '(, of which)? *:$', ''
                            ),
                            '[^a-z0-9]+', '_', 'g'
                        ),
                        '_'
                    ),
                    '_'
                ),
                1, 8
            ),
            '_'
        ) as label_slug
    from cells as c
    inner join header_rows as h on c.sheet_name = h.sheet_name and c.row_number > h.header_row + 1
    where c.column_number = 1
),

parents as (  -- the nearest row above at level 0, 1, 2 and 3, for the levels above the row's own
    select
        l.*,
        {% for k in range(4) %}
            case
                when l.label_level > {{ k }} then (
                    select max(p.row_number)
                    from labels as p
                    where p.sheet_name = l.sheet_name and p.row_number < l.row_number and p.label_level <= {{ k }}
                )
            end as p{{ k }}{% if not loop.last %},{% endif %}
        {% endfor %}
    from labels as l
),

items as (
    select
        p.sheet_name,
        p.row_number,
        p.label_level,
        p.txt as item_label,
        lower(replace(p.sheet_name, '.', '')) || '.' || concat_ws(
            '.',
            l0.label_slug,
            case when p.p1 <> coalesce(p.p0, -1) then l1.label_slug end,
            case when p.p2 <> coalesce(p.p1, -1) then l2.label_slug end,
            case when p.p3 <> coalesce(p.p2, -1) then l3.label_slug end,
            p.label_slug
        ) as item_code,
        concat_ws(
            ' > ',
            l0.txt,
            case when p.p1 <> coalesce(p.p0, -1) then l1.txt end,
            case when p.p2 <> coalesce(p.p1, -1) then l2.txt end,
            case when p.p3 <> coalesce(p.p2, -1) then l3.txt end,
            p.txt
        ) as item_path
    from parents as p
    left join labels as l0 on p.sheet_name = l0.sheet_name and p.p0 = l0.row_number
    left join labels as l1 on p.sheet_name = l1.sheet_name and p.p1 = l1.row_number
    left join labels as l2 on p.sheet_name = l2.sheet_name and p.p2 = l2.row_number
    left join labels as l3 on p.sheet_name = l3.sheet_name and p.p3 = l3.row_number
)

select
    c.sheet_name,
    i.item_code,
    i.item_label,
    i.item_path,
    i.label_level,
    'Q' as frequency,
    pe.period_date,
    strftime(pe.period_date, '%Y') || '-Q' || cast(quarter(pe.period_date) as varchar) as period_label,
    case
        when c.sheet_name = 'Tab.1' and u.unit_texts = 0 then 'number'
        when c.sheet_name <> 'Tab.1' and u.unit_texts = 1 then 'mln_pln'
    end as unit_code,
    c.number_value as value,
    case
        when c.number_value is not null then 'ok'
        when c.txt = '*' then 'confidential'
        when c.txt = '(.)' then 'not_available'
        else 'unparsed'
    end as cell_status,
    coalesce(e.sheet_name is not null and pe.period_date = date '2022-04-01', false) as is_estimated,
    c.txt as value_text,
    c.row_number as source_row,
    c.column_number as source_column,
    c.source_version,
    c.raw_sha256
from cells as c
inner join header_rows as h on c.sheet_name = h.sheet_name and c.row_number > h.header_row + 1
left join items as i on c.sheet_name = i.sheet_name and c.row_number = i.row_number
left join periods as pe on c.sheet_name = pe.sheet_name and c.column_number = pe.column_number
left join units as u on c.sheet_name = u.sheet_name
left join estimated as e on c.sheet_name = e.sheet_name
where c.column_number > 1 and c.txt <> ''
