{# Centrum e-Zdrowia register of pharmaceutical wholesalers (Rejestr Hurtowni Farmaceutycznych), register PLS-043: one
   row per wholesaler permit record of the newest daily export (dane.gov.pl dataset 2134, CSV;
   bronze.cez_registers_wholesalers). Grain: wholesaler_id. Status and type (wholesaler, consignment or customs
   warehouse) as published; permit dates as published; the voivodeship's TERYT code from its printed name; powiat,
   gmina, locality, TERC and SIMC as published. No name, street, owner or case signature (Bronze allowlist). #}
with newest as ({{ poc_cez_registers_newest('cez_registers_wholesalers') }}
)

select
    cast(state_date as date) as state_date,
    {{ poc_cez_registers_id('wholesaler_id', 'cez_wholesalers.wholesaler_id') }} as wholesaler_id,
    {{ poc_cez_registers_text('status') }} as status,
    {{ poc_cez_registers_text('status') }} = 'Aktywna' as is_active,
    {{ poc_cez_registers_text('wholesaler_type') }} as wholesaler_type,
    {{ poc_cez_registers_date('permit_issue_date', 'cez_wholesalers.permit_issue_date') }} as permit_issue_date,
    {{ poc_cez_registers_date('permit_withdrawal_date', 'cez_wholesalers.permit_withdrawal_date') }}
        as permit_withdrawal_date,
    {{ poc_cez_registers_date('permit_expiry_date', 'cez_wholesalers.permit_expiry_date') }} as permit_expiry_date,
    {{ poc_cez_registers_text('voivodeship_name') }} as voivodeship_name,
    {{ poc_cez_registers_voivodeship('voivodeship_name') }} as voivodeship_code,
    {{ poc_cez_registers_text('powiat_name') }} as powiat_name,
    {{ poc_cez_registers_text('gmina_name') }} as gmina_name,
    {{ poc_cez_registers_text('locality') }} as locality,
    {{ poc_cez_registers_text('terc') }} as terc,
    {{ poc_cez_registers_text('simc') }} as simc,
    entity,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from newest
