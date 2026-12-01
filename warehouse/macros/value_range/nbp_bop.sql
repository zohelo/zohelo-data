{# NBP balance of payments (#2780): million EUR, Poland; current account 2026-Q2 -6,225, net IIP -283,248 (Dev trial
   43163012721). Documentation only until metrics_current_account_components and metrics_fdi_inflow are in `models`
   (draft concepts are outside the test's scope). Moved from tests/metrics_value_range.sql.
   Trade in services (PLG-048, #3510): million PLN, Poland to the World, services total; exports 105,092 (2010) to
   488,062 (2025), imports 323,806 (2025) (layout probe 46611572012). Documentation only: poc_metrics_exports_services
   is not listed, as for wto_stats. #}
{% macro poc_value_range__nbp_bop() %}
    {{ return({
        'bounds': [
            ['current_account_components', '%', '-1e6', '1e6'],
            ['fdi_inflow', '%', '-1e6', '1e6'],
            ['exports_services', 'nbp_bop:services:PLN:credit:S', '0', '2e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
