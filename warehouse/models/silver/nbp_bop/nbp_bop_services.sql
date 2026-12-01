{# NBP international trade in services of Poland by partner and service item (register PLG-048) from
   bronze.nbp_bop_cells, entity services (mhu-dane-en.xlsx, newest Landing copy): one row per flow x year x partner x
   service item with a value. The workbook's Data sheet is a long table (layout probe 46611572012): row 1 is the header
   'Data type', 'Year', 'Country name', 'International accounting item', 'Services Name', 'Value' in columns A to F, and
   every later row one record. The header is checked cell by cell (header_ok): a moved or renamed column gives no row,
   which fails tests/nbp_bop_services_complete.sql. Codes as published (flow Credit / Debit / Net, the EBOPS item code
   trimmed, the partner name); closed lists are tested in _nbp_bop.yml. Values in million PLN ("The data are presented
   in mm PLN", Explanatory notes), as published, integers. A record without a value (column F empty: 4,380 of 66,048 in
   the probe) is no row, never 0; a value that is not a number gets cell_status 'unparsed' and fails accepted_values.
   Published zeros are kept. #}
with cells as (
    select
        *,
        trim(value_text) as txt
    from ({{ xlsx_newest_cells(source('nbp_bop', 'nbp_bop_cells')) }})
    where entity = 'services' and sheet_name = 'Data'
),

header_ok as (  -- the six header cells of row 1, exactly
    select raw_sha256
    from cells
    where row_number = 1
    group by raw_sha256
    having
        count(*) = 6
        and max(case when column_number = 1 then txt end) = 'Data type'
        and max(case when column_number = 2 then txt end) = 'Year'
        and max(case when column_number = 3 then txt end) = 'Country name'
        and max(case when column_number = 4 then txt end) = 'International accounting item'
        and max(case when column_number = 5 then txt end) = 'Services Name'
        and max(case when column_number = 6 then txt end) = 'Value'
),

records as (
    select
        c.entity,
        c.row_number,
        max(case when c.column_number = 1 then c.txt end) as flow,
        max(case when c.column_number = 2 then c.txt end) as year_text,
        max(case when c.column_number = 3 then c.txt end) as partner_name,
        max(case when c.column_number = 4 then c.txt end) as item_code,
        max(case when c.column_number = 5 then c.txt end) as item_name,
        max(case when c.column_number = 6 then c.txt end) as value_text,
        count(*) filter (where c.column_number > 6) as cells_right_of_value,
        c.raw_sha256,
        c.source_version
    from cells as c
    inner join header_ok as h on c.raw_sha256 = h.raw_sha256
    where c.row_number > 1
    group by c.entity, c.row_number, c.raw_sha256, c.source_version
)

select
    entity,
    flow,
    try_cast(year_text as integer) as year,
    make_date(try_cast(year_text as integer), 1, 1) as date_key,
    partner_name,
    item_code,
    item_name,
    'mln_pln' as unit_code,
    'A' as frequency,
    try_cast(value_text as double) as value,
    case
        when
            try_cast(value_text as double) is null
            or not regexp_matches(coalesce(year_text, ''), '^(19|20)[0-9]{2}$')
            or cells_right_of_value > 0
            then 'unparsed'
        else 'ok'
    end as cell_status,
    row_number as source_row_number,
    raw_sha256,
    source_version
from records
where value_text is not null
