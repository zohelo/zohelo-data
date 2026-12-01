{# Senate of the Republic of Poland (register PLG-025, route O50): each senator's mark in each vote of term XI, as
   printed on the vote's print page (glosowanie-drukuj,<vote_id>.html). Grain: vote_id x row_number (the row on the
   page). The page prints a name and a mark but no senator id: senator_id is filled only when the words of the
   printed name (lower case, in any order: the print page and the senators list order first and last names
   differently, trial 46530051154) match exactly one senator on the senators list (never a first-match pick);
   otherwise it stays empty. Marks as printed (za, przec., wstrz., nie gł., nieob.); a blank cell stays empty, never
   a mark. Names and votes are public-role data (O50).
   Source: bronze.senat_vote_results.senator_marks. #}
with pages as (
    select
        cast(vote_id as bigint) as vote_id,
        senator_marks,
        source_version,
        raw_sha256
    from {{ source('senat', 'senat_vote_results') }}
    qualify ingested_at = max(ingested_at) over (partition by entity)
),

marks as (
    select
        vote_id,
        source_version,
        raw_sha256,
        unnest(from_json(senator_marks, '[{"position": "VARCHAR", "name": "VARCHAR", "mark": "VARCHAR"}]')) as entry
    from pages
),

rows_printed as (
    select
        vote_id,
        source_version,
        raw_sha256,
        cast(struct_extract(entry, 'position') as integer) as row_number,
        struct_extract(entry, 'name') as name,
        struct_extract(entry, 'mark') as mark
    from marks
),

names as (
    select
        list_sort(string_split(lower(name), ' ')) as name_words,
        min(senator_id) as senator_id,
        count(*) as senators
    from {{ ref('senat_senators') }}
    group by 1
)

select
    k.vote_id,
    k.row_number,
    k.name as senator_name,
    case when n.senators = 1 then n.senator_id end as senator_id,
    k.mark,
    k.source_version,
    k.raw_sha256
from rows_printed as k
left join names as n on list_sort(string_split(lower(k.name), ' ')) = n.name_words
