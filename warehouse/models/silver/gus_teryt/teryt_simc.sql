{# TERYT SIMC (official variant): localities at the newest catalogue state, with their
   gmina (TERC) and parent locality. MZ is "występowanie nazwy zwyczajowej (0-tak,1-nie)" in GUS's structure
   description of the full files (eteryt pliki_pelne_struktury.aspx): has_common_name is true for '0', false for
   '1' and null for anything else (#1192). source_version is the Bronze version, carried as published. #}
with newest as (
    select * from {{ source('gus_teryt', 'teryt_records') }}
    where
        entity = 'SIMC_Urzedowy'
        and source_version = (
            select max(latest.source_version) from {{ source('gus_teryt', 'teryt_records') }} as latest
            where latest.entity = 'SIMC_Urzedowy'
        )
)

select
    sym as simc_code,
    nullif(sympod, sym) as parent_simc_code,
    woj || pow || gmi || rodz_gmi as gmina_terc_code,
    rm as locality_type_code,
    case mz when '0' then true when '1' then false end as has_common_name,
    nazwa as name_pl,
    cast(stan_na as date) as state_date,
    cast(strptime(source_version, '%Y%m%dT%H%M%SZ') as date) as catalogue_date,
    source_version,
    raw_sha256
from newest
