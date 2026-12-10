{{ config(alias='fact_labour_market_annual', materialized='gold_external') }}
{# Spike (P4 PR 3, #3665; dev only, injected into warehouse/models/gold/ at run time): the labour-market annual subject
   fact. Written per block by warehouse/observations.py (choice 3), never by dbt: this body is what `dbt show` and
   compiled lineage read; the gold_external materialization runs no part of it. #}
select * from {{ this }}
