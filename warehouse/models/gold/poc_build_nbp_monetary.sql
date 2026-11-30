{{ config(alias='build_nbp_monetary', tags=['gold_block']) }}
{# Gold build stage: NBP monetary statistics (PLG-004) and MFI balance-sheet statistics (PLG-005), observations of
   silver.nbp_monetary_series. Block 'monetary'. The smallest selection the register entries name, picked by
   workbook, sheet, table and the column number NBP prints (item_code), never by position; the test
   nbp_monetary_selected_items fails when one of them is missing or its label changed, so a renumbered column
   stops the build instead of feeding another series:
   - PLG-004, M3 and counterparts (podaz_bilansowa), month-end stocks in PLN million: M3, M2, M1 and currency in
     circulation excluding MFIs' vault cash (sheet AM); M3 annual growth rate, transaction-based, per cent (sheet
     AM_12MP, column 'M3 > transactions'; not seasonally adjusted);
   - PLG-005, assets and liabilities of MFIs (nalez_zobow_mif), month-end stocks in PLN million: MFI loans to
     households and to non-financial corporations (sheets MIF_N_GD, MIF_N_P, 'Loans > total'), deposits and other
     liabilities of MFIs to households and to non-financial corporations, excluding repos (sheets MIF_Z_GD, MIF_Z_P,
     the total column).
   One measure per item, one frequency (M) per measure, Poland only (geography 'PL', no breakdown). Values as
   published (no rescaling); only cells with a number (cell_status 'ok'), so the published 'n/a' never becomes a
   row. #}
with selected (
    measure_code, entity, sheet_name, table_no, item_code, item_label, unit_code, unit_name, measure_name
) as (
    values
    ('m3', 'podaz_bilansowa', 'AM', 1, '23', 'M3', 'mln_pln', 'PLN million', 'Broad money M3, stock (NBP)'),
    ('m2', 'podaz_bilansowa', 'AM', 1, '19', 'M2', 'mln_pln', 'PLN million', 'Intermediate money M2, stock (NBP)'),
    ('m1', 'podaz_bilansowa', 'AM', 1, '11', 'M1', 'mln_pln', 'PLN million', 'Narrow money M1, stock (NBP)'),
    (
        'currency_in_circulation', 'podaz_bilansowa', 'AM', 1, '1',
        'Currency in circulation (excluding MFIs'' vault cash)', 'mln_pln', 'PLN million',
        'Currency in circulation excluding MFIs'' vault cash, stock (NBP)'
    ),
    (
        'm3_growth_transactions', 'podaz_bilansowa', 'AM_12MP', 1, '21', 'M3 > transactions', 'pct', '%',
        'Broad money M3, annual growth rate, transaction-based, not seasonally adjusted (NBP)'
    ),
    (
        'household_loans', 'nalez_zobow_mif', 'MIF_N_GD', 1, '7', 'Loans > total', 'mln_pln', 'PLN million',
        'MFI loans to households, stock (NBP)'
    ),
    (
        'nfc_loans', 'nalez_zobow_mif', 'MIF_N_P', 1, '7', 'Loans > total', 'mln_pln', 'PLN million',
        'MFI loans to non-financial corporations, stock (NBP)'
    ),
    (
        'household_deposits', 'nalez_zobow_mif', 'MIF_Z_GD', 1, '18',
        'MFIs deposits and other liabilities to households > total', 'mln_pln', 'PLN million',
        'MFI deposits and other liabilities to households, excluding repos, stock (NBP)'
    ),
    (
        'nfc_deposits', 'nalez_zobow_mif', 'MIF_Z_P', 1, '17',
        'MFIs deposits and other liabilities to non-financial corporations > total', 'mln_pln', 'PLN million',
        'MFI deposits and other liabilities to non-financial corporations, excluding repos, stock (NBP)'
    )
),

rows_in as (
    select
        s.*,
        x.measure_code,
        x.unit_name,
        x.measure_name
    from {{ ref('nbp_monetary_series') }} as s
    inner join selected as x
        on
            s.entity = x.entity and s.sheet_name = x.sheet_name and s.table_no = x.table_no
            and s.item_code = x.item_code and s.item_label = x.item_label and s.unit_code = x.unit_code
    where s.cell_status = 'ok' and s.value is not null
)

select
    'nbp_monetary' as source_system,
    'monetary' as block_id,
    'NBP monetary and MFI balance-sheet statistics' as block_name,
    'nbp_monetary:monetary:' || unit_code || ':' || measure_code as measure_key,
    measure_name,
    measure_code as measure_codes,
    unit_code,
    unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    period_date as date_key,
    strftime(period_date, '%Y-%m') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from rows_in
