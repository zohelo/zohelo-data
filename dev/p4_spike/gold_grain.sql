{# Spike (P4 PR 3; dev only, injected into warehouse/tests/generic/ at run time): one row per `columns` (the grain the
   properties declare under meta grain), as tests/fact_grain.sql checks the generic facts. #}
{% test gold_grain(model, columns) %}
select {{ columns | join(', ') }}, count(*) as rows_per_key
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
