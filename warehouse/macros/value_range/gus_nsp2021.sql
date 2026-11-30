{# GUS census tables (#2897): urban share in % (Dev trial 43288120956). Housing indicators (#2921), TABL. 2 of the
   housing workbook (Dev probe 46423803745): useful floor area per person 20.4 to 30.8 m2 (Poland 23.3 in 2011, 27.5 in
   2021), persons per room 0.66 to 0.99 (Poland 0.81 and 0.71); the bounds catch a scale or column error. #}
{% macro poc_value_range__gus_nsp2021() %}
    {{ return({
        'bounds': [
            ['urban_population_share', '%', '0', '100'],
            ['floor_area_per_person', '%', '5', '100'],
            ['persons_per_room', '%', '0.1', '5'],
        ],
        'models': ['poc_metrics_urban_population_share', 'poc_metrics_floor_area_per_person', 'poc_metrics_persons_per_room'],
    }) }}
{% endmacro %}
