{# cez_open_data (#3436, #3437): persons vaccinated against COVID-19 in pharmacies in one powiat and day 5 to
   4,000 (values below 5 are suppressed); pharmacist prescriptions in one voivodeship, month and status up to 58,385
   (Dev trial 46514274831); COVID-19 cases reported in one area and day up to about 35,000 (Poland, April 2021), deaths
   up to about 1,000, shares of fully vaccinated residents 0 to 100 % (PLS-038, #3478). No metrics models yet, so the
   bounds are documentation only (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__cez_open_data() %}
    {{ return({
        'bounds': [
            ['pharmacy_covid_vaccinated_persons', 'cez_open_data:vaccinations:persons:covid_persons', '5', '2e4'],
            ['pharmacist_prescriptions', 'cez_open_data:prescriptions:prescriptions:rx_voivodeship', '5', '5e5'],
            ['covid_new_cases', 'cez_open_data:covid:persons:covid_cases', '0', '1e5'],
            ['covid_deaths', 'cez_open_data:covid:persons:covid_deaths', '0', '5e3'],
            ['covid_fully_vaccinated_share', 'cez_open_data:covid:pct_population:full_share', '0', '100'],
        ],
        'models': [],
    }) }}
{% endmacro %}
