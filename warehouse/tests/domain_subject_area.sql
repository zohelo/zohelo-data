-- seeds/domain.csv subject_area (Gold redesign P4, #3668): every group and subgroup row names a subject area, a
-- subgroup the same one as its group, and a domain row none (a domain can span subject areas). A row returned breaks
-- one of these; the subject area itself is checked against seeds/subject_area.csv by a relationships test.
select
    d.domain_key,
    d.level,
    d.subject_area,
    p.subject_area as parent_subject_area
from {{ ref('domain') }} as d
left join {{ ref('domain') }} as p on d.parent_key = p.domain_key
where
    (d.level in ('group', 'subgroup') and d.subject_area is null)
    or (d.level = 'domain' and d.subject_area is not null)
    or (d.level = 'subgroup' and d.subject_area is distinct from p.subject_area)
