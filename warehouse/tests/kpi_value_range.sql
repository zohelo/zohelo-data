-- KPI values from the facts (Gold redesign P1, #3609): every value of a KPI defined in the semantic layer (a metric
-- under semantic_models/kpi/, found through its meta kpi_key) lies within the plausible range for its KPI, source and
-- measure. The same rows gold.publish exports with kpi_source facts (warehouse/kpi.py): total series, `_X` left out,
-- the value normalised to the KPI's unit through gold.bridge_kpi_measure and poc_rescale. The bounds and the rules
-- (positive_concepts, published_zeros, a measure without a bound fails) are those of tests/metrics_value_range.sql,
-- which reads the metrics tables until the contract PR of P1 deletes it with them; keep the two lists equal until then.
{#- A declaration returns {'bounds': [...]} or, while the metrics tables exist, {'bounds': [...], 'models': [...]}. #}
{%- set positive_concepts = [
    'population',
    'population_projection',
    'gdp_current_prices',
    'gdp_per_capita',
    'fx_rate',
] -%}
{#- [concept_key, source_system, measure_key, geography_key]. World Bank WDI NY.GDP.MKTP.CN, Serbia 1990-1992: the bulk
    CSV prints "0" and the API answers value 0 with "decimal": 0 (Dev run 45896947355, archive 20261116T010849Z);
    1989 and 1993-1994 are empty and 1995 is 63,443,500,000. Most likely the hyperinflation-era GDP restated in
    today's dinars rounds to 0. #}
{%- set published_zeros = [
    ['gdp_current_prices', 'world_bank_wdi', 'world_bank_wdi:NY.GDP.MKTP.CN', 'RS'],
] -%}
{%- set kpis = [] -%}
{%- for metric in (graph.metrics.values() if graph is defined else []) -%}
    {%- set key = (metric.config.meta or {}).get('kpi_key') or (metric.meta or {}).get('kpi_key') -%}
    {%- if key and key not in kpis -%}{%- do kpis.append(key) -%}{%- endif -%}
{%- endfor -%}
{%- set registered = namespace(bounds=[], keys=[], models=[]) -%}
{%- for source in (poc_registered('poc_value_range__') if context is defined else []) -%}
    {%- set declared = context['poc_value_range__' ~ source]() -%}
    {%- if declared is not mapping or declared.keys() | list | sort not in [['bounds'], ['bounds', 'models']] -%}
        {%- do exceptions.raise_compiler_error(
            'poc_value_range__' ~ source ~ ': return {"bounds": [...]}, optionally with "models": [...]'
        ) -%}
    {%- endif -%}
    {%- for bound in declared.bounds -%}
        {%- set text = bound | map('string') | list -%}
        {%- if bound | length != 4
            or not modules.re.fullmatch('[a-z0-9_]+', text[0])
            or not modules.re.fullmatch('-?[0-9]+(\\.[0-9]+)?(e-?[0-9]+)?', text[2])
            or not modules.re.fullmatch('-?[0-9]+(\\.[0-9]+)?(e-?[0-9]+)?', text[3]) -%}
            {%- do exceptions.raise_compiler_error(
                'poc_value_range__' ~ source ~ ': a bound is [concept_key, measure_key_pattern, value_min, value_max]'
                ~ ' with numbers as text, e.g. [\'population\', \'%\', \'0\', \'5e7\'], not ' ~ bound
            ) -%}
        {%- endif -%}
        {%- set key = text[0] ~ '|' ~ source ~ '|' ~ text[1] -%}
        {%- if key in registered.keys -%}
            {%- do exceptions.raise_compiler_error('poc_value_range__' ~ source ~ ': bound ' ~ key ~ ' is declared twice') -%}
        {%- endif -%}
        {%- do registered.keys.append(key) -%}
        {%- do registered.bounds.append([text[0], source, text[1], text[2], text[3]]) -%}
    {%- endfor -%}
    {%- for model in declared.get('models') or [] -%}
        {%- do registered.models.append(model) -%}
    {%- endfor -%}
{%- endfor -%}
{#- Expand phase: while declarations list metrics models, the KPIs checked are the defined ones whose model is listed,
    the coverage of tests/metrics_value_range.sql; once no declaration lists one, every defined KPI. #}
{%- if registered.models -%}
    {%- set kpis = kpis | select('in', registered.models | map('replace', 'poc_metrics_', '') | list) | list -%}
{%- endif %}
with bounds (concept_key, source_system, measure_key_pattern, value_min, value_max) as (
    values
    {%- for bound in registered.bounds %}
    ('{{ bound[0] }}', '{{ bound[1] }}', '{{ bound[2] | replace("'", "''") }}', {{ bound[3] }}, {{ bound[4] }})
        {%- if not loop.last %},{% endif %}
    {%- endfor %}
),

metrics as (
    select
        b.kpi_key as concept_key,
        f.source_system,
        f.measure_key,
        f.geography_key,
        f.date_key,
        case when b.ratio is null or b.ratio = 1 then f.value else {{ poc_rescale('f.value', 'b.ratio') }} end as value
    from (
        select series_key, measure_key, geography_key, date_key, value, source_system
        from {{ ref('poc_fact_annual') }}
        union all
        select series_key, measure_key, geography_key, date_key, value, source_system
        from {{ ref('poc_fact_semiannual') }}
        union all
        select series_key, measure_key, geography_key, date_key, value, source_system
        from {{ ref('poc_fact_quarterly') }}
        union all
        select series_key, measure_key, geography_key, date_key, value, source_system
        from {{ ref('poc_fact_monthly') }}
        union all
        select series_key, measure_key, geography_key, date_key, value, source_system
        from {{ ref('poc_fact_daily') }}
    ) as f
    inner join {{ ref('bridge_kpi_measure') }} as b on f.measure_key = b.measure_key
    inner join {{ ref('poc_dim_series') }} as s on f.series_key = s.series_key
    where
        s.is_total
        and f.geography_key <> '_X'
        and b.kpi_key in ({{ "'" ~ ((kpis | sort) or ['-']) | join("', '") ~ "'" }})
)

select
    m.concept_key,
    m.source_system,
    m.measure_key,
    m.geography_key,
    m.date_key,
    m.value,
    b.value_min,
    b.value_max
from metrics as m
left join bounds as b
    on
        m.concept_key = b.concept_key
        and m.source_system = b.source_system
        and m.measure_key like b.measure_key_pattern
where
    m.value < b.value_min
    or m.value > b.value_max
    or b.value_min is null
    or (
        m.value <= 0
        and m.concept_key in ({{ "'" ~ positive_concepts | join("', '") ~ "'" }})
        and not (m.value = 0 and concat_ws('|', m.concept_key, m.source_system, m.measure_key, m.geography_key) in (
            {%- for z in published_zeros %}'{{ z | join('|') }}'{{ ', ' if not loop.last }}{% endfor -%}
        ))
    )
