{{ config(alias='fact_regulatory_filing') }}
{# Gold event table (filings, FAC-08): one row per report of the three sources, keyed by filing_key ('knf_espi:<report_id>',
   'gpw_ebi:<report_id>' or 'xbrl_filings:<fxo_id>'), from silver.knf_espi_reports, silver.gpw_ebi_reports and
   silver.xbrl_filings_filings. ESPI and EBI give no official number of the company, so their reports point to the unknown
   organisation; a yearly ESEF report is joined to the current organisation with its LEI, and an unknown LEI also gives the
   unknown organisation. The issuer name is kept as printed and is never matched to a company by name. #}
with company as (
    select
        lei,
        organisation_sk
    from {{ ref('dim_organisation') }}
    where is_current
),

espi as (
    select
        'knf_espi:' || r.report_id as filing_key,
        'ESPI' as channel,
        'knf_espi' as source_system,
        r.received_date as date_key,
        r.report_type as kind,
        cast(null as varchar) as report_number,
        r.issuer_name,
        cast(null as varchar) as isin,
        cast(null as varchar) as lei,
        cast(null as date) as period_end,
        r.link,
        {{ poc_sk('organisation', ["'_U'"]) }} as organisation_sk,
        r.source_version,
        r.raw_sha256
    from {{ ref('knf_espi_reports') }} as r
),

ebi as (
    select
        'gpw_ebi:' || g.report_id as filing_key,
        'EBI' as channel,
        'gpw_ebi' as source_system,
        g.published_date as date_key,
        g.category as kind,
        g.report_number,
        g.issuer_name,
        g.isin,
        cast(null as varchar) as lei,
        cast(null as date) as period_end,
        g.link,
        {{ poc_sk('organisation', ["'_U'"]) }} as organisation_sk,
        g.source_version,
        g.raw_sha256
    from {{ ref('gpw_ebi_reports') }} as g
),

esef as (
    select
        'xbrl_filings:' || f.fxo_id as filing_key,
        'ESEF' as channel,
        'xbrl_filings' as source_system,
        cast(f.date_added as date) as date_key,
        'annual report' as kind,
        cast(null as varchar) as report_number,
        f.issuer_name,
        cast(null as varchar) as isin,
        f.lei,
        f.period_end,
        f.package_url as link,
        coalesce(c.organisation_sk, {{ poc_sk('organisation', ["'_U'"]) }}) as organisation_sk,
        f.source_version,
        f.raw_sha256
    from {{ ref('xbrl_filings_filings') }} as f
    left join company as c on f.lei = c.lei
)

select * from espi
union all
select * from ebi
union all
select * from esef
