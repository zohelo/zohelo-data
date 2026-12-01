-- Gold build stage of the World Bank Enterprise Surveys (register GL-010, Data360 dataset WB_ES), by rule
-- (docs/gold-coverage.md; rule in docs/sources/world_bank_es.md "Gold by rule"): every published value of
-- silver.world_bank_es_observations, every indicator (WB_ES_T_* all firms, WB_ES_M_* manufacturing, WB_ES_S_*
-- services), economy, survey year and breakdown, in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.world_bank_es_observations (indicator × economy × sex × age × urbanisation
--               × sector × firm size × other firm characteristic × unit × survey year, newest file)
--   geo_map     gold.map_geography rows of world_bank_es (static: ISO3 of every Gold country)
--   measure_key = world_bank_es:world_bank_es_observations:<unit>:<INDICATOR>@A: one measure per indicator, as the
--                 curated stage (each indicator has one unit); <unit> is UNIT_MEASURE, with _E<UNIT_MULT> when the
--                 multiplier is not 0 (0 in every row so far; such a code stays unmapped and is reported)
--   breakdown   = the published codes of COMP_BREAKDOWN_1 (sector), COMP_BREAKDOWN_2 (firm size) and
--                 COMP_BREAKDOWN_3 (other firm characteristic) always, and SEX, AGE and URBANISATION when not '_Z'
--                 ('_Z' in every row so far, so they add nothing to the key until the source fills them);
--                 is_total when every one of them is '_T' (total) or '_Z' (not applicable)
--   value       = as published (D33): % of firms, %, days, index, score, number, years, hours, weeks, months
--   date_key    = 1 January of the survey year, frequency A (survey years are irregular per economy)
--   geography   = by ISO3 through the map; a code without a Gold country (TWN) stays _X with its code
--   status      = OBS_STATUS A or empty 'ok', P 'provisional', E 'estimated', any other flag 'flagged'
--   name        = indicator label and unit label (one per measure: the greatest label, the same on every run)
-- Not loaded: a row without a number (value null in Silver: OBS_VALUE empty or not numeric; none so far; nothing is
-- 0-filled; published zeros are loaded), a row flagged F (forecast; projections are not observations), a year that
-- is not a 4-digit year (year null in Silver), and a year after the year of the file's version (the first 4-digit
-- year in source_version): the file publishes survey results only. A second published row of one series and year
-- would repeat series_key × date_key and reject the block; Silver's grain test makes that impossible.
with placed as (
    select
        s.*,
        s.unit_measure || case when coalesce(s.unit_mult, 0) = 0 then '' else '_E' || cast(s.unit_mult as varchar) end
            as unit_code,
        try_cast(nullif(regexp_extract(s.source_version, '(19|20)\d{2}'), '') as integer) as version_year
    from silver as s
    where
        s.value is not null
        and not isnan(s.value)
        and not isinf(s.value)
        and s.year is not null
        and coalesce(s.obs_status, 'A') <> 'F'
),

named as (
    select
        p.*,
        max(p.indicator_label) over (partition by p.indicator, p.unit_code) as measure_label,
        max(p.unit_measure_label) over (partition by p.indicator, p.unit_code) as unit_label
    from placed as p
    where p.version_year is null or p.year <= p.version_year
)

select
    'world_bank_es' as source_system,
    'world_bank_es_observations' as block_id,
    'World Bank Enterprise Surveys: every indicator by economy, sector, firm size and firm characteristic (Data360 WB_ES)'
        as block_name,
    'world_bank_es:world_bank_es_observations:' || n.unit_code || ':' || n.indicator || '@A' as measure_key,
    coalesce(n.measure_label, n.indicator) || ', ' || coalesce(n.unit_label, n.unit_code) as measure_name,
    n.indicator as measure_codes,
    n.unit_code,
    coalesce(n.unit_label, n.unit_code) as unit_name,
    n.ref_area as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(n.year, 1, 1) as date_key,
    cast(n.year as varchar) as period_label,
    '{"comp_breakdown_1": ' || to_json(n.comp_breakdown_1)
    || ', "comp_breakdown_2": ' || to_json(n.comp_breakdown_2)
    || ', "comp_breakdown_3": ' || to_json(n.comp_breakdown_3)
    || case when coalesce(n.sex, '_Z') = '_Z' then '' else ', "sex": ' || to_json(n.sex) end
    || case when coalesce(n.age, '_Z') = '_Z' then '' else ', "age": ' || to_json(n.age) end
    || case when coalesce(n.urbanisation, '_Z') = '_Z' then '' else ', "urbanisation": ' || to_json(n.urbanisation) end
    || '}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    coalesce(n.comp_breakdown_1 in ('_T', '_Z'), false)
    and coalesce(n.comp_breakdown_2 in ('_T', '_Z'), false)
    and coalesce(n.comp_breakdown_3 in ('_T', '_Z'), false)
    and coalesce(n.sex, '_Z') in ('_T', '_Z')
    and coalesce(n.age, '_Z') in ('_T', '_Z')
    and coalesce(n.urbanisation, '_Z') in ('_T', '_Z') as is_total,
    n.value,
    case
        when coalesce(n.obs_status, 'A') = 'A' then 'ok'
        when n.obs_status = 'P' then 'provisional'
        when n.obs_status = 'E' then 'estimated'
        else 'flagged'
    end as observation_status_key,
    n.source_version,
    n.raw_sha256
from named as n
left join geo_map as g on n.ref_area = g.source_code
