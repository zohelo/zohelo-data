-- nbp_monetary: each item the Gold build stage selects (warehouse/models/gold_stage/poc_build_nbp_monetary.sql) is in
-- Silver under its sheet, table and published column number with the expected label and unit, and has a value in the
-- newest month of its workbook. A renumbered or relabelled column fails here instead of dropping a measure or
-- feeding another series into it. Returns each selected item that is not found.
with expected (entity, sheet_name, table_no, item_code, item_label, unit_code) as (
    values
    ('podaz_bilansowa', 'AM', 1, '23', 'M3', 'mln_pln'),
    ('podaz_bilansowa', 'AM', 1, '19', 'M2', 'mln_pln'),
    ('podaz_bilansowa', 'AM', 1, '11', 'M1', 'mln_pln'),
    ('podaz_bilansowa', 'AM', 1, '1', 'Currency in circulation (excluding MFIs'' vault cash)', 'mln_pln'),
    ('podaz_bilansowa', 'AM_12MP', 1, '21', 'M3 > transactions', 'pct'),
    ('nalez_zobow_mif', 'MIF_N_GD', 1, '7', 'Loans > total', 'mln_pln'),
    ('nalez_zobow_mif', 'MIF_N_P', 1, '7', 'Loans > total', 'mln_pln'),
    ('nalez_zobow_mif', 'MIF_Z_GD', 1, '18', 'MFIs deposits and other liabilities to households > total', 'mln_pln'),
    (
        'nalez_zobow_mif', 'MIF_Z_P', 1, '17',
        'MFIs deposits and other liabilities to non-financial corporations > total', 'mln_pln'
    )
),

newest as (
    select
        entity,
        max(period_date) as last_month
    from {{ ref('nbp_monetary_series') }}
    group by entity
),

found as (
    select distinct
        s.entity,
        s.sheet_name,
        s.table_no,
        s.item_code,
        s.item_label,
        s.unit_code
    from {{ ref('nbp_monetary_series') }} as s
    inner join newest as n on s.entity = n.entity and s.period_date = n.last_month
    where s.cell_status = 'ok'
)

select e.*
from expected as e
left join found as f
    on
        e.entity = f.entity and e.sheet_name = f.sheet_name and e.table_no = f.table_no
        and e.item_code = f.item_code and e.item_label = f.item_label and e.unit_code = f.unit_code
where f.entity is null
