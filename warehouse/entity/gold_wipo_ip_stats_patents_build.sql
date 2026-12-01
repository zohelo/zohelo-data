-- Gold build stage of WIPO IP Statistics patents (register GL-032), by rule (docs/gold-coverage.md; rule in
-- docs/sources/wipo_ip_stats.md "Gold by rule"): every published count of silver.wipo_ip_stats_patent_publications
-- and silver.wipo_ip_stats_patent_grants, every filing office, applicant origin, WIPO technology field and year, in
-- the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by
-- warehouse/observations.py to each of the two tables' files as one block; the two tables share one shape (same
-- file, same Silver rules), so they share this stage. Relations:
--   silver      the data files of ONE of the two Silver tables (office x origin x technology field x year)
--   geo_map     gold.map_geography rows of wipo_ip_stats (static: ISO2 of every Gold country)
--   block_id    = the Silver table, from its measure column (publications -> wipo_ip_stats_patent_publications,
--                 grants -> wipo_ip_stats_patent_grants); any other measure gives no block and fails the not_null
--                 check of the builder
--   measure_key = wipo_ip_stats:<table>:<unit>@A, unit publications or grants (the curated stage's units)
--   geography   = the filing office (the office that received the filing), by ISO2 through the map; regional
--                 offices (EP, EA, AP, OA, GC), historical codes (CS, YU, DD, AN), other codes without a Gold
--                 country and '**' stay _X with their code kept
--   breakdown   = {"applicant_origin": <origin code as published, '**' not stated>, "technology_field": <0-35>}
--                 always; the files publish no total of either, so no series is a total (the curated
--                 build_wipo_ip_stats keeps the sums by office and by origin and the field totals)
--   value       = the published count (D33), frequency A, date_key 1 January of the year
--   status      = ok (the files carry no flags)
--   name        = the measure's description; names of breakdown codes are not stored (gold-coverage decision 7)
-- Not loaded: a row without a count or a year (null in Silver: a cell of another shape; none so far; nothing is
-- 0-filled). Silver's unique test on office x origin x field x year makes a repeated series_key x date_key
-- impossible; one would reject the block.
select
    'wipo_ip_stats' as source_system,
    case s.measure
        when 'publications' then 'wipo_ip_stats_patent_publications'
        when 'grants' then 'wipo_ip_stats_patent_grants'
    end as block_id,
    case s.measure
        when 'publications' then 'WIPO patent publications: every filing office x applicant origin x technology field'
        when 'grants' then 'WIPO patent grants: every filing office x applicant origin x technology field'
    end as block_name,
    case s.measure
        when 'publications' then 'wipo_ip_stats:wipo_ip_stats_patent_publications:publications@A'
        when 'grants' then 'wipo_ip_stats:wipo_ip_stats_patent_grants:grants@A'
    end as measure_key,
    case s.measure
        when 'publications' then 'Patent publications'
        when 'grants' then 'Patent grants'
    end || ' at the filing office, by applicant origin and WIPO technology field (WIPO)' as measure_name,
    s.measure as measure_codes,
    s.measure as unit_code,
    'patent ' || s.measure as unit_name,
    s.office_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(s.year, 1, 1) as date_key,
    cast(s.year as varchar) as period_label,
    '{"applicant_origin": ' || to_json(s.origin_code)
    || ', "technology_field": ' || to_json(s.technology_field_code) || '}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(s.value as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join geo_map as g on s.office_code = g.source_code
where s.value is not null and s.year is not null
