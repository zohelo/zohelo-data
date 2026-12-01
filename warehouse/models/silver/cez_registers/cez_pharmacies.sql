{# Centrum e-Zdrowia register of pharmacies (Rejestr Aptek), register PLS-041: one row per pharmacy permit record of
   the newest daily export (dane.gov.pl dataset 1925, XLS; bronze.cez_registers_pharmacies). Grain: pharmacy_id.
   Status, type, permit kind and issuing authority as published; dates as published (null where empty); the
   voivodeship's TERYT code from its printed name and the powiat key (voivodeship code | normalised powiat name) for
   the geography map; gmina, locality, TERC and SIMC as published (TERC is filled for about half). No name, street,
   contact, owner or manager (Bronze allowlist, ingestion/to_bronze/cez_registers/load.py). #}
with newest as ({{ poc_cez_registers_newest('cez_registers_pharmacies') }}
)

select
    cast(state_date as date) as state_date,
    {{ poc_cez_registers_id('pharmacy_id', 'cez_pharmacies.pharmacy_id') }} as pharmacy_id,
    {{ poc_cez_registers_text('status') }} as status,
    {{ poc_cez_registers_text('status') }} = 'AKTYWNA' as is_active,
    {{ poc_cez_registers_text('pharmacy_type') }} as pharmacy_type,
    {{ poc_cez_registers_date('opening_date', 'cez_pharmacies.opening_date') }} as opening_date,
    {{ poc_cez_registers_text('permit_kind') }} as permit_kind,
    {{ poc_cez_registers_date('permit_issue_date', 'cez_pharmacies.permit_issue_date') }} as permit_issue_date,
    {{ poc_cez_registers_date('permit_withdrawal_date', 'cez_pharmacies.permit_withdrawal_date') }}
        as permit_withdrawal_date,
    {{ poc_cez_registers_date('permit_expiry_date', 'cez_pharmacies.permit_expiry_date') }} as permit_expiry_date,
    {{ poc_cez_registers_text('issuing_authority') }} as issuing_authority,
    {{ poc_cez_registers_text('voivodeship_name') }} as voivodeship_name,
    {{ poc_cez_registers_voivodeship('voivodeship_name') }} as voivodeship_code,
    {{ poc_cez_registers_text('powiat_name') }} as powiat_name,
    {{ poc_cez_registers_voivodeship('voivodeship_name') }} || '|' || {{ poc_cez_registers_powiat_name('powiat_name') }}
        as powiat_key,
    {{ poc_cez_registers_text('gmina_name') }} as gmina_name,
    {{ poc_cez_registers_text('locality') }} as locality,
    {{ poc_cez_registers_text('terc') }} as terc,
    {{ poc_cez_registers_text('simc') }} as simc,
    case {{ poc_cez_registers_text('mail_order') }}
        when 'TAK' then true
        when 'NIE' then false
        else error('cez_pharmacies.mail_order: not TAK or NIE: ' || coalesce(mail_order, 'NULL'))
    end as mail_order,
    entity,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from newest
