{# GDOŚ Central Register of Nature Protection Forms, CRFOP (register PL-ENV-017, #3662): the forms of nature protection
   of the newest dane.gov.pl export of each form (bronze.gdos_crfop_rows, dataset 471, CC0 1.0), one row per form.
   A workbook row with fop_id opens a form; the rows after it without fop_id are further legal acts of that form, so a
   form's acts are its row and the rows up to the next fop_id (legal_acts counts them, last_act_published_date is the
   newest publication date among them). Kept as published: CRFOP id (fop_id) and INSPIRE id, the Natura 2000 site code,
   form type, name, the flag 'archiwalny' (t/f; GDOŚ does not document it: every national park reads 't'), creation
   date, area in hectares (an area published as 0.0000, 96 forms in the export of 4 Feb 2026, is NULL: not stated,
   never a zero area; the text stays in Bronze), the supervising body, and the form-specific attributes (Natura 2000 directive, protection
   plan and conservation tasks flags, buffer zone and its area, reserve kind and protection and ecosystem types,
   documentation-site kind and category, ecological-site kind). Boundary descriptions, protection goals and the act
   texts stay in Bronze. The 10 Natura 2000 sites with a PLC code (designated under both directives) appear as two
   forms each, so natura2000_site_code is not unique. Grain: fop_id. #}
with rows as (
    select *
    from {{ source('gdos_crfop', 'gdos_crfop_rows') }}
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

grouped as (
    select
        *,
        count(fop_id) over (partition by entity order by sheet_row rows unbounded preceding) as form_seq
    from rows
),

acts as (
    select
        entity,
        form_seq,
        count(*) as legal_acts,
        max(cast(akt_prawny_data_pub as date)) as last_act_published_date
    from grouped
    group by entity, form_seq
)

select
    cast(g.fop_id as bigint) as fop_id,
    g.inspire_id,
    g.kod_n2k as natura2000_site_code,
    g.entity as form_group,
    g.typ_formy_nazwa as form_type,
    g.nazwa as name,
    g.archiwalny as archiwalny_flag,
    cast(g.data_utworzenia as date) as created_date,
    g.konwencja = 't' as convention,
    nullif(cast(g.powierzchnia as decimal(14, 4)), 0) as area_ha,
    g.nadzorca as supervisor,
    g.rodzaj_n2k_nazwa as natura2000_directive,
    g.plan_ochrony = 't' as protection_plan,
    g.zadania_ochronne = 't' as conservation_tasks,
    g.otulina = 't' as buffer_zone,
    nullif(cast(g.powierzchnia_ot as decimal(14, 4)), 0) as buffer_area_ha,
    g.rodzaj_rezerwatu_nazwa as reserve_kind,
    g.typ_ochrony_nazwa as protection_type,
    g.podtyp_ochrony_nazwa as protection_subtype,
    g.typ_ekosystemu_nazwa as ecosystem_type,
    g.podtyp_ekosystemu_nazwa as ecosystem_subtype,
    g.rodzaj_stan_nazwa as documentation_site_kind,
    g.kategoria_stan_nazwa as documentation_site_category,
    g.rodzaj_uzytku_nazwa as ecological_site_kind,
    a.legal_acts,
    a.last_act_published_date,
    g.source_version,
    g.raw_sha256,
    g.ingested_at
from grouped as g
inner join acts as a on g.entity = a.entity and g.form_seq = a.form_seq
where g.fop_id is not null
