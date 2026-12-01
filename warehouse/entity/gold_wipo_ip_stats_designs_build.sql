-- Gold build stage of WIPO IP Statistics industrial designs (register GL-032), by rule (docs/gold-coverage.md; rule
-- in docs/sources/wipo_ip_stats.md "Gold by rule"): every published design count of silver.wipo_ip_stats_designs,
-- in applications and in registrations, every office, applicant origin, Locarno class and year, in the common
-- observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the
-- table's files as one block. Relations:
--   silver      the data files of silver.wipo_ip_stats_designs (measure x office x origin x Locarno class x year)
--   geo_map     gold.map_geography rows of wipo_ip_stats (static: ISO2 of every Gold country)
--   block_id    = wipo_ip_stats_designs (the Silver table)
--   measure_key = wipo_ip_stats:wipo_ip_stats_designs:designs:<applications|registrations>@A: unit designs (the
--                 design count, not the number of applications, as the curated stage); the published measure
--                 defines the measure
--   geography   = the office, by ISO2 through the map; regional offices (EM, BX, OA, AP, EA), historical codes
--                 (AN), other codes without a Gold country and '**' stay _X with their code kept
--   breakdown   = {"applicant_origin": <origin code as published, '**' not stated>, "locarno_class": <0-32>}
--                 always; no published totals, so no series is a total. The files hold only the offices that report
--                 designs by class, so a sum of these rows is not an office's total (curated stage, same reason)
--   value       = the published count (D33), frequency A, date_key 1 January of the year
--   status      = ok (the files carry no flags)
--   name        = the measure's description; names of breakdown codes are not stored (gold-coverage decision 7)
-- Not loaded: a row without a count or a year (null in Silver; none so far; nothing is 0-filled). Silver's unique
-- test on measure x office x origin x class x year makes a repeated series_key x date_key impossible; one would
-- reject the block.
select
    'wipo_ip_stats' as source_system,
    'wipo_ip_stats_designs' as block_id,
    'WIPO industrial designs in applications and registrations: every office x applicant origin x Locarno class'
        as block_name,
    'wipo_ip_stats:wipo_ip_stats_designs:designs:' || s.measure || '@A' as measure_key,
    case s.measure
        when 'applications' then 'Industrial designs in applications (design count)'
        when 'registrations' then 'Industrial designs in registrations (design count)'
    end || ' at the office, by applicant origin and Locarno class (WIPO)' as measure_name,
    s.measure as measure_codes,
    'designs' as unit_code,
    'industrial designs' as unit_name,
    s.office_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(s.year, 1, 1) as date_key,
    cast(s.year as varchar) as period_label,
    '{"applicant_origin": ' || to_json(s.origin_code)
    || ', "locarno_class": ' || to_json(s.locarno_class) || '}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(s.value as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join geo_map as g on s.office_code = g.source_code
where s.value is not null and s.year is not null and s.measure in ('applications', 'registrations')
