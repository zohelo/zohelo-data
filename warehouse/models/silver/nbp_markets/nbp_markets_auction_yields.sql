{# NBP yields on Treasury securities at primary auctions (PLG-043) from bronze.nbp_markets_cells: every landed copy of
   rynki.xlsx (the table overwrites itself after auctions; each copy is a snapshot, all kept in Bronze). One row per
   Treasury line x auction date: the yield at the stop price of that auction ("rentowność odpowiadająca cenie minimalnej
   przyjętej na przetargu"), per cent, as published.
   Layout of the PL sheet (layout probe 46611572012): a header row with 'rentowność*' in column B and 'data ostatniej
   aukcji' in column C; under it the section headings 'Krótkoterminowe:' and 'Długoterminowe:' in column A, and one row
   per line: column A its name, B the yield, C the auction date (an Excel date serial). Text rows without B and C
   (links, the footnote) are not lines.
   A line's code is fixed by rule from its name, never by row position: Treasury bills 'bony skarbowe z <n>-tygodniowym
   terminem wykupu' -> 'tbill_<n>w'; bonds 'obligacje <series> o terminie wykupu w dniu <dd.mm.yyyy> ...' -> the
   series in lower case ('ok0128'), with its maturity date. A row with a yield or date whose name fits neither rule gets
   line_code null and fails not_null; a yield or date that is not a number gets cell_status 'unparsed' and fails
   accepted_values; an empty yield is no row (never 0).
   Snapshots: the same line and auction date seen in several copies is one observation. The value of the newest copy
   holding it is kept (a choice between versions of one file, by version); values_seen counts the distinct values
   across copies, and tests/nbp_markets_auction_yields_complete.sql warns when copies disagree. #}
with cells as (
    select
        *,
        trim(value_text) as txt
    from {{ source('nbp_markets', 'nbp_markets_cells') }}
    where sheet_name = 'PL'
    qualify row_number() over (partition by raw_sha256, source_row_number order by ingested_at) = 1
),

header as (  -- the header row of each copy: 'data ostatniej aukcji' in column C
    select
        raw_sha256,
        row_number as header_row
    from cells
    where column_number = 3 and lower(txt) like 'data ostatniej aukcji%'
),

grid as (  -- one row per sheet row under the header: columns A, B and C side by side
    select
        c.entity,
        c.raw_sha256,
        c.source_version,
        c.row_number,
        max(c.ingested_at) as ingested_at,
        max(case when c.column_number = 1 then regexp_replace(c.txt, '\s+', ' ', 'g') end) as label,
        max(case when c.column_number = 2 then c.txt end) as yield_text,
        max(case when c.column_number = 3 then c.txt end) as date_text,
        max(case when c.column_number = 3 then c.number_format end) as date_format
    from cells as c
    inner join header as h on c.raw_sha256 = h.raw_sha256 and c.row_number > h.header_row
    where c.txt <> ''
    group by c.entity, c.raw_sha256, c.source_version, c.row_number
),

sections as (
    select
        *,
        last_value(
            case
                when label = 'Krótkoterminowe:' then 'short_term'
                when label = 'Długoterminowe:' then 'long_term'
            end ignore nulls
        ) over (partition by raw_sha256 order by row_number rows unbounded preceding) as term
    from grid
),

lines as (  -- rows with a yield or a date are lines
    select
        *,
        case
            when regexp_matches(label, '^bony skarbowe z [0-9]+-tygodniowym terminem wykupu$')
                then 'tbill_' || regexp_extract(label, '([0-9]+)-tygodniowym', 1) || 'w'
            when
                regexp_matches(label, '^obligacje [A-Z]{2}[0-9]{4} o terminie wykupu w dniu [0-9.]{10}')
                then lower(regexp_extract(label, '^obligacje ([A-Z]{2}[0-9]{4})', 1))
        end as line_code,
        case
            when regexp_matches(label, '^bony skarbowe') then 'bill'
            when regexp_matches(label, '^obligacje') then 'bond'
        end as security_type,
        cast(try_strptime(regexp_extract(label, 'w dniu ([0-9]{2}\.[0-9]{2}\.[0-9]{4})', 1), '%d.%m.%Y') as date)
            as maturity_date,
        try_cast(yield_text as double) as yield_value,
        try_cast(date_text as integer) as date_serial
    from sections
    where yield_text is not null or date_text is not null
),

observed as (
    select
        entity,
        line_code,
        label as line_label,
        security_type,
        term,
        maturity_date,
        cast(date '1899-12-30' + to_days(date_serial) as date) as auction_date,
        yield_value as value,
        case
            when yield_value is null or date_serial is null or date_serial < 36526  -- before 2000: not an auction date
                then 'unparsed'
            else 'ok'
        end as cell_status,
        source_version,
        ingested_at,
        raw_sha256
    from lines
    where yield_text is not null
),

seen as (  -- copies holding each line x auction date, and the distinct values among them
    select
        line_code,
        auction_date,
        count(*) as snapshots,
        count(distinct value) as values_seen
    from observed
    group by all
)

select
    o.entity,
    o.line_code,
    o.line_label,
    o.security_type,
    o.term,
    o.maturity_date,
    o.auction_date,
    'pct' as unit_code,
    'D' as frequency,
    o.value,
    o.cell_status,
    s.snapshots,
    s.values_seen,
    o.source_version,
    o.raw_sha256
from observed as o
left join seen as s
    on o.line_code is not distinct from s.line_code and o.auction_date is not distinct from s.auction_date
qualify rank() over (
    partition by o.line_code, o.auction_date order by o.source_version desc, o.ingested_at desc, o.raw_sha256 asc
) = 1
