{{ config(alias='dim_gus_teryt_locality', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; #1192): the localities of the TERYT SIMC catalogue,
   official variant (register PLS-007), one row per SIMC record = simc_code, the register's own identifier (SYM), at
   the newest catalogue state (silver.teryt_simc is latest-only). Attributes as the register publishes them: the name,
   the RM locality type code (01 wieś, 96 miasto, 00 część miejscowości, ...; the WMRODZ names are not in Silver), the
   MZ flag as has_common_name (GUS: "występowanie nazwy zwyczajowej (0-tak,1-nie)"; MZ = '1', false, on every
   record of the 2026-01-01 state), the basic locality of a part (SYMPOD, null when the record is itself the basic
   locality) and the record's state date; source_version is the Bronze version carried through silver.teryt_simc.
   Areas by code, never by name: the record's gmina TERC code (WWPPGGR) and its powiat (WWPP) and voivodeship (WW)
   prefixes, each mapped through poc_map_geography (source gus_teryt) to the TERC:<code> key of dim_geography; a code
   TERYT TERC does not hold today stays '_X' with the code kept in gmina_terc_code. The TERC units themselves are the
   Polish areas of dim_geography; the record counts per area are the build stage poc_build_gus_teryt. #}
with simc as (select * from {{ ref('teryt_simc') }}),

geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'gus_teryt'
)

select
    s.simc_code,
    s.name_pl,
    nullif(trim(s.locality_type_code), '') as locality_type_code,
    s.has_common_name,
    s.parent_simc_code,
    s.gmina_terc_code,
    coalesce(gm.geography_key, '_X') as gmina_key,
    coalesce(pw.geography_key, '_X') as powiat_key,
    coalesce(wo.geography_key, '_X') as voivodeship_key,
    s.state_date,
    s.catalogue_date,
    s.source_version,
    s.raw_sha256
from simc as s
left join geo as gm on s.gmina_terc_code = gm.source_code
left join geo as pw on substr(s.gmina_terc_code, 1, 4) = pw.source_code
left join geo as wo on substr(s.gmina_terc_code, 1, 2) = wo.source_code
