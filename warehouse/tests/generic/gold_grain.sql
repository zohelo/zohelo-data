{# The declared grain of a Gold fact (Gold redesign P4, #3665 choice 8; docs/model.md "Grain and fact type"): one row
   per `columns`, the list its properties file declares under meta grain. Model-level (a column-level generic test
   would be given column_name). Returns each key that holds more than one row. The subject facts apply it to their
   curated: blocks (config where); the per-block writers check every block's grain before they accept it. #}
{% test gold_grain(model, columns) %}
select
    {{ columns | join(', ') }},
    count(*) as rows_per_key
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
