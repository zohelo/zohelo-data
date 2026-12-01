{{ config(alias='build_nbp_banking', tags=['gold_block']) }}
{# Gold build stage: NBP capital adequacy of the banking sector (PLG-038) and senior loan officer opinion survey
   (PLG-044), observations of silver.nbp_banking_capital_adequacy and silver.nbp_banking_credit_survey. Every Silver
   value:
   - block capital_adequacy: one measure per sheet x item, quarterly; the Own_Funds items carry the prefix
     'own_funds_' (that sheet repeats the CET1 total of Capital_Ratio, kept as published on each);
   - block credit_survey: one measure per statistic (net percentage, diffusion index) x question x item, quarterly,
     dated by the quarter the question refers to (Silver's horizon): state questions by the past quarter, prediction
     questions by the quarter in which the survey is run and which they ask about, so no value is dated after its
     survey (an expectation recorded in the survey, not a projection of a value).
   Every measure has one frequency (Q), so series_key (which carries none) and date_key are unique together. Codes come
   from Silver's closed lists (item_code, question_no, statistic_code: not_null and accepted_values there), never from
   a column position. Poland only (geography 'PL', no breakdown). Values and units as published (D33, no rescaling:
   PLN million, per cent, and the survey's fractions as 'share'); only cells with a number (cell_status 'ok'). #}
with capital as (
    select
        'capital_adequacy' as block_id,
        'NBP capital adequacy of the banking sector (COREP)' as block_name,
        case when sheet_name = 'Own_Funds' then 'own_funds_' else '' end || item_code as measure_code,
        item_label
        || case when sheet_name = 'Own_Funds' then ' (own funds table)' else '' end
        || ', banking sector (NBP, COREP)' as measure_name,
        unit_code,
        case unit_code when 'mln_pln' then 'PLN million' else '%' end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_banking_capital_adequacy') }}
    where cell_status = 'ok' and value is not null
),

survey as (
    select
        'credit_survey' as block_id,
        'NBP senior loan officer opinion survey' as block_name,
        statistic_code || '_q' || cast(question_no as varchar) || '_' || item_code as measure_code,
        trim(regexp_replace(question_label, '^Q\.\d+:\s*|\s*\([SP]\)$', '', 'g'))
        || ': ' || item_label
        || case statistic_code when 'net' then ', net percentage' else ', diffusion index' end
        || case horizon when 'P' then ', expected for the next three months' else ', past three months' end
        || ' (NBP senior loan officer survey, Q' || cast(question_no as varchar) || ')' as measure_name,
        unit_code,
        'share (1 = 100%)' as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_banking_credit_survey') }}
    where cell_status = 'ok' and value is not null
),

rows_in as (
    select * from capital
    union all
    select * from survey
)

select
    'nbp_banking' as source_system,
    block_id,
    block_name,
    'nbp_banking:' || block_id || ':' || unit_code || ':' || measure_code as measure_key,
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
