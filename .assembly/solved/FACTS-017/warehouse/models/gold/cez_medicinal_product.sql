{{ config(alias='dim_cez_registers_medicinal_product', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; Task in the PR): one row per medicinal product (human or
   veterinary) of the Centrum e-Zdrowia register of medicinal products (Rejestr Produktów Leczniczych, register PLS-042)
   at the newest daily export (silver.cez_medicinal_products keeps the newest export only), keyed by the register's own
   product_id. Every Silver attribute as published: product and common name, type, pharmaceutical form, strength,
   authorisation holder (a company), procedure, authorisation number, validity as published and as a date when it is
   one, legal basis, the ban on use in animals and the ATC codes in the register's order (an empty list when none).
   The register is national: no territory key. Routes, substances, packages and manufacturers are not loaded in Bronze,
   so they are not in Gold either. #}
select
    product_id,
    state_date,
    product_name,
    common_name,
    product_type,
    pharmaceutical_form,
    strength,
    authorisation_holder,
    procedure_type,
    authorisation_number,
    authorisation_validity,
    authorisation_valid_until,
    legal_basis,
    animal_use_ban,
    atc_codes,
    source_version,
    raw_sha256
from {{ ref('cez_medicinal_products') }}
