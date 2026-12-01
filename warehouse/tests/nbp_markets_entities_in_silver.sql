-- nbp_markets (PLG-043): every copy (raw_sha256) of the table in Bronze yields Silver rows. A copy whose header row
-- or lines the Silver model no longer finds would otherwise drop out silently; returns the copy. A copy whose every
-- line is also in a newer copy still counts, because Silver keeps the newest copy per line and auction date: the test
-- reads the lines found in each copy before that choice, through the copies' header rows.
with headers as (
    select distinct raw_sha256
    from {{ source('nbp_markets', 'nbp_markets_cells') }}
    where sheet_name = 'PL' and column_number = 3 and lower(trim(value_text)) like 'data ostatniej aukcji%'
)

select distinct b.raw_sha256
from {{ source('nbp_markets', 'nbp_markets_cells') }} as b
anti join headers as h on b.raw_sha256 = h.raw_sha256
union all
select 'no rows' as raw_sha256
from (select 1) as one
where not exists (select 1 from {{ ref('nbp_markets_auction_yields') }})
