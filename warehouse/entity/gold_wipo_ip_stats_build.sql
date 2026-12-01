-- Gold build stage of WIPO IP Statistics (register GL-032), by rule (docs/gold-coverage.md; rule in
-- docs/sources/wipo_ip_stats.md "Gold by rule"): every published count of the three Silver tables
-- silver.wipo_ip_stats_patent_publications, silver.wipo_ip_stats_patent_grants and silver.wipo_ip_stats_designs,
-- every filing office, applicant origin, WIPO technology field or Locarno class and year, in the common observation
-- shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to each table's files
-- as one block; the tables share this stage. Relations:
--   silver      the data files of ONE of the three Silver tables (patents: office x origin x technology field x
--               year; designs: measure x office x origin x Locarno class x year). The class column is
--               technology_field_code in the patent tables and locarno_class in the design table; the stage takes
--               whichever of the two the table has (DuckDB COLUMNS), so one stage reads both shapes
--   geo_map     gold.map_geography rows of wipo_ip_stats (static: ISO2 of every Gold country)
--   block_id    = the Silver table, from its measure column (publications -> wipo_ip_stats_patent_publications,
--                 grants -> wipo_ip_stats_patent_grants, applications and registrations -> wipo_ip_stats_designs); a
--                 row of any other measure gets no measure_key and fails the builder's not_null check
--   measure_key = wipo_ip_stats:<table>:<unit>[:<measure>]@A: patents wipo_ip_stats:<table>:publications@A and
--                 :grants@A; designs wipo_ip_stats:wipo_ip_stats_designs:designs:applications@A and
--                 :registrations@A (unit designs, the design count, not the number of applications); the units of
--                 the curated stage, each with a unit_map row of the source
--   geography   = the filing office (the office that received the filing), by ISO2 through the map; regional
--                 offices (EP, EM, EA, AP, OA, GC, BX), historical codes (CS, YU, DD, AN), other codes without a Gold
--                 country and '**' stay _X with their code kept
--   breakdown   = {"applicant_origin": <origin code as published, '**' not stated>, "technology_field": <0-35>} for
--                 patents, {"applicant_origin": ..., "locarno_class": <0-32>} for designs, always. The files publish
--                 no total of either dimension, so no series is a total; the curated build_wipo_ip_stats keeps the
--                 sums by office and by origin (and the patent field totals). A sum of design rows is not an
--                 office's total: the design files hold only the offices that report designs by class
--   value       = the published count (D33), frequency A, date_key 1 January of the year
--   status      = ok (the files carry no flags)
--   name        = the measure's description; names of breakdown codes are not stored (gold-coverage decision 7)
-- Not loaded: a row without a count or a year (null in Silver: a cell of another shape; none so far; nothing is
-- 0-filled). Silver's unique tests (office x origin x class x year; designs also x measure) make a repeated
-- series_key x date_key impossible; one would reject the block.
with cells as (
    select
        s.measure,
        s.office_code,
        s.origin_code,
        coalesce(*columns('^(technology_field_code|locarno_class)$')) as class_code,
        s.year,
        s.value,
        s.source_version,
        s.raw_sha256,
        case when s.measure in ('publications', 'grants') then 'technology_field' else 'locarno_class' end
            as class_dimension,
        case s.measure
            when 'publications' then 'wipo_ip_stats_patent_publications'
            when 'grants' then 'wipo_ip_stats_patent_grants'
            when 'applications' then 'wipo_ip_stats_designs'
            when 'registrations' then 'wipo_ip_stats_designs'
        end as block_id
    from silver as s
    where s.value is not null and s.year is not null
)

select
    'wipo_ip_stats' as source_system,
    r.block_id,
    case r.block_id
        when 'wipo_ip_stats_patent_publications'
            then 'WIPO patent publications: every filing office x applicant origin x technology field'
        when 'wipo_ip_stats_patent_grants'
            then 'WIPO patent grants: every filing office x applicant origin x technology field'
        else 'WIPO industrial designs in applications and registrations: every office x applicant origin x Locarno class'
    end as block_name,
    case r.measure
        when 'publications' then 'wipo_ip_stats:wipo_ip_stats_patent_publications:publications@A'
        when 'grants' then 'wipo_ip_stats:wipo_ip_stats_patent_grants:grants@A'
        when 'applications' then 'wipo_ip_stats:wipo_ip_stats_designs:designs:applications@A'
        when 'registrations' then 'wipo_ip_stats:wipo_ip_stats_designs:designs:registrations@A'
    end as measure_key,
    case r.measure
        when 'publications' then 'Patent publications at the filing office, by applicant origin and WIPO technology field'
        when 'grants' then 'Patent grants at the filing office, by applicant origin and WIPO technology field'
        when 'applications' then 'Industrial designs in applications (design count) at the office, by applicant origin and Locarno class'
        when 'registrations' then 'Industrial designs in registrations (design count) at the office, by applicant origin and Locarno class'
    end || ' (WIPO)' as measure_name,
    r.measure as measure_codes,
    case when r.class_dimension = 'technology_field' then r.measure else 'designs' end as unit_code,
    case when r.class_dimension = 'technology_field' then 'patent ' || r.measure else 'industrial designs' end
        as unit_name,
    r.office_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(r.year, 1, 1) as date_key,
    cast(r.year as varchar) as period_label,
    '{"applicant_origin": ' || to_json(r.origin_code)
    || ', "' || r.class_dimension || '": ' || to_json(r.class_code) || '}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(r.value as double) as value,
    'ok' as observation_status_key,
    r.source_version,
    r.raw_sha256
from cells as r
left join geo_map as g on r.office_code = g.source_code
