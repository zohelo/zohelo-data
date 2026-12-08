select measure_key, '|' || string_agg(distinct concept_key, '|' order by concept_key) || '|' as kpi_keys from (
    
    select
        k.kpi_key as concept_key,
        k.name_en,
        k.name_pl,
        u.name_en as unit,
        m.source_system,
        m.measure_key_pattern,
        m.definition
    from "r2"."gold"."kpi_measure" as m
    inner join "r2"."gold"."kpi" as k on m.kpi_key = k.kpi_key
    inner join "r2"."gold"."unit" as u on k.unit_key = u.unit_key
    order by k.kpi_key, m.priority
) as c join "r2"."gold"."dim_measure" as b on b.activated and b.source_system = c.source_system and b.measure_key like c.measure_key_pattern group by measure_key