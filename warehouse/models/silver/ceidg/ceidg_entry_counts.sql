{# CEIDG (register PLG-014): entries of the Central Register and Information on Economic Activity counted by the data
   warehouse API v3, by area (PL = all of Poland; the 16 voivodeships by TERC code, from the business address) and
   status (_T = all five, AKTYWNY, WYKRESLONY, ZAWIESZONY, OCZEKUJE_NA_ROZPOCZECIE_DZIALANOSCI,
   WYLACZNIE_W_FORMIE_SPOLKI), one snapshot per read day (bronze.ceidg_counts keeps every read). entries is the API's
   count as published. HTTP 204 for one status of an area is the API's answer that no entry matches (Bronze rejects a
   204 for an area total, where it could mean an unrecognised name): entries 0, answer_status 'no_match'. Poland
   includes entries whose address has no voivodeship (abroad or not stated; 795,584 in Dev trial 46425866207), so the voivodeships need not add up to it, and a
   status breakdown need not add up to _T exactly (entries change during the 15-minute read). Two reads of one day
   cannot land (one copy a UTC day); should they, the newest version of that day is the snapshot. Grain: snapshot_date
   x area_code x status_code. #}
with answers as (
    select
        *,
        cast(strptime(source_version, '%Y%m%dT%H%M%SZ') as date) as snapshot_date
    from {{ source('ceidg', 'ceidg_counts') }}
    qualify rank() over (
        partition by cast(strptime(source_version, '%Y%m%dT%H%M%SZ') as date)
        order by source_version desc, ingested_at desc
    ) = 1
)

select
    snapshot_date,
    area_code,
    status_code,
    case
        when http_status = '204' and entry_count is null then 0
        when http_status = '200' and regexp_full_match(entry_count, '[0-9]+') then cast(entry_count as bigint)
        else error(
            'ceidg: answer ' || area_code || ' ' || status_code || ' http ' || http_status
            || ' count ' || coalesce(entry_count, 'null')
        )
    end as entries,
    case http_status when '204' then 'no_match' else 'ok' end as answer_status,
    raw_sha256,
    source_version
from answers
