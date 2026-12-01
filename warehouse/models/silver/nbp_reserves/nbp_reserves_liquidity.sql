{# NBP template on international reserves and foreign currency liquidity (register PLG-047, the IMF SDDS template):
   every value of the sheets PLN, EUR and USD of pap.xlsx (entity reserves_liquidity) in bronze.nbp_reserves_cells,
   newest Landing copy (the two note sheets stay in Bronze).
   Grain: sheet_name x item_code x maturity_code x period_date (monthly).
   Layout (layout probe 46549148928, file of 20 Nov 2026), the same on the three sheets (labels compared cell by cell):
   - the header row has 'Wyszczególnienie / Item ... Stan na koniec/At the end of' in column 1 and, in columns 2
     onwards, the month as a date-formatted serial (January 2017 to October 2026; some on the 2nd or 10th day of
     the month: the month is kept); the unit ('mln EUR', 'w mln USD/mn USD') stands above it;
   - below it, one row per template line, its name 'Polish / English' in column 1. The template nests its lines
     (I.A(1)(a), II.1 outflows principal, ...) and repeats the same names ('Razem / Total', '(a) Pozycja krótka /
     Short position') under different parents, so a line is known by its place. The list `items` below names each
     line by its source row and the English words its label must contain: a label that does not contain them
     (a row inserted, moved or renamed) gives item_code null and fails not_null, never another line's code.
     Lines 'Total', 'Up to 1 month', 'More than 1 and up to 3 months', 'More than 3 months and up to 1 year' are
     the residual maturities (total, m00_01, m01_03, m03_12) of the nearest other line above; other lines: 'none'.
   - line I.A(4) 'volume in millions of fine troy ounces' is a quantity: unit mln_troy_oz on every sheet.
   Values as stored: million units of the sheet's currency (outflows negative, as printed), never converted;
   zeros are NBP's own (lines that do not apply); an empty cell is no row. cell_status 'ok' (a number) or
   'unparsed' (text in a value cell, fails accepted_values). #}
with cells as (
    select
        entity,
        sheet_name,
        row_number,
        column_number,
        trim(regexp_replace(value_text, '\s+', ' ', 'g')) as txt,
        try_cast(trim(value_text) as double) as number_value,
        cell_type = 'n'
        and contains(lower(coalesce(number_format, '')), 'yy')
        and not contains(coalesce(number_format, ''), '#') as is_date,
        source_version,
        raw_sha256
    from ({{ xlsx_newest_cells(source('nbp_reserves', 'nbp_reserves_cells')) }})
    where entity = 'reserves_liquidity' and sheet_name in ('PLN', 'EUR', 'USD')
),

items (source_row, item_code, label_words, item_name) as (
    values
    (6, 'i_a', 'official reserve assets', 'Official reserve assets'),
    (7, 'i_a_1', 'foreign currency reserves', 'Foreign currency reserves'),
    (8, 'i_a_1_a', 'securities', 'Foreign currency reserves: securities'),
    (
        9, 'i_a_1_a_ow_located_abroad', 'issuer headquartered in poland but located abroad',
        'Securities, of which issuer headquartered in Poland but located abroad'
    ),
    (10, 'i_a_1_b', 'total currency and deposits with', 'Foreign currency reserves: total currency and deposits'),
    (
        11, 'i_a_1_b_i', 'other national central banks, bis and imf',
        'Currency and deposits with other national central banks, BIS and IMF'
    ),
    (12, 'i_a_1_b_ii', 'banks headquartered in poland', 'Currency and deposits with banks headquartered in Poland'),
    (
        13, 'i_a_1_b_ii_ow_located_abroad', 'located abroad',
        'Deposits with banks headquartered in Poland, of which located abroad'
    ),
    (
        14, 'i_a_1_b_iii', 'banks headquartered outside poland',
        'Currency and deposits with banks headquartered outside Poland'
    ),
    (
        15, 'i_a_1_b_iii_ow_located_pl', 'located in poland',
        'Deposits with banks headquartered outside Poland, of which located in Poland'
    ),
    (16, 'i_a_2', 'imf reserve position', 'IMF reserve position'),
    (17, 'i_a_3', 'sdrs', 'SDRs'),
    (18, 'i_a_4', 'gold (including gold deposits', 'Gold (including gold deposits and gold swapped)'),
    (19, 'i_a_4_volume', 'volume in millions of fine troy ounces', 'Gold, volume in millions of fine troy ounces'),
    (20, 'i_a_5', 'other reserve assets', 'Other reserve assets'),
    (21, 'i_a_5_derivatives', 'financial derivatives', 'Other reserve assets: financial derivatives'),
    (22, 'i_a_5_loans', 'loans to nonbank nonresidents', 'Other reserve assets: loans to nonbank nonresidents'),
    (23, 'i_a_5_other', '/ other', 'Other reserve assets: other'),
    (24, 'i_b', 'other foreign currency assets', 'Other foreign currency assets'),
    (25, 'i_b_securities', 'securities not included', 'Other foreign currency assets: securities'),
    (26, 'i_b_deposits', 'deposits not included', 'Other foreign currency assets: deposits'),
    (27, 'i_b_loans', 'loans not included', 'Other foreign currency assets: loans'),
    (
        28,
        'i_b_derivatives',
        'financial derivatives not included',
        'Other foreign currency assets: financial derivatives'
    ),
    (29, 'i_b_gold', 'gold not included', 'Other foreign currency assets: gold'),
    (30, 'i_b_other', '/ other', 'Other foreign currency assets: other'),
    (
        32, 'ii_1', 'foreign currency loans, securities, and deposits',
        'Predetermined drains: foreign currency loans, securities and deposits'
    ),
    (
        38,
        'ii_1_out_principal',
        'principal',
        'Predetermined drains: loans, securities, deposits, outflows, principal'
    ),
    (43, 'ii_1_out_interest', 'interest', 'Predetermined drains: loans, securities, deposits, outflows, interest'),
    (49, 'ii_1_in_principal', 'principal', 'Predetermined drains: loans, securities, deposits, inflows, principal'),
    (54, 'ii_1_in_interest', 'interest', 'Predetermined drains: loans, securities, deposits, inflows, interest'),
    (60, 'ii_2_short', 'short positions', 'Predetermined drains: forwards and futures, short positions'),
    (65, 'ii_2_long', 'long positions', 'Predetermined drains: forwards and futures, long positions'),
    (70, 'ii_3', 'other (specify)', 'Predetermined drains: other'),
    (75, 'ii_3_repo_out', 'outflows related to repos', 'Predetermined drains: outflows related to repos'),
    (80, 'ii_3_repo_in', 'inflows related to reverse repos', 'Predetermined drains: inflows related to reverse repos'),
    (85, 'ii_3_trade_credit_out', 'trade credit (-)', 'Predetermined drains: trade credit (-)'),
    (90, 'ii_3_trade_credit_in', 'trade credit (+)', 'Predetermined drains: trade credit (+)'),
    (95, 'ii_3_payable', 'other accounts payable', 'Predetermined drains: other accounts payable'),
    (100, 'ii_3_receivable', 'other accounts receivable', 'Predetermined drains: other accounts receivable'),
    (106, 'iii_1', 'contingent liabilities in foreign currency', 'Contingent drains: contingent liabilities'),
    (
        111, 'iii_1_a', 'collateral guarantees on debt falling due within 1 year',
        'Contingent drains: collateral guarantees on debt falling due within 1 year'
    ),
    (116, 'iii_1_b', 'other contingent liabilities', 'Contingent drains: other contingent liabilities'),
    (
        121, 'iii_2', 'securities issued with embedded options',
        'Contingent drains: foreign currency securities issued with embedded options'
    ),
    (123, 'iii_3', 'provided by:', 'Undrawn, unconditional credit lines provided by'),
    (
        128, 'iii_3_a', 'international organizations (+)',
        'Credit lines provided by other monetary authorities, BIS, IMF and international organizations'
    ),
    (
        133, 'iii_3_a_ncb', 'other national monetary authorities (+)',
        'Credit lines provided by other national monetary authorities'
    ),
    (138, 'iii_3_a_bis', 'bis (+)', 'Credit lines provided by BIS'),
    (143, 'iii_3_a_imf', 'imf (+)', 'Credit lines provided by the IMF'),
    (
        148, 'iii_3_a_other_io', 'other international organizations (+)',
        'Credit lines provided by other international organizations'
    ),
    (
        153, 'iii_3_b', 'banks and other financial institutions headquartered in poland (+)',
        'Credit lines provided by banks and other financial institutions headquartered in Poland'
    ),
    -- NBP's English label repeats 'headquartered in Poland' for (c); the Polish one too; the IMF template's (c) is
    -- 'headquartered outside the reporting country'. Kept as line (c).
    (
        158, 'iii_3_c', 'banks and other financial institutions headquartered',
        'Credit lines provided by banks and other financial institutions, line (c)'
    ),
    (163, 'iii_4', 'provided to:', 'Undrawn, unconditional credit lines provided to'),
    (
        168, 'iii_4_a', 'international organizations (-)',
        'Credit lines provided to other monetary authorities, BIS, IMF and international organizations'
    ),
    (
        173, 'iii_4_a_ncb', 'other national monetary authorities (-)',
        'Credit lines provided to other national monetary authorities'
    ),
    (178, 'iii_4_a_bis', 'bis (-)', 'Credit lines provided to BIS'),
    (183, 'iii_4_a_imf', 'imf (-)', 'Credit lines provided to the IMF'),
    (
        188, 'iii_4_a_other_io', 'other international organizations (-)',
        'Credit lines provided to other international organizations'
    ),
    (
        193, 'iii_4_b', 'headquartered in poland (-)',
        'Credit lines provided to banks and other financial institutions headquartered in Poland'
    ),
    (
        198, 'iii_4_c', 'headquartered outside poland (-)',
        'Credit lines provided to banks and other financial institutions headquartered outside Poland'
    ),
    (204, 'iii_5_short', 'short positions', 'Contingent drains: currency options, short positions'),
    (209, 'iii_5_short_bought_puts', 'bought puts', 'Currency options, short positions: bought puts'),
    (214, 'iii_5_short_written_calls', 'written calls', 'Currency options, short positions: written calls'),
    (219, 'iii_5_long', 'long positions', 'Contingent drains: currency options, long positions'),
    (224, 'iii_5_long_bought_calls', 'bought calls', 'Currency options, long positions: bought calls'),
    (229, 'iii_5_long_written_puts', 'written puts', 'Currency options, long positions: written puts'),
    (236, 'iii_m1_short', 'short position', 'In-the-money options at current exchange rates, short position'),
    (241, 'iii_m1_long', 'long position', 'In-the-money options at current exchange rates, long position'),
    (247, 'iii_m2_short', 'short position', 'In-the-money options at a 5% depreciation, short position'),
    (252, 'iii_m2_long', 'long position', 'In-the-money options at a 5% depreciation, long position'),
    (258, 'iii_m3_short', 'short position', 'In-the-money options at a 5% appreciation, short position'),
    (263, 'iii_m3_long', 'long position', 'In-the-money options at a 5% appreciation, long position'),
    (269, 'iii_m4_short', 'short position', 'In-the-money options at a 10% depreciation, short position'),
    (274, 'iii_m4_long', 'long position', 'In-the-money options at a 10% depreciation, long position'),
    (280, 'iii_m5_short', 'short position', 'In-the-money options at a 10% appreciation, short position'),
    (285, 'iii_m5_long', 'long position', 'In-the-money options at a 10% appreciation, long position'),
    (291, 'iii_m6_short', 'short position', 'In-the-money options, other scenario, short position'),
    (296, 'iii_m6_long', 'long position', 'In-the-money options, other scenario, long position'),
    (
        303, 'iv_1_a', 'short-term domestic currency debt indexed to the exchange rate',
        'Memo: short-term domestic currency debt indexed to the exchange rate'
    ),
    (
        304, 'iv_1_b', 'settled by other means',
        'Memo: financial instruments denominated in foreign currency and settled by other means'
    ),
    (305, 'iv_1_b_ndf', 'nondeliverable forwards', 'Memo: nondeliverable forwards'),
    (306, 'iv_1_b_ndf_short', 'short positions', 'Memo: nondeliverable forwards, short positions'),
    (307, 'iv_1_b_ndf_long', 'long positions', 'Memo: nondeliverable forwards, long positions'),
    (308, 'iv_1_b_other', 'other instruments', 'Memo: other instruments settled by other means'),
    (309, 'iv_1_c', 'pladged assets', 'Memo: pledged assets'),
    (310, 'iv_1_c_reserve', 'included in reserve assets', 'Memo: pledged assets included in reserve assets'),
    (
        311, 'iv_1_c_other_fx', 'included in other foreign currency assets',
        'Memo: pledged assets included in other foreign currency assets'
    ),
    (312, 'iv_1_d', 'securities lent and on repo', 'Memo: securities lent and on repo'),
    (313, 'iv_1_d_lent_in', 'lent or repoed and included in table i', 'Memo: lent or repoed and included in Table I'),
    (
        314, 'iv_1_d_lent_out', 'lent or repoed but not included in table i',
        'Memo: lent or repoed but not included in Table I'
    ),
    (
        315, 'iv_1_d_borrowed_in', 'borrowed or acquired and included in table',
        'Memo: borrowed or acquired and included in Table I'
    ),
    (
        316, 'iv_1_d_borrowed_out', 'borrowed or acquired but not included in table',
        'Memo: borrowed or acquired but not included in Table I'
    ),
    (
        317, 'iv_1_e', 'financial derivative assets (net, marked to market)',
        'Memo: financial derivative assets (net, marked to market)'
    ),
    (318, 'iv_1_e_forwards', 'forwards / forwards', 'Memo: financial derivative assets, forwards'),
    (319, 'iv_1_e_futures', 'futures / futures', 'Memo: financial derivative assets, futures'),
    (320, 'iv_1_e_swaps', 'swapy / swaps', 'Memo: financial derivative assets, swaps'),
    (321, 'iv_1_e_options', 'opcje / options', 'Memo: financial derivative assets, options'),
    (322, 'iv_1_e_other', 'inne / other', 'Memo: financial derivative assets, other'),
    (
        323, 'iv_1_f', 'subject to margin calls',
        'Memo: derivatives with a residual maturity over one year subject to margin calls'
    ),
    (
        324, 'iv_1_f_fwd', 'forward leg of currency swaps',
        'Memo: derivatives over one year, forwards and futures vis-a-vis the domestic currency'
    ),
    (
        325,
        'iv_1_f_fwd_short',
        'short positions',
        'Memo: derivatives over one year, forwards and futures, short positions'
    ),
    (326, 'iv_1_f_fwd_long', 'long positions', 'Memo: derivatives over one year, forwards and futures, long positions'),
    (
        327, 'iv_1_f_opt', 'vis-a-vis the domestic currency',
        'Memo: derivatives over one year, options vis-a-vis the domestic currency'
    ),
    (328, 'iv_1_f_opt_short', 'short positions', 'Memo: derivatives over one year, options, short positions'),
    (329, 'iv_1_f_opt_short_bought_puts', 'bought puts', 'Memo: derivatives over one year, options, bought puts'),
    (330, 'iv_1_f_opt_short_written_calls', 'written calls', 'Memo: derivatives over one year, options, written calls'),
    (331, 'iv_1_f_opt_long', 'long positions', 'Memo: derivatives over one year, options, long positions'),
    (332, 'iv_1_f_opt_long_bought_calls', 'bought calls', 'Memo: derivatives over one year, options, bought calls'),
    (333, 'iv_1_f_opt_long_written_puts', 'written puts', 'Memo: derivatives over one year, options, written puts'),
    (335, 'iv_2_a', 'currency composition of reserves', 'Memo: currency composition of reserves'),
    (336, 'iv_2_a_sdr', 'currencies in sdr basket', 'Memo: reserves in currencies of the SDR basket'),
    (337, 'iv_2_a_non_sdr', 'currencies not in sdr basket', 'Memo: reserves in currencies not in the SDR basket')
),

header as (  -- 'Wyszczególnienie / Item ... Stan na koniec/At the end of'
    select
        sheet_name,
        min(row_number) as header_row
    from cells
    where column_number = 1 and starts_with(lower(txt), 'wyszczególnienie / item')
    group by all
),

units as (  -- above the header: 'mln EUR', 'w mln USD/mn USD', ...; one currency, the sheet's own
    select
        c.sheet_name,
        count(distinct regexp_extract(c.txt, '^(w )?mln ([A-Z]{3})', 2)) as unit_texts,
        min(regexp_extract(c.txt, '^(w )?mln ([A-Z]{3})', 2)) as unit_currency
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name and c.row_number < h.header_row
    where regexp_full_match(c.txt, '(w )?mln [A-Z]{3}(/mn [A-Z]{3})?')
    group by all
),

periods as (
    select
        c.sheet_name,
        c.column_number,
        cast(date_trunc('month', date '1899-12-30' + cast(round(c.number_value) as integer)) as date) as period_date
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name and c.row_number = h.header_row
    where c.column_number > 1 and c.is_date and c.number_value between 1 and 2958465
),

lines as (  -- column 1 below the header: the template lines
    select
        c.sheet_name,
        c.row_number,
        c.txt,
        case
            when ends_with(lower(c.txt), '/ total') then 'total'
            when ends_with(lower(c.txt), '/ up to 1 month') then 'm00_01'
            when ends_with(lower(c.txt), '/ more than 1 and up to 3 months') then 'm01_03'
            when ends_with(lower(c.txt), '/ more than 3 months and up to 1 year') then 'm03_12'
        end as maturity_code
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name and c.row_number > h.header_row
    where c.column_number = 1 and c.txt <> ''
),

lines_placed as (
    select
        l.sheet_name,
        l.row_number,
        l.txt,
        coalesce(l.maturity_code, 'none') as maturity_code,
        case
            when l.maturity_code is null then l.row_number
            else (
                select max(p.row_number)
                from lines as p
                where p.sheet_name = l.sheet_name and p.row_number < l.row_number and p.maturity_code is null
            )
        end as item_row
    from lines as l
),

lines_named as (
    select
        lp.sheet_name,
        lp.row_number,
        lp.maturity_code,
        lp.item_row,
        p.txt as item_text,
        case when contains(lower(p.txt), i.label_words) then i.item_code end as item_code,
        i.item_name
    from lines_placed as lp
    left join lines as p on lp.sheet_name = p.sheet_name and lp.item_row = p.row_number
    left join items as i on lp.item_row = i.source_row
),

data_cells as (
    select
        c.sheet_name,
        c.row_number,
        c.column_number,
        c.txt,
        c.number_value,
        c.source_version,
        c.raw_sha256
    from cells as c
    inner join header as h on c.sheet_name = h.sheet_name and c.row_number > h.header_row
    where c.column_number > 1 and c.txt <> ''
)

select
    d.sheet_name,
    case when u.unit_texts = 1 and u.unit_currency = d.sheet_name then d.sheet_name end as currency_code,
    n.item_code,
    n.maturity_code,
    n.item_name,
    n.item_text,
    'M' as frequency,
    p.period_date,
    strftime(p.period_date, '%Y-%m') as period_label,
    case when n.item_code = 'i_a_4_volume' then 'mln_troy_oz' else 'mln_' || lower(u.unit_currency) end as unit_code,
    d.number_value as value,
    case when d.number_value is not null then 'ok' else 'unparsed' end as cell_status,
    d.txt as value_text,
    d.row_number as source_row,
    d.column_number as source_column,
    d.source_version,
    d.raw_sha256
from data_cells as d
left join lines_named as n on d.sheet_name = n.sheet_name and d.row_number = n.row_number
left join periods as p on d.sheet_name = p.sheet_name and d.column_number = p.column_number
left join units as u on d.sheet_name = u.sheet_name
