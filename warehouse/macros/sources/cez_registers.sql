{# cez_registers (registers PLS-041, PLS-042, PLS-043): Silver helpers, Gold registration (D34,
   docs/source-registration.md) and geography. The exports store an empty field as an empty string; it is a missing
   value, never zero. #}
{% macro poc_cez_registers_text(column) -%}
    nullif(trim({{ column }}), '')
{%- endmacro %}

{# A date as published ('yyyy-mm-dd', implausible days such as 1900-01-01 or 3002-01-22 kept as published); any other
   text fails the build instead of becoming null. #}
{% macro poc_cez_registers_date(column, label) -%}
    case
        when {{ poc_cez_registers_text(column) }} is null then null
        when try_cast({{ poc_cez_registers_text(column) }} as date) is not null
            and regexp_full_match({{ poc_cez_registers_text(column) }}, '[0-9]{4}-[0-9]{2}-[0-9]{2}')
            then cast({{ poc_cez_registers_text(column) }} as date)
        else error('{{ label }}: not a date: ' || {{ column }})
    end
{%- endmacro %}

{# The register's own id (digits only); any other text fails the build. #}
{% macro poc_cez_registers_id(column, label) -%}
    case
        when regexp_full_match(trim({{ column }}), '[0-9]+') then trim({{ column }})
        else error('{{ label }}: not an id: ' || coalesce({{ column }}, 'NULL'))
    end
{%- endmacro %}

{# The voivodeship's TERYT code from its name as printed: the exports spell the same name in upper, lower and title
   case, with a hyphen or a space ("Kujawsko pomorskie"; Dev probe 46594684256); an unknown name gives null (the
   not_null test fails). #}
{% macro poc_cez_registers_voivodeship(column) -%}
    case regexp_replace(lower(trim({{ column }})), '[-\s]+', '-', 'g')
        when 'dolnośląskie' then '02'
        when 'kujawsko-pomorskie' then '04'
        when 'lubelskie' then '06'
        when 'lubuskie' then '08'
        when 'łódzkie' then '10'
        when 'małopolskie' then '12'
        when 'mazowieckie' then '14'
        when 'opolskie' then '16'
        when 'podkarpackie' then '18'
        when 'podlaskie' then '20'
        when 'pomorskie' then '22'
        when 'śląskie' then '24'
        when 'świętokrzyskie' then '26'
        when 'warmińsko-mazurskie' then '28'
        when 'wielkopolskie' then '30'
        when 'zachodniopomorskie' then '32'
    end
{%- endmacro %}

{# A powiat name, normalised the same way on both sides of the geography map: lower case, a trailing "(<voivodeship>)"
   and a leading "powiat " or "m. st. " removed, hyphens and runs of spaces as one space. #}
{% macro poc_cez_registers_powiat_name(column) -%}
    trim(regexp_replace(
        regexp_replace(
            regexp_replace(lower(trim({{ column }})), '\s*\([^)]*\)\s*$', ''),
            '^(powiat|m\.\s*st\.)\s+', ''
        ),
        '[-\s]+', ' ', 'g'
    ))
{%- endmacro %}

{# Newest Landing copy of the entity (a Bronze table may briefly hold two before the latest-only prune). #}
{% macro poc_cez_registers_newest(table) -%}
    select *
    from {{ source('cez_registers', table) }}
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
{%- endmacro %}

{% macro poc_source__cez_registers() %}
    {{ return({'block_model': 'poc_build_cez_registers', 'blocks': [
        ['pharmacies', 'Register of pharmacies (active pharmacies)'],
        ['medicinal_products', 'Register of medicinal products (products listed)'],
        ['wholesalers', 'Register of pharmaceutical wholesalers (active wholesalers)'],
    ]}) }}
{% endmacro %}

{# Areas: 'PL'; 'woj:<voivodeship TERC>'; '<voivodeship TERC>|<normalised powiat name>' for the TERYT powiats of
   dim_geography (the exports name the powiat, the TERC code is filled for half of the pharmacies only). Static (geo),
   no Silver read: the map never waits for this source. An unmatched powiat name maps to _X and is counted by the build
   check. #}
{% macro poc_geography__cez_registers() %}
cez_registers as (
    select
        'cez_registers' as source_system,
        substr(g.terc_code, 1, 2) || '|' || {{ poc_cez_registers_powiat_name('g.name_pl') }} as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat' and g.terc_code is not null
    union all
    select
        'cez_registers' as source_system,
        'woj:' || g.terc_code as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo' and g.terc_code is not null
    union all
    select
        'cez_registers' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
