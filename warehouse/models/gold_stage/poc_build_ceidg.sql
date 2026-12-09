{{ config(alias='build_ceidg', tags=['gold_block']) }}
{# Gold build stage: CEIDG (register PLG-014), block 'entries', counts of CEIDG entries from
   silver.ceidg_entry_counts, an entity count per snapshot (one read a month, the read day as date). One measure per
   status: measure_key ceidg:entries:entries:<_T|AKTYWNY|WYKRESLONY|ZAWIESZONY|OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI|
   WYLACZNIE_W_FORMIE_SPOLKI>, daily frequency only (a snapshot date), so one frequency per measure. Values as the
   API counts them, unit 'entries' as published (D33). The no_match answers (HTTP 204, entries 0 in Silver) are not
   loaded: Gold never holds a 0 the API did not print. Areas through poc_map_geography (section ceidg, static): PL and
   the voivodeships by TERC code; an unmapped code maps to _X and is counted by build_check. Counts only: no entry is
   read. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'ceidg'
)

select
    'ceidg' as source_system,
    'entries' as block_id,
    'CEIDG: entries of the business register by voivodeship and status' as block_name,
    'ceidg:entries:entries:' || c.status_code as measure_key,
    'CEIDG entries, status ' || case c.status_code when '_T' then 'all' else c.status_code end as measure_name,
    c.status_code as measure_codes,
    'entries' as unit_code,
    'register entries' as unit_name,
    c.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    c.snapshot_date as date_key,
    cast(c.snapshot_date as varchar) as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(c.entries as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from {{ ref('ceidg_entry_counts') }} as c
left join geo as g on c.area_code = g.source_code
where c.answer_status = 'ok'
