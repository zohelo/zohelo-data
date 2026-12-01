-- senat (PLG-025): every landed vote print page yields one Silver row per senator row it prints (senators_listed),
-- and the senators marked 'za' equal the printed 'za' total. One test per Silver model.
with marks as (
    select
        vote_id,
        count(*) as rows_found,
        count(*) filter (where mark = 'za') as marked_for
    from {{ ref('senat_senator_votes') }}
    group by vote_id
)

select
    'vote ' || v.vote_id || ': ' || coalesce(m.rows_found, 0) || ' senator rows, page lists ' || v.senators_listed
    as problem
from {{ ref('senat_votes') }} as v
left join marks as m on v.vote_id = m.vote_id
where v.results_landed and coalesce(m.rows_found, 0) != v.senators_listed
union all
select 'vote ' || v.vote_id || ': ' || m.marked_for || ' marked za, total za ' || v.votes_for as problem
from {{ ref('senat_votes') }} as v
inner join marks as m on v.vote_id = m.vote_id
where v.results_landed and m.marked_for != v.votes_for
