{# NBP monetary statistics (#3398, #3399): Poland, PLN million and per cent. Newest month October 2026 (layout probe
   and Dev trial 46409169036): M3 2,993,115, M1 2,196,747, currency in circulation 507,712, MFI loans to households
   887,288 and to non-financial corporations 463,888, deposits of households 1,574,587. M3 annual growth (per cent)
   since 2005. The bounds are checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_monetary() %}
    {{ return({
        'bounds': [
            ['money_supply_m3', '%', '0', '1e8'],
            ['money_supply_m1', '%', '0', '1e8'],
            ['currency_in_circulation', '%', '0', '1e8'],
            ['household_loans', '%', '0', '1e8'],
            ['nfc_loans', '%', '0', '1e8'],
            ['household_deposits', '%', '0', '1e8'],
            ['nfc_deposits', '%', '0', '1e8'],
            ['m3_growth', '%', '-50', '100'],
        ],
    }) }}
{% endmacro %}
