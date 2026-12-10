-- indicator_subject (Gold redesign P4, #3668): a row's domain_key is a group or subgroup of seeds/domain.csv, which
-- names the subject area; a domain row (no subject area) or an unknown key would leave the measure without one. A
-- row returned: name the group or subgroup the measure belongs to.
select
    s.source_system,
    s.measure_key_pattern,
    s.domain_key,
    d.level
from {{ ref('indicator_subject') }} as s
left join {{ ref('domain') }} as d on s.domain_key = d.domain_key
where d.subject_area is null
