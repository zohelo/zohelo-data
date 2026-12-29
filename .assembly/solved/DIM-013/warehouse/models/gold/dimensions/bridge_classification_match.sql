{{ config(list_file='dimension_lists/classification_match.csv') }}
{# Which code of one classification list equals which code of another, and how (the same, wider, narrower or partly).
   Read from the list of links; only "the same" is used in calculations (for_calculation). #}

select
    list,
    from_version,
    from_code,
    to_version,
    to_code,
    match_kind,
    from_version || ':' || from_code as from_key,
    to_version || ':' || to_code as to_key,
    match_kind = 'the same' as for_calculation
from {{ list_file() }}
