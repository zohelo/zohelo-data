{# Senate of the Republic of Poland (register PLG-025, route O50): club and circle membership of term XI senators as
   the clubs list (/sklad/kluby-i-kola/) shows it on the newest landed copy. Grain: senator_id (a senator belongs to
   one club or circle at a time). club_name and member_count as printed; the parser already checked that each block
   links as many distinct senators as it prints. Names are public-role data (O50). Source: bronze.senat_clubs. #}
select
    cast(senator_id as integer) as senator_id,
    senator_name,
    cast(club_number as integer) as club_number,
    club_name,
    cast(member_count as integer) as member_count,
    source_version,
    raw_sha256
from {{ source('senat', 'senat_clubs') }}
-- newest copy of the clubs list, by its version (download time); Bronze also prunes older copies
qualify ingested_at = max(ingested_at) over (partition by entity)
