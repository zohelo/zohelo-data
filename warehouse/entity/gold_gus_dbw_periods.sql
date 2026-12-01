-- Step of the GUS DBW Gold build: the block's period ids (id_okres) placed on the calendar. DBW words a
-- period as `<cycle> - <kind of data> - <name>` ("miesiąc - dane miesięczne - styczeń", "kwartał - dane
-- kwartalne - 1 kwartał", "rok - dane roczne - rok", "co dwa lata - dane roczne - rok"); the year is the
-- row's id_daty. The frequency is the spacing of the observations, the first month comes from the name:
--   dane roczne + rok → A; dane półroczne + N półrocze → S; dane kwartalne + N kwartał → Q;
--   dane miesięczne + month → M (also when the cycle is a year or a quarter: a monthly figure taken once a
--   year or once a quarter; the cycle then becomes part of the measure key, cycle_frequency).
-- Periods that are not one plain month, quarter, half-year or calendar year are their own measures
-- (decision D45; docs/gold-coverage.md decision 5): `period_kind` goes into the measure key before the
-- frequency, the value stays as published (never differenced, never folded into the plain frequency):
--   YTD  dane narastające from January or the first quarter or half-year to the named month, quarter or
--        half-year ("styczeń - marzec", "1 kwartał - 3 kwartał", "1 kwartał", "1 półrocze - 2 półrocze"):
--        M, Q or S, placed on the first day of the closing month, quarter or half-year
--   3Y   dane trzyletnie ("rok - dane trzyletnie - rok", "co dwa lata - dane trzyletnie - rok"): A, placed
--        on 1 January of the year DBW gives
--   Y<MM> a full year that starts in month MM ("rok - dane roczne - lipiec - czerwiec" → Y07; "co trzy lata
--        - dane roczne - 2 czerwca - 1 czerwca" → Y06): A, placed on 1 January of the year DBW gives
-- The 68 period ids of all DBW Silver have one label each (Dev probe 46735209549). Everything else has no
-- frequency and its rows are not loaded (counted as explained exclusions, decision 10): cumulative periods
-- that start in July ("miesiąc - dane narastające - lipiec - marzec", a year to date of a July year, not
-- defined by D45) and part-years worded as annual ("rok - dane roczne - lipiec - grudzień"). They are never
-- folded into another frequency.
with read as (
    select
        try_cast(element_id as integer) as period_id,
        label as period_name,
        lower(trim(string_split(label, ' - ')[1])) as cycle,
        lower(trim(string_split(label, ' - ')[2])) as kind,
        lower(trim(array_to_string(string_split(label, ' - ')[3:], ' - '))) as name,
        -- first and last end of a span ("styczeń - marzec", "1 kwartał - 3 kwartał", "2 czerwca - 1 czerwca");
        -- a name without " - " is both ends
        lower(trim(string_split(array_to_string(string_split(label, ' - ')[3:], ' - '), ' - ')[1])) as span_first,
        lower(trim(string_split(array_to_string(string_split(label, ' - ')[3:], ' - '), ' - ')[-1])) as span_last
    from labels
    where column_name = 'id_okres'
),

months as (  -- nominative ("styczeń") and genitive ("2 czerwca") names
    select * from (
        values
        ('styczeń', 1), ('luty', 2), ('marzec', 3), ('kwiecień', 4), ('maj', 5), ('czerwiec', 6),
        ('lipiec', 7), ('sierpień', 8), ('wrzesień', 9), ('październik', 10), ('listopad', 11), ('grudzień', 12),
        ('stycznia', 1), ('lutego', 2), ('marca', 3), ('kwietnia', 4), ('maja', 5), ('czerwca', 6),
        ('lipca', 7), ('sierpnia', 8), ('września', 9), ('października', 10), ('listopada', 11), ('grudnia', 12)
    ) as t (month_name, month_number)
),

ends as (
    select
        r.*,
        mf.month_number as first_month_of_span,
        ml.month_number as last_month_of_span,
        try_cast(regexp_extract(r.span_first, '^([0-9]{1,2}) ', 1) as integer) as first_day_of_span,
        try_cast(regexp_extract(r.span_last, '^([0-9]{1,2}) ', 1) as integer) as last_day_of_span,
        try_cast(regexp_extract(r.span_first, '^([1-4]) kwartał$', 1) as integer) as first_quarter,
        try_cast(regexp_extract(r.span_last, '^([1-4]) kwartał$', 1) as integer) as last_quarter,
        try_cast(regexp_extract(r.span_first, '^([12]) półrocze$', 1) as integer) as first_half,
        try_cast(regexp_extract(r.span_last, '^([12]) półrocze$', 1) as integer) as last_half
    from read as r
    left join months as mf on regexp_replace(r.span_first, '^[0-9]{1,2} ', '') = mf.month_name
    left join months as ml on regexp_replace(r.span_last, '^[0-9]{1,2} ', '') = ml.month_name
),

kinds as (
    select
        e.*,
        case
            when e.kind = 'dane narastające' and e.first_month_of_span = 1 and e.last_month_of_span is not null
                then 'YTD'
            when e.kind = 'dane narastające' and e.first_quarter = 1 and e.last_quarter is not null then 'YTD'
            when e.kind = 'dane narastające' and e.first_half = 1 and e.last_half is not null then 'YTD'
            when e.kind = 'dane trzyletnie' and e.name = 'rok' then '3Y'
            -- twelve months from a month other than January: the last month is the one before the first, or the
            -- same month one day earlier ("2 czerwca - 1 czerwca")
            when
                e.kind = 'dane roczne'
                and e.first_month_of_span between 2 and 12
                and (
                    e.last_month_of_span = (e.first_month_of_span + 10) % 12 + 1
                    or (
                        e.last_month_of_span = e.first_month_of_span
                        and e.last_day_of_span = e.first_day_of_span - 1
                    )
                )
                then 'Y' || lpad(cast(e.first_month_of_span as varchar), 2, '0')
        end as period_kind
    from ends as e
)

select
    k.period_id,
    k.period_name,
    case
        when k.cycle = 'miesiąc' then 'M'
        when k.cycle = 'kwartał' then 'Q'
        when k.cycle = 'półrocze' then 'S'
        when k.cycle = 'rok' or k.cycle like 'co %' or k.cycle = 'wielolecie' then 'A'
        else 'X'
    end as cycle_frequency,
    k.period_kind,
    case
        when k.kind = 'dane roczne' and k.name = 'rok' then 'A'
        when k.kind = 'dane półroczne' and regexp_matches(k.name, '^[12] półrocze$') then 'S'
        when k.kind = 'dane kwartalne' and regexp_matches(k.name, '^[1-4] kwartał$') then 'Q'
        when k.kind = 'dane miesięczne' and m.month_number is not null then 'M'
        when k.period_kind = 'YTD' and k.last_month_of_span is not null then 'M'
        when k.period_kind = 'YTD' and k.last_quarter is not null then 'Q'
        when k.period_kind = 'YTD' and k.last_half is not null then 'S'
        when k.period_kind = '3Y' or k.period_kind like 'Y%' then 'A'
    end as frequency,
    case
        when k.kind = 'dane roczne' and k.name = 'rok' then 1
        when k.kind = 'dane półroczne' and regexp_matches(k.name, '^[12] półrocze$')
            then (cast(substr(k.name, 1, 1) as integer) - 1) * 6 + 1
        when k.kind = 'dane kwartalne' and regexp_matches(k.name, '^[1-4] kwartał$')
            then (cast(substr(k.name, 1, 1) as integer) - 1) * 3 + 1
        when k.kind = 'dane miesięczne' then m.month_number
        when k.period_kind = 'YTD' and k.last_month_of_span is not null then k.last_month_of_span
        when k.period_kind = 'YTD' and k.last_quarter is not null then (k.last_quarter - 1) * 3 + 1
        when k.period_kind = 'YTD' and k.last_half is not null then (k.last_half - 1) * 6 + 1
        when k.period_kind = '3Y' or k.period_kind like 'Y%' then 1
    end as first_month
from kinds as k
left join months as m on k.name = m.month_name
where k.period_id is not null
