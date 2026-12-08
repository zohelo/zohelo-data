{# NBP exchange rates: fx_rate (moved from tests/metrics_value_range.sql). gold_price: PLN per gram of gold of 1000
   fineness, 116.35 to 624.92 (2026-03-03), latest 4 Dec 2026 (Dev trial 48024845680, #3602). #}
{% macro poc_value_range__nbp() %}
    {{ return({
        'bounds': [
            ['fx_rate', '%', '0', '100000'],
            ['gold_price', '%', '1', '1e4'],
        ],
        'models': [
            'poc_metrics_fx_rate',
            'poc_metrics_gold_price',
        ],
    }) }}
{% endmacro %}
