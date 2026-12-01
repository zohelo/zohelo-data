-- Gold build stage of PKW election results (register PLG-029), by rule (docs/gold-coverage.md; rule in
-- docs/sources/pkw.md "Gold by rule"): every published value of silver.pkw_results, every election, level, area,
-- protocol column, committee list and candidate of the declared result files, in the common observation shape (the
-- 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one
-- block. Relations:
--   silver      the data files of silver.pkw_results (one published cell: election x level x file x area x column)
--   geo_map     gold.map_geography rows of pkw (static TERYT rows of macros/sources/pkw.sql, never Silver)
--   block_id    = pkw_results (the Silver table)
--   measure_key = pkw:pkw_results:<unit>:<election type>:<measure>@D. <measure> is Silver's measure_code (turnout,
--                 eligible_voters, ballots_issued, valid_votes, valid_votes_pct, invalid_votes, invalid_votes_pct,
--                 list_votes, list_share, candidate_votes); a protocol column (commissions, ballots, envelopes) is
--                 protocol:<header slug>, the header as published, lower case, Polish letters without diacritics,
--                 every other run of characters '_'. The unit is Silver's (pct, persons, votes, number; a protocol
--                 column of a per-cent file is pct). The President's two rounds are two dates of the same measures;
--                 every election type has its own measures, so one measure_key has one frequency (D)
--   geography   = the area of the row: PL (sejmiki town/country file), voivodeship WW, powiat WWPP, gmina WWPPGG by
--                 TERYT code, voivodeships of files without a code and the EP 2024 rows of cities with powiat rights
--                 by name (the curated stage's source codes). Abroad (one row per country) and ships are no Gold
--                 area: they stay _X with the code <level>:<Silver area_key> (e.g. gmina:abroad::Niemcy), so they
--                 are in Gold and never added to a Polish area
--   breakdown   = {"committee": <header or row label as published>} for list votes and shares (Poland file:
--                 plus "settlement": miasto | wies, the total column ogolem has none), {"candidate": <header as
--                 published>} for the President; '{}' and is_total for every other measure
--   value       = as published (D33: counts and per cents, never rescaled, no share computed); a published 0 is a
--                 0 (an empty cell has no Bronze row and so no row here)
--   date_key    = the election day (frequency D), period_label YYYY-MM-DD
--   status      = ok (the files carry no flags)
-- Not loaded: a cell without a number (value null: none so far; the Silver completeness test fails on one) and the
-- cells of two committees of one name (is_ambiguous: 12 cells of the sejmiki town/country file; never picked). The
-- curated poc_build_pkw (its own keys) stays the KPI layer; each of its rows is a row here.
with cells as (
    select
        s.*,
        case s.area_kind
            when 'country' then 'PL'
            when 'teryt' then s.area_code
            when 'voivodeship_name' then 'woj:' || lower(s.area_name)
            when 'city_powiat_name' then 'city:' || lower(s.wojewodztwo_name) || ':' || lower(s.area_name)
            else s.area_level || ':' || s.area_key
        end as geography_source_code,
        case
            when s.measure_code = 'protocol'
                then 'protocol:' || trim(
                    regexp_replace(
                        strip_accents(replace(lower(s.column_label), 'ł', 'l')), '[^a-z0-9]+', '_', 'g'
                    ),
                    '_'
                )
            else s.measure_code
        end as measure_part
    from silver as s
    where s.value is not null and not s.is_ambiguous
)

select
    'pkw' as source_system,
    'pkw_results' as block_id,
    'PKW election results: every published value of the area result files' as block_name,
    'pkw:pkw_results:' || c.unit_code || ':' || c.election_type || ':' || c.measure_part || '@D' as measure_key,
    case c.measure_code
        when 'turnout' then 'Turnout (%)'
        when 'eligible_voters' then 'Voters entitled to vote'
        when 'ballots_issued' then 'Voters who were issued ballot papers (in person and by post)'
        when 'valid_votes' then 'Valid votes cast for all lists or candidates'
        when 'valid_votes_pct' then 'Valid votes (% of votes cast)'
        when 'invalid_votes' then 'Invalid votes'
        when 'invalid_votes_pct' then 'Invalid votes (% of votes cast)'
        when 'list_votes' then 'Valid votes cast for the list of a committee'
        when 'list_share' then 'Share of the valid votes cast for the list of a committee (%)'
        when 'candidate_votes' then 'Valid votes cast for a candidate'
        when 'protocol' then 'Protocol: ' || c.column_label || case when c.unit_code = 'pct' then ' (%)' else '' end
    end || ', ' || case c.election_type
        when 'sejm' then 'Sejm elections'
        when 'pe' then 'European Parliament elections'
        when 'sejmik' then 'voivodeship assembly elections'
        when 'prezydent' then 'presidential elections'
    end || ' (PKW)' as measure_name,
    c.election_type || ':' || c.measure_part as measure_codes,
    c.unit_code,
    case c.unit_code when 'pct' then '%' when 'persons' then 'persons' when 'votes' then 'votes' else 'number' end
        as unit_name,
    c.geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    c.election_date as date_key,
    strftime(c.election_date, '%Y-%m-%d') as period_label,
    case
        when c.breakdown_code is null then '{}'
        when c.measure_code = 'candidate_votes' then '{"candidate": ' || to_json(c.breakdown_code) || '}'
        when c.settlement_code in ('miasto', 'wies')
            then '{"committee": ' || to_json(c.breakdown_code) || ', "settlement": "' || c.settlement_code || '"}'
        else '{"committee": ' || to_json(c.breakdown_code) || '}'
    end as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    c.breakdown_code is null as is_total,
    cast(c.value as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from cells as c
left join geo_map as g on c.geography_source_code = g.source_code
