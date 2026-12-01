{# NBP financial accounts (register PLG-039): every value of the long tables 'Dane - Data' of krf_szeregi.xlsx (entity
   krf_series, quarterly), KRF_w-t-w_Szeregi.xlsx (krf_wtw_series, from-whom-to-whom, quarterly) and rrf_szeregi.xlsx
   (rrf_series, annual) in bronze.nbp_financial_cells (ingestion/to_bronze/nbp_financial/load.py), newest Landing copy.
   Grain: entity x consolidation x data_type x item x instrument x sector x debtor x creditor x period_date (one
   frequency per entity: Q for krf and krf_wtw, A for rrf).
   Layout (layout probe 46557689077, files of 21 Oct 2026): one header row, then one row per series and period. The
   columns are found by their header text, never by position: 'Okres / Period', 'Konsolidacja / Consolidation' (rrf
   only: S consolidated, N non-consolidated), 'Typ danych / Data type' (S stocks, T transactions), 'Pozycja w
   bilansie / Balance sheet item' (krf and rrf: A financial assets, Z liabilities, B balancing item), 'Instrument'
   (ESA 2010 codes as printed: '(A)F.22', '(A)F.63+(A)F.64+(A)F.65', 'BF.90/B.9F'), 'Sektor / Sector' (krf and rrf),
   'Dłużnik / Debtor' and 'Wierzyciel / Creditor' (krf_wtw), 'Wartość / Value'. A column the file does not have is
   'none' for that entity; a column the entity should have and does not find is null and fails not_null.
   Periods: '2003_Q4' (krf, krf_wtw) and '2003' (rrf); a period text of the other form gives no date (not_null fails).
   Unit: the file's Info sheet must say 'Data are presented in PLN millions.' (unit_code mln_pln, else null).
   Codes are kept as printed (closed lists in accepted_values); values as stored, never rescaled; NBP's printed zeros
   are kept; an empty cell is no row (never 0). cell_status 'ok' (a number) or 'unparsed' (text, fails
   accepted_values). #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_financial', 'nbp_financial_cells')) }})
    where entity in ('krf_series', 'krf_wtw_series', 'rrf_series')
),

units as (  -- the Info sheet's statement of the unit
    select
        entity,
        count(*) as unit_statements
    from cells
    where sheet_name = 'Info' and txt = 'Data are presented in PLN millions.'
    group by all
),

header_rows as (
    select
        entity,
        min(row_number) as header_row
    from cells
    where sheet_name = 'Dane - Data' and txt = 'Okres / Period'
    group by all
),

columns as (
    select
        c.entity,
        c.column_number,
        case c.txt
            when 'Okres / Period' then 'period'
            when 'Konsolidacja / Consolidation' then 'consolidation'
            when 'Typ danych / Data type' then 'data_type'
            when 'Pozycja w bilansie / Balance sheet item' then 'item'
            when 'Instrument' then 'instrument'
            when 'Sektor / Sector' then 'sector'
            when 'Dłużnik / Debtor' then 'debtor'
            when 'Wierzyciel / Creditor' then 'creditor'
            when 'Wartość / Value' then 'value'
        end as role
    from cells as c
    inner join header_rows as h on c.entity = h.entity and c.row_number = h.header_row
    where c.sheet_name = 'Dane - Data'
),

data_rows as (
    select
        c.entity,
        c.row_number,
        max(case when k.role = 'period' then c.txt end) as period_text,
        max(case when k.role = 'consolidation' then c.txt end) as consolidation_text,
        max(case when k.role = 'data_type' then c.txt end) as data_type_text,
        max(case when k.role = 'item' then c.txt end) as item_text,
        max(case when k.role = 'instrument' then c.txt end) as instrument_text,
        max(case when k.role = 'sector' then c.txt end) as sector_text,
        max(case when k.role = 'debtor' then c.txt end) as debtor_text,
        max(case when k.role = 'creditor' then c.txt end) as creditor_text,
        max(case when k.role = 'value' then c.txt end) as value_text,
        max(case when k.role = 'value' then c.number_value end) as number_value,
        count(case when k.role = 'value' then 1 end) as value_cells,
        any_value(c.source_version) as source_version,
        any_value(c.raw_sha256) as raw_sha256
    from cells as c
    inner join header_rows as h on c.entity = h.entity and c.row_number > h.header_row
    inner join columns as k on c.entity = k.entity and c.column_number = k.column_number
    where c.sheet_name = 'Dane - Data'
    group by c.entity, c.row_number
)

select
    d.entity,
    case when d.entity = 'rrf_series' then d.consolidation_text else 'none' end as consolidation,
    d.data_type_text as data_type,
    case when d.entity = 'krf_wtw_series' then 'none' else d.item_text end as item,
    d.instrument_text as instrument,
    case when d.entity = 'krf_wtw_series' then 'none' else d.sector_text end as sector,
    case when d.entity = 'krf_wtw_series' then d.debtor_text else 'none' end as debtor,
    case when d.entity = 'krf_wtw_series' then d.creditor_text else 'none' end as creditor,
    case when d.entity = 'rrf_series' then 'A' else 'Q' end as frequency,
    case
        when d.entity = 'rrf_series' and regexp_full_match(d.period_text, '(19|20)[0-9]{2}')
            then make_date(cast(d.period_text as integer), 1, 1)
        when d.entity <> 'rrf_series' and regexp_full_match(d.period_text, '(19|20)[0-9]{2}_Q[1-4]')
            then make_date(
                cast(left(d.period_text, 4) as integer), cast(right(d.period_text, 1) as integer) * 3 - 2, 1
            )
    end as period_date,
    replace(d.period_text, '_', '-') as period_label,
    case when u.unit_statements = 1 then 'mln_pln' end as unit_code,
    d.number_value as value,
    case when d.number_value is not null and d.value_cells = 1 then 'ok' else 'unparsed' end as cell_status,
    d.value_text,
    d.row_number as source_row,
    d.source_version,
    d.raw_sha256
from data_rows as d
left join units as u on d.entity = u.entity
where d.value_text is not null
