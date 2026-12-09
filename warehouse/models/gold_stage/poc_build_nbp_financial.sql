{{ config(alias='build_nbp_financial', tags=['gold_block']) }}
{# Gold build stage: NBP financial accounts (PLG-039) and investment funds statistics (PLG-040), observations of
   silver.nbp_financial_accounts and silver.nbp_financial_investment_funds. Every Silver value:
   - block financial_accounts: one measure per file x consolidation x data type x item x instrument x sector (or
     debtor x creditor for the from-whom-to-whom file). The code starts with the file: 'q' quarterly accounts
     (krf), 'wtw' from-whom-to-whom (quarterly), 'a_con' / 'a_ncon' annual consolidated / non-consolidated (rrf), so
     each measure_key has one frequency (series_key carries none). Parts are joined by '.', codes inside a part by
     '_': 'q.s.b.bf90_b9f.s14' = quarterly, stocks, balancing item BF.90 (financial net worth), households.
   - block investment_funds: one measure per item (sheet and label path, Silver item_code), in million PLN or, on
     Tab.1, a number of entities; only cells with a value ('*' confidential and '(.)' no information are no rows).
   Codes come from Silver (columns found by header text; items by their label path), never from a position. Poland
   only (geography 'PL'): sectors and holders are measure parts, so every series is the total for Poland
   (is_total). Values and units as published (D33): million PLN never rescaled, nested items never summed with their
   parents; NBP's printed zeros kept. Status 'estimated' for Q2 2022 on the sheets that say so (Tab.2, Tab.5), else
   'ok'. #}
with fa as (
    select
        *,
        regexp_replace(replace(replace(lower(instrument), '(a)', ''), '.', ''), '[+/]', '_', 'g') as instrument_code,
        regexp_replace(replace(lower(sector), '.', ''), '\+', '_', 'g') as sector_code,
        regexp_replace(replace(lower(debtor), '.', ''), '\+', '_', 'g') as debtor_code,
        regexp_replace(replace(lower(creditor), '.', ''), '\+', '_', 'g') as creditor_code
    from {{ ref('nbp_financial_accounts') }}
    where cell_status = 'ok' and value is not null
),

sector_names (code, name) as (
    values
    ('S.11', 'non-financial corporations'),
    ('S.121+S.122+S.123', 'monetary financial institutions'),
    ('S.121', 'central bank'),
    ('S.122+S.123', 'other monetary financial institutions'),
    ('S.124', 'investment funds except money market funds'),
    (
        'S.125+S.126+S.127',
        'other financial intermediaries, financial auxiliaries, captive financial institutions and money lenders'
    ),
    ('S.128', 'insurance corporations'),
    ('S.129', 'pension funds'),
    ('S.128+S.129', 'insurance corporations and pension funds'),
    ('S.13', 'general government'),
    ('S.14', 'households'),
    ('S.15', 'non-profit institutions serving households'),
    ('S.14+S.15', 'households and non-profit institutions serving households'),
    ('S.2', 'rest of the world')
),

instrument_names (code, name) as (
    values
    ('(A)F.11', 'monetary gold'),
    ('(A)F.12', 'special drawing rights (SDRs)'),
    ('(A)F.21', 'currency'),
    ('(A)F.22', 'transferable deposits'),
    ('(A)F.29', 'other deposits'),
    ('(A)F.22+(A)F.29', 'deposits'),
    ('(A)F.31', 'short-term debt securities'),
    ('(A)F.32', 'long-term debt securities'),
    ('(A)F.41', 'short-term loans'),
    ('(A)F.42', 'long-term loans'),
    ('(A)F.511', 'listed shares'),
    ('(A)F.512', 'unlisted shares'),
    ('(A)F.519', 'other equity'),
    ('(A)F.52', 'investment fund shares or units'),
    ('(A)F.521', 'money market fund shares or units'),
    ('(A)F.522', 'non-MMF investment fund shares or units'),
    (
        '(A)F.61+(A)F.66',
        'non-life insurance technical reserves and provisions for calls under standardised guarantees'
    ),
    ('(A)F.62', 'life insurance and annuity entitlements'),
    (
        '(A)F.63+(A)F.64+(A)F.65',
        'pension entitlements, claims of pension funds on pension managers and entitlements to non-pension benefits'
    ),
    ('(A)F.7', 'financial derivatives and employee stock options'),
    ('(A)F.81', 'trade credits and advances'),
    ('(A)F.89', 'other accounts receivable/payable')
),

labelled as (
    select
        f.*,
        case f.entity
            when 'krf_series' then 'q'
            when 'krf_wtw_series' then 'wtw'
            when 'rrf_series' then case f.consolidation when 'S' then 'a_con' when 'N' then 'a_ncon' end
        end as file_code,
        case f.entity
            when 'krf_series' then 'quarterly'
            when 'krf_wtw_series' then 'from whom to whom'
            when 'rrf_series' then
                case f.consolidation when 'S' then 'annual, consolidated' when 'N' then 'annual, non-consolidated' end
        end as file_name,
        case
            when f.instrument = 'BF.90/B.9F' and f.data_type = 'S' then 'financial net worth (BF.90)'
            when f.instrument = 'BF.90/B.9F' then 'net lending (+) / net borrowing (-) (B.9F)'
            when f.item = 'A' then 'financial assets, ' || i.name
            when f.item = 'Z' then 'liabilities, ' || i.name
            when f.item = 'none' then i.name
        end as item_name,
        case f.data_type
            when 'S' then 'stocks at the end of the ' || case f.frequency when 'Q' then 'quarter' else 'year' end
            when 'T' then 'transactions in the ' || case f.frequency when 'Q' then 'quarter' else 'year' end
        end as flow_name,
        case
            when f.entity = 'krf_wtw_series' then 'debtor ' || d.name || ', creditor ' || c.name
            else s.name
        end as sector_name
    from fa as f
    left join instrument_names as i on f.instrument = i.code
    left join sector_names as s on f.sector = s.code
    left join sector_names as d on f.debtor = d.code
    left join sector_names as c on f.creditor = c.code
),

financial_accounts as (
    select
        'financial_accounts' as block_id,
        'NBP financial accounts' as block_name,
        case
            when entity = 'krf_wtw_series'
                then concat_ws('.', file_code, instrument_code, debtor_code, creditor_code)
            else concat_ws('.', file_code, lower(data_type), lower(item), instrument_code, sector_code)
        end as measure_code,
        'Financial accounts, ' || file_name || ': ' || item_name || ', ' || flow_name || ', ' || sector_name
        || ', million PLN (NBP)' as measure_name,
        unit_code,
        'million PLN' as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        'ok' as observation_status_key,
        source_version,
        raw_sha256
    from labelled
),

investment_funds as (
    select
        'investment_funds' as block_id,
        'NBP investment funds statistics' as block_name,
        item_code as measure_code,
        'Investment funds ('
        || case sheet_name
            when 'Tab.1' then 'entities of the investment funds market'
            when 'Tab.2' then 'selected groups of funds'
            when 'Tab.3' then 'open-end funds'
            when 'Tab.4' then 'specialised open-end funds'
            when 'Tab.5' then 'closed-end funds'
            when 'Tab.6' then 'sales and redemptions of units'
        end
        || ', NBP ' || sheet_name || '): '
        || trim(regexp_replace(regexp_replace(item_path, '(,? ?of which:?|:)', '', 'gi'), ' +', ' ', 'g'))
        || case unit_code when 'number' then ', number' else ', million PLN' end as measure_name,
        unit_code,
        case unit_code when 'number' then 'number' else 'million PLN' end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        case when is_estimated then 'estimated' else 'ok' end as observation_status_key,
        source_version,
        raw_sha256
    from {{ ref('nbp_financial_investment_funds') }}
    where cell_status = 'ok' and value is not null
),

rows_in as (
    select * from financial_accounts
    union all
    select * from investment_funds
)

select
    'nbp_financial' as source_system,
    block_id,
    block_name,
    'nbp_financial:' || block_id || ':' || unit_code || ':' || measure_code as measure_key,
    measure_name,
    measure_code as measure_codes,
    unit_code,
    unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    period_date as date_key,
    period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    observation_status_key,
    source_version,
    raw_sha256
from rows_in
