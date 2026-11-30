{# cez_open_data (#3436, #3437): persons vaccinated against COVID-19 in pharmacies in one powiat and day 5 to
   4,000 (values below 5 are suppressed); pharmacist prescriptions in one voivodeship, month and status up to 58,385
   (Dev trial 46514274831). No metrics models yet, so the bounds are documentation only
   (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__cez_open_data() %}
    {{ return({
        'bounds': [
            ['pharmacy_covid_vaccinated_persons', 'cez_open_data:vaccinations:persons:covid_persons', '5', '2e4'],
            ['pharmacist_prescriptions', 'cez_open_data:prescriptions:prescriptions:rx_voivodeship', '5', '5e5'],
        ],
        'models': [],
    }) }}
{% endmacro %}
