{{ config(alias='build_nbp_payments', tags=['gold_block']) }}
{# Gold build stage: NBP banknotes and coins in circulation (PLG-041) and payment cards, card transactions, ATMs and
   acquiring (PLG-045), observations of silver.nbp_payments_cash and silver.nbp_payments_cards. Every Silver value:
   - block cash: one measure per workbook x item: 'circulation_' + item (end of month, M), the lodgement and withdrawal
     items as named in Silver ('volume_...', 'value_...', quarter flows, Q) and the frequency rates of return
     ('..._return_cycles', '..._return_days', rolling four quarters, Q);
   - block cards: one measure per workbook x frequency x item, '<workbook>_<q|a>__<item>' (for example
     'transactions_value_q__total'): the quarterly and annual sheets are separate measures, and the share rows of the
     number and value workbooks stay apart by the workbook prefix.
   Every measure has one frequency, so series_key (which carries none) and date_key are unique together. Codes come
   from Silver's closed lists (item_code: not_null and accepted_values there), never from a column position. Poland
   only (geography 'PL', no breakdown). Values and units as published (D33, no rescaling: million pieces, million zł,
   zł, numbers, per cent, times, days); only cells with a number (cell_status 'ok'). #}
with cash as (
    select
        'cash' as block_id,
        'NBP banknotes and coins in circulation' as block_name,
        case when entity = 'cash_structure' then 'circulation_' else '' end || item_code as measure_code,
        case entity
            when 'cash_structure' then 'Banknotes and coins in circulation at the end of the month'
            when 'cash_flows' then 'Lodgements at and withdrawals from NBP in the quarter'
            else 'Frequency rate of return to NBP, last four quarters'
        end || ': ' || item_label || ' (NBP)' as measure_name,
        unit_code,
        case unit_code
            when 'mln_pieces' then 'million pieces'
            when 'mln_pln' then 'PLN million'
            when 'times' then 'times'
            else 'days'
        end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_payments_cash') }}
    where cell_status = 'ok' and value is not null
),

cards as (
    select
        'cards' as block_id,
        'NBP payment cards, card transactions, ATMs and acquiring' as block_name,
        case entity
            when 'card_transactions_number' then 'transactions_number'
            when 'card_transactions_value' then 'transactions_value'
            else entity
        end || '_' || lower(frequency) || '__' || item_code as measure_code,
        case entity
            when 'cards' then 'Payment cards in issue'
            when 'card_transactions_number' then 'Number of payment card transactions'
            when 'card_transactions_value' then 'Value of payment card transactions'
            when 'atms' then 'ATMs and cash deposit machines'
            else 'Card acquiring in Poland'
        end || ': ' || item_label
        || case frequency when 'Q' then ', quarterly' else ', annual' end || ' (NBP)' as measure_name,
        unit_code,
        case unit_code when 'pln' then 'PLN' when 'pct' then '%' else 'number' end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_payments_cards') }}
    where cell_status = 'ok' and value is not null
),

rows_in as (
    select * from cash
    union all
    select * from cards
)

select
    'nbp_payments' as source_system,
    block_id,
    block_name,
    'nbp_payments:' || block_id || ':' || unit_code || ':' || measure_code as measure_key,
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
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from rows_in
