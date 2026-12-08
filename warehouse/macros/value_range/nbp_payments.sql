{# NBP cash circulation and payment cards (#3472, #3473): Poland. Bounds from layout probe 46562110939: banknotes and
   coins in circulation 73,146 (January 2007) to 521,525 PLN million (October 2026); payment cards in issue 3.9 million
   (1998Q4) to 47.1 million; card transactions 28.3 million (1999Q1) to about 2.9 billion a quarter, worth PLN 2.4
   billion to about PLN 360 billion a quarter; ATMs 8,054 (2004Q4) to 24,000. The bounds catch a value read in
   thousands or millions, or a share row read as a count. The bounds are
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_payments() %}
    {{ return({
        'bounds': [
            ['banknotes_coins_in_circulation', 'nbp_payments:%', '10000', '2000000'],
            ['payment_cards_in_issue', 'nbp_payments:%', '1000000', '200000000'],
            ['card_transactions_number', 'nbp_payments:%', '1000000', '20000000000'],
            ['card_transactions_value', 'nbp_payments:%', '100000000', '10000000000000'],
            ['atms_number', 'nbp_payments:%', '1000', '100000'],
        ],
    }) }}
{% endmacro %}
