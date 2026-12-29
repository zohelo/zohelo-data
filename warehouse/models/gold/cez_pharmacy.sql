{{ config(alias='dim_cez_registers_pharmacy', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; Task in the PR): one row per pharmacy permit record of the
   Centrum e-Zdrowia register of pharmacies (Rejestr Aptek, register PLS-041) at the newest daily export
   (silver.cez_pharmacies keeps the newest export only), keyed by the register's own pharmacy_id, every status (the
   build stage gold.build_cez_registers counts only AKTYWNA). Every Silver attribute as published: status, type, permit
   kind, issue, withdrawal and expiry dates, issuing authority, opening date, the printed voivodeship, powiat and gmina
   names, locality, TERC and SIMC (filled for about half), mail order. No name, street, contact, owner or manager: the
   Bronze allowlist (ingestion/to_bronze/cez_registers/load.py) never loads them.
   Areas by the build stage's rule: voivodeship_key from the voivodeship code of the printed name ('woj:<code>'),
   powiat_key from the printed powiat name matched within its voivodeship (powiat_source_code, Silver powiat_key), both
   through poc_map_geography source cez_registers; a code the map does not hold is '_X', with the source code kept.
   The published TERC and SIMC stay as text (no gmina key yet: TERC is empty for about half of the records). #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_registers'
)

select
    p.pharmacy_id,
    p.state_date,
    p.status,
    p.is_active,
    p.pharmacy_type,
    p.opening_date,
    p.permit_kind,
    p.permit_issue_date,
    p.permit_withdrawal_date,
    p.permit_expiry_date,
    p.issuing_authority,
    p.voivodeship_name,
    p.voivodeship_code,
    coalesce(wo.geography_key, '_X') as voivodeship_key,
    p.powiat_name,
    p.powiat_key as powiat_source_code,
    coalesce(pw.geography_key, '_X') as powiat_key,
    p.gmina_name,
    p.locality,
    p.terc,
    p.simc,
    p.mail_order,
    p.source_version,
    p.raw_sha256
from {{ ref('cez_pharmacies') }} as p
left join geo as wo on 'woj:' || p.voivodeship_code = wo.source_code
left join geo as pw on p.powiat_key = pw.source_code
