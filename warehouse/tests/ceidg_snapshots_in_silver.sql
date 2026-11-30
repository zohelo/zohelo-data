-- ceidg: every read day in Bronze (bronze.ceidg_counts keeps every copy) yields a Silver snapshot. A copy the Silver
-- model no longer reads (a changed version format) would otherwise drop its day silently; returns the day missing.
with bronze_days as (
    select distinct cast(strptime(source_version, '%Y%m%dT%H%M%SZ') as date) as snapshot_date
    from {{ source('ceidg', 'ceidg_counts') }}
),

silver_days as (
    select distinct snapshot_date
    from {{ ref('ceidg_entry_counts') }}
)

select b.snapshot_date
from bronze_days as b
left join silver_days as s on b.snapshot_date = s.snapshot_date
where s.snapshot_date is null
