{# Decisions of the President of UOKiK (register PLG-020; concentration decisions PLG-021): one row per decision entry
   of the database's view WWW-wszystkie (https://decyzje.uokik.gov.pl/bp/dec_prez.nsf), from bronze.uokik_decisions_entries,
   the newest landed export of the view (the owner's manual drop, D43, O48). Grain: unid x category_key (a Domino
   categorised view lists a multi-category document once per category; gold.uokik_decision is one row per unid).

   Public index fields only (O48): the decision cell also names the parties (a party can be a natural person), and no
   text of it reaches Silver except the value right after the labels "Numer decyzji:" and "Data decyzji:", and only when
   that value has the closed shape below; every other text node of the cell (subject, parties) is ignored. Domino
   pass-thru HTML is written "[<b>]Numer decyzji: [</b>]": the brackets around tags are removed before the tags.
   number_status / date_status: ok = the shape matched; none = the value holds no letter or digit (one entry of the
   export of 30 Nov 2026 has "-/"); unknown_shape = anything else, whose text is never kept (accepted_values fails on it).
   Number shape: a signature in capitals (at most one lower-case "i", as DOZiK, and a digit), further "-LETTERS" groups
   (DKK-WA-, RKR-AA-), a dash or space, digit groups joined by / - or ., optional capital initials (DKK2-421-12/19/AI).
   department_code = the letters that start the number (DKK, DOZIK, RWA); is_concentration = DKK (Departament Kontroli
   Koncentracji, PLG-021). decision_year = the year of the date, else the view's year category. category as listed
   (one category of the export has an empty name: kept empty, key "unnamed"). Source codes kept as listed. #}
with newest as (
    select *
    from {{ source('uokik_decisions', 'uokik_decisions_entries') }}
    qualify rank() over (partition by entity order by ingested_at desc) = 1
),

entries as (
    select
        *,
        len(string_split(position, '.')) as depth,
        split_part(position, '.', 1) as category_position,
        split_part(position, '.', 1) || '.' || split_part(position, '.', 2) as year_position,
        replace(replace(regexp_replace(cell, '\[?(<[^>]*>)\]?', '\1', 'g'), '&nbsp;', ' '), '&amp;', '&') as clean
    from newest
),

categories as (
    select
        entity,
        category_position,
        trim(regexp_replace(regexp_replace(clean, '<[^>]*>', ' ', 'g'), '\s+', ' ', 'g')) as category,
        try_cast(descendants as integer) as category_descendants
    from entries
    where depth = 1
),

years as (
    select
        entity,
        year_position,
        trim(regexp_replace(regexp_replace(clean, '<[^>]*>', ' ', 'g'), '\s+', ' ', 'g')) as year_category
    from entries
    where depth = 2
),

decisions as (
    select
        e.entity,
        upper(e.unid) as unid,
        nullif(e.noteid, '') as noteid,
        e.category_position,
        e.year_position,
        trim(regexp_replace(
            regexp_extract(e.clean, 'Numer decyzji:\s*(?:<[^>]*>\s*)*([^<]*)', 1), '\s+', ' ', 'g'
        )) as number_text,
        trim(regexp_replace(
            regexp_extract(e.clean, 'Data decyzji:\s*(?:<[^>]*>\s*)*([^<]*)', 1), '\s+', ' ', 'g'
        )) as date_text,
        e.source_row_number,
        e.source_version,
        e.raw_sha256,
        e.ingested_at
    from entries as e
    where e.depth = 3
),

checked as (
    select
        *,
        case
            when not regexp_matches(coalesce(number_text, ''), '[0-9A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]') then 'none'
            when regexp_full_match(
                number_text,
                '[A-ZĄĆĘŁŃÓŚŹŻ]{1,6}(?:i[A-ZĄĆĘŁŃÓŚŹŻ]{1,3})?[0-9]?(?:-[A-ZĄĆĘŁŃÓŚŹŻ]{1,6})*(?: ?[-–] ?| )'
                || '[0-9]{1,5}(?:[-/.][0-9]{1,5}){0,4}(?:/[A-Z]{1,4})?'
            ) then 'ok'
            else 'unknown_shape'
        end as number_status,
        case
            when not regexp_matches(coalesce(date_text, ''), '[0-9]') then 'none'
            when
                try_strptime(date_text, '%d.%m.%Y') is not null
                and regexp_full_match(date_text, '[0-9]{2}\.[0-9]{2}\.[0-9]{4}')
                then 'ok'
            else 'unknown_shape'
        end as date_status
    from decisions
),

typed as (
    select
        d.unid,
        d.noteid,
        case when d.number_status = 'ok' then d.number_text end as decision_number,
        d.number_status,
        case when d.date_status = 'ok' then strptime(d.date_text, '%d.%m.%Y')::date end as decision_date,
        d.date_status,
        c.category,
        c.category_descendants,
        y.year_category,
        d.source_row_number,
        d.entity,
        d.source_version,
        d.raw_sha256,
        d.ingested_at
    from checked as d
    left join categories as c on d.entity = c.entity and d.category_position = c.category_position
    left join years as y on d.entity = y.entity and d.year_position = y.year_position
)

select
    unid,
    noteid,
    decision_number,
    number_status,
    upper(regexp_extract(decision_number, '^([A-ZĄĆĘŁŃÓŚŹŻi]+)', 1)) as department_code,
    decision_date,
    date_status,
    coalesce(year(decision_date), try_cast(year_category as integer)) as decision_year,
    category,
    coalesce(
        nullif(trim(regexp_replace(
            lower(strip_accents(replace(replace(category, 'ł', 'l'), 'Ł', 'L'))), '[^a-z0-9]+', '_', 'g'
        ), '_'), ''),
        'unnamed'
    ) as category_key,
    year_category,
    coalesce(upper(regexp_extract(decision_number, '^([A-ZĄĆĘŁŃÓŚŹŻi]+)', 1)) = 'DKK', false) as is_concentration,
    'https://decyzje.uokik.gov.pl/bp/dec_prez.nsf/WWW-wszystkie/' || unid || '?OpenDocument' as link,
    category_descendants,
    source_row_number,
    entity,
    source_version,
    raw_sha256,
    ingested_at
from typed
