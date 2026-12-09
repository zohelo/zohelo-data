-- Names of one GUS DBW block's breakdown dimensions and positions for gold_breakdown_slot.sql and
-- gold_breakdown_member.sql (Gold redesign P3, #3649), from the dictionary files of its Silver files (`dictionary`:
-- bronze.dbw_dictionary_items; columns id_wymiar_<n> name dimension ids, id_pozycja_<n> position ids). Where the
-- files word a label differently, the newest file's wording is taken, as gold_gus_dbw_labels.sql does.
select
    case when regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$') then 'dimension' else 'code' end as kind,
    case when regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$') then cast(id_elementu as varchar) end as dimension_id,
    case when regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$') then cast(id_elementu as varchar) end as code,
    arg_max(opis, (entity_id, opis)) as label
from dictionary
where regexp_matches(lower(nazwa_kolumny), '^id_(wymiar|pozycja)_[1-9]$') and id_elementu is not null
group by all
