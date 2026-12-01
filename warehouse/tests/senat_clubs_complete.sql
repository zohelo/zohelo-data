-- senat (PLG-025): the newest Bronze copy of the clubs list yields Silver rows; every club's rows equal the count it
-- prints; every senator in office on the senators list is in a club or circle block (a missing one shows the layout
-- or the list changed). One test per Silver model.
with clubs as (
    select * from {{ ref('senat_clubs') }}
),

bronze as (
    select count(*) as files
    from (select distinct entity, raw_sha256 from {{ source('senat', 'senat_clubs') }})
)

select 'clubs list landed but no Silver rows' as problem
from bronze
where files > 0 and not exists (select 1 from clubs)
union all
select 'club ' || club_number || ': ' || count(*) || ' rows, prints ' || any_value(member_count) as problem
from clubs
group by club_number
having count(*) != any_value(member_count)
union all
select 'senator in office not in a club block: ' || s.senator_id as problem
from {{ ref('senat_senators') }} as s
where s.in_office and exists (select 1 from clubs) and s.senator_id not in (select senator_id from clubs)
