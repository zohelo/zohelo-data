{{ config(alias='dim_cez_registers_wholesaler', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; Task in the PR): one row per wholesaler permit record of the
   Centrum e-Zdrowia register of pharmaceutical wholesalers (Rejestr Hurtowni Farmaceutycznych, register PLS-043) at the
   newest daily export (silver.cez_wholesalers keeps the newest export only), keyed by the register's own
   wholesaler_id, every status (the build stage counts only Aktywna). Every Silver attribute as published: status, type
   (wholesaler, consignment or customs warehouse), permit issue, withdrawal and expiry dates, the printed voivodeship,
   powiat and gmina names, locality, TERC and SIMC. No name, street, owner or case signature: the Bronze allowlist never
   loads them.
   Areas by the build stage's rule: voivodeship_key from the voivodeship code of the printed name ('woj:<code>');
   powiat_key from the printed powiat name matched within its voivodeship (powiat_source_code, the same normalisation
   as silver.cez_pharmacies powiat_key, macros/sources/cez_registers.sql), both through poc_map_geography source
   cez_registers; an empty powiat name is '_Z'; a code the map does not hold is '_X', with the source code kept. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_registers'
),

wholesalers as (
    select
        *,
        case
            when powiat_name is not null
                then voivodeship_code || '|' || {{ poc_cez_registers_powiat_name('powiat_name') }}
        end as powiat_source_code
    from {{ ref('cez_wholesalers') }}
)

select
    w.wholesaler_id,
    w.state_date,
    w.status,
    w.is_active,
    w.wholesaler_type,
    w.permit_issue_date,
    w.permit_withdrawal_date,
    w.permit_expiry_date,
    w.voivodeship_name,
    w.voivodeship_code,
    coalesce(wo.geography_key, '_X') as voivodeship_key,
    w.powiat_name,
    w.powiat_source_code,
    case when w.powiat_source_code is null then '_Z' else coalesce(pw.geography_key, '_X') end as powiat_key,
    w.gmina_name,
    w.locality,
    w.terc,
    w.simc,
    w.source_version,
    w.raw_sha256
from wholesalers as w
left join geo as wo on 'woj:' || w.voivodeship_code = wo.source_code
left join geo as pw on w.powiat_source_code = pw.source_code
