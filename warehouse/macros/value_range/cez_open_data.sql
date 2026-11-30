{# cez_open_data (#3436, #3437): BOUNDS_EVIDENCE. No metrics models yet, so the bounds are documentation only
   (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__cez_open_data() %}
    {{ return({
        'bounds': [
            ['pharmacy_covid_vaccinated_persons', 'cez_open_data:vaccinations:persons:covid_persons', '5', '1e5'],
            ['pharmacist_prescriptions', 'cez_open_data:prescriptions:prescriptions:rx_voivodeship', '5', '1e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
