{{ config(alias='dim_indicator') }}
{# Gold redesign P2 (#3633 items 7–8): the indicator dimension, one row per activated measure of gold.dim_measure
   (measure_key), beside dim_measure, which zohelo-bi, ops/measure_names.py and kpi.py read until it retires in P6
   (expand/contract). Read from dim_measure only, never from the blocks.
   indicator_sk, source_sk and unit_sk are poc_sk of the natural keys (macros/poc_keys.sql), the same formula as
   dim_source.source_sk and dim_unit.unit_sk, so they join without a lookup; a measure without a unit code takes
   unit '_U'. name_pl, name_en: the reviewed names of gold.measure_name (O47), null until a measure is named; the
   names make this table rebuild with every names batch, harmless while no model reads it.
   conformed_unit_key: the unit_map row of the measure's unit code with the longest matching measure_key_pattern
   (empty = every measure), the rule of gold.bridge_kpi_measure (ties: tests/unit_map_pattern_ties.sql);
   base_unit_key is that unit's base. A unit code '_Z' or '_U' is the special member of dim_unit (conformed to
   itself, no base). frequencies: the codes of the measure as '|A|Q|'; frequency: the single code,
   else '_U'.
   additivity (additive | semi_additive_time | non_additive | unknown), decided in this order (additivity_basis):
   'declared', the gold.indicator_additivity row of the measure's source with the longest matching pattern (ties:
   tests/indicator_additivity_pattern_ties.sql); else 'unit_rate', non_additive when the conformed unit is a rate
   (unit is_rate); else 'none', unknown.
   domain_key, subject_area (Gold redesign P4, #3665 choice 1): the gold.indicator_subject row of the measure's
   source with the longest matching pattern (ties: tests/indicator_subject_pattern_ties.sql) names the domain_key, a
   group or subgroup of seed domain, whose subject_area is the measure's; a measure no row matches is '_U' in both
   and stays out of every subject fact (tests/dim_indicator_subject_unassigned.sql warns). feed: 'curated', the
   measures of the dbt build stages (hand keys); the per-block (rule-key) measures are gold.<source>_measures.
   Special members (is_special): '_Z' (not applicable) and '_U' (unknown); a total over indicators is never valid,
   so there is no '_T'. No inferred members (is_inferred false): every activated measure is a row. #}
with measures as (
    select
        measure_key,
        source_system,
        dataset_key,
        block_id,
        measure_name,
        kpi_keys,
        unit_key,
        frequencies,
        first_date,
        last_date
    from {{ ref('poc_dim_measure') }}
    where activated
),

units as (
    select
        m.measure_key,
        src.unit_key as conformed_unit_key
    from measures as m
    left join lateral (
        select arg_max(um.unit_key, length(coalesce(um.measure_key_pattern, ''))) as unit_key
        from {{ ref('unit_map') }} as um
        where
            um.source_system = m.source_system
            and um.unit_code = m.unit_key
            and m.measure_key like coalesce(nullif(um.measure_key_pattern, ''), '%')
    ) as src on true
),

declared as (
    select
        m.measure_key,
        d.additivity
    from measures as m
    left join lateral (
        select arg_max(ia.additivity, length(coalesce(ia.measure_key_pattern, ''))) as additivity
        from {{ ref('indicator_additivity') }} as ia
        where
            ia.source_system = m.source_system
            and m.measure_key like coalesce(nullif(ia.measure_key_pattern, ''), '%')
    ) as d on true
),

subjects as (
    select
        m.measure_key,
        coalesce(s.domain_key, tm.domain_key) as domain_key
    from measures as m
    left join lateral (
        select arg_max(isub.domain_key, length(coalesce(isub.measure_key_pattern, ''))) as domain_key
        from {{ ref('indicator_subject') }} as isub
        where
            isub.source_system = m.source_system
            and m.measure_key like coalesce(nullif(isub.measure_key_pattern, ''), '%')
    ) as s on true
    left join lateral (
        select tm.domain_key
        from read_csv('{{ invocation_args_dict["project_dir"] }}/dimension_lists/theme_map.csv') as tm
        where
            tm.source_system = m.source_system
            and m.block_id is not null
            and m.block_id = any(string_split(tm.block_ids, ' '))
        order by tm.domain_key
        limit 1
    ) as tm on true
),

resolved as (
    select
        m.*,
        coalesce(u.conformed_unit_key, case when m.unit_key in ('_Z', '_U') then m.unit_key end) as conformed_unit_key,
        cu.base_unit_key,
        case
            when d.additivity is not null then d.additivity
            when cu.is_rate then 'non_additive'
            else 'unknown'
        end as additivity,
        case
            when d.additivity is not null then 'declared'
            when cu.is_rate then 'unit_rate'
            else 'none'
        end as additivity_basis,
        coalesce(sd.subject_area, '_U') as subject_area,
        case when sd.subject_area is not null then s.domain_key else '_U' end as domain_key
    from measures as m
    inner join units as u on m.measure_key = u.measure_key
    inner join declared as d on m.measure_key = d.measure_key
    inner join subjects as s on m.measure_key = s.measure_key
    left join {{ ref('unit') }} as cu on u.conformed_unit_key = cu.unit_key
    left join {{ ref('domain') }} as sd on s.domain_key = sd.domain_key
),

members as (
    select
        r.measure_key,
        r.source_system,
        r.dataset_key,
        r.block_id,
        r.measure_name,
        n.name_pl,
        n.name_en,
        r.kpi_keys,
        r.unit_key,
        r.conformed_unit_key,
        r.base_unit_key,
        case when len(r.frequencies) > 0 then '|' || array_to_string(r.frequencies, '|') || '|' end as frequencies,
        case when len(r.frequencies) = 1 then r.frequencies[1] else '_U' end as frequency,
        r.first_date,
        r.last_date,
        r.additivity,
        r.additivity_basis,
        r.domain_key,
        r.subject_area,
        'curated' as feed,
        false as is_special
    from resolved as r
    left join {{ ref('measure_name') }} as n on r.measure_key = n.measure_key
    union all
    select
        s.measure_key,
        '_U' as source_system,
        null as dataset_key,
        null as block_id,
        s.measure_name,
        s.name_pl,
        s.name_en,
        null as kpi_keys,
        s.measure_key as unit_key,
        s.measure_key as conformed_unit_key,
        null as base_unit_key,
        null as frequencies,
        '_U' as frequency,
        null as first_date,
        null as last_date,
        'unknown' as additivity,
        'none' as additivity_basis,
        s.measure_key as domain_key,
        s.measure_key as subject_area,
        s.measure_key as feed,
        true as is_special
    from (
        values
        ('_Z', 'Not applicable', 'Nie dotyczy', 'Not applicable'),
        ('_U', 'Unknown', 'Nieznany wskaźnik', 'Unknown indicator')
    ) as s (measure_key, measure_name, name_pl, name_en)
)

select
    {{ poc_sk('indicator', ['measure_key']) }} as indicator_sk,
    measure_key,
    source_system,
    dataset_key,
    block_id,
    measure_name,
    name_pl,
    name_en,
    kpi_keys,
    unit_key,
    conformed_unit_key,
    base_unit_key,
    {{ poc_sk('source', ['source_system']) }} as source_sk,
    {{ poc_sk('unit', ["coalesce(unit_key, '_U')"]) }} as unit_sk,
    frequencies,
    frequency,
    cast(first_date as date) as first_date,
    cast(last_date as date) as last_date,
    additivity,
    additivity_basis,
    domain_key,
    subject_area,
    feed,
    is_special,
    false as is_inferred
from members
