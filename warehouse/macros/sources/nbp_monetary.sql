{# nbp_monetary (registers PLG-004, PLG-005): Gold registration, decision D34 (docs/source-registration.md). Block
   'monetary' (models/gold_stage/poc_build_nbp_monetary.sql). Poland only: the build stage writes geography 'PL' itself,
   so no geography macro. #}
{% macro poc_source__nbp_monetary() %}
    {{ return({'block_model': 'poc_build_nbp_monetary', 'blocks': [['monetary', 'NBP monetary and MFI balance-sheet statistics']]}) }}
{% endmacro %}
