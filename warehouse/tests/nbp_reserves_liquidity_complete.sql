-- nbp_reserves template on reserves and foreign currency liquidity: (1) every line (item x maturity) of every sheet has
-- a value for every month between the sheet's first and last month; (2) the three sheets carry the same 264 lines
-- (the model's list names 111 template lines: 59 without maturity columns, 51 with the four of them and one, the
-- puttable bonds of III.2, with its total only: 59 + 51 x 4 + 1 = 264); (3) the gold volume in fine troy ounces, not a currency amount, is the same on the
-- three sheets, so Gold may take it from one (poc_build_nbp_reserves takes the PLN sheet's).
-- One test per Silver model (it reads only nbp_reserves_liquidity).
with obs as (
    select * from {{ ref('nbp_reserves_liquidity') }}
),

sheets as (
    select
        sheet_name,
        min(period_date) as first_period,
        max(period_date) as last_period,
        count(distinct item_code || '|' || maturity_code) as lines
    from obs
    group by all
),

line_gaps as (
    select
        'gap' as problem,
        o.sheet_name,
        o.item_code || '|' || o.maturity_code as line,
        count(distinct o.period_date) as found
    from obs as o
    inner join sheets as s on o.sheet_name = s.sheet_name
    group by o.sheet_name, o.item_code, o.maturity_code, s.first_period, s.last_period
    having count(distinct o.period_date) <> date_diff('month', min(s.first_period), max(s.last_period)) + 1
),

line_count as (
    select
        'lines' as problem,
        sheet_name,
        null as line,
        lines as found
    from sheets
    where lines <> 264 or (select count(*) from sheets) <> 3
),

gold_volume as (
    select
        'gold volume differs' as problem,
        string_agg(sheet_name, ',') as sheet_name,
        strftime(period_date, '%Y-%m') as line,
        count(distinct value) as found
    from obs
    where item_code = 'i_a_4_volume'
    group by period_date
    having count(distinct value) <> 1 or count(*) <> 3
)

select * from line_gaps
union all
select * from line_count
union all
select * from gold_volume
