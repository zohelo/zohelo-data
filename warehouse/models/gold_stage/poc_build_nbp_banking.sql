{{ config(alias='build_nbp_banking', tags=['gold_block']) }}
{# Gold build stage: NBP capital adequacy of the banking sector (PLG-038), senior loan officer opinion survey
   (PLG-044) and banking sector financial data (PLG-037), observations of silver.nbp_banking_capital_adequacy,
   silver.nbp_banking_credit_survey and silver.nbp_banking_sector. Every Silver value:
   - block capital_adequacy: one measure per sheet x item, quarterly; the Own_Funds items carry the prefix
     'own_funds_' (that sheet repeats the CET1 total of Capital_Ratio, kept as published on each);
   - block credit_survey: one measure per statistic (net percentage, diffusion index) x question x item, quarterly,
     dated by the quarter the question refers to (Silver's horizon): state questions by the past quarter, prediction
     questions by the quarter in which the survey is run and which they ask about, so no value is dated after its
     survey (an expectation recorded in the survey, not a projection of a value);
   - block banking_sector: one measure per workbook x sheet x heading path (Silver's item_code), monthly (quarterly
     for the four quarterly frozen sheets: the frequency is Silver's, per sheet); a period that the sheet marks with a
     significant change against the period before is observation status 'break'. The frozen 2009-2017 sheets are
     measures of their own (other tables, other headings), never joined to the 2018 series.
   Every measure has one frequency (Q, or M/Q per sheet in banking_sector), so series_key (which carries none) and date_key are unique together. Codes come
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

sector as (
    select
        'banking_sector' as block_id,
        'NBP banking sector financial data' as block_name,
        item_code as measure_code,
        sheet_title || ': ' || item_path
        || case
            when sheet_name = 'Income statement' or entity = 'income_1995' then ', cumulated from January' else ''
        end
        || case when entity like '%\_1995' escape '\' then ' (2009-2017 table)' else '' end
        || ', banking sector (NBP)' as measure_name,
        unit_code,
        'PLN million' as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        case when period_marker is null then 'ok' else 'break' end as observation_status_key,
        source_version,
        raw_sha256
    from {{ ref('nbp_banking_sector') }}
    where cell_status = 'ok' and value is not null
),

rows_in as (
    select
        *,
        'ok' as observation_status_key
    from capital
    union all
    select
        *,
        'ok' as observation_status_key
    from survey
    union all
    select
        block_id,
        block_name,
        measure_code,
        measure_name,
        unit_code,
        unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256,
        observation_status_key
    from sector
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
    observation_status_key,
    source_version,
    raw_sha256
from rows_in
