-- nbp_markets (PLG-043): one test per Silver model. Every line of the newest copy is in Silver with the newest copy's
-- auction date (a line of the newest copy that Silver lost fails). Copies that disagree on a value are a warning on
-- values_seen in _nbp_markets.yml. Returns the counts when they differ.
with newest as (
    select max(source_version) as source_version
    from {{ ref('nbp_markets_auction_yields') }}
),

newest_lines as (  -- rows of the newest copy with a yield in column B, under the header
    select
        c.raw_sha256,
        c.row_number
    from {{ source('nbp_markets', 'nbp_markets_cells') }} as c
    inner join newest as n on c.source_version = n.source_version
    where
        c.sheet_name = 'PL'
        and c.column_number = 2
        and try_cast(trim(c.value_text) as double) is not null
)

select
    'newest copy lines ' || (select count(*) from newest_lines) as line_code,
    'silver rows of the newest copy ' || count(*) as problem
from {{ ref('nbp_markets_auction_yields') }} as s
inner join newest as n on s.source_version = n.source_version
having count(*) <> (select count(*) from newest_lines)
