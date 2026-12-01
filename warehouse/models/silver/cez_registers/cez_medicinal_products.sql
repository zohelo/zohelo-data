{# Centrum e-Zdrowia register of medicinal products (Rejestr Produktów Leczniczych), register PLS-042: one row per
   medicinal product (human or veterinary) of the newest daily export (dane.gov.pl dataset 397, XML;
   bronze.cez_registers_products). Grain: product_id. Names, form, strength, authorisation holder (companies),
   procedure, authorisation number, validity and legal basis as published; authorisation_valid_until = the validity
   when it is a date (null for 'Bezterminowe' or empty); atc_codes = the product's ATC codes in the register's order
   (an empty list when it has none). Routes, substances, packages and manufacturers are not loaded. #}
with newest as ({{ poc_cez_registers_newest('cez_registers_products') }}
)

select
    cast(state_date as date) as state_date,
    {{ poc_cez_registers_id('product_id', 'cez_medicinal_products.product_id') }} as product_id,
    {{ poc_cez_registers_text('product_name') }} as product_name,
    {{ poc_cez_registers_text('common_name') }} as common_name,
    {{ poc_cez_registers_text('product_type') }} as product_type,
    {{ poc_cez_registers_text('pharmaceutical_form') }} as pharmaceutical_form,
    {{ poc_cez_registers_text('strength') }} as strength,
    {{ poc_cez_registers_text('authorisation_holder') }} as authorisation_holder,
    {{ poc_cez_registers_text('procedure_type') }} as procedure_type,
    {{ poc_cez_registers_text('authorisation_number') }} as authorisation_number,
    {{ poc_cez_registers_text('authorisation_validity') }} as authorisation_validity,
    case
        when regexp_full_match(trim(authorisation_validity), '[0-9]{4}-[0-9]{2}-[0-9]{2}')
            then cast(trim(authorisation_validity) as date)
    end as authorisation_valid_until,
    {{ poc_cez_registers_text('legal_basis') }} as legal_basis,
    case
        when {{ poc_cez_registers_text('animal_use_ban') }} is null then false
        when {{ poc_cez_registers_text('animal_use_ban') }} = 'TAK' then true
        else error('cez_medicinal_products.animal_use_ban: not TAK or empty: ' || animal_use_ban)
    end as animal_use_ban,
    case
        when {{ poc_cez_registers_text('atc_codes') }} is null then cast([] as varchar[])
        else string_split(trim(atc_codes), '|')
    end as atc_codes,
    entity,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from newest
