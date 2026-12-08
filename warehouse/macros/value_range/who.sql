{# WHO data.who.int (#2408): years; highest 87.37 (all areas, 2000-2021, Dev trial 43159213097). #}
{% macro poc_value_range__who() %}
    {{ return({
        'bounds': [
            ['life_expectancy', '%', '0', '130'],
        ],
    }) }}
{% endmacro %}
