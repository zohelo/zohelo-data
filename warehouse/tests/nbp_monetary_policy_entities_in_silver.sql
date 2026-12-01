-- nbp_monetary_policy (PLG-042): every year file (entity) in Bronze yields Silver rows. A file whose 'Item' row, year
-- or month headings the Silver model no longer finds would otherwise drop out silently; returns the entity.
select distinct b.entity
from {{ source('nbp_monetary_policy', 'nbp_monetary_policy_cells') }} as b
anti join {{ ref('nbp_monetary_policy_rates') }} as s on b.entity = s.entity
