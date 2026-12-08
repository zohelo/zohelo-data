select * from (
    select distinct
        cm.concept_key,
        cm.measure_key,
        cm.source_system,
        dm.unit_key as unit_code,
        tgt.unit_key as target_unit_key,
        src.unit_key as source_unit_key,
        su.base_unit_key as source_base_unit_key,
        tu.base_unit_key as target_base_unit_key,
        case
            when su.base_unit_key = tu.base_unit_key then cast(su.factor as double) / cast(tu.factor as double)
        end as ratio
    from "r2"."gold"."concept_measures" as cm
    inner join "r2"."gold"."dim_measure" as dm on dm.measure_key = cm.measure_key
    left join lateral (
        select arg_min(coalesce(km.unit_key, k.unit_key), km.priority) as unit_key
        from "r2"."gold"."kpi_measure" as km
        inner join "r2"."gold"."kpi" as k on k.kpi_key = km.kpi_key
        where
            km.kpi_key = cm.concept_key
            and km.source_system = cm.source_system
            and cm.measure_key like km.measure_key_pattern
    ) as tgt on true
    left join lateral (
        select arg_max(um.unit_key, length(coalesce(um.measure_key_pattern, ''))) as unit_key
        from "r2"."gold"."unit_map" as um
        where
            um.source_system = cm.source_system
            and um.unit_code = dm.unit_key
            and cm.measure_key like coalesce(nullif(um.measure_key_pattern, ''), '%')
    ) as src on true
    left join "r2"."gold"."unit" as su on su.unit_key = src.unit_key
    left join "r2"."gold"."unit" as tu on tu.unit_key = tgt.unit_key
    
)