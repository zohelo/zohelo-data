-- Names of a block's breakdown dimensions and codes for gold_breakdown_slot.sql and gold_breakdown_member.sql (Gold
-- redesign P3, #3649), for a source without a code list to read: none (its build stage gives the labels it has in
-- breakdown_label_json). Columns: kind (dimension | code), dimension_id, code, label.
select
    cast(null as varchar) as kind,
    cast(null as varchar) as dimension_id,
    cast(null as varchar) as code,
    cast(null as varchar) as label
where false
