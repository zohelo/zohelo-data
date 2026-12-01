{# OpenData.org (BrightQuery) geography codes and Gold block (D34 registration, docs/source-registration.md). #}
{% macro poc_geography__opendata_org() %}
-- OpenData.org (EX-005): the country of the address (Senzing ADDR_COUNTRY), by ISO 3166-1 alpha-2 or alpha-3;
-- states and other subdivisions are a breakdown, not a geography.
opendata_org as (
    select
        'opendata_org' as source_system,
        g.iso2 as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'country' and g.iso2 is not null
    union
    select
        'opendata_org' as source_system,
        g.iso3 as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'country' and g.iso3 is not null
)
{% endmacro %}

{% macro poc_source__opendata_org() %}
    {{ return({
        'block_model': 'poc_build_opendata_org',
        'blocks': [
            ['organizations', 'OpenData.org organizations'],
            ['people', 'OpenData.org business contacts'],
            ['locations', 'OpenData.org locations'],
        ],
    }) }}
{% endmacro %}
