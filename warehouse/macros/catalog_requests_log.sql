{#- on-run-end (dbt_project.yml, #3695): DuckDB's requests to the R2 Data Catalog host in this dbt command, one row per
    method and URL, as JSON lines to the file warehouse/build.py names in ZOHELO_CATALOG_REQUESTS_FILE. The HTTP log
    is on from the start (plugin warehouse/dbt_http_log.py). Without the file name or the catalog URL: nothing. -#}
{% macro catalog_requests_log() %}
    {%- set path = env_var('ZOHELO_CATALOG_REQUESTS_FILE', '') -%}
    {%- set url = env_var('STORAGE_LAKEHOUSE_CATALOG_URL', '') -%}
    {%- set host = modules.re.sub('^[a-z]+://', '', url).split('/')[0] -%}
    {%- if execute and path and host -%}
        copy (
            select
                request.type as method,
                regexp_extract(request.url, '^[^?]*') as url,
                count(*) as requests
            from duckdb_logs_parsed('HTTP')
            where regexp_extract(request.url, '^[a-z]+://([^/?]+)', 1) = '{{ host | replace("'", "''") }}'
            group by all
        ) to '{{ path | replace("'", "''") }}' (format json)
    {%- else -%}
        select 1
    {%- endif -%}
{% endmacro %}
