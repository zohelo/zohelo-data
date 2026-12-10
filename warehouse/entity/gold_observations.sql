-- Gold fact rows of ONE block (docs/gold-coverage.md; Gold redesign P4, #3665 choices 3 and 4): every row of the
-- block's build stage (`build`: the 21-column common observation shape), one per series × period, with the columns of
-- a subject fact gold.fact_<subject_area>_<frequency> and the table each row goes to (`fact_table`, not written).
-- warehouse/observations.py checks the grain here (series_key × date_key unique; a rule key ends `@<frequency>`, so
-- it never meets a curated hand key in a fact) and then writes one file per table, each sorted by breakdown_sk,
-- measure_key, geography_key, series_key, date_key (the key columns run-length encode).
-- series_key as in the macro poc_series_key: measure | area (an unmatched area keeps its code) | breakdown.
-- Keys (poc_sk, macros/poc_keys.sql, computed here, never joined from a dimension): indicator_sk of measure_key and
-- source_sk of source_system as the block's measures compute them (gold_measures.sql, the same formula), geography_sk
-- of geography_key (an unmatched area `_X` with its source code, D50 rule 6, so two unmatched codes never share a key)
-- and unit_sk of the unit code as published (D33), each hashed once per distinct value of the block rather than per
-- row, breakdown_sk of the block's combination (`combinations`: gold_breakdown_combinations.sql, by the row's dataset,
-- the marked expression warehouse/observations.py puts in place, and breakdown text). gold_block =
-- rule:<source>:<block>: a fact's partition, so the per-block feed and the curated feed of one dataset never replace
-- each other.
-- Routing: a measure whose subject area (`measures`: gold_measures.sql) is a statistical subject of
-- seeds/subject_area.csv and whose frequency has a fact word (`fact_frequency`: ops/gold_shape.yaml
-- subject_fact_frequencies) goes to fact_<subject_area>_<word>; any other row ('_U', or a frequency without a fact)
-- stays in gold.<source>_observations ('observations'). A row lives in exactly one table.
with geographies as (
    select
        geography_key,
        geography_source_code,
        cast(
            cast(
                cast(
                    '0x'
                    || substr(
                        md5(
                            'geography|' || geography_key
                            || case when geography_key = '_X' then '|' || coalesce(geography_source_code, '') else '' end
                        ),
                        1,
                        16
                    ) as ubigint
                ) as bit
            ) as bigint
        ) as geography_sk
    from (select distinct
        geography_key,
        geography_source_code
    from build)
),

units as (
    select
        unit_code,
        cast(cast(cast('0x' || substr(md5('unit|' || coalesce(unit_code, '_U')), 1, 16) as ubigint) as bit) as bigint)
            as unit_sk
    from (select distinct unit_code from build)
)

select
    b.date_key,
    b.value,
    b.unit_code as unit_key,
    b.observation_status_key,
    b.measure_key
    || '|'
    || b.geography_key
    || case when b.geography_key = '_X' then ':' || coalesce(b.geography_source_code, '') else '' end
    || '|'
    || b.breakdown_json as series_key,
    b.measure_key,
    b.geography_key,
    m.indicator_sk,
    g.geography_sk,
    c.breakdown_sk,
    m.source_sk,
    u.unit_sk,
    b.source_system,
    b.block_id,
    'rule:' || b.source_system || ':' || b.block_id as gold_block,
    b.frequency,
    b.period_label,
    b.source_version,
    b.raw_sha256,
    coalesce('fact_' || s.subject_area || '_' || f.word, 'observations') as fact_table
from (select *, (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key from build) as b
left join combinations as c on b.dataset_key = c.dataset_key and b.breakdown_json = c.breakdown_json
left join measures as m on b.measure_key = m.measure_key
left join geographies as g
    on
        b.geography_key = g.geography_key
        and b.geography_source_code is not distinct from g.geography_source_code
left join units as u on b.unit_code is not distinct from u.unit_code
left join subject_areas as s on m.subject_area = s.subject_area
left join fact_frequency as f on b.frequency = f.frequency
