{{ config(alias='protected_area') }}
{# Gold entity table (register source, playbook section 7; #3662): one row per form of nature protection of Poland
   from GDOŚ's Central Register of Nature Protection Forms (CRFOP, register PL-ENV-017), keyed by the form's INSPIRE
   identifier as CRFOP publishes it (crfop_inspire_id, namespace PL.ZIPOP.1393), with the CRFOP id and, for Natura
   2000 sites, the EU site code. Newest dane.gov.pl export of each form (silver.gdos_crfop_protected_areas is
   latest-only). No areas: the export names no gmina, powiat or voivodeship and has no geometry (only the blocked WFS
   has them), so no geography key. source_system is a column so that another source's protected areas extend this
   table instead of copying it. #}
select
    inspire_id as crfop_inspire_id,
    fop_id as crfop_fop_id,
    natura2000_site_code,
    'gdos_crfop' as source_system,
    form_group,
    form_type,
    name,
    archiwalny,
    created_date,
    area_ha,
    supervisor,
    natura2000_directive,
    protection_plan,
    conservation_tasks,
    buffer_zone,
    buffer_area_ha,
    reserve_kind,
    protection_type,
    ecosystem_type,
    documentation_site_kind,
    ecological_site_kind,
    legal_acts,
    last_act_published_date,
    source_version,
    raw_sha256
from {{ ref('gdos_crfop_protected_areas') }}
