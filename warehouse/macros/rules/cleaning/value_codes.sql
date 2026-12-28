{#- CLEAN-005. The rule before_replace__value_codes for tables of silver (relation.schema is silver) whose description
    has `value_codes` (model.config.meta.value_codes, the form in warehouse/clean_rules/value_codes.py). A sign that is
    not in the list is the reason "unknown code q in nbp: 3 rows, for example PL, 2024", one row for each such sign.
    An empty value without a sign is no reason. dbt runs in the folder warehouse/, so the list is
    read_csv('clean_rules/value_codes.csv', header = true, all_varchar = true). -#}
{% macro before_replace__value_codes(relation, copy) %}
{% if execute and relation.schema == 'silver' %}
{% set codes = model.config.get('meta', {}).get('value_codes') %}
{% if codes %}
{% set example = [] %}
{% for name in codes.example %}
{% set _ = example.append('cast("' ~ name ~ '" as varchar)') %}
{% endfor %}
{% set example_sql = "concat_ws(', ', " ~ (example | join(', ')) ~ ")" %}
{% set parts = [] %}
{% for column in codes.columns %}
{% set quoted = '"' ~ column ~ '"' %}
{% set _ = parts.append("select '" ~ codes.source ~ "' as source, " ~ quoted ~ " as sign, " ~ example_sql ~ " as example from " ~ copy ~ " where " ~ quoted ~ " is not null and " ~ quoted ~ " <> ''") %}
{% endfor %}
{% set query %}
with signs as (
  {{ parts | join(' union all ') }}
), unknown as (
  select signs.source, signs.sign, signs.example
  from signs
  left join read_csv('clean_rules/value_codes.csv', header = true, all_varchar = true) as list
    on list.source_system = signs.source and list.publisher_code = signs.sign
  where list.publisher_code is null
)
select source, sign, count(*), min(example)
from unknown
group by source, sign
order by sign
{% endset %}
{% set reasons = [] %}
{% for row in run_query(query).rows %}
{% set _ = reasons.append('unknown code ' ~ row[1] ~ ' in ' ~ row[0] ~ ': ' ~ row[2] ~ ' rows, for example ' ~ row[3]) %}
{% endfor %}
{% if reasons %}{{ exceptions.raise_compiler_error(reasons | join('; ')) }}{% endif %}
{% endif %}
{% endif %}
{% endmacro %}
