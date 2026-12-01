-- nbp_bop (PLG-048): one test per Silver model. Every record of the newest services workbook in Bronze that has a
-- value (Data sheet, row 2 on, column F) is a row of silver.nbp_bop_services, so a moved or renamed header column
-- (no row at all) or a lost record fails; and each item code has one item name (a renamed item would otherwise give
-- two labels for one code). Returns what differs.
with newest as (
    select *
    from ({{ xlsx_newest_cells(source('nbp_bop', 'nbp_bop_cells')) }})
    where entity = 'services'
),

bronze_records as (
    select count(*) as records
    from newest
    where sheet_name = 'Data' and row_number > 1 and column_number = 6 and trim(value_text) <> ''
),

silver_rows as (
    select count(*) as records
    from {{ ref('nbp_bop_services') }}
)

select
    'records with a value' as what,
    'bronze ' || b.records || ', silver ' || s.records as detail
from bronze_records as b
cross join silver_rows as s
where b.records <> s.records or (b.records = 0 and exists (select 1 from newest))
union all
select
    'item ' || item_code as what,
    count(distinct item_name) || ' names' as detail
from {{ ref('nbp_bop_services') }}
group by item_code
having count(distinct item_name) > 1
