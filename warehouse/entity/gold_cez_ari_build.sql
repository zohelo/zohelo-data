-- Gold build stage of the Centrum e-Zdrowia ARI report (register PLS-039, dane.gov.pl dataset 3413), by rule
-- (docs/gold-coverage.md): every ARI count of silver.cez_ari_weekly in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Weekly
-- periods go to the per-block tables with their own frequency (D35 (4)); the curated fact_* tables have no weekly
-- fact, so this source has no poc_build stage and no KPI yet (playbook "Time"). Relations:
--   silver      the data files of silver.cez_ari_weekly (ISO week x age group x powiat)
--   geo_map     gold.map_geography rows of cez_ari (4-digit TERYT powiat code -> powiat; poc_geography__cez_ari)
--   measure_key = cez_ari:cez_ari_weekly:medical_events:ari_events@W: lb_zdarzen_med_ari, medical events reported for
--                 acute respiratory infections (the report's outpatient consultations); one frequency (W)
--   value       = the count as published (D33); published zeros are kept
--   breakdown   = {"age_group": <label>} (18 groups as published; Silver maps the two spreadsheet-mangled labels back
--                 by an explicit list); no all-ages total is derived (is_total false): the file has no such row and a
--                 sum is an own calculation
--   date_key    = the ISO week's Monday (Silver's week_start); period_label as published, 2024-02
--   geography   = the powiat through the map; a code the map does not know stays _X with its code
--   status      = `ok`
-- Not loaded: all medical events (lb_zdarzen_med; stay in Silver, both counts would double the rows), a cell whose text
-- is not an integer (Silver status `unparsed`, no value; none in the file). A cell the file lacks has no Silver row and
-- no Gold row; nothing is 0-filled.
select
    'cez_ari' as source_system,
    'cez_ari_weekly' as block_id,
    'Centrum e-Zdrowia: outpatient medical events for acute respiratory infections (powiat, week, age group)'
        as block_name,
    'cez_ari:cez_ari_weekly:medical_events:ari_events@W' as measure_key,
    'Outpatient medical events for acute respiratory infections, by powiat, week and age group (Centrum e-Zdrowia, '
    || 'weekly)' as measure_name,
    'ari_events' as measure_codes,
    'medical_events' as unit_code,
    'medical events' as unit_name,
    s.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'W' as frequency,
    s.week_start as date_key,
    s.period_label,
    cast(to_json({ 'age_group': s.age_group }) as varchar) as breakdown_json,
    cast(to_json({ 'age_group': s.age_group }) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(s.ari_events as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join geo_map as g on s.area_code = g.source_code
where s.ari_events_status = 'ok' and s.ari_events is not null
